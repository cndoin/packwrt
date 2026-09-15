#!/bin/sh
# Build the samples feed with the official OpenWrt SDK container.
#
#   ./build-in-docker.sh                     # build every package found in this feed
#   ./build-in-docker.sh myapp luci-app-x    # build only these packages
#
# Works on Linux, macOS, WSL and Git Bash on Windows (the host path is converted
# to a Windows path for the Docker daemon when running under MSYS/Cygwin).
#
# Environment overrides:
#   ARCH_TAG   SDK container tag      (default: x86_64-25.12.0)
#   SDK_IMAGE  container image        (default: openwrt/sdk)
#   JOBS       make parallelism       (default: 4)
#   SDK_REPO   registry path          (default: openwrt/sdk -> also ghcr.io/openwrt/sdk)
#
# Artifacts land in ./bin/packages/<arch>/samples/
#   OpenWrt 24.10 and older -> *.ipk    (opkg)
#   OpenWrt 25.12 and newer -> *.apk    (apk)

set -eu

ARCH_TAG="${ARCH_TAG:-x86_64-25.12.0}"
SDK_IMAGE="${SDK_IMAGE:-openwrt/sdk}"
FEED_NAME="samples"
JOBS="${JOBS:-4}"

HERE="$(cd "$(dirname "$0")" && pwd)"

# Docker Desktop on Windows needs a Windows-style path for the bind mount.
case "$(uname -s 2>/dev/null || echo unknown)" in
MINGW* | MSYS* | CYGWIN*)
	if command -v cygpath >/dev/null 2>&1; then
		HERE="$(cygpath -w "$HERE")"
	fi
	;;
esac

if ! command -v docker >/dev/null 2>&1; then
	echo "ERROR: docker not found." >&2
	echo "       Install Docker Desktop, or build in CI with the generated" >&2
	echo "       .github/workflows/build-package.yml (no local Docker needed)." >&2
	exit 1
fi

# Default target list: every direct subdirectory containing a Makefile.
if [ "$#" -gt 0 ]; then
	PKGS="$*"
else
	PKGS=""
	for d in "$HERE"/*/; do
		[ -f "${d}Makefile" ] || continue
		base="$(basename "$d")"
		PKGS="${PKGS}${PKGS:+ }${base}"
	done
fi

if [ -z "$PKGS" ]; then
	echo "ERROR: no package (a directory containing a Makefile) in $HERE" >&2
	exit 1
fi

TARGETS=""
for p in $PKGS; do
	TARGETS="$TARGETS package/${p}/compile"
done

echo "==> image    : ${SDK_IMAGE}:${ARCH_TAG}"
echo "==> feed dir : ${HERE}  ->  /feed"
echo "==> packages : ${PKGS}"
echo "==> jobs     : ${JOBS}"

docker run --rm -i \
	-v "${HERE}:/feed" \
	-v "${HERE}/bin:/builder/bin" \
	-e FEED_NAME="${FEED_NAME}" \
	-e TARGETS="${TARGETS}" \
	-e JOBS="${JOBS}" \
	"${SDK_IMAGE}:${ARCH_TAG}" /bin/sh -eu -c '
# Snapshot images ship a setup.sh instead of a pre-populated tree.
if [ ! -d ./scripts ]; then
	./setup.sh
fi

# Serve this host directory to the SDK as a local feed.
if ! grep -q "src-link ${FEED_NAME}" feeds.conf 2>/dev/null; then
	printf "src-link %s /feed\n" "${FEED_NAME}" >>feeds.conf
fi

./scripts/feeds update -a
./scripts/feeds install -a
make defconfig

# shellcheck disable=SC2086
make ${TARGETS} V=s -j"${JOBS}"
'

echo "==> artifacts:"
find "${HERE}/bin/packages" -type f \( -name '*.ipk' -o -name '*.apk' \) 2>/dev/null || true
