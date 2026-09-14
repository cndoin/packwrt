# OpenWrt Package Makefile Reference

Verified against `openwrt/openwrt` build system (`include/package.mk`, `include/package-pack.mk`) and
`luci.mk`. A package is a directory containing a `Makefile` plus optional `files/`, `patches/`, `src/`.

```
package/<category>/<name>/
├── Makefile          # required
├── files/            # static files installed verbatim (init scripts, config, uci-defaults)
├── patches/          # quilt patches applied in filename order (001-*.patch, 002-*.patch, …)
└── src/              # local source tree (when not downloading an upstream tarball)
```

## Minimal skeleton (upstream tarball)

```makefile
# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Your Name <you@example.com>

include $(TOPDIR)/rules.mk

PKG_NAME:=hello
PKG_VERSION:=2.12.1
PKG_RELEASE:=1

PKG_SOURCE:=$(PKG_NAME)-$(PKG_VERSION).tar.gz
PKG_SOURCE_URL:=https://ftp.gnu.org/gnu/hello/
PKG_HASH:=8d99142afd92576f30b0cd7cb42a8dc6809998bc5d607d88761f512e26c7db20

PKG_LICENSE:=GPL-3.0-or-later
PKG_LICENSE_FILES:=COPYING
PKG_MAINTAINER:=Your Name <you@example.com>
PKG_CPE_ID:=cpe:/a:gnu:hello

PKG_BUILD_PARALLEL:=1
PKG_INSTALL:=1

include $(INCLUDE_DIR)/package.mk

define Package/hello
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=The GNU Hello World program
  URL:=https://www.gnu.org/software/hello/
  DEPENDS:=+libpthread
endef

define Package/hello/description
GNU Hello prints a friendly greeting. Reference implementation for GNU packaging.
endef

define Build/Configure
	$(call Build/Configure/Default)
endef

define Build/Compile
	$(call Build/Compile/Default)
endef

define Package/hello/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/src/hello $(1)/usr/bin/hello
endef

$(eval $(call BuildPackage,hello))
```

## Local-source skeleton (no download)

```makefile
include $(TOPDIR)/rules.mk

PKG_NAME:=mytool
PKG_VERSION:=1.0.0
PKG_RELEASE:=1

PKG_LICENSE:=MIT
PKG_LICENSE_FILES:=LICENSE
PKG_MAINTAINER:=Your Name <you@example.com>

include $(INCLUDE_DIR)/package.mk

define Package/mytool
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=My tool
  DEPENDS:=+libubus +libubox +libuci
endef

define Package/mytool/description
One-line plus longer description. Shown by opkg/apk info.
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(CP) ./src/* $(PKG_BUILD_DIR)/
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_CPPFLAGS) -o $(PKG_BUILD_DIR)/mytool $(PKG_BUILD_DIR)/mytool.c \
		$(TARGET_LDFLAGS) -lubus -lubox -luci
endef

define Package/mytool/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/mytool $(1)/usr/bin/mytool
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/mytool.config $(1)/etc/config/mytool
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./files/mytool.init $(1)/etc/init.d/mytool
endef

$(eval $(call BuildPackage,mytool))
```

> `$(CP)` copies without following symlinks (use it, not `cp -r`). `$(INSTALL_BIN)` sets 0755,
> `$(INSTALL_CONF)` sets 0600, `$(INSTALL_DATA)` sets 0644, `$(INSTALL_DIR)` sets 0755.
> `$(1)` inside a `Package/*/install` block is the staging root of the package being assembled.

## Core `PKG_*` variables

| Variable | Purpose / notes |
| --- | --- |
| `PKG_NAME` | Package name. **No underscores.** Defaults to the directory name for feeds builds. |
| `PKG_VERSION` | Upstream version string. |
| `PKG_RELEASE` | Packaging revision. Start at `1`; increment on packaging-only changes; reset on version bump. |
| `PKG_SOURCE` | Downloaded tarball filename (usually `$(PKG_NAME)-$(PKG_VERSION).tar.gz`). |
| `PKG_SOURCE_URL` | Space-separated list of download URLs, tried in order. `@SF`, `@GNU`, `@GITHUB` are shortcuts. |
| `PKG_HASH` | **SHA-256** (64 hex) of the tarball. Mandatory when `PKG_SOURCE` is set. |
| `PKG_LICENSE` | SPDX identifier(s), space separated, e.g. `GPL-2.0-only` or `MIT`. |
| `PKG_LICENSE_FILES` | License filename(s) inside the unpacked source, e.g. `COPYING`. |
| `PKG_MAINTAINER` | `Name <email>`; required by the packages feed. |
| `PKG_CPE_ID` | e.g. `cpe:/a:vendor:product` — enables CVE tracking. |
| `PKG_BUILD_DIR` | Where sources are unpacked/built. Default `$(BUILD_DIR)/$(PKG_NAME)-$(PKG_VERSION)`. |
| `PKG_BUILD_PARALLEL` | `1` → pass `-j$(nproc)` into the package's own build. |
| `PKG_BUILD_FLAGS` | `+gc-sections`, `+lto`, `-lto`, `+parallel`, `+pic`, … |
| `PKG_INSTALL` | `1` → run upstream `make install` with `DESTDIR=$(PKG_INSTALL_DIR)`. |
| `PKG_INSTALL_DIR` | Where upstream `make install` lands. |
| `PKG_CONFIG_DEPENDS` | Config symbols that, when changed, force `Build/Configure` to re-run. |
| `PKG_BUILD_DEPENDS` | Build-time-only dependencies (use **directory/source name**, e.g. `openssl`, not `libopenssl`). |
| `PKG_PROVIDES` | Virtual package provided (e.g. `PROVIDES:=libopenssl`). |
| `PKGARCH` | Bare variable inside `Package/*` (`PKGARCH:=all` for arch-independent packages). |
| `PKG_FIXUP` | `libtool`, `autoreconf`, `patch-libtool`, `gettext-version`. |

### VCS (git) sources

```makefile
PKG_SOURCE_PROTO:=git
PKG_SOURCE_URL:=https://github.com/example/project.git
PKG_SOURCE_VERSION:=<full 40-char commit sha>
PKG_SOURCE_DATE:=2026-03-01
PKG_MIRROR_HASH:=<sha256 of the generated tarball>
```
`PKG_SOURCE_VERSION` must be a commit hash — not a branch/tag — for reproducible builds.
`PKG_SOURCE_DATE` controls the generated tarball name; `PKG_MIRROR_HASH` is the SHA-256 of that
tarball and is what the mirror/CI verifies.

## `Package/<name>` metadata block

```makefile
define Package/<name>
  SECTION:=net|utils|base|libs|sound|luci|…
  CATEGORY:=Network|Utilities|Base system|Libraries|LuCI|…
  SUBMENU:=Web Servers/Proxies            # optional extra menu nesting
  TITLE:=Short one-liner shown in menuconfig
  URL:=https://upstream.example/
  DEPENDS:=+libubox +libubus +kmod-nf-nat @!TARGET_uml
  EXTRA_DEPENDS:=mytool (>= 1.2.3)        # versioned runtime dep, comma-separated
  PROVIDES:=myvirtualpkg
  CONFLICTS:=otherpkg
  ALTERNATIVES:=200:/usr/bin/mytool:/usr/bin/mytool-v2   # priority:link:target
  USERID:=mytool=620:mytool=620           # auto-create user/group on install
  DEFAULT:=y                              # y / m / n
endef
```

`DEPENDS` syntax: `+pkg` = select and enable (runtime dep); `@SYMBOL` = require config symbol;
`+PACKAGE_foo:bar` = pull `bar` only when `foo` is selected; `@(A||B)` = boolean expressions are allowed.

## Build macros

| Macro | Role |
| --- | --- |
| `Build/Prepare` | Unpack/prepare sources. Default handles download+extract; override to copy `./src`. |
| `Build/Configure` | Run upstream configure/CMake/Meson. |
| `Build/Compile` | Build. `$(call Build/Compile/Default)` keeps the standard flags. |
| `Build/InstallDev` | Install headers/libs into `$(STAGING_DIR)` so other packages can link against this one. |
| `Package/<name>/install` | Assemble files into `$(1)`, the per-package staging root. Runs once per binary package. |
| `Package/<name>/conffiles` | List files preserved across upgrades, e.g. `/etc/config/mytool`. |
| `Package/<name>/preinst`, `postinst`, `prerm`, `postrm` | Maintainer scripts. In them, check `[ -n "$${IPKG_INSTROOT}" ]` and skip runtime actions during image builds. |
| `BuildPackage` | Terminator. `$(eval $(call BuildPackage,name))`; optional 2nd arg adds runtime deps: `$(eval $(call BuildPackage,mytool,+libsqlite3))`. |

Standard build helpers: `$(call Build/Configure/Default,<extra configure args>)`,
`$(call Build/Compile/Default,<extra make targets>)`, `$(call Build/Install/Default)`,
`$(call Build/InstallDev/Default)`.

Multi-package Makefiles define several `Package/<name>` blocks (usually one main package plus a
`-utils`, `-docs` or `lib<name>` split), share one `PKG_BUILD_DIR`, and end with several `BuildPackage`
calls. A split library package usually also needs `Build/InstallDev` plus
`Package/lib<name>/install` copying `$(PKG_INSTALL_DIR)/usr/lib/*.so*`.

## Install patterns for common file types

```makefile
define Package/mydaemon/install
	# binaries
	$(INSTALL_DIR) $(1)/usr/sbin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/mydaemon $(1)/usr/sbin/mydaemon

	# procd init script
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./files/mydaemon.init $(1)/etc/init.d/mydaemon

	# UCI config (0600, preserved on upgrade)
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/mydaemon.config $(1)/etc/config/mydaemon

	# run-once seeding of defaults
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/mydaemon.defaults $(1)/etc/uci-defaults/95-mydaemon

	# shared libs
	$(INSTALL_DIR) $(1)/usr/lib
	$(CP) $(PKG_INSTALL_DIR)/usr/lib/libmy*.so.* $(1)/usr/lib/
endef

define Package/mydaemon/conffiles
/etc/config/mydaemon
endef

define Package/mydaemon/postinst
#!/bin/sh
[ -n "$${IPKG_INSTROOT}" ] || {
	/etc/init.d/mydaemon enable
	/etc/init.d/mydaemon start
}
exit 0
endef
```

`conffiles` is honoured by both opkg and apk and is what protects a user's configuration during
`sysupgrade` and package upgrades. Always declare it for anything under `/etc/config/`.
For an image build the maintainer scripts also receive `$${IPKG_INSTROOT}` set; guard runtime calls on it.

## Patches

`patches/NNN-description.patch` are quilt-format unified diffs, applied in numeric order after
unpacking. Use `make package/<name>/{clean,prepare} V=s QUILT=1`, then
`cd build_dir/target-*/<pkg>-<ver> && quilt push -a`, edit, `quilt refresh`. If a patch has no
`From:`/`Signed-off-by:` header the feed CI will request a refresh (`NO_REFRESH_CHECK=1` disables it).

## Testing the Makefile without building

```sh
# expand and print variables only
make -C /path/to/sdk package/mytool/DUMP=1 V=s 2>&1 | head -50

# check for the classic TAB problem before a full build
grep -nP '^ +\S' package/mytool/Makefile   # any hit on a recipe line is a bug
```
