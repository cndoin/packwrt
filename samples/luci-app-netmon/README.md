# luci-app-netmon

Traffic monitor for OpenWrt with a LuCI dashboard.

- Version: `1.0.0-r1`
- Licence: `GPL-2.0-only`
- Maintainer: Qihuolin <dev@example.com>
- Package type: `luci-app`
- Artifact name: `luci-app-netmon`
- Target OpenWrt release: `25.12.0`

## Build

`src-link` feed inside the official SDK container:

```sh
docker run --rm -it -v "$PWD/..:/feed" -v "$PWD/bin:/builder/bin" \
  openwrt/sdk:<arch>-25.12.0 /bin/bash
# inside the container:
echo "src-link samples /feed" >> feeds.conf
./scripts/feeds update -a && ./scripts/feeds install -a
make package/luci-app-netmon/{clean,compile} V=s -j$(nproc)
```

Or let CI do it: `.github/workflows/build-package.yml` (uses `openwrt/gh-action-sdk`).

## Install

```sh
# OpenWrt 24.10 and older (.ipk / opkg)
opkg install ./luci-app-netmon"_1.0.0-r1_all.ipk"

# OpenWrt 25.12 and newer (.apk / apk) - self-built packages are unsigned
apk add --allow-untrusted ./luci-app-netmon-1.0.0-r1.apk
```

Exact filenames depend on the target architecture; `_all` applies to
architecture-independent packages (`PKGARCH:=all`).

## Test

```sh
sh test.sh luci-app-netmon 1.0.0
```

## Licence

GPL-2.0-only - confirm the text against the upstream source and keep
`PKG_LICENSE` / `PKG_LICENSE_FILES` in the Makefile consistent with it.
