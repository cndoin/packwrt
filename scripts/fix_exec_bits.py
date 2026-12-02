#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make sure shipped executable files actually carry the executable bit.

Why this is a cross-platform trap
---------------------------------
git records exactly two file modes: 100644 and 100755. Files created on Windows
are always 100644, and the local filesystem has no POSIX mode bits at all.

* `files/*` installed with `$(INSTALL_BIN)` in the package Makefile: fine either
  way, because the build sets 0755 at install time.
* anything under `root/`: copied by `luci.mk` with `cp -pR`, which *preserves* the
  source mode. An init script, a `uci-defaults` script or a `ucode` RPC handler
  under `root/` without the bit will not be executable on the device - the package
  installs cleanly and then silently does nothing.

This script fixes both, on every platform:

* on POSIX it chmods the file to 0755
* on any OS inside a git work tree it also updates the mode in the index
  (`git update-index --add --chmod=+x`), which is what actually travels to GitHub

Usage
-----
    python fix_exec_bits.py ./my-feed
    python fix_exec_bits.py ./my-feed --check   # report only; exit 1 if any is missing
"""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - not a TextIOWrapper (redirected/pipe)
        pass

# test*.sh are the upstream CI contract; build-in-docker.sh is generated at the
# feed root (not inside any package) and is meant to be run as ./build-in-docker.sh,
# so it needs the bit too - on Windows it is the only way it arrives executable.
FIXED_NAMES = {
    "test.sh", "pre-test.sh", "test-version.sh", "post-test.sh",
    "build-in-docker.sh",
}
EXEC_DIR_MARKERS = (
    "/root/etc/init.d/",
    "/root/etc/uci-defaults/",
    "/root/etc/rc.d/",
    "/root/usr/share/rpcd/ucode/",
    "/root/usr/libexec/rpcd/",
)


def starts_with_shebang(path: pathlib.Path) -> bool:
    try:
        with open(path, "rb") as fh:
            return fh.read(2) == b"#!"
    except OSError:
        return False


def needs_exec(path: pathlib.Path) -> bool:
    posix = path.as_posix()
    if path.name in FIXED_NAMES:
        return True
    if path.suffix in {".init", ".defaults"}:
        return True
    if any(marker in posix for marker in EXEC_DIR_MARKERS):
        return True
    # Generic rule: a script with a shebang, shipped under files/ or root/.
    if "/files/" in posix or "/root/" in posix:
        return starts_with_shebang(path)
    return False


def find_packages(root: pathlib.Path) -> list[pathlib.Path]:
    # Guard against being handed a file: iterdir() raises on a non-directory.
    if not root.is_dir():
        if root.is_file() and root.name == "Makefile":
            return [root.parent]
        return []
    if (root / "Makefile").is_file():
        return [root]
    return sorted(d for d in root.iterdir() if d.is_dir() and (d / "Makefile").is_file())


def git_root(start: pathlib.Path) -> pathlib.Path | None:
    if not shutil.which("git"):
        return None
    dir_path = start.parent if start.is_file() else start
    try:
        proc = subprocess.run(
            ["git", "-C", str(dir_path), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=20, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return pathlib.Path(proc.stdout.strip())


def repo_relative(repo: pathlib.Path, target: pathlib.Path) -> str | None:
    """Path of `target` relative to `repo`, or None when it is outside the repo.

    Both sides are resolved before comparing. On Windows a process inherits the
    *8.3 short* spelling of its paths when the account or TMP carries a long name
    (GitHub's `windows-latest` runner: `C:/Users/RUNNER~1/...`). `git rev-parse
    --show-toplevel` always answers in long form, so a plain `relative_to` then
    raises ValueError and the caller silently does nothing - which is exactly how
    this script used to fail on CI while passing locally.

    `os.path.realpath` is used, not `abspath`: only the real-path call expands an
    8.3 component to its long name. Comparing the canonical spellings also copes
    with a temp directory reached through a SUBST or a differently-cased drive,
    and the separator guard keeps `/repo` from matching `/repo-extra`.
    """
    try:
        repo_abs = os.path.normcase(os.path.realpath(str(repo)))
        target_abs = os.path.normcase(os.path.realpath(str(target)))
    except (OSError, ValueError):
        return None
    if target_abs == repo_abs:
        return ""
    if not target_abs.startswith(repo_abs.rstrip("\\/") + os.sep):
        return None
    return os.path.relpath(target_abs, repo_abs).replace(os.sep, "/")


def git_set_exec(repo: pathlib.Path, target: pathlib.Path) -> bool:
    rel = repo_relative(repo, target)
    if rel is None:
        return False
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "update-index", "--add", "--chmod=+x", "--", rel],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def git_mode_is_exec(repo: pathlib.Path, target: pathlib.Path) -> bool | None:
    """Read the mode git recorded, or None when the file is untracked/unknown."""
    rel = repo_relative(repo, target)
    if rel is None:
        return None
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "ls-files", "-s", "--", rel],
            capture_output=True, text=True, timeout=20, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    line = (proc.stdout or "").strip()
    if not line:
        return None
    return line.split()[0] == "100755"


def is_executable(path: pathlib.Path, repo: pathlib.Path | None) -> bool | None:
    """True/False when it can be determined, None when it cannot.

    On POSIX the filesystem mode is authoritative. On Windows there are no POSIX
    mode bits, so the git index is the only reliable source.
    """
    if os.name != "nt":
        return bool(path.stat().st_mode & 0o111)
    if repo is not None:
        return git_mode_is_exec(repo, path)
    return None


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Set the executable bit on OpenWrt package payloads.",
    )
    ap.add_argument("paths", nargs="+", help="package directory, or a feed root")
    ap.add_argument("--check", action="store_true",
                    help="report missing bits and exit 1 instead of fixing")
    ap.add_argument("--quiet", action="store_true", help="only print problems")
    args = ap.parse_args()

    wanted: list[pathlib.Path] = []
    for raw in args.paths:
        root = pathlib.Path(raw)
        if not root.exists():
            print(f"ERROR: {root.as_posix()} does not exist", file=sys.stderr)
            return 1
        if not root.is_dir():
            if root.is_file() and root.name == "Makefile":
                root = root.parent
            elif root.is_file() and needs_exec(root):
                wanted.append(root)
                continue
            else:
                print(
                    f"ERROR: {root.as_posix()} is a file; give a package directory, Makefile or feed root",
                    file=sys.stderr,
                )
                return 1
        packages = find_packages(root)
        for pkg in packages:
            wanted.extend(p for p in sorted(pkg.rglob("*")) if p.is_file() and needs_exec(p))
        # Feed-level helpers (build-in-docker.sh) sit at the feed root, outside
        # every package tree, so the loop above never sees them.
        if root.is_dir() and root not in packages:
            wanted.extend(
                p for p in sorted(root.iterdir()) if p.is_file() and needs_exec(p)
            )
        if not packages and not wanted:
            # Nothing to fix is not an error - this tool is idempotent, and a feed
            # root that happens to be empty should not fail CI.
            print(f"WARNING: no package found in {root.as_posix()}", file=sys.stderr)
            continue

    wanted = list(dict.fromkeys(wanted))  # de-duplicate, keep order

    if not wanted:
        if not args.quiet:
            print("No files requiring the executable bit were found.")
        return 0

    repo = git_root(pathlib.Path(args.paths[0]).resolve())
    unfixable_reason = (
        "no git repository found - on Windows the bit can only be recorded via git"
        if os.name == "nt" and repo is None
        else None
    )

    fixed: list[str] = []
    already: list[str] = []
    unknown: list[str] = []

    for path in wanted:
        rel = path.as_posix()
        state = is_executable(path, repo)

        if state is True:
            already.append(rel)
            continue
        if state is None:
            unknown.append(rel)
        if args.check:
            continue

        if os.name != "nt":
            try:
                path.chmod(path.stat().st_mode | 0o755)
            except (OSError, NotImplementedError):
                pass
        if repo is not None:
            git_set_exec(repo, path)
        fixed.append(rel)

    if args.check:
        problems = [p.as_posix() for p in wanted if is_executable(p, repo) is not True]
        if problems:
            print(f"{len(problems)} payload(s) are not marked executable:")
            for rel in problems:
                print(f"  {rel}")
            if unfixable_reason:
                print(f"\nNOTE: {unfixable_reason}")
            print("\nRun without --check to fix them (chmod + git update-index --chmod=+x).")
            return 1
        if not args.quiet:
            print(f"OK: all {len(wanted)} payload(s) are executable.")
        return 0

    if not args.quiet or fixed:
        print(f"checked {len(wanted)} payload(s)")
        print(f"  already executable : {len(already)}")
        print(f"  fixed              : {len(fixed)}")
        for rel in fixed:
            print(f"    {rel}")
        if unknown:
            print(f"  could not verify   : {len(unknown)} (not tracked by git yet)")
        if unfixable_reason:
            print(f"\nNOTE: {unfixable_reason}")
            print("      Run this again after `git init` / `git add`.")
        elif repo is not None:
            print(f"\ngit index updated in {repo.as_posix()} - commit the mode change.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
