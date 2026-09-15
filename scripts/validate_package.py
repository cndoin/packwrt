#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Static validator for OpenWrt package trees.

Catches the failures that would otherwise only show up after a multi-minute
build, or as a mysterious runtime error on the device. Standard library only.

    python validate_package.py ./feed/myapp
    python validate_package.py ./feed            # validates every package found
    python validate_package.py ./feed/myapp -v   # also print INFO findings

Exit code is 0 when there are no ERRORs (warnings are allowed), 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
from dataclasses import dataclass

# Windows consoles default to a legacy codepage and would raise UnicodeEncodeError
# on a non-ASCII path; force UTF-8 with a lossy fallback on every platform.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - not a TextIOWrapper (redirected/pipe)
        pass

ERROR, WARN, INFO = "ERROR", "WARN", "INFO"
ORDER = {ERROR: 0, WARN: 1, INFO: 2}

CMD_BLOCK = re.compile(
    r"^define\s+(?:"
    r"Build/[A-Za-z]+"
    r"|Package/\S+/(?:install|preinst|postinst|prerm|postrm|config)"
    r")\s*$"
)
TARGET_LINE = re.compile(r"^[^\t#\s][^:=]*:\s*$")
HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
HEX32 = re.compile(r"^[0-9a-fA-F]{32}$")
LEGACY_LICENSE = re.compile(r"\b(?:A?GPL|LGPL)-\d(?:\.\d)?\+")
BARE_LICENSE = re.compile(r"\b(?:A?GPL|LGPL)-\d(?:\.\d)?(?![-\w])")
RPC_OBJECT = re.compile(r"object\s*:\s*['\"]([^'\"]+)['\"]")
HOST_PATH = re.compile(r"(?:^|[\s\"'])((?:/[a-z]+)+/(?:home|Users)/\S+|[A-Za-z]:[\\/])")
INIT_SHEBANG = "#!/bin/sh /etc/rc.common"

# Extensions whose line endings actually matter on the target: shell scripts with
# CRLF fail with a confusing "not found", and Makefiles break outright.
EOL_SENSITIVE_SUFFIXES = {
    ".mk", ".sh", ".js", ".json", ".uc", ".c", ".h", ".init", ".config", ".lua", ".patch",
}


@dataclass
class Issue:
    level: str
    path: str
    line: int
    message: str

    def render(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"  [{self.level:<5}] {where}: {self.message}"


class Report:
    def __init__(self) -> None:
        self.issues: list[Issue] = []

    def add(self, level: str, message: str, path="", line: int = 0) -> None:
        # Always report with forward slashes so output is identical on Windows,
        # macOS and Linux (and comparable across CI runs).
        if isinstance(path, pathlib.PurePath):
            path = path.as_posix()
        self.issues.append(Issue(level, str(path), line, message))

    def count(self, level: str) -> int:
        return sum(1 for i in self.issues if i.level == level)


def read_text(path: pathlib.Path, report: Report) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        report.add(ERROR, "file starts with a UTF-8 BOM - the build system will fail to parse it", path)
        raw = raw[3:]
    eol_matters = path.name == "Makefile" or path.suffix in EOL_SENSITIVE_SUFFIXES or "." not in path.name
    if b"\r\n" in raw and eol_matters:
        report.add(
            ERROR,
            "CRLF line endings - this file is shipped to a Linux target and must use LF "
            "(a shell script with CRLF fails with 'not found')",
            path,
        )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        report.add(WARN, "not valid UTF-8 (continuing with replacement characters)", path)
        return raw.decode("utf-8", errors="replace")


def strip_comments(text: str) -> str:
    """Remove make comments so commented-out code is never mistaken for real code.

    Make treats an unescaped '#' as the start of a comment everywhere, so this
    matches the build system's own reading of the file.
    """
    out = []
    for line in text.split("\n"):
        result = []
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "\\" and i + 1 < len(line):
                result.append(line[i : i + 2])
                i += 2
                continue
            if ch == "#":
                break
            result.append(ch)
            i += 1
        out.append("".join(result))
    return "\n".join(out)


def license_findings(license_value: str) -> list[tuple[str, str]]:
    """Flag SPDX identifiers that are deprecated or ambiguous."""
    findings: list[tuple[str, str]] = []
    for token in license_value.split():
        token = token.strip().strip("()")
        if not token:
            continue
        if re.fullmatch(r"(?:A?GPL|LGPL)-\d(?:\.\d)?\+", token):
            findings.append(
                (WARN, f"licence '{token}' uses the deprecated '+' suffix; use '-or-later'")
            )
        elif re.fullmatch(r"(?:A?GPL|LGPL)-\d(?:\.\d)?", token):
            findings.append(
                (WARN, f"licence '{token}' is ambiguous; use '{token}-only' or '{token}-or-later'")
            )
        elif not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+-]*", token):
            findings.append((WARN, f"'{token}' does not look like an SPDX identifier"))
    return findings


def makefile_vars(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for m in re.finditer(r"^(?:export\s+)?([A-Z][A-Z0-9_]*)\s*[:+?]?=\s*(.*)$", text, re.M):
        key, value = m.group(1), m.group(2).strip()
        value = re.sub(r"\\\s*$", "", value).strip()
        found.setdefault(key, value)
    return found


# --------------------------------------------------------------------------- #
# Makefile checks
# --------------------------------------------------------------------------- #

def check_makefile(pkg: pathlib.Path, mf: pathlib.Path, report: Report) -> tuple[bool, str]:
    """Returns (is_luci_app, pkg_name)."""
    text = read_text(mf, report)
    code = strip_comments(text)
    rel = mf.relative_to(pkg.parent) if pkg.parent != pkg else mf.name
    lines = text.split("\n")
    v = makefile_vars(code)

    is_luci = "luci.mk" in code
    has_pkg_include = "$(INCLUDE_DIR)/package.mk" in code
    has_kernel = "$(INCLUDE_DIR)/kernel.mk" in code

    # --- structure -------------------------------------------------------- #
    if "$(TOPDIR)/rules.mk" not in code:
        report.add(ERROR, "missing 'include $(TOPDIR)/rules.mk'", rel)
    if not (has_pkg_include or has_kernel or is_luci):
        report.add(
            ERROR,
            "missing 'include $(INCLUDE_DIR)/package.mk' (or kernel.mk / luci.mk)",
            rel,
        )

    terminator = "$(eval $(call BuildPackage," in code
    kmod_terminator = "$(eval $(call KernelPackage," in code
    if is_luci and terminator:
        report.add(
            WARN,
            "luci.mk already emits $(eval $(call BuildPackage,...)); remove your own call",
            rel,
        )
    if not (terminator or kmod_terminator or is_luci):
        report.add(
            ERROR,
            "no '$(eval $(call BuildPackage,<name>))' terminator - the package will not be built",
            rel,
        )
    if has_kernel and not kmod_terminator:
        report.add(ERROR, "kernel.mk included but no '$(eval $(call KernelPackage,...))'", rel)

    # --- tab indentation -------------------------------------------------- #
    in_cmd = False
    prev_sig = ""
    for n, line in enumerate(lines, 1):
        stripped = line.strip()
        if not in_cmd and CMD_BLOCK.match(line):
            in_cmd = True
            continue
        if in_cmd and stripped == "endef":
            in_cmd = False
            continue
        if stripped and line[0] == " ":
            if in_cmd:
                report.add(
                    ERROR,
                    f"command indented with spaces, not a TAB: {stripped[:60]!r}",
                    rel,
                    n,
                )
            elif TARGET_LINE.match(prev_sig):
                report.add(
                    ERROR,
                    f"recipe indented with spaces, not a TAB: {stripped[:60]!r}",
                    rel,
                    n,
                )
        if stripped and not stripped.startswith("#"):
            prev_sig = line

    # --- identity / metadata --------------------------------------------- #
    pkg_name = v.get("PKG_NAME", "")
    if not pkg_name:
        if is_luci:
            pkg_name = pkg.name
        else:
            report.add(ERROR, "PKG_NAME is not set", rel)
    elif "_" in pkg_name:
        report.add(ERROR, f"PKG_NAME '{pkg_name}' contains an underscore", rel)

    if not v.get("PKG_LICENSE"):
        report.add(ERROR, "PKG_LICENSE is missing (required for feed compliance)", rel)
    else:
        lic = v["PKG_LICENSE"]
        for level, message in license_findings(lic):
            report.add(level, f"PKG_LICENSE: {message}", rel)
        if len(lic.split()) > 1:
            report.add(INFO, f"multiple licences declared: {lic}", rel)

    if not v.get("PKG_MAINTAINER"):
        report.add(ERROR, "PKG_MAINTAINER is missing (required for feed compliance)", rel)
    if not v.get("PKG_LICENSE_FILES") and v.get("PKG_SOURCE"):
        report.add(INFO, "consider adding PKG_LICENSE_FILES (path to the licence in the source)", rel)

    if not v.get("PKG_VERSION") and not is_luci:
        report.add(WARN, "PKG_VERSION is not set", rel)
    if not v.get("PKG_RELEASE"):
        report.add(INFO, "PKG_RELEASE is not set (defaults to 1)", rel)

    # --- source / hash ---------------------------------------------------- #
    if v.get("PKG_SOURCE"):
        digest = v.get("PKG_HASH", "")
        if not digest:
            report.add(ERROR, "PKG_SOURCE is set but PKG_HASH is missing", rel)
        elif HEX32.fullmatch(digest):
            report.add(WARN, "PKG_HASH looks like an MD5 - use the SHA-256 instead", rel)
        elif not HEX64.fullmatch(digest):
            report.add(ERROR, f"PKG_HASH '{digest}' is not a 64-character SHA-256", rel)
        if v.get("PKG_MD5SUM"):
            report.add(WARN, "PKG_MD5SUM is legacy - replace with PKG_HASH", rel)
    elif v.get("PKG_SOURCE_URL") and not v.get("PKG_SOURCE_PROTO"):
        report.add(WARN, "PKG_SOURCE_URL without PKG_SOURCE is usually a mistake", rel)

    if v.get("PKG_SOURCE_PROTO") == "git":
        ver = v.get("PKG_SOURCE_VERSION", "")
        if not re.fullmatch(r"[0-9a-fA-F]{40}", ver):
            report.add(
                ERROR,
                "PKG_SOURCE_VERSION must be a full 40-character commit hash for reproducible builds",
                rel,
            )
        if not v.get("PKG_MIRROR_HASH"):
            report.add(WARN, "git source without PKG_MIRROR_HASH (mirror/CI cannot verify it)", rel)

    # --- terminator vs PKG_NAME ------------------------------------------ #
    if terminator and pkg_name:
        for m in re.finditer(r"\$\(eval \$\(call BuildPackage,([^,)]+)", code):
            if m.group(1).strip() != pkg_name:
                report.add(
                    WARN,
                    f"BuildPackage argument '{m.group(1).strip()}' differs from PKG_NAME '{pkg_name}'",
                    rel,
                )

    # --- install target sanity ------------------------------------------- #
    if re.search(r"^\s*(?:cp|install)\s+.*\s/(?:usr|etc)/(?!\$)", code, re.M):
        report.add(
            WARN,
            "looks like a file is copied to an absolute path; use $(1)/... inside Package/*/install",
            rel,
        )
    if HOST_PATH.search(code):
        report.add(WARN, "absolute host path found in the Makefile", rel)
    if "\t" not in text and not is_luci:
        report.add(ERROR, "no TAB indentation anywhere - recipes cannot be valid", rel)

    # --- declared config files vs conffiles ------------------------------ #
    if re.search(r"/etc/config/", code) and not re.search(r"define Package/\S+/conffiles", code):
        if has_pkg_include:
            report.add(
                WARN,
                "package installs /etc/config files but defines no conffiles block - "
                "user configuration will be lost on upgrade",
                rel,
            )

    return is_luci, pkg_name


# --------------------------------------------------------------------------- #
# LuCI checks
# --------------------------------------------------------------------------- #

def load_json(path: pathlib.Path, report: Report) -> dict | None:
    try:
        data = json.loads(read_text(path, report) or "{}")
    except json.JSONDecodeError as exc:
        report.add(ERROR, f"invalid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})", path)
        return None
    if not isinstance(data, dict):
        report.add(ERROR, "top level of the file must be a JSON object", path)
        return None
    return data


def check_luci(pkg: pathlib.Path, report: Report) -> None:
    menu_dir = pkg / "root/usr/share/luci/menu.d"
    acl_dir = pkg / "root/usr/share/rpcd/acl.d"
    view_dir = pkg / "htdocs/luci-static/resources/view"

    menu_entries: list[tuple[pathlib.Path, str, dict]] = []
    for f in sorted(menu_dir.glob("*.json")) if menu_dir.is_dir() else []:
        data = load_json(f, report)
        if data is None:
            continue
        for key, entry in data.items():
            if not isinstance(entry, dict):
                report.add(ERROR, f"menu entry '{key}' must be an object", f)
                continue
            menu_entries.append((f, key, entry))
    if menu_dir.is_dir() and not menu_entries:
        report.add(WARN, "menu.d exists but contains no menu entries", menu_dir)

    acl_groups: set[str] = set()
    ubus_objs: dict[str, set[str]] = {}
    uci_names: set[str] = set()
    for f in sorted(acl_dir.glob("*.json")) if acl_dir.is_dir() else []:
        data = load_json(f, report)
        if data is None:
            continue
        for group, spec in data.items():
            acl_groups.add(group)
            if not isinstance(spec, dict):
                report.add(ERROR, f"ACL group '{group}' must be an object", f)
                continue
            for scope in ("read", "write"):
                body = spec.get(scope)
                if body is None:
                    continue
                if not isinstance(body, dict):
                    report.add(ERROR, f"ACL '{group}.{scope}' must be an object", f)
                    continue
                ubus = body.get("ubus", {})
                if ubus and not isinstance(ubus, dict):
                    report.add(ERROR, f"ACL '{group}.{scope}.ubus' must map object -> method list", f)
                elif isinstance(ubus, dict):
                    for obj, methods in ubus.items():
                        ubus_objs.setdefault(obj, set())
                        if not isinstance(methods, list) or not all(
                            isinstance(x, str) for x in methods
                        ):
                            report.add(
                                ERROR,
                                f"ACL '{group}.{scope}.ubus.{obj}' must be a list of method names",
                                f,
                            )
                        else:
                            ubus_objs[obj].update(methods)
                cfg = body.get("uci", [])
                if isinstance(cfg, list):
                    for c in cfg:
                        if not isinstance(c, str):
                            report.add(ERROR, f"ACL '{group}.{scope}.uci' must be a list of strings", f)
                        elif "/" in c:
                            report.add(
                                ERROR,
                                f"uci ACL entry '{c}' must be a bare config name "
                                "(no /etc/config/ prefix)",
                                f,
                            )
                        else:
                            uci_names.add(c)
    if not (acl_dir.is_dir() and acl_groups):
        report.add(WARN, "no acl.d file - the UI will fail with 'Access denied' if it uses RPC/UCI", pkg)

    # --- view files ------------------------------------------------------- #
    view_files = sorted(view_dir.rglob("*.js")) if view_dir.is_dir() else []
    referenced: set[str] = set()

    for f, key, entry in menu_entries:
        action = entry.get("action") or {}
        if not isinstance(action, dict):
            report.add(ERROR, f"menu entry '{key}': action must be an object", f)
            continue
        atype = action.get("type")
        path = action.get("path")
        if atype is None:
            report.add(WARN, f"menu entry '{key}': action.type is missing", f)
        if atype in ("view", "cbi", "template") and not path:
            report.add(ERROR, f"menu entry '{key}': action.path is required for type '{atype}'", f)
        if atype == "view" and isinstance(path, str):
            if path.endswith(".js"):
                report.add(ERROR, f"menu entry '{key}': action.path must not include '.js'", f)
            else:
                target = view_dir / f"{path}.js"
                if not target.is_file():
                    report.add(
                        ERROR,
                        f"menu entry '{key}': action.path '{path}' has no file at "
                        f"htdocs/luci-static/resources/view/{path}.js",
                        f,
                    )
                referenced.add(f"{path}.js")

        deps = entry.get("depends") or {}
        if isinstance(deps, dict):
            for group in deps.get("acl", []) or []:
                if group not in acl_groups:
                    report.add(
                        ERROR,
                        f"menu entry '{key}': depends.acl '{group}' matches no group in acl.d",
                        f,
                    )
            uci_dep = deps.get("uci")
            if isinstance(uci_dep, dict):
                for cfg in uci_dep:
                    if cfg not in uci_names:
                        report.add(
                            WARN,
                            f"menu entry '{key}': depends.uci '{cfg}' is not granted in acl.d",
                            f,
                        )
        if not isinstance(entry.get("title"), (str, dict)):
            report.add(WARN, f"menu entry '{key}': title should be a string or a language map", f)
        if "order" in entry and not isinstance(entry["order"], int):
            report.add(WARN, f"menu entry '{key}': order should be an integer", f)

    # --- rpc.declare objects vs ACL --------------------------------------- #
    for f in view_files:
        text = read_text(f, report)
        for obj in RPC_OBJECT.findall(text):
            if obj not in ubus_objs and acl_groups:
                report.add(
                    WARN,
                    f"view calls ubus object '{obj}' which no acl.d entry grants - "
                    "the UI will show 'Access denied'",
                    f.relative_to(pkg),
                )
    for obj in ubus_objs:
        providers = []
        ucode_dir = pkg / "root/usr/share/rpcd/ucode"
        for cand in sorted(ucode_dir.glob("*")) if ucode_dir.is_dir() else []:
            if obj in read_text(cand, report):
                providers.append(cand)
        for cand in (pkg / "root/usr/libexec/rpcd").glob("*") if (pkg / "root/usr/libexec/rpcd").is_dir() else []:
            if cand.name == obj:
                providers.append(cand)
        if not providers:
            report.add(
                INFO,
                f"ubus object '{obj}' is granted but not provided by this package - "
                "verify the providing package is in DEPENDS",
                pkg,
            )

    for f in view_files:
        rel = f.relative_to(view_dir).as_posix()
        if rel not in referenced:
            report.add(INFO, f"view file '{rel}' is not referenced by any menu entry", f.relative_to(pkg))

    # --- config seeding vs menu dependency ------------------------------- #
    seeded: set[str] = set()
    cfg_dir = pkg / "root/etc/config"
    if cfg_dir.is_dir():
        seeded.update(p.name for p in cfg_dir.iterdir() if p.is_file())
    files_dir = pkg / "files"
    if files_dir.is_dir():
        for p in files_dir.iterdir():
            if p.name.endswith(".config"):
                seeded.add(p.name[: -len(".config")])
    uci_defaults = pkg / "root/etc/uci-defaults"
    for p in sorted(uci_defaults.iterdir()) if uci_defaults.is_dir() else []:
        text = read_text(p, report)
        seeded.update(re.findall(r"uci\s+(?:-q\s+)?(?:set|add)\s+([\w.-]+)\.", text))
        seeded.update(re.findall(r"commit\s+([\w.-]+)", text))
    for f, key, entry in menu_entries:
        uci_dep = (entry.get("depends") or {}).get("uci") if isinstance(entry.get("depends"), dict) else None
        if isinstance(uci_dep, dict):
            for cfg in uci_dep:
                if cfg not in seeded:
                    report.add(
                        WARN,
                        f"menu entry '{key}' depends on uci '{cfg}' but nothing in the package "
                        "creates that config - the entry will stay hidden",
                        f,
                    )


# --------------------------------------------------------------------------- #
# init script checks
# --------------------------------------------------------------------------- #

def check_init_scripts(pkg: pathlib.Path, report: Report) -> None:
    candidates: list[pathlib.Path] = []
    for d in (pkg / "files", pkg / "root/etc/init.d"):
        if d.is_dir():
            candidates.extend(p for p in d.iterdir() if p.is_file())

    for f in candidates:
        text = read_text(f, report)
        first = text.split("\n", 1)[0]
        looks_like_init = "rc.common" in text or "procd" in text or f.suffix == ".init"
        if not looks_like_init:
            continue
        rel = f.relative_to(pkg)
        if first.strip() != INIT_SHEBANG:
            report.add(
                ERROR,
                f"init script must start with '{INIT_SHEBANG}' (found {first.strip()!r})",
                rel,
                1,
            )
        if "USE_PROCD=1" not in text:
            report.add(WARN, "init script does not set USE_PROCD=1", rel)
        if not re.search(r"^START=", text, re.M):
            report.add(WARN, "init script has no START= ordering value", rel)
        if not re.search(r"^\s*(?:start_service|start)\s*\(\s*\)", text, re.M):
            report.add(ERROR, "init script defines no start_service()", rel)
        for cfg in re.findall(r"procd_set_param\s+file\s+(\S+)", text):
            rel_cfg = cfg.lstrip("/")
            if not (pkg / "root" / rel_cfg).is_file() and not (
                pkg / "files" / f"{pathlib.Path(cfg).name}.config"
            ).is_file():
                report.add(
                    WARN,
                    f"procd tracks '{cfg}' for reloads but the package does not ship it",
                    rel,
                )
        if not os.access(f, os.X_OK) and os.name != "nt":
            report.add(WARN, "file is not executable (install it with $(INSTALL_BIN))", rel)


# --------------------------------------------------------------------------- #
# driver
# --------------------------------------------------------------------------- #

def find_packages(root: pathlib.Path) -> list[pathlib.Path]:
    # Guard against being handed a file: iterdir() raises on a non-directory, and a
    # stack trace is a terrible answer to "you pointed me at the wrong path".
    if not root.is_dir():
        if root.is_file() and root.name == "Makefile":
            return [root.parent]
        return []
    if (root / "Makefile").is_file():
        return [root]
    return sorted(
        d for d in root.iterdir() if d.is_dir() and (d / "Makefile").is_file()
    )


def validate(pkg: pathlib.Path, verbose: bool) -> Report:
    report = Report()
    mf = pkg / "Makefile"
    is_luci, _name = check_makefile(pkg, mf, report)
    if is_luci or (pkg / "htdocs").is_dir() or (pkg / "root/usr/share/luci").is_dir():
        check_luci(pkg, report)
    check_init_scripts(pkg, report)

    show = {ERROR, WARN} | ({INFO} if verbose else set())
    issues = sorted(
        (i for i in report.issues if i.level in show),
        key=lambda i: (ORDER[i.level], i.path, i.line),
    )

    errors, warns = report.count(ERROR), report.count(WARN)
    status = "FAIL" if errors else ("PASS (with warnings)" if warns else "PASS")
    print(f"\n=== {pkg.name} === {status}  ({errors} errors, {warns} warnings)")
    for issue in issues:
        print(issue.render())
    if not verbose and report.count(INFO):
        print(f"  [{INFO:<5}] {report.count(INFO)} informational finding(s) hidden - rerun with -v")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate OpenWrt package trees.")
    ap.add_argument("paths", nargs="+", help="package directory, or a feed root")
    ap.add_argument("-v", "--verbose", action="store_true", help="also show INFO findings")
    args = ap.parse_args()

    total_errors = 0
    total_warns = 0
    for raw in args.paths:
        root = pathlib.Path(raw)
        if not root.exists():
            print(f"ERROR: {root.as_posix()} does not exist", file=sys.stderr)
            total_errors += 1
            continue
        if not root.is_dir():
            if root.is_file() and root.name == "Makefile":
                root = root.parent
            else:
                print(
                    f"ERROR: {root.as_posix()} is a file; give a package directory, Makefile or a feed root",
                    file=sys.stderr,
                )
                total_errors += 1
                continue
        packages = find_packages(root)
        if not packages:
            print(f"ERROR: no package (directory containing a Makefile) found in {root}", file=sys.stderr)
            total_errors += 1
            continue
        for pkg in packages:
            report = validate(pkg, args.verbose)
            total_errors += report.count(ERROR)
            total_warns += report.count(WARN)

    print(
        f"\n{'-' * 60}\n"
        f"{len(args.paths)} path(s) checked - {total_errors} error(s), {total_warns} warning(s)"
    )
    return 1 if total_errors else 0


if __name__ == "__main__":
    sys.exit(main())
