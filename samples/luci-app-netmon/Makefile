# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Qihuolin <dev@example.com>

include $(TOPDIR)/rules.mk

LUCI_TITLE:=NetMon
LUCI_DEPENDS:=+luci-base
LUCI_PKGARCH:=all
LUCI_DESCRIPTION:=Traffic monitor for OpenWrt with a LuCI dashboard.

PKG_NAME:=luci-app-netmon
PKG_VERSION:=1.0.0
PKG_RELEASE:=1

PKG_LICENSE:=GPL-2.0-only
PKG_MAINTAINER:=Qihuolin <dev@example.com>

include ../../luci.mk

# luci.mk already registers this package (and one luci-i18n-<app>-<lang> package per
# po/<lang>/ directory) with the build system. Do NOT register it again here.
#
# If this app also ships a native helper package, depend on it at runtime, e.g.
#   LUCI_DEPENDS:=+luci-base +netmon-helper
