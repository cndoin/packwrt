# netmon-agent

Background collector feeding the NetMon LuCI app.

- Version: `1.0.0-r1`
- Licence: `GPL-2.0-only`
- Maintainer: Qihuolin <dev@example.com>
- Package type: `c-daemon`
- Artifact name: `netmon-agent`
- Target OpenWrt release: `25.12.0`

## Build

`src-link` feed inside the official SDK container:

```sh
docker run --rm -it -v "$PWD/..:/feed" -v "$PWD/bin:/builder/bin" \
  openwrt/sdk:<arch>-25.12.0 /bin/bash
# inside the container:
echo "src-link samples /feed" >> feeds.conf
./scripts/feeds update -a && ./scripts/feeds install -a
make package/netmon-agent/{clean,compile} V=s -j$(nproc)
```

Or let CI do it: `.github/workflows/build-package.yml` (uses `openwrt/gh-action-sdk`).

## Install

```sh
# OpenWrt 24.10 and older (.ipk / opkg)
opkg install ./netmon-agent"_1.0.0-r1_all.ipk"

# OpenWrt 25.12 and newer (.apk / apk) - self-built packages are unsigned
apk add --allow-untrusted ./netmon-agent-1.0.0-r1.apk
```

Exact filenames depend on the target architecture; `_all` applies to
architecture-independent packages (`PKGARCH:=all`).

## Test

```sh
sh test.sh netmon-agent 1.0.0
```

## Licence

GPL-2.0-only - confirm the text against the upstream source and keep
`PKG_LICENSE` / `PKG_LICENSE_FILES` in the Makefile consistent with it.
