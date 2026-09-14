# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-09-14

First public release.

### Added

- `SKILL.md` - five-phase workflow for OpenWrt package development
  (fix the target → scaffold → static validation → build → verify and install).
- `references/makefile-reference.md` - every `PKG_*` variable, `Build/*` and
  `Package/*` macro, install patterns, patches, multi-package Makefiles.
- `references/luci-app-guide.md` - LuCI app layout, `luci.mk` variables,
  JS views, `menu.d`, `acl.d`, ucode rpcd handlers, i18n, ACL debugging.
- `references/build-and-test.md` - ipk vs apk, the three build routes, output
  paths, signing, install commands, QEMU/rootfs testing, the `test.sh` contract,
  and an opkg↔apk command cheatsheet.
- `references/licensing.md` - SPDX identifiers, OpenWrt licence policy,
  an 8-step compliance audit, and the GPL compatibility traps.
- `references/troubleshooting.md` - roughly 25 real failures mapped to cause and fix.
- `scripts/scaffold_package.py` - generates six package types
  (`luci-app`, `c-binary`, `c-daemon`, `script`, `library`, `kernel-module`)
  from 27 templates, plus feed-level build helpers and a CI workflow.
- `scripts/validate_package.py` - static analysis with no Docker required:
  structure, required fields, TAB indentation, SPDX sanity, hash format,
  CRLF/BOM, LuCI menu↔view path resolution, ACL/ubus coverage, init script form.
- `scripts/inspect_artifact.py` - parses a built `.ipk` (ar + tar) or `.apk`
  (gzip) without installing it, and runs the generic checks the upstream CI runs:
  hardcoded `/build_dir/` paths, unstripped ELF, missing executable bits.
- `scripts/check_env.py` - reports which OpenWrt build route the current machine
  can actually use (Docker SDK / GitHub Actions / native Linux).
- `scripts/fix_exec_bits.py` - sets the executable bit for shipped payloads, both
  on the filesystem and in the git index, which is the only thing that works on
  Windows. LuCI `root/` payloads are copied with `cp -pR`, so a missing bit means
  a silently non-executable init or `uci-defaults` script on the device.
- `tests/test_skill.py` - 21-test self-check covering every package type, the
  TAB/LF/ASCII invariants, the validator's positive and negative cases, and
  `.ipk`/`.apk` parsing. Standard library only; runs on all three platforms.
- GitHub Actions CI running the suite on Ubuntu, macOS and Windows across
  Python 3.10 and 3.13, plus a fresh-clone smoke test.

### Notes

- Verified against OpenWrt 24.10 (`opkg`, `.ipk`) and OpenWrt 25.12+ (`apk`, `.apk`).
- The tooling needs Python 3.8+ and nothing else. Compiling packages still requires
  a Linux toolchain of some kind; on Windows and macOS that means Docker or CI.
