<#
.SYNOPSIS
    Build the samples feed with the official OpenWrt SDK container.

.DESCRIPTION
    Windows equivalent of build-in-docker.sh. Runs the build inside the
    openwrt/sdk container so no Linux toolchain is needed on the host.

    Artifacts land in .\bin\packages\<arch>\samples\
        OpenWrt 24.10 and older -> *.ipk  (opkg)
        OpenWrt 25.12 and newer -> *.apk  (apk)

.PARAMETER Package
    Package directory names to build. Default: every subdirectory that
    contains a Makefile.

.PARAMETER ArchTag
    SDK container tag. Default: x86_64-25.12.0

.PARAMETER SdkImage
    Container image. Default: openwrt/sdk  (mirrors: ghcr.io/openwrt/sdk,
    quay.io/openwrt/sdk)

.PARAMETER Jobs
    make parallelism. Default: 4

.EXAMPLE
    .\build-in-docker.ps1

.EXAMPLE
    .\build-in-docker.ps1 -Package myapp, luci-app-myapp

.EXAMPLE
    .\build-in-docker.ps1 -ArchTag mipsel_24kc-24.10.2
#>
[CmdletBinding()]
param(
	[string[]] $Package,
	[string]   $ArchTag  = "x86_64-25.12.0",
	[string]   $SdkImage = "openwrt/sdk",
	[int]      $Jobs     = 4
)

$ErrorActionPreference = "Stop"

$here = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
	Write-Error @"
docker was not found.
Install Docker Desktop, or build in CI with the generated
.github/workflows/build-package.yml (no local Docker needed).
"@
}

if (-not $Package -or $Package.Count -eq 0) {
	$Package = Get-ChildItem -LiteralPath $here -Directory |
		Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName "Makefile") } |
		ForEach-Object { $_.Name }
}

if (-not $Package -or $Package.Count -eq 0) {
	Write-Error "No package (a directory containing a Makefile) found in $here"
}

$targets = ($Package | ForEach-Object { "package/$_/compile" }) -join " "

Write-Host "==> image    : ${SdkImage}:${ArchTag}"
Write-Host "==> feed dir : ${here}  ->  /feed"
Write-Host "==> packages : $($Package -join ', ')"
Write-Host "==> jobs     : $Jobs"

# Single-quoted here-string: the variables are expanded inside the container,
# not by PowerShell, so no escaping is needed.
$inner = @'
set -eu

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
'@

docker run --rm -i `
	-v "${here}:/feed" `
	-v "${here}\bin:/builder/bin" `
	-e FEED_NAME="samples" `
	-e TARGETS="$targets" `
	-e JOBS="$Jobs" `
	"${SdkImage}:${ArchTag}" /bin/sh -eu -c $inner

if ($LASTEXITCODE -ne 0) {
	Write-Error "build failed with exit code $LASTEXITCODE"
}

Write-Host "==> artifacts:"
$binDir = Join-Path $here "bin\packages"
if (Test-Path -LiteralPath $binDir) {
	Get-ChildItem -LiteralPath $binDir -Recurse -File |
		Where-Object { $_.Extension -in ".ipk", ".apk" } |
		ForEach-Object { Write-Host "    $($_.FullName)" }
}
else {
	Write-Host "    (none - check the build log above)"
}
