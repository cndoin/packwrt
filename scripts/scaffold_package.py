#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate a correct OpenWrt package tree from the templates in
assets/templates/. Standard library only - runs on Windows, macOS and Linux.

Examples
--------
    python scaffold_package.py --type luci-app --name luci-app-myapp \\
        --title "MyApp" --version 1.0.0 --license GPL-2.0-only \\
        --maintainer "Your Name <you@example.com>" --out ./my-feed

    python scaffold_package.py --type c-daemon --name mydaemon --version 2.1.0 \\
        --license MIT --maintainer "Your Name <you@example.com>" --out ./my-feed

Types: luci-app | c-binary | c-daemon | script | library | kernel-module
"""

from __future__ import annotations

import argparse
import datetime
import pathlib
import re
import sys

TEMPLATES = pathlib.Path(__file__).resolve().parent.parent / "assets" / "templates"

# Console output must survive every platform: Windows consoles default to a legacy
# codepage (cp936, cp1252, ...) and would raise UnicodeEncodeError on a non-ASCII
# path. Reconfiguring to UTF-8 with errors="replace" makes it safe everywhere.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - not a TextIOWrapper (redirected/pipe)
        pass


def write_text_lf(path: pathlib.Path, content: str) -> None:
    """Write UTF-8 with LF endings on every platform.

    Uses open() rather than Path.write_text(newline=...) so Python 3.8/3.9 behave
    identically to 3.10+.
    """
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)

TYPES = ("luci-app", "c-binary", "c-daemon", "script", "library", "kernel-module")

# Upper bound on PKG_NAME. Artifacts are named
# <name>_<version>-<release>_<arch>.{ipk,apk} and kernel modules get a "kmod-"
# prefix, so the usable name is shorter than the OS component limit.
MAX_NAME_LEN = 64

# Templates written at the feed root for every package, on top of whatever the
# selected type needs. Defined once and imported by the tests: duplicating this
# list is how a renamed template silently becomes an orphan.
ALWAYS_TEMPLATES = (
    "test.sh.tmpl",
    "package-readme.md.tmpl",
    "github-actions-build.yml.tmpl",
    "build-in-docker.sh.tmpl",
    "build-in-docker.ps1.tmpl",
)

PLACEHOLDER = re.compile(r"@@([A-Z0-9_]+)@@")

# Blocks inside a Makefile whose body is shell commands and therefore must be
# TAB-indented. `define Package/<name>` (the metadata block) is deliberately
# excluded: its body is variable data, not commands.
CMD_BLOCK = re.compile(
    r"^define\s+(?:"
    r"Build/[A-Za-z]+"
    r"|Package/\S+/(?:install|preinst|postinst|prerm|postrm|config)"
    r")\s*$"
)
TARGET_LINE = re.compile(r"^[^\t#\s][^:=]*:\s*$")

TEST_BODIES = {
    "luci-app": """\t# the app must be installed, registered and reachable
\tfor f in \\
\t\t/usr/share/luci/menu.d/{name}.json \\
\t\t/usr/share/rpcd/acl.d/{name}.json \\
\t\t/www/luci-static/resources/view/{base}/form.js \\
\t\t/www/luci-static/resources/view/{base}/status.js
\tdo
\t\t[ -f "$f" ] || {{ echo "missing $f" >&2; exit 1; }}
\tdone

\t/etc/init.d/rpcd reload
\tubus call luci.{base} status >/dev/null 2>&1 || {{
\t\techo "RPC object luci.{base} is not reachable" >&2
\t\texit 1
\t}}""",
    "c-binary": """\t{name} --version 2>&1 | grep -F "$VER" || exit 1""",
    "c-daemon": """\t{name} --version 2>&1 | grep -F "$VER" || exit 1

\t[ -x /etc/init.d/{name} ] || {{ echo "init script missing or not executable" >&2; exit 1; }}

\t/etc/init.d/{name} enable
\t/etc/init.d/{name} start
\tsleep 2

\tpidof {name} >/dev/null || {{ logread; echo "{name} did not start" >&2; exit 1; }}

\t/etc/init.d/{name} stop""",
    "script": """\t[ -x /usr/bin/{name} ] || exit 1
\t{name} --version 2>&1 | grep -F "$VER" || exit 1""",
    "library": """\tls /usr/lib/lib{name}.so.* >/dev/null 2>&1 || {{
\t\techo "shared object lib{name}.so.* not installed" >&2
\t\texit 1
\t}}""",
    "kernel-module": """\tmodprobe {san} || exit 1
\tgrep -q "^{san} " /proc/modules || {{ dmesg | tail -20; exit 1; }}
\trmmod {san} 2>/dev/null || true""",
}

MODULE_LICENSE_BY_SPDX = (
    ("GPL", "GPL"),
    ("MIT", "Dual MIT/GPL"),
    ("BSD", "Dual BSD/GPL"),
    ("MPL", "Dual MPL/GPL"),
)


def module_license(spdx: str) -> tuple[str, bool]:
    """Map an SPDX id to a MODULE_LICENSE() string the kernel recognises."""
    up = spdx.upper()
    for needle, value in MODULE_LICENSE_BY_SPDX:
        if needle in up:
            return value, True
    return "Proprietary", False


def normalize_makefile(text: str) -> str:
    """Convert space-indented command lines to TAB indentation.

    Only command blocks are touched. Metadata blocks (``define Package/<name>``)
    keep their two-space style, because their body is data, not shell.
    """
    out: list[str] = []
    in_cmd_block = False
    prev_significant = ""

    for line in text.split("\n"):
        stripped = line.strip()

        if not in_cmd_block and CMD_BLOCK.match(line):
            in_cmd_block = True
            out.append(line)
            continue

        if in_cmd_block and stripped == "endef":
            in_cmd_block = False
            out.append(line)
            continue

        if stripped and line[0] == " ":
            if in_cmd_block:
                out.append("\t" + stripped)
                prev_significant = stripped
                continue
            if TARGET_LINE.match(prev_significant):
                out.append("\t" + stripped)
                prev_significant = stripped
                continue

        out.append(line)
        if stripped and not stripped.startswith("#"):
            prev_significant = line

    return "\n".join(out)


def render(name: str, ctx: dict[str, str]) -> str:
    def repl(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in ctx:
            raise KeyError(
                f"template '{name}' uses @@{key}@@ which the generator does not define"
            )
        return str(ctx[key])

    return PLACEHOLDER.sub(repl, (TEMPLATES / name).read_text(encoding="utf-8"))


def plan_for(pkg_type: str, name: str, base: str) -> list[tuple[str, str, bool]]:
    """Return (relative destination, template, executable) triples."""
    if pkg_type == "luci-app":
        return [
            ("Makefile", "luci-app-makefile.tmpl", False),
            (f"htdocs/luci-static/resources/view/{base}/form.js", "luci-view-form.js.tmpl", False),
            (f"htdocs/luci-static/resources/view/{base}/status.js", "luci-view-status.js.tmpl", False),
            (f"root/usr/share/luci/menu.d/{name}.json", "menu.json.tmpl", False),
            (f"root/usr/share/rpcd/acl.d/{name}.json", "acl.json.tmpl", False),
            (f"root/usr/share/rpcd/ucode/{base}.uc", "rpcd-ucode.uc.tmpl", True),
            (f"root/etc/uci-defaults/80_{base}", "uci-defaults.tmpl", True),
            (f"root/etc/config/{base}", "uci-config.tmpl", False),
        ]
    if pkg_type == "c-binary":
        return [
            ("Makefile", "package-makefile-c.tmpl", False),
            ("src/Makefile", "src-makefile-c.tmpl", False),
            ("src/main.c", "c-main.tmpl", False),
        ]
    if pkg_type == "c-daemon":
        return [
            ("Makefile", "package-makefile-daemon.tmpl", False),
            ("src/Makefile", "src-makefile-c.tmpl", False),
            ("src/main.c", "c-main.tmpl", False),
            (f"files/{name}.init", "init-script.tmpl", True),
            (f"files/{name}.config", "uci-config.tmpl", False),
            (f"files/{name}.defaults", "uci-defaults.tmpl", True),
        ]
    if pkg_type == "script":
        return [
            ("Makefile", "package-makefile-script.tmpl", False),
            (f"files/{name}", "package-script.tmpl", True),
        ]
    if pkg_type == "library":
        return [
            ("Makefile", "package-makefile-library.tmpl", False),
            ("src/Makefile", "src-makefile-lib.tmpl", False),
            (f"src/{name}.c", "lib-main.tmpl", False),
            (f"src/{name}.h", "lib-header.tmpl", False),
        ]
    if pkg_type == "kernel-module":
        return [
            ("Makefile", "package-makefile-kmod.tmpl", False),
            ("src/Makefile", "kmod-src-makefile.tmpl", False),
            ("src/main.c", "kmod-main.tmpl", False),
        ]
    raise SystemExit(f"unknown type: {pkg_type}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Scaffold an OpenWrt package tree.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--type", required=True, choices=TYPES)
    ap.add_argument("--name", required=True, help="package name (no underscores)")
    ap.add_argument("--version", default="1.0.0")
    ap.add_argument("--release", default="1", help="PKG_RELEASE (default 1)")
    ap.add_argument("--license", default="MIT", help="SPDX id, e.g. GPL-2.0-only")
    ap.add_argument("--maintainer", default="Your Name <you@example.com>")
    ap.add_argument("--title", default=None)
    ap.add_argument("--description", default=None)
    ap.add_argument("--out", default=".", help="feed root directory to create the package in")
    ap.add_argument("--feed-name", default=None, help="feed name for the feeds.conf snippet")
    ap.add_argument(
        "--openwrt-version",
        default="25.12.0",
        help="OpenWrt release used for SDK/CI image tags (default 25.12.0 -> .apk)",
    )
    ap.add_argument(
        "--arch",
        default="x86_64,mipsel_24kc",
        help="comma-separated architectures for the CI matrix",
    )
    ap.add_argument("--license-file", default=None, help="copy this file to <pkg>/LICENSE")
    ap.add_argument("--force", action="store_true", help="overwrite an existing package dir")
    ap.add_argument(
        "--no-feed-extras",
        action="store_true",
        help="do not emit feeds.conf snippet / CI workflow at the feed root",
    )
    args = ap.parse_args()

    name = args.name.strip()
    if "_" in name:
        sys.exit("ERROR: package names must not contain underscores (uses '_' as a separator)")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+.-]*", name):
        sys.exit(f"ERROR: invalid package name '{name}'")
    # Long names build a directory the OS cannot create (255-byte limit per
    # component on ext4, 260-char path limit on Windows) and blow past the
    # artifact filename convention <name>_<version>-<release>_<arch>.ipk.
    # Rejecting here keeps the failure a clear message instead of an OSError
    # traceback from mkdir.
    if len(name) > MAX_NAME_LEN:
        sys.exit(
            f"ERROR: package name is {len(name)} characters; the limit is {MAX_NAME_LEN} "
            f"(long names exceed the filesystem component limit and the "
            f"'<name>_<version>-<release>_<arch>' artifact convention)"
        )
    if not re.fullmatch(r"[0-9]+", str(args.release)):
        sys.exit("ERROR: --release must be an integer")

    if args.type == "luci-app" and name.startswith("luci-"):
        parts = name.split("-", 2)
        base = parts[2] if len(parts) == 3 and parts[2] else parts[-1]
    else:
        base = name

    out_root = pathlib.Path(args.out).resolve()
    if out_root.exists() and not out_root.is_dir():
        sys.exit(f"ERROR: --out points at a file, not a directory: {out_root.as_posix()}")
    pkg_dir = out_root / name

    if pkg_dir.exists() and not pkg_dir.is_dir():
        sys.exit(f"ERROR: {pkg_dir.as_posix()} exists and is a file, not a package directory")
    if pkg_dir.exists() and any(pkg_dir.iterdir()) and not args.force:
        sys.exit(f"ERROR: {pkg_dir.as_posix()} already exists and is not empty (use --force)")

    mod_license, kernel_ok = module_license(args.license)
    if args.type == "kernel-module" and not kernel_ok:
        print(
            f"WARNING: '{args.license}' is not a kernel-recognised module licence; "
            "MODULE_LICENSE() will be 'Proprietary' and the module will taint the kernel.",
            file=sys.stderr,
        )

    arch_list = [a.strip() for a in args.arch.split(",") if a.strip()]
    arch_matrix = "[ " + ", ".join(arch_list) + " ]"

    pkg_out_name = f"kmod-{name}" if args.type == "kernel-module" else name
    test_body = TEST_BODIES[args.type].format(
        name=name, base=base, san=name.replace("-", "_")
    )

    feed_raw = args.feed_name or out_root.name
    feed_repo = re.sub(r"[^A-Za-z0-9_.-]", "-", feed_raw).strip(".-") or "myfeed"

    ctx = {
        "NAME": name,
        "BASENAME": base,
        "NAME_UPPER": re.sub(r"[^A-Za-z0-9]", "_", name).upper(),
        "NAME_SAN": name.replace("-", "_"),
        "VERSION": args.version,
        "RELEASE": str(args.release),
        "LICENSE": args.license,
        "MAINTAINER": args.maintainer,
        "TITLE": args.title or name,
        "DESCRIPTION": args.description or f"{args.title or name} package for OpenWrt.",
        "YEAR": str(datetime.date.today().year),
        "DATE": datetime.date.today().isoformat(),
        "ARCH_MATRIX": arch_matrix,
        "SDK_TAG": f"{arch_list[0]}-{args.openwrt_version}",
        "OWRT_VERSION": args.openwrt_version,
        "REPO": feed_repo,
        "PKGTYPE": args.type,
        "PKG_OUT_NAME": pkg_out_name,
        "MODULE_LICENSE": mod_license,
        "TEST_BODY": test_body,
    }

    planned = [t for _, t, _ in plan_for(args.type, name, base)] + list(ALWAYS_TEMPLATES)
    missing = sorted({t for t in planned if not (TEMPLATES / t).exists()})
    if missing:
        sys.exit(f"ERROR: missing templates: {', '.join(missing)}")

    written: list[pathlib.Path] = []

    def emit(path: pathlib.Path, content: str, executable: bool) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_lf(path, content)
        if executable:
            try:
                path.chmod(0o755)
            except (OSError, NotImplementedError):
                # Windows has no POSIX mode bits. For `files/*` the Makefile installs
                # with $(INSTALL_BIN) so 0755 is applied at build time; for LuCI `root/`
                # payloads, run scripts/fix_exec_bits.py to set the bit in the git index.
                pass
        written.append(path)

    for rel, tmpl, executable in plan_for(args.type, name, base):
        text = render(tmpl, ctx)
        if pathlib.Path(rel).name == "Makefile":
            text = normalize_makefile(text)
        emit(pkg_dir / rel, text, executable)

    # per-package test + readme
    emit(pkg_dir / "test.sh", render("test.sh.tmpl", ctx), True)
    emit(pkg_dir / "README.md", render("package-readme.md.tmpl", ctx), False)

    if args.license_file:
        src = pathlib.Path(args.license_file)
        if not src.is_file():
            sys.exit(f"ERROR: --license-file not found: {src}")
        emit(pkg_dir / "LICENSE", src.read_text(encoding="utf-8", errors="replace"), False)

    # feed-root extras
    if not args.no_feed_extras:
        snippet = out_root / "feeds.conf.default.snippet"
        if not snippet.exists():
            emit(
                snippet,
                f"# Add this line to feeds.conf INSIDE the OpenWrt SDK container.\n"
                f"# The generated build scripts mount this directory at /feed, so the\n"
                f"# container-side path below is correct as-is.\n"
                f"#\n"
                f"# host directory: {out_root.as_posix()}\n"
                f"src-link {ctx['REPO']} /feed\n",
                False,
            )

        emit(
            out_root / ".github" / "workflows" / "build-package.yml",
            render("github-actions-build.yml.tmpl", ctx),
            False,
        )
        emit(out_root / "build-in-docker.sh", render("build-in-docker.sh.tmpl", ctx), True)
        emit(out_root / "build-in-docker.ps1", render("build-in-docker.ps1.tmpl", ctx), False)

    # report
    print(f"Scaffolded '{name}' ({args.type}) in {pkg_dir.as_posix()}\n")
    recipe_block = re.compile(
        r"^define\s+(?:Build/|Package/\S+/(?:install|postinst|preinst|prerm|postrm))",
        re.M,
    )
    for path in sorted(written):
        try:
            rel = path.relative_to(out_root).as_posix()
        except ValueError:
            rel = path.as_posix()
        flag = ""
        if path.name == "Makefile":
            text = path.read_text(encoding="utf-8")
            if "\t" in text:
                flag = "  [TAB-checked]"
            elif recipe_block.search(text):
                flag = "  [WARNING: recipe lines have no TAB indent]"
            else:
                flag = "  [no recipes]"
        print(f"  {rel}{flag}")

    print(
        "\nNext steps:\n"
        f"  1. python {pathlib.Path(__file__).name} --help   # other types/options\n"
        f"  2. python ../validate_package.py {pkg_dir.name}   # static lint (no Docker needed)\n"
        f"  3. Build one of these ways:\n"
        f"       - Linux/macOS/WSL/Git-Bash : ./{ctx['REPO']}/build-in-docker.sh\n"
        f"       - Windows PowerShell       : .\\{ctx['REPO']}\\build-in-docker.ps1\n"
        f"       - no Docker anywhere       : push to GitHub, use the generated CI workflow\n"
    )
    if not args.license_file:
        print(
            "NOTE: no LICENSE file was written. Set PKG_LICENSE / PKG_LICENSE_FILES to match the\n"
            "      real upstream licence (copy it in with --license-file, or fetch it with the source).\n"
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as exc:
        # Long paths, permission problems and reserved device names surface here
        # as OSError. A traceback tells the user nothing useful; name the cause.
        sys.exit(
            f"ERROR: filesystem operation failed: {exc}\n"
            f"       (usually a path that is too long for this OS, a name the "
            f"filesystem rejects, or a directory you cannot write to)"
        )
