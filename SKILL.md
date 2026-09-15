---
name: packwrt
description: "Develop, package, build and test OpenWrt software packages end-to-end. Use this skill whenever the task involves OpenWrt, ImmortalWrt or LEDE plugin and add-on development, LuCI web app development, package Makefile authoring, .ipk (opkg) or .apk (apk) artifact building, OpenWrt SDK, Docker or GitHub Actions build pipelines, custom feed repositories, procd init scripts, UCI configuration and uci-defaults, rpcd plus ACL wiring, or installing and testing a package on a router or in a QEMU/rootfs container. Trigger on phrases such as 'OpenWrt 插件', 'OpenWrt 软件包', '写个 luci-app', '打包 ipk', '编译 apk', 'openwrt package', 'feeds 源', 'opkg install 自制包', 'OpenWrt SDK 编译', '路由器插件开发', or any request to port software to OpenWrt."
license: MIT
agent_created: true
---

# OpenWrt Package Development

Build OpenWrt packages (CLI tools, daemons, kernel modules, LuCI web apps) and get them compiled,
packaged and verified with the minimum number of moving parts.

## Non-negotiable facts (verify these first, they break builds silently)

1. **Two package managers are live in the wild — pick the right one per target.**
   - OpenWrt **24.10 and older → `opkg` → `.ipk` artifacts**, repo config `/etc/opkg/distfeeds.conf`
   - OpenWrt **25.12 and newer → `apk` (Alpine Package Keeper) → `.apk` artifacts**, repo config `/etc/apk/repositories.d/distfeeds.list`
   - The **same Makefile source produces both**; the build system decides based on `CONFIG_USE_APK`. Do NOT hand-write `.ipk`/`.apk`.
   - Always ask or detect the target release before building. A `.ipk` will not install on 25.12+ and vice versa.
2. **Makefile recipe lines MUST be indented with a real TAB.** Spaces produce `missing separator` /
   silently ignored rules. This is the single most common failure.
3. **Every package Makefile must end with `$(eval $(call BuildPackage,<name>))`** (one call per produced
   binary package). LuCI apps get this automatically via `luci.mk`.
4. **`PKG_NAME` must not contain underscores** — the build system uses `_` to separate name/version/arch
   in artifact filenames.
5. **`PKG_LICENSE` (SPDX) + `PKG_MAINTAINER` are mandatory** for any package intended for a feed or
   upstream submission. Missing license metadata is a compliance failure, not a style nit.
6. **`PKG_HASH` must be a SHA-256** of the source tarball (64 hex chars), and it must be regenerated
   whenever `PKG_VERSION` changes. `md5` is legacy; `PKG_MD5SUM` should not be used for new packages.
7. Bump `PKG_RELEASE` (not `PKG_VERSION`) when the *packaging* changes but the upstream version stays
   the same. Reset it to `1` when `PKG_VERSION` changes.

## Operating rules for the executing agent

Follow these before writing code. Every rule here is here because breaking it
produced a package that built, installed, and then silently did nothing.

### Plan before acting

Write a numbered plan and list the assumptions it rests on **before** creating or
editing a file:

```
Plan
1. Target: OpenWrt <release> / <target> / <subtarget> / <arch>   [source: user | device]
2. Artifact: .ipk | .apk                                          [derived from release]
3. Package type: <type>                                           [source: user]
4. Scaffold -> 5. Validate until 0 errors -> 6. Build -> 7. Inspect, install, run test.sh
Assumptions to confirm: <anything the user has not supplied>
```

If the plan depends on a fact you do not have, stop and ask. Do not proceed on a guess.

### Never invent these

| Fact | Where it must come from |
| --- | --- |
| Release / target / subtarget / architecture | the user, or `cat /etc/openwrt_release` on the device |
| `PKG_HASH` | **compute it** with `sha256sum` on the downloaded tarball |
| Licence and SPDX id | the upstream `LICENSE` / `COPYING` - read it |
| SDK container tag | `references/build-and-test.md` or openwrt.org |
| LuCI API names, `menu.d` / `acl.d` keys | `references/luci-app-guide.md` |
| Dependency package names | grep the feed - do not assume `libfoo` exists |
| Whether the artifact is `.ipk` or `.apk` | derive from the release: `<=24.10` ipk, `>=25.12` apk |

If a source is unavailable, say "I could not verify this" and ask. A wrong hash or a
made-up dependency only fails after a full build.

### Verify, then report real output

Never say "done" or "should work". Run the command and quote the actual output:

- Scaffolded? run `validate_package.py`, quote `0 error(s)`.
- Built? run `inspect_artifact.py`, quote the checks.
- Installed? run the package's `test.sh`, quote the exit status.

If a step cannot run in this environment (no Docker, no device), say so and name the
step the user must run. Never simulate a result you did not observe.

### Failure protocol

1. Read the actual error. 2. Look it up in `references/troubleshooting.md`.
3. Fix and re-run. 4. After **two** failed attempts, stop and report: the exact
command, the exact error, what you tried, and what you need.

### Definition of done

- [ ] Target release and architecture confirmed with the user or the device
- [ ] `validate_package.py` reports **0 errors** (quoted in the reply)
- [ ] `PKG_LICENSE` and `PKG_MAINTAINER` set, licence verified against upstream
- [ ] Artifact inspected with `inspect_artifact.py` (quoted)
- [ ] `test.sh` exercises the feature, not merely the file list
- [ ] `fix_exec_bits.py` run if the package ships anything under `root/`
- [ ] Anything unverifiable here is listed explicitly as a follow-up

## Platform support (check this before promising a build)

The tooling here is standard-library Python and behaves identically on Windows, macOS and Linux.
Compiling a package is a different matter - that always needs a Linux toolchain. So run this first:

```bash
python scripts/check_env.py
```

It probes the OS, Python, git and docker - including whether the docker *engine* is actually
reachable, which a bare `which docker` check gets wrong - then reports which of the three build routes
is usable and recommends one. `--json` for machine-readable output, `--strict` to exit non-zero when
no route is available.

Three platform traps the bundled tools already handle:

- **No POSIX mode bits on Windows.** Files created there are always `100644` in git. For `files/*` the
  package Makefile fixes that at install time with `$(INSTALL_BIN)`, but LuCI payloads under `root/`
  are copied by `luci.mk` with `cp -pR`, which *preserves* the source mode - so an init script or a
  `uci-defaults` script without the bit installs cleanly and then silently never runs. Run
  `python scripts/fix_exec_bits.py <feed>` (it fixes the filesystem mode *and* the git index), and gate
  it in CI with `--check`.
- **CRLF.** A Makefile or shell script generated with CRLF fails with `missing separator`, or with a
  baffling `not found` on the device. All generated output is LF-only, `.gitattributes` normalises the
  repository, and `validate_package.py` flags CRLF in any shipped file.
- **Console codepage.** Windows consoles default to a legacy codepage and would crash on a non-ASCII
  path. Every script forces stdout/stderr to UTF-8 with `errors="replace"`.

## Bundled tooling

| Script | Purpose | Docker? |
| --- | --- | --- |
| `scripts/check_env.py` | Report which build route this machine can actually use | no |
| `scripts/scaffold_package.py` | Generate a complete package tree (6 types, 27 templates) | no |
| `scripts/validate_package.py` | Static analysis; non-zero exit on real problems | no |
| `scripts/inspect_artifact.py` | Parse a built `.ipk`/`.apk`; upstream CI's generic checks | no |
| `scripts/fix_exec_bits.py` | Set the executable bit on the filesystem and in the git index | no |

## Workflow

Follow these five phases. Do not skip straight to writing a Makefile before Phase 1 — a wrong target
release invalidates everything downstream.

### Phase 1 — Establish the target (ask, do not assume)

Collect, in one short round of questions:

| Needed | Why it matters |
| --- | --- |
| Target release (`24.10.x` / `25.12.x` / snapshot) | decides `.ipk` vs `.apk` |
| Target platform (`x86/64`, `ramips/mt7621`, `qualcommax/ipq807x`, `bcm27xx/bcm2712`, …) | SDK/toolchain selection |
| Architecture (`mipsel_24kc`, `aarch64_cortex-a53`, `x86_64`, …) | artifact directory + SDK image tag |
| Package kind | CLI tool / daemon (procd) / library / kernel module / LuCI app |
| Upstream source | release tarball, git repo, or local source bundled in the package |
| Runtime dependencies | `DEPENDS:=+libxyz +kmod-...` |
| Where it will be tested | real device, QEMU VM, or a container |

If the user does not know the architecture, tell them to run on the device:

```sh
cat /etc/openwrt_release          # DISTRIB_TARGET='ramips/mt7621'
grep -o 'Architecture:.*' /etc/os-release 2>/dev/null
opkg print-architecture 2>/dev/null || apk --print-arch
```

### Phase 2 — Scaffold the package tree

Never hand-create the directory layout. Generate it so paths and boilerplate are correct:

```bash
python scripts/scaffold_package.py --type luci-app   --name myapp   --version 1.0.0 \
    --license GPL-2.0 --maintainer "Your Name <you@example.com>" --out ./my-feed
python scripts/scaffold_package.py --type c-daemon  --name mydaemon --version 2.1.0 \
    --license MIT --maintainer "Your Name <you@example.com>" --out ./my-feed
python scripts/scaffold_package.py --type script    --name myscript --version 0.1.0 --out ./my-feed
```

`--type` accepts: `luci-app`, `c-binary`, `c-daemon`, `script`, `kernel-module`, `library`.
The generator also writes feed-level helpers so the package can be built from any host OS: a
`feeds.conf.default.snippet`, `build-in-docker.sh` (Linux/macOS/WSL/Git Bash), `build-in-docker.ps1`
(Windows) and `.github/workflows/build-package.yml` (GitHub Actions). See
`references/makefile-reference.md` for every generated variable, and `references/luci-app-guide.md`
for the LuCI app layout.

### Phase 3 — Validate statically, before spending build time

```bash
python scripts/validate_package.py ./my-feed/myapp
```

This lints structure, Makefile fields, TAB indentation, JSON validity of `menu.d`/`acl.d`, LuCI view
vs `menu.action.path` consistency, init-script form and ACL/ubus coverage. Fix **every** error before
building. Details on what it checks: `references/troubleshooting.md`.

### Phase 4 — Build

Choose exactly one route, based on what is actually available on the machine.

| Route | Use when | Cost |
| --- | --- | --- |
| **A. Docker SDK** (preferred) | Docker Desktop available | first run pulls ~1–2 GB |
| **B. GitHub Actions** | no Docker / no Linux (e.g. bare Windows) | needs a GitHub repo |
| **C. Local Linux buildroot/SDK** | Linux host, repeated builds | large disk + toolchain build |

Route A — official SDK container, artifact lands in `./bin`:

```bash
docker run --rm -it \
  -v "$PWD/feed:/feed" -v "$PWD/bin:/builder/bin" \
  openwrt/sdk:x86-64-25.12.0 /bin/bash
# inside the container:
echo "src-link myfeed /feed" >> feeds.conf
./scripts/feeds update -a && ./scripts/feeds install -a
make package/myapp/{clean,compile} V=s -j$(nproc)
exit
# → bin/packages/x86_64/myfeed/myapp_1.0.0-r1.apk   (or *.ipk on 24.10)
```

The scaffolded `build-in-docker.sh` (Linux/macOS/WSL/Git Bash) and `build-in-docker.ps1` (Windows) do
exactly this - mount the feed at `/feed`, add the `src-link`, install feeds and compile every package
in the directory. Prefer them over hand-typed docker commands.

Route B — commit the package and let CI build it; use the generated
`.github/workflows/build-package.yml` with `openwrt/gh-action-sdk`, then download the artifact from the
Actions run. This is the only route that works on a machine with no Docker and no Linux.

Route C — on Linux with buildroot/SDK: `./scripts/feeds update -a && ./scripts/feeds install -a`,
then `make menuconfig` to select the package as `<M>`, then
`make package/<name>/{clean,compile} V=s`.

Full command reference, path tables and CI variable list: `references/build-and-test.md`.

### Phase 5 — Verify the artifact, then install

1. Inspect without a device (works on Windows, no Docker):

```bash
python scripts/inspect_artifact.py bin/packages/x86_64/myfeed/myapp_1.0.0-r1.apk
```

It reports metadata, installed file list, and runs the same sanity checks the official OpenWrt CI runs
(hardcoded `/build_dir/` paths, unstripped ELF, missing shared-library deps). Do not ship an artifact
that reports an error here.

Before that, if the package ships anything under `root/` (any LuCI app does), make sure the executable
bits are right - on Windows this is the difference between a working package and one that installs
cleanly and does nothing:

```bash
python scripts/fix_exec_bits.py ./my-feed --check   # report only, exit 1 if wrong
python scripts/fix_exec_bits.py ./my-feed           # fix filesystem mode + git index
```

2. Install and smoke-test:

```sh
# 24.10 and older
scp myapp_1.0.0-r1_all.ipk root@192.168.1.1:/tmp/
ssh root@192.168.1.1 'cd /tmp && opkg install ./myapp_1.0.0-r1_all.ipk'

# 25.12 and newer (self-built packages are unsigned)
scp myapp_1.0.0-r1.apk root@192.168.1.1:/tmp/
ssh root@192.168.1.1 'cd /tmp && apk add --allow-untrusted ./myapp_1.0.0-r1.apk'
```

3. Always add a functional test script next to the Makefile (`test.sh`, optionally `test-version.sh`
   and `pre-test.sh`). The upstream CI executes it inside an OpenWrt rootfs container, and it is the
   cheapest regression net you will ever get. Template and contract: `references/build-and-test.md`.

## Licensing and compliance

Every package needs a verified license before it is distributed. OpenWrt itself is
`GPL-2.0-only`; the LuCI tree is `Apache-2.0`; each ported package carries its own license — confirm it
from the upstream `COPYING`/`LICENSE`, never from a guess. Declare `PKG_LICENSE` in SPDX form and
`PKG_LICENSE_FILES` pointing at the file in the source tree, then run the checklist in
`references/licensing.md`, which also lists GPL-incompatibility traps (OpenSSL pre-3.0, non-free
firmware blobs, `-or-later` vs `-only`).

## Reference index

Load only what the task needs.

| File | Contents |
| --- | --- |
| `references/makefile-reference.md` | Every `PKG_*` variable, `Build/*` and `Package/*` macros, install patterns, multi-package Makefiles, patches, subdirectories |
| `references/luci-app-guide.md` | LuCI app tree, `luci.mk` variables, JS/RPC views, `menu.d`, `acl.d`, ucode rpcd handlers, i18n, "Access denied" debugging |
| `references/build-and-test.md` | ipk vs apk, SDK/Docker/CI/local routes, output paths, signing, install, QEMU/rootfs testing, `test.sh` contract, opkg↔apk cheatsheet |
| `references/licensing.md` | SPDX IDs, OpenWrt license policy, compliance audit checklist, common traps |
| `references/troubleshooting.md` | Error → cause → fix table for the ~25 failures that actually happen |

## Templates (`assets/templates/`)

`package-makefile-c.tmpl`, `package-makefile-daemon.tmpl`, `package-makefile-script.tmpl`,
`package-makefile-kmod.tmpl`, `package-makefile-library.tmpl`, `luci-app-makefile.tmpl`,
`init-script.tmpl`, `uci-config.tmpl`, `uci-defaults.tmpl`, `menu.json.tmpl`, `acl.json.tmpl`,
`luci-view-form.js.tmpl`, `luci-view-status.js.tmpl`, `rpcd-ucode.uc.tmpl`, `c-main.tmpl`,
`kmod-main.tmpl`, `kmod-src-makefile.tmpl`, `lib-main.tmpl`, `lib-header.tmpl`,
`src-makefile-c.tmpl`, `src-makefile-lib.tmpl`, `package-script.tmpl`, `package-readme.md.tmpl`,
`test.sh.tmpl`, `github-actions-build.yml.tmpl`, `build-in-docker.sh.tmpl`,
`build-in-docker.ps1.tmpl`.

That is 27 templates and the list is exhaustive — `tests/test_skill.py` fails if a template is
renamed without updating it, and also fails if a template is orphaned.

The scaffold script fills these automatically. Read them directly when hand-writing a variant that the
generator does not cover. Templates are pure ASCII and LF-only by design - they are copied verbatim
into generated packages, so a stray non-ASCII byte or a CRLF would break the build on the target.

## Hard-won rules of thumb

- Put static files (init scripts, UCI defaults, config) under `<pkg>/files/` and install them with
  `$(INSTALL_CONF)` / `$(INSTALL_BIN)`, or mirror the rootfs layout under `<pkg>/root/` and let
  `BuildPackage` copy it — never `cp` from an absolute host path.
- `uci-defaults` scripts run **once**, on first install or first boot, and are deleted afterwards. Use
  them for seeding `/etc/config/<name>`, not for migrations that must re-run.
- A LuCI app that calls an RPC with no matching `acl.d` entry fails with "Access denied" in the UI and
  an `ubus` permission error in `logread`. Wire ACL and ubus together, then `/etc/init.d/rpcd reload`.
- When a daemon must survive a reboot, ship BOTH the init script and the `ENABLE`/postinst wiring; a
  script alone is not self-enabling.
- Kernel modules need `include $(INCLUDE_DIR)/kernel.mk` and must be built inside a full buildroot —
  the SDK alone cannot produce kmods for a different kernel version.
- Never test a package by copying binaries by hand and calling it done. The acceptance test is
  "install from the artifact with the package manager, then invoke the feature".
