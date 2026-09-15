#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Functional test for netmon-agent.
#
# The OpenWrt package CI installs the built artifact inside an OpenWrt rootfs
# container and then runs this script with:
#     $1 = package name (including variant, e.g. netmon-agent)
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
"netmon-agent")
	netmon-agent --version 2>&1 | grep -F "$VER" || exit 1

	[ -x /etc/init.d/netmon-agent ] || { echo "init script missing or not executable" >&2; exit 1; }

	/etc/init.d/netmon-agent enable
	/etc/init.d/netmon-agent start
	sleep 2

	pidof netmon-agent >/dev/null || { logread; echo "netmon-agent did not start" >&2; exit 1; }

	/etc/init.d/netmon-agent stop
	;;
*)
	echo "untested package: $PKG" >&2
	exit 1
	;;
esac
