# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Qihuolin <dev@example.com>

include $(TOPDIR)/rules.mk

PKG_NAME:=netmon-agent
PKG_VERSION:=1.0.0
PKG_RELEASE:=1

PKG_LICENSE:=GPL-2.0-only
PKG_LICENSE_FILES:=LICENSE
PKG_MAINTAINER:=Qihuolin <dev@example.com>

PKG_BUILD_PARALLEL:=1

include $(INCLUDE_DIR)/package.mk

# Common runtime dependencies, add what you need: +libubox +libubus +libuci +libpthread
define Package/netmon-agent
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=NetMon agent
  URL:=https://example.com/netmon-agent
  DEPENDS:=
endef

define Package/netmon-agent/description
Background collector feeding the NetMon LuCI app.
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(CP) ./src/* $(PKG_BUILD_DIR)/
endef

define Build/Compile
	$(MAKE) -C $(PKG_BUILD_DIR) \
		CC="$(TARGET_CC)" \
		CFLAGS="$(TARGET_CFLAGS) $(TARGET_CPPFLAGS)" \
		LDFLAGS="$(TARGET_LDFLAGS)" \
		all
endef

define Package/netmon-agent/install
	$(INSTALL_DIR) $(1)/usr/sbin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/netmon-agent $(1)/usr/sbin/netmon-agent

	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./files/netmon-agent.init $(1)/etc/init.d/netmon-agent

	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/netmon-agent.config $(1)/etc/config/netmon-agent

	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/netmon-agent.defaults $(1)/etc/uci-defaults/95-netmon-agent
endef

define Package/netmon-agent/conffiles
/etc/config/netmon-agent
endef

define Package/netmon-agent/postinst
#!/bin/sh
[ -n "$${IPKG_INSTROOT}" ] || {
	/etc/init.d/netmon-agent enable
	/etc/init.d/netmon-agent start
}
exit 0
endef

$(eval $(call BuildPackage,netmon-agent))
