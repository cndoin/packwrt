#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Functional test for luci-app-netmon.
#
# The OpenWrt package CI installs the built artifact inside an OpenWrt rootfs
# container and then runs this script with:
#     $1 = package name (including variant, e.g. luci-app-netmon)
#     $2 = upstream version (no OpenWrt release suffix)
# Exit 0 on success, non-zero on failure. Also usable by hand on a device.
#
# Companion scripts, also optional:
#   pre-test.sh     - runs before installation (install extra test dependencies)
#   test-version.sh - replaces the generic "--version | grep PKG_VERSION" check

set -u

PKG="$1"
VER="$2"

case "$PKG" in
"luci-app-netmon")
	# the app must be installed, registered and reachable
	for f in \
		/usr/share/luci/menu.d/luci-app-netmon.json \
		/usr/share/rpcd/acl.d/luci-app-netmon.json \
		/www/luci-static/resources/view/netmon/form.js \
		/www/luci-static/resources/view/netmon/status.js
	do
		[ -f "$f" ] || { echo "missing $f" >&2; exit 1; }
	done

	/etc/init.d/rpcd reload
	ubus call luci.netmon status >/dev/null 2>&1 || {
		echo "RPC object luci.netmon is not reachable" >&2
		exit 1
	}
	;;
*)
	echo "untested package: $PKG" >&2
	exit 1
	;;
esac
