# Building and Testing OpenWrt Packages

## 1. Decide the artifact format first

| Target release | Package manager | Artifact | Feed config | Self-built install command |
| --- | --- | --- | --- | --- |
| 24.10.x and older | `opkg` | `.ipk` | `/etc/opkg/distfeeds.conf` | `opkg install ./x.ipk` |
| 25.12.x and newer | `apk` (Alpine Package Keeper) | `.apk` | `/etc/apk/repositories.d/distfeeds.list` | `apk add --allow-untrusted ./x.apk` |

Both formats are produced from the *same* Makefile; the build system selects the backend from the
`CONFIG_USE_APK` Kconfig symbol. Never hand-package an `.ipk`/`.apk` — always let the build system do it.

Naming differs:

```
OPKG:  $(NAME)$(ABIV)_$(VERSION)_$(PKGARCH).ipk     → myapp_1.0.0-r1_mipsel_24kc.ipk
APK:   $(NAME)$(ABIV)-$(VERSION).apk                → myapp_1.0.0-r1.apk
```

`PKGARCH:=all` packages (pure scripts, LuCI JS apps) use the `all`/`noarch` arch and install on any target.

## 2. Route A — official SDK container (recommended)

The SDK is a relocatable, prebuilt cross toolchain for one target. It cannot build kernel modules.

```sh
mkdir -p work/bin work/feed/mypkg && cd work
# put your package tree at ./feed/mypkg/  (or use a src-link feed)

docker run --rm -it -v "$PWD/feed:/feed" -v "$PWD/bin:/builder/bin" \
  openwrt/sdk:x86-64-25.12.0 /bin/bash

# ---- inside the container ----
echo "src-link myfeed /feed" >> feeds.conf
./scripts/feeds update -a
./scripts/feeds install -a
[ ! -d ./scripts ] && ./setup.sh        # snapshot images only: downloads the SDK payload
make defconfig
make package/mypkg/{clean,compile} V=s -j$(nproc)
# → bin/packages/<arch>/myfeed/mypkg_<ver>-r1.<ext>
```

Container tags: `<target>-<version>` (e.g. `x86-64-25.12.0`, `ramips-mt7621-24.10.2`) or
`<arch>-<version>`. Registries are interchangeable: `openwrt/sdk`, `ghcr.io/openwrt/sdk`,
`quay.io/openwrt/sdk`. Use `main` or `SNAPSHOT` for rolling builds. Sizes are 1–2 GB.

Always mount `./bin` to the host, otherwise the artifact disappears with the container.

## 3. Route B — GitHub Actions (works with no local Docker / no Linux)

`openwrt/gh-action-sdk` builds packages inside the official SDK containers on a runner and uploads the
artifacts. Generated workflow (see `assets/templates/github-actions-build.yml.tmpl`):

```yaml
name: Build OpenWrt Package
on: [ push, workflow_dispatch, pull_request ]

jobs:
  build:
    name: Build ${{ matrix.arch }}
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        arch: [ x86_64, mipsel_24kc, aarch64_cortex-a53 ]
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - name: Build
        uses: openwrt/gh-action-sdk@main
        env:
          ARCH: ${{ matrix.arch }}-25.12.0      # pin the release, don't float
      - uses: actions/upload-artifact@v4
        with:
          name: ${{ matrix.arch }}-packages
          path: bin/packages/${{ matrix.arch }}/*/*.{ipk,apk}
          if-no-files-found: error
```

Useful environment variables: `ARCH` (SDK image tag), `PACKAGES` (space-separated subset to build),
`EXTRA_FEEDS` (extra feeds, `|` becomes whitespace), `FEEDNAME` (feed name, default `action`),
`INDEX=1` (also build the repository index), `KEY_BUILD` (usign key for `.ipk` feed signing),
`PRIVATE_KEY` (key for `.apk` feed signing), `IGNORE_ERRORS`, `V` (verbosity), `NO_REFRESH_CHECK`,
`NO_SHFMT_CHECK`, `NO_DEFAULT_FEEDS`, `BUILD_LOG=1`.

## 4. Route C — local Linux buildroot / SDK

```sh
git clone https://git.openwrt.org/openwrt/openwrt.git
cd openwrt
git checkout openwrt-25.12            # or v24.10.2
./scripts/feeds update -a && ./scripts/feeds install -a
make menuconfig                       # select target + set your package to <M> or <*>
make defconfig
make toolchain/install                 # once; ~1 h
make package/mypkg/{clean,compile} V=s -j$(nproc)
```

For a buildroot, add a local feed instead of copying sources into `package/`:

```sh
echo "src-link myfeed /home/me/my-feed" >> feeds.conf
./scripts/feeds update myfeed && ./scripts/feeds install -a -p myfeed
```

A `src-link` feed makes the buildroot read your working tree directly — no copy step, instant
iteration. `./scripts/feeds update -a && ./scripts/feeds install -a` after adding feeds.

## 5. Useful build targets

| Command | Effect |
| --- | --- |
| `make package/<name>/clean` | Remove build dir and artifacts for the package. |
| `make package/<name>/prepare` | Download + unpack + apply patches only. |
| `make package/<name>/compile` | prepare + compile + package. |
| `make package/<name>/install` | Stage into `$(PKG_INSTALL_DIR)`. |
| `make package/index` | Rebuild the repository index (needed to serve `bin/packages/` as a feed). |
| `make package/<name>/compile V=s` | Verbose output — use `V=s` (or `V=99`) for every real debugging run. |
| `make -j$(nproc)` | Build everything selected. |

Output locations:

```
bin/packages/<arch>/<feed>/<name>_<ver>-r<rel>_<arch>.ipk     (opkg)
bin/packages/<arch>/<feed>/<name>-<ver>.apk                   (apk)
build_dir/target-<arch>_<libc>/<name>-<version>/              (unpacked/built sources)
build_dir/<host dirs>/                                        (host tools)
staging_dir/target-<arch>_<libc>/                             (headers/libs for dependents)
```

## 6. Verifying an artifact without a device

`scripts/inspect_artifact.py` parses the artifact directly:

```bash
python scripts/inspect_artifact.py bin/packages/x86_64/myfeed/myapp-1.0.0-r1.apk
```

It reports package metadata (name/version/arch/license/depends), the installed file list with sizes,
and applies the same generic checks the upstream OpenWrt package CI applies:

- **Hardcoded build path** — ELF/script payload containing `/build_dir/` (breaks nothing at runtime but
  means a path leaked into the build → almost always a bug).
- **Unstripped ELF** — a `.symtab` section in an installed binary; bloats flash.
- **Missing shared-library dependency** — an undefined `NEEDED` library not in the payload or in the
  declared `DEPENDS`.
- **Executable bit** — files under `/usr/bin`, `/usr/sbin`, `/etc/init.d` that are not `0755`.

## 7. Installing and testing on a device

```sh
# copy over
scp myapp_1.0.0-r1_mipsel_24kc.ipk root@192.168.1.1:/tmp/    # 24.10-
scp myapp_1.0.0-r1.apk          root@192.168.1.1:/tmp/       # 25.12+

# install
ssh root@192.168.1.1 'cd /tmp && opkg update && opkg install ./myapp_1.0.0-r1_mipsel_24kc.ipk'
ssh root@192.168.1.1 'cd /tmp && apk add --allow-untrusted ./myapp_1.0.0-r1.apk'

# verify
ssh root@192.168.1.1 'opkg files myapp'          # or: apk info -L myapp
ssh root@192.168.1.1 'apk info --contents myapp'
```

Self-built packages are unsigned. `opkg` ignores signatures for local files, **`apk` does not** — hence
`--allow-untrusted`. To serve a local feed, generate the index (`make package/index`) and point the
device at the directory (`/etc/opkg/customfeeds.conf` or `/etc/apk/repositories.d/`).

## 8. Testing in QEMU / a container (no hardware needed)

The official rootfs containers give a real OpenWrt runtime:

```sh
# same architecture as the host (x86_64 → runs natively)
docker run --rm -it -v /tmp:/tmp openwrt/rootfs:x86_64-25.12.0
# inside:
[ ! -d ./scripts ] && ./setup.sh        # snapshot tags only
mkdir -p /var/lock
apk update
apk add --allow-untrusted /tmp/myapp-1.0.0-r1.apk
myapp --version
```

For a foreign architecture use QEMU user-mode emulation — on Linux install `qemu-user-static` and
`binfmt-support`, then `docker run --platform linux/arm64 openwrt/rootfs:...` works transparently; on
Windows use the `--platform` flag with Docker Desktop's built-in QEMU.

Full-system testing (kernel modules, firewall, real networking) needs a real QEMU VM:

```sh
wget https://downloads.openwrt.org/releases/25.12.0/targets/x86/64/openwrt-25.12.0-x86-64-generic-ext4-combined.img.gz
gunzip -k openwrt-25.12.0-x86-64-generic-ext4-combined.img.gz
qemu-system-x86_64 -m 256 -drive file=openwrt-25.12.0-x86-64-generic-ext4-combined.img,format=raw \
  -netdev user,id=n0 -device e1000,netdev=n0 -nographic
```

## 9. The `test.sh` contract (upstream CI)

Place these next to the package `Makefile`; the official CI executes them inside a rootfs container
after installing the artifact. They are optional but strongly recommended.

| Script | When it runs | Contract |
| --- | --- | --- |
| `pre-test.sh` | before install | install test-only deps, e.g. `apk add openssl-util` |
| `test.sh` | after install | called with `$1=<PKG_NAME (incl. variant)>` and `$2=<upstream version>`; exit non-zero on failure |
| `test-version.sh` | instead of the generic version check | set `PKG_NAME`/`PKG_VERSION` env vars, `case` on `$PKG_NAME`; exit 0 if unverifiable, 1 if package unknown |

```sh
#!/bin/sh
# test.sh — verify the feature actually works, not just that files exist
case "$1" in
"mytool")
	mytool --version 2>&1 | grep -F "$2" || exit 1
	/etc/init.d/mytool start
	sleep 2
	pidof mydaemon >/dev/null || { logread; exit 1; }
	mytool status | grep -q '"running":true' || exit 1
	/etc/init.d/mytool stop
	;;
*)	echo "untested package $1" >&2; exit 1 ;;
esac
```

`$CI_HELPERS` points at `ci_helpers.sh` with colour-output helpers when running under CI.

## 10. opkg ↔ apk command cheatsheet

| Task | opkg (24.10-) | apk (25.12+) |
| --- | --- | --- |
| refresh index | `opkg update` | `apk update` |
| install | `opkg install x` | `apk add x` |
| refresh + install | `opkg update && opkg install x` | `apk --update-cache add x` |
| remove | `opkg remove x` | `apk del x` |
| list installed | `opkg list-installed` | `apk info` |
| list available | `opkg list` | `apk list` |
| search | `opkg list \| grep p` | `apk list p` |
| package info | `opkg info p` | `apk info -a p` |
| files in package | `opkg files p` | `apk info -L p` |
| which package owns a file | `opkg search p` | `apk info --who-owns p` |
| dependencies | `opkg depends p` | `apk info --depends p` |
| reverse deps | `opkg whatdepends p` | `apk info --rdepends p` |
| providers | `opkg -A whatprovides p` | `apk list --providers p` |
| dry run | — | `apk del --simulate p` |
| install local, unsigned | `opkg install ./x.ipk` | `apk add --allow-untrusted ./x.apk` |
| extract without installing | `tar -xvf x.ipk` | `apk extract --allow-untrusted x.apk` |
| list package files (raw) | — | `apk info --contents p` |
| dump index metadata | — | `apk adbdump packages.adb` |

Never run `apk upgrade` on a router to update all packages — incomplete dependency metadata can brick
the device. Upgrade through Attended Sysupgrade / `owut` / the firmware selector instead.

## 11. Cross-architecture notes

- The SDK/toolchain must match the target *subtarget*, not just the CPU family. A `ramips/mt7621`
  artifact will not run on `ramips/mt76x8` even though both are `mipsel_24kc`.
- `.ipk`/`.apk` arch strings come from the SDK: `mipsel_24kc`, `mips_24kc`, `arm_cortex-a7_neon-vfpv4`,
  `aarch64_cortex-a53`, `x86_64`, `i386_pentium4`, …
- An `Exec format error` on install or first run means an architecture mismatch, not a broken package.
- `PKGARCH:=all` sidesteps all of this for pure scripts and JS.
