# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Nothing has been published yet, so everything below is still unreleased.

### Changed

- **Renamed to PackWrt** (slug `packwrt`). The old working name was
  `openwrt-package-dev`; the skill directory, the frontmatter name, the packaged
  zip and every reference now use `packwrt`.
- Templates renamed for clarity: `luci-form.js.tmpl` -> `luci-view-form.js.tmpl`,
  `luci-view.js.tmpl` -> `luci-view-status.js.tmpl`,
  `gh-action-build.yml.tmpl` -> `github-actions-build.yml.tmpl`.

### Fixed

- Passing a file where a directory was expected made `validate_package.py` and
  `fix_exec_bits.py` raise `NotADirectoryError`. Both tools now cleanly support
  passing a direct `Makefile` path.
- `--out` pointing at a file made `scaffold_package.py` raise `FileNotFoundError`.
- A very long `--name` (e.g. 300 chars) passed the character-class check and then
  made `mkdir` raise `OSError`, printing a traceback. Names are now capped at
  `MAX_NAME_LEN` (64) with a clear message, and any remaining filesystem error is
  reported as a one-line error instead of a traceback.
- `SKILL.md` and `references/build-and-test.md` still listed the pre-rename
  template names (luci-view.js.tmpl, luci-form.js.tmpl, gh-action-build.yml.tmpl)
  from the entry above, which no longer exist on disk.
- `fix_exec_bits.py` exited 1 on an empty tree; as an idempotent fixer it now warns
  and exits 0, so a feed root with nothing to fix does not fail CI.
- `fix_exec_bits.py` ignored `build-in-docker.sh`: it lives at the feed root,
  outside every package tree, so it was never scanned and kept mode 100644 - the
  documented `./build-in-docker.sh` invocation fails after a fresh clone. It is
  now recognised and the feed root is scanned as well as the packages, even when no
  child packages exist yet.
- `fix_exec_bits.py` silently did nothing on GitHub's `windows-latest` runners,
  where the process is handed 8.3 short paths (`C:/Users/RUNNER~1/...`) while
  `git rev-parse --show-toplevel` still answers in long form. `Path.relative_to`
  raised `ValueError`, `git_set_exec` returned False and `git_mode_is_exec`
  returned None, so no mode was ever written and `--check` reported the unchanged
  `100644`. The two spellings are now canonicalised with `os.path.realpath` before
  they are compared, in the new `repo_relative()` helper.
- `uci-defaults.tmpl`: `set @@BASENAME@@.main=enabled` mistakenly set section type
  to the string "enabled" instead of enabling the service option. Fixed to set
  `enabled='1'` and proper section type, ensuring services start cleanly on install.
- `luci-view-form.js.tmpl`: Used `form.TypedSection, 'main'`, which mismatched
  `config @@BASENAME@@ 'main'` and left the LuCI web interface completely blank.
  Fixed to `form.NamedSection, 'main', '@@BASENAME@@'`.
- `src-makefile-lib.tmpl`: Shared library recipe failed to create soname symlink
  (`libfoo.so.1`) and link-time symlink (`libfoo.so`), breaking dependent package
  compilation (`cannot find -lfoo`) and dynamic loading.
- `package-makefile-script.tmpl`: Added missing `PKGARCH:=all` for
  architecture-independent script packages.
- `package-readme.md.tmpl`: Removed accidental stray quote in `opkg install` command.
- `test.sh.tmpl`: Added default parameter fallbacks (`${1:-...}`, `${2:-...}`) to
  prevent unbound variable crashes under `set -u` when run without arguments.
- `scaffold_package.py`: Basename is now only extracted for `luci-app` packages;
  sanitized repository/feed names with spaces to prevent corrupting `feeds.conf`.

### Added

- `INSTALL.md` - the canonical, bilingual install guide (all platforms, verify,
  update, uninstall, troubleshooting).
- `AGENTS.md` - install and operating instructions for AI agents, including the
  anti-hallucination rules and a plan-first workflow.
- An "Operating rules for the executing agent" section in `SKILL.md`: plan before
  acting, never invent the release/architecture/hash/licence, verify with real
  output, and a two-attempt failure protocol.
- Bundled reference `samples/` (`luci-app-netmon` and `netmon-agent`) inside the repo.
- GitHub issue templates (`.github/ISSUE_TEMPLATE/bug_report.yml` and `feature_request.yml`).
- 10 new regression test cases (44 total at the time) covering library symlinks, script
  architecture, LuCI section mapping, uci-defaults option values, test.sh defaults,
  and CLI path handling.
- Test suite now shares one generated tree per package type, cutting process
  startups roughly in half.

### Performance

Measured on Windows with Python 3.13 (interpreter startup alone is ~0.32 s):

| Operation | Wall time |
| --- | --- |
| `scaffold_package.py` (one package) | ~0.31 s |
| `validate_package.py` on 20 packages | ~0.32 s |
| `check_env.py` | ~0.75 s |
| full self-test suite (30 tests) | ~12 s |

Runtime is dominated by Python process startup, not by the tooling.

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
