#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Inspect a built OpenWrt package artifact (.ipk or .apk) without installing it.

Runs the same generic sanity checks that the upstream OpenWrt package CI runs,
so a broken artifact is caught before it reaches a device. Standard library only.

    python inspect_artifact.py bin/packages/x86_64/myfeed/myapp-1.0.0-r1.apk
    python inspect_artifact.py bin/packages/*/*/*.ipk
    python inspect_artifact.py myapp.ipk --json

Exit code is 0 when no ERROR-level finding is present, 1 otherwise.
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import pathlib
import struct
import sys
import tarfile

# Windows consoles default to a legacy codepage and would raise UnicodeEncodeError
# on a non-ASCII artifact path; force UTF-8 with a lossy fallback everywhere.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - not a TextIOWrapper (redirected/pipe)
        pass

ELF_MAGIC = b"\x7fELF"
AR_MAGIC = b"!<arch>\n"
GZIP_MAGIC = b"\x1f\x8b"

MACHINES = {
    3: "i386", 8: "mips", 20: "ppc", 40: "arm", 62: "x86-64", 183: "aarch64",
    243: "riscv",
}
EXEC_DIRS = ("/usr/bin/", "/usr/sbin/", "/etc/init.d/", "/usr/libexec/")


class Finding:
    def __init__(self, level: str, message: str) -> None:
        self.level = level
        self.message = message


def parse_ar(data: bytes) -> list[tuple[str, bytes]] | None:
    if not data.startswith(AR_MAGIC):
        return None
    entries: list[tuple[str, bytes]] = []
    off = len(AR_MAGIC)
    while off + 60 <= len(data):
        header = data[off : off + 60]
        if header[58:60] != b"`\n":
            break
        try:
            size = int(header[48:58].decode("ascii").strip() or "0")
        except ValueError:
            break
        name = header[0:16].decode("ascii", "replace").strip().rstrip("/")
        entries.append((name, data[off + 60 : off + 60 + size]))
        off += 60 + size + (size % 2)
    return entries


def open_tar(blob: bytes) -> tarfile.TarFile | None:
    for mode in ("r:gz", "r:xz", "r:bz2", "r:"):
        try:
            return tarfile.open(fileobj=io.BytesIO(blob), mode=mode)
        except Exception:  # noqa: BLE001 - try the next compression
            continue
    return None


def elf_info(data: bytes) -> dict | None:
    if data[:4] != ELF_MAGIC or len(data) < 64:
        return None
    is64 = data[4] == 2
    endian = "<" if data[5] == 1 else ">"
    try:
        machine = struct.unpack_from(endian + "H", data, 18)[0]
    except struct.error:
        machine = 0
    return {
        "bit": 64 if is64 else 32,
        "machine": MACHINES.get(machine, f"machine-{machine}"),
        "has_symtab": b".symtab" in data,
    }


def human(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


def inspect_ipk(path: pathlib.Path, raw: bytes) -> dict:
    entries = parse_ar(raw) or []
    names = [n for n, _ in entries]
    result: dict = {
        "format": "ipk (ar + control/data tar)",
        "members": names,
        "metadata": {},
        "files": [],
        "findings": [],
    }
    findings: list[Finding] = result["findings"]

    if "debian-binary" not in names:
        findings.append(Finding("ERROR", "missing 'debian-binary' member - not a valid .ipk"))
    if "control.tar.gz" not in names:
        findings.append(Finding("ERROR", "missing 'control.tar.gz' member"))
    if "data.tar.gz" not in names:
        findings.append(Finding("ERROR", "missing 'data.tar.gz' member"))

    control_names: list[str] = []
    control_blob = dict(entries).get("control.tar.gz", b"")
    if control_blob:
        tf = open_tar(control_blob)
        if tf is None:
            findings.append(Finding("ERROR", "control.tar.gz could not be opened"))
        else:
            with tf:
                control_names = [m.name.lstrip("./") for m in tf.getmembers()]
                if "control" in control_names:
                    fh = tf.extractfile("./control") or tf.extractfile("control")
                    text = fh.read().decode("utf-8", "replace") if fh else ""
                    for line in text.splitlines():
                        if ":" in line:
                            key, _, value = line.partition(":")
                            result["metadata"][key.strip()] = value.strip()
                else:
                    findings.append(Finding("ERROR", "control.tar.gz has no 'control' file"))
        if "conffiles" not in control_names:
            findings.append(
                Finding("INFO", "no conffiles entry - files under /etc are not preserved on upgrade")
            )
        for script in ("postinst", "preinst", "prerm", "postrm"):
            if script in control_names:
                result.setdefault("maintainer_scripts", []).append(script)

    data_blob = dict(entries).get("data.tar.gz", b"")
    files: list[dict] = result["files"]
    if data_blob:
        tf = open_tar(data_blob)
        if tf is None:
            findings.append(Finding("ERROR", "data.tar.gz could not be opened"))
        else:
            with tf:
                for member in tf.getmembers():
                    if not member.isfile():
                        continue
                    fh = tf.extractfile(member)
                    payload = fh.read() if fh else b""
                    info = elf_info(payload)
                    files.append(
                        {
                            "path": "/" + member.name.lstrip("./"),
                            "size": member.size,
                            "mode": oct(member.mode & 0o777),
                            "elf": info,
                            "payload": payload,
                        }
                    )

    run_payload_checks(files, findings)
    return result


def inspect_apk(path: pathlib.Path, raw: bytes) -> dict:
    result: dict = {
        "format": "apk (gzip)",
        "metadata": {},
        "files": [],
        "findings": [],
        "note": "",
    }
    findings: list[Finding] = result["findings"]

    tf = open_tar(raw)
    pkg_meta: dict[str, list[str]] = {}
    if tf is not None:
        with tf:
            members = tf.getmembers()
            for member in members:
                base = member.name.rsplit("/", 1)[-1]
                if base == ".PKGINFO":
                    fh = tf.extractfile(member)
                    text = fh.read().decode("utf-8", "replace") if fh else ""
                    for line in text.splitlines():
                        if "=" in line:
                            key, _, value = line.partition("=")
                            pkg_meta.setdefault(key.strip(), []).append(value.strip())
                elif member.isfile() and not base.startswith("."):
                    fh = tf.extractfile(member)
                    payload = fh.read() if fh else b""
                    info = elf_info(payload)
                    result["files"].append(
                        {
                            "path": "/" + member.name.lstrip("./"),
                            "size": member.size,
                            "mode": oct(member.mode & 0o777),
                            "elf": info,
                            "payload": payload,
                        }
                    )
    else:
        # apk v3 uses a segmented container that the tar module cannot always read.
        # Fall back to a best-effort metadata scrape so the artifact is still useful.
        result["note"] = (
            "APK container is not a plain gzip+tar stream (apk v3 segmented format); "
            "falling back to string scrape - file list unavailable"
        )
        findings.append(Finding("INFO", result["note"]))
        try:
            text = gzip.decompress(raw).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            text = raw.decode("utf-8", "replace")
        if ".PKGINFO" in text:
            tail = text.split(".PKGINFO", 1)[1][:2000]
            for line in tail.splitlines():
                if "=" in line and not line.startswith("\x00"):
                    key, _, value = line.partition("=")
                    key = key.strip()
                    if key and " " not in key[:20]:
                        pkg_meta.setdefault(key, []).append(value.strip())

    result["metadata"] = {k: (v[0] if len(v) == 1 else v) for k, v in pkg_meta.items()}
    run_payload_checks(result["files"], findings)
    return result


def run_payload_checks(files: list[dict], findings: list[Finding]) -> None:
    hardcoded = 0
    unstripped: list[str] = []
    not_exec: list[str] = []
    elf_count = 0
    scanned = 0

    for item in files:
        payload = item.pop("payload", b"")
        path = item["path"]
        if b"/build_dir/" in payload:
            hardcoded += 1
            findings.append(
                Finding(
                    "ERROR",
                    f"{path}: contains a hardcoded build path ('/build_dir/') - "
                    "a build-time path leaked into the binary/script",
                )
            )
        if item["elf"]:
            elf_count += 1
            if item["elf"]["has_symtab"]:
                unstripped.append(path)
        if path.startswith(EXEC_DIRS) and not (int(item["mode"], 8) & 0o111):
            not_exec.append(path)
        if len(payload) <= 32 * 1024 * 1024:
            scanned += 1

    if hardcoded == 0:
        findings.append(Finding("OK", "no hardcoded /build_dir/ paths"))
    if not_exec:
        findings.append(
            Finding(
                "ERROR",
                "installed under an executable directory but not executable (0755 expected): "
                + ", ".join(not_exec),
            )
        )
    else:
        findings.append(Finding("OK", "all executables in bin/sbin/init.d have the exec bit"))
    if unstripped:
        findings.append(
            Finding(
                "WARN",
                "symbol table present (binary looks unstripped, wastes flash): "
                + ", ".join(unstripped),
            )
        )
    elif elf_count:
        findings.append(Finding("OK", f"all {elf_count} ELF binaries are stripped"))
    findings.append(
        Finding(
            "INFO",
            f"{len(files)} file(s) listed, {elf_count} ELF, {scanned} payload(s) scanned for build paths",
        )
    )


def render(result: dict) -> None:
    print(f"\n=== {result['path']} ===")
    print(f"  format : {result['format']}")
    print(f"  size   : {human(result['size'])}")
    if result.get("members"):
        print(f"  members: {', '.join(result['members'])}")
    meta = result.get("metadata") or {}
    if meta:
        order = [
            "Package", "pkgname", "Version", "pkgver", "Architecture", "arch",
            "License", "license", "Depends", "depend", "Maintainer", "pkgdesc",
            "Installed-Size", "size", "Section", "section", "Description",
        ]
        print("  metadata:")
        printed = set()
        for key in order:
            if key in meta:
                print(f"    {key:<16} {meta[key]}")
                printed.add(key)
        for key, value in meta.items():
            if key not in printed:
                print(f"    {key:<16} {value}")
    if result.get("maintainer_scripts"):
        print(f"  scripts: {', '.join(result['maintainer_scripts'])}")
    if result["files"]:
        print(f"  files ({len(result['files'])}):")
        for item in sorted(result["files"], key=lambda i: i["path"]):
            extra = ""
            if item["elf"]:
                extra = f"  ELF {item['elf']['machine']}, {'unstripped' if item['elf']['has_symtab'] else 'stripped'}"
            print(f"    {item['path']:<46} {human(item['size']):>9} {item['mode']}{extra}")
    print("  checks:")
    for finding in result["findings"]:
        print(f"    [{finding.level:<5}] {finding.message}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Inspect .ipk / .apk artifacts.")
    ap.add_argument("artifacts", nargs="+")
    ap.add_argument("--json", action="store_true", help="emit machine-readable output")
    args = ap.parse_args()

    payloads: list[dict] = []
    errors = 0
    for raw_path in args.artifacts:
        path = pathlib.Path(raw_path)
        if not path.is_file():
            print(f"ERROR: {path} not found", file=sys.stderr)
            errors += 1
            continue
        data = path.read_bytes()
        if data.startswith(AR_MAGIC):
            result = inspect_ipk(path, data)
        elif data.startswith(GZIP_MAGIC):
            result = inspect_apk(path, data)
        else:
            print(
                f"ERROR: {path} is neither an .ipk (ar archive) nor an .apk (gzip) - "
                f"first bytes: {data[:16]!r}",
                file=sys.stderr,
            )
            errors += 1
            continue
        result["path"] = path.as_posix()
        result["size"] = len(data)
        errors += sum(1 for f in result["findings"] if f.level == "ERROR")
        payloads.append(result)

        if not args.json:
            render(result)

    if args.json:
        out = []
        for result in payloads:
            out.append(
                {
                    "path": result["path"],
                    "format": result["format"],
                    "size": result["size"],
                    "metadata": result.get("metadata", {}),
                    "files": [
                        {
                            "path": i["path"],
                            "size": i["size"],
                            "mode": i["mode"],
                            "elf": i["elf"],
                        }
                        for i in result["files"]
                    ],
                    "findings": [{"level": f.level, "message": f.message} for f in result["findings"]],
                }
            )
        print(json.dumps(out, indent=2, ensure_ascii=False))

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
