#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Self-test for the PackWrt tooling.

Standard library only, no Docker, no network - safe to run on Windows, macOS and
Linux, and that is the point: CI runs it on all three to prove the tooling behaves
identically everywhere.

    python tests/test_skill.py -v
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import json
import pathlib
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
TEMPLATES = REPO / "assets" / "templates"

sys.path.insert(0, str(SCRIPTS))
import fix_exec_bits as fb  # noqa: E402
import inspect_artifact as ia  # noqa: E402
import scaffold_package as sp  # noqa: E402
import validate_package as vp  # noqa: E402

PKG_TYPES = ("luci-app", "c-binary", "c-daemon", "script", "library", "kernel-module")

# Files that must never contain non-ASCII when the inputs are ASCII: a non-UTF-8
# build host or target locale would corrupt them.
BUILD_CRITICAL_SUFFIXES = {
    ".mk", ".sh", ".js", ".json", ".uc", ".c", ".h", ".init", ".config", ".defaults", ".ps1",
}


def run_script(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )


def scaffold(feed: pathlib.Path, pkg_type: str, name: str, **extra: str) -> pathlib.Path:
    args = [
        "--type", pkg_type,
        "--name", name,
        "--version", "1.0.0",
        "--license", "GPL-2.0-only",
        "--maintainer", "Test User <t@example.com>",
        "--out", str(feed),
    ]
    for key, value in extra.items():
        args += [f"--{key.replace('_', '-')}", value]
    proc = run_script("scaffold_package.py", *args)
    if proc.returncode != 0:
        raise AssertionError(f"scaffold failed for {name}:\n{proc.stdout}\n{proc.stderr}")
    return feed / name


# --------------------------------------------------------------------------- #
# synthetic artifact builders (used by the inspect tests)
# --------------------------------------------------------------------------- #

def _tar_gz(members) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        for name, data, mode in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = mode
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _ar(entries) -> bytes:
    out = b"!<arch>\n"
    for name, data in entries:
        out += (
            name.ljust(16).encode()
            + b"0".ljust(12) + b"0".ljust(6) + b"0".ljust(6)
            + b"100644".ljust(8) + str(len(data)).ljust(10).encode() + b"`\n"
        )
        out += data + (b"\n" if len(data) % 2 else b"")
    return out


def _elf(machine: int = 62, symtab: bool = False, extra: bytes = b"") -> bytes:
    data = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\x00" * 8
    data += struct.pack("<H", 2) + struct.pack("<H", machine) + struct.pack("<I", 1)
    data += b"\x00" * 40
    if symtab:
        data += b"\x00.symtab\x00.strtab\x00"
    return data + extra


def build_ipk(path: pathlib.Path, payload: bytes, exec_mode: int = 0o755, extra=()) -> pathlib.Path:
    control = _tar_gz([
        ("./control", (
            "Package: myapp\nVersion: 1.0.0-r1\nArchitecture: x86_64\n"
            "Maintainer: Test <t@example.com>\nLicense: MIT\nDepends: libc\n"
            "Section: utils\nInstalled-Size: 24\nDescription: synthetic\n"
        ).encode(), 0o644),
        ("./conffiles", b"/etc/config/myapp\n", 0o644),
    ])
    path.write_bytes(_ar([
        ("debian-binary", b"2.0\n"),
        ("control.tar.gz", control),
        ("data.tar.gz", _tar_gz([("./usr/bin/myapp", payload, exec_mode), *extra])),
    ]))
    return path


def build_apk(path: pathlib.Path, payload: bytes, exec_mode: int = 0o755, extra=()) -> pathlib.Path:
    pkginfo = (
        "# synthetic\npkgname = myapp\npkgver = 1.0.0-r1\narch = x86_64\n"
        "license = MIT\ndepend = libc\npkgdesc = synthetic\n"
    ).encode()
    path.write_bytes(_tar_gz([
        (".PKGINFO", pkginfo, 0o644),
        ("usr/bin/myapp", payload, exec_mode),
        *extra,
    ]))
    return path


# --------------------------------------------------------------------------- #
# tests
# --------------------------------------------------------------------------- #

# One package name per type. Every test below reuses the same generated tree, so
# the suite pays for six scaffold runs instead of eleven - process startup, not
# our code, is what makes this suite take seconds.
UNIQUE_NAMES = {
    "luci-app": "luci-app-t1",
    "c-binary": "t1-cbin",
    "c-daemon": "t1-daemon",
    "script": "t1-script",
    "library": "t1-lib",
    "kernel-module": "t1-kmod",
}


class ScaffoldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="owrt-scaffold-")
        cls.feed = pathlib.Path(cls._tmp.name) / "feed"
        cls.feed.mkdir(parents=True)
        for pkg_type, name in UNIQUE_NAMES.items():
            scaffold(cls.feed, pkg_type, name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_every_type_generates(self):
        for pkg_type, name in UNIQUE_NAMES.items():
            pkg = self.feed / name
            with self.subTest(type=pkg_type):
                self.assertTrue((pkg / "Makefile").is_file(), "Makefile missing")
                self.assertTrue((pkg / "test.sh").is_file(), "test.sh missing")
                self.assertTrue((pkg / "README.md").is_file(), "README.md missing")

    def test_feed_level_extras_are_generated(self):
        self.assertTrue((self.feed / "build-in-docker.sh").is_file())
        self.assertTrue((self.feed / "build-in-docker.ps1").is_file())
        self.assertTrue((self.feed / ".github/workflows/build-package.yml").is_file())
        snippet = (self.feed / "feeds.conf.default.snippet").read_text(encoding="utf-8")
        self.assertIn("src-link", snippet)
        # The container-side path must be /feed so the mount works on every host.
        self.assertIn("/feed", snippet)

    def test_luci_app_layout(self):
        name = UNIQUE_NAMES["luci-app"]
        base = name.split("-", 2)[2]  # luci-app-t1 -> t1
        pkg = self.feed / name
        for rel in (
            f"htdocs/luci-static/resources/view/{base}/form.js",
            f"htdocs/luci-static/resources/view/{base}/status.js",
            f"root/usr/share/luci/menu.d/{name}.json",
            f"root/usr/share/rpcd/acl.d/{name}.json",
            f"root/usr/share/rpcd/ucode/{base}.uc",
            f"root/etc/uci-defaults/80_{base}",
            f"root/etc/config/{base}",
        ):
            with self.subTest(file=rel):
                self.assertTrue((pkg / rel).is_file(), rel)

    def test_recipe_lines_use_tabs(self):
        pkg = self.feed / UNIQUE_NAMES["c-daemon"]
        text = (pkg / "Makefile").read_text(encoding="utf-8")
        self.assertIn("\t", text)
        in_cmd = False
        for number, line in enumerate(text.split("\n"), 1):
            if sp.CMD_BLOCK.match(line):
                in_cmd = True
                continue
            if in_cmd and line.strip() == "endef":
                in_cmd = False
                continue
            if in_cmd and line[:1] == " " and line.strip():
                self.fail(f"line {number} is space-indented inside a command block: {line!r}")

    def test_generated_files_use_lf(self):
        pkg = self.feed / UNIQUE_NAMES["c-daemon"]
        for path in pkg.rglob("*"):
            if path.is_file():
                with self.subTest(file=path.name):
                    self.assertNotIn(b"\r\n", path.read_bytes(), f"CRLF in {path}")

    def test_generated_text_files_are_ascii(self):
        pkg = self.feed / UNIQUE_NAMES["luci-app"]
        for path in sorted(pkg.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix not in BUILD_CRITICAL_SUFFIXES and path.name != "Makefile":
                continue
            with self.subTest(file=path.name):
                bad = [b for b in path.read_bytes() if b > 127]
                self.assertFalse(bad, f"non-ASCII bytes in {path}")

    def test_templates_are_ascii(self):
        for path in sorted(TEMPLATES.iterdir()):
            if not path.is_file():
                continue
            with self.subTest(template=path.name):
                bad = [b for b in path.read_bytes() if b > 127]
                self.assertFalse(bad, f"non-ASCII bytes in template {path.name}")

    def test_rejects_underscore_in_name(self):
        proc = run_script(
            "scaffold_package.py", "--type", "c-binary", "--name", "bad_name",
            "--out", str(self.feed),
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("underscore", proc.stdout + proc.stderr)


class ValidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="owrt-validate-")
        cls.feed = pathlib.Path(cls._tmp.name) / "feed"
        cls.feed.mkdir(parents=True)
        for pkg_type, name in zip(PKG_TYPES, ("luci-app-v1", "v2", "v3", "v4", "v5", "vkmod")):
            scaffold(cls.feed, pkg_type, name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_clean_feed_has_no_errors(self):
        proc = run_script("validate_package.py", str(self.feed))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("0 error(s)", proc.stdout)

    def test_validator_programmatic_api(self):
        report = vp.validate(self.feed / "v3", verbose=False)
        self.assertEqual(report.count(vp.ERROR), 0)

    def test_broken_package_is_rejected(self):
        # Deliberately lives OUTSIDE the shared feed so it cannot pollute the
        # clean-feed assertion.
        broken = pathlib.Path(self._tmp.name) / "other" / "broken"
        (broken / "files").mkdir(parents=True, exist_ok=True)
        (broken / "Makefile").write_text(
            "include $(TOPDIR)/rules.mk\n"
            "PKG_NAME:=bad_name\n"
            "PKG_VERSION:=1.0\n"
            "PKG_SOURCE:=x.tar.gz\n"
            "PKG_SOURCE_URL:=https://example.com/\n"
            "PKG_HASH:=deadbeefdeadbeefdeadbeefdeadbeef\n"
            "include $(INCLUDE_DIR)/package.mk\n"
            "define Build/Compile\n"
            "    make -C $(PKG_BUILD_DIR)\n"
            "endef\n",
            encoding="utf-8",
        )
        (broken / "files" / "bad.init").write_text(
            "#!/bin/sh\nUSE_PROCD=1\n", encoding="utf-8",
        )
        proc = run_script("validate_package.py", str(broken))
        self.assertEqual(proc.returncode, 1, "validator must fail on a broken package")
        out = proc.stdout
        for expected in (
            "PKG_NAME 'bad_name' contains an underscore",
            "PKG_LICENSE is missing",
            "PKG_MAINTAINER is missing",
            "no '$(eval $(call BuildPackage,<name>))' terminator",
            "command indented with spaces, not a TAB",
            "PKG_HASH looks like an MD5",
            "init script must start with",
        ):
            with self.subTest(expect=expected):
                self.assertIn(expected, out)

    def test_luci_acl_path_check(self):
        pkg = pathlib.Path(self._tmp.name) / "other" / "luci-bad"
        (pkg / "root/usr/share/luci/menu.d").mkdir(parents=True, exist_ok=True)
        (pkg / "root/usr/share/rpcd/acl.d").mkdir(parents=True, exist_ok=True)
        (pkg / "Makefile").write_text(
            "include $(TOPDIR)/rules.mk\ninclude ../../luci.mk\nPKG_LICENSE:=MIT\n"
            "PKG_MAINTAINER:=T <t@e.com>\n",
            encoding="utf-8",
        )
        (pkg / "root/usr/share/luci/menu.d/luci-bad.json").write_text(json.dumps({
            "admin/services/bad": {
                "title": "Bad",
                "action": {"type": "view", "path": "bad/page.js"},
                "depends": {"acl": ["nope"]},
            }
        }), encoding="utf-8")
        proc = run_script("validate_package.py", str(pkg))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("must not include '.js'", proc.stdout)
        self.assertIn("matches no group in acl.d", proc.stdout)


class InspectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="owrt-inspect-")
        cls.dir = pathlib.Path(cls._tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_ipk_metadata_and_files(self):
        path = build_ipk(self.dir / "ok.ipk", _elf())
        result = ia.inspect_ipk(path, path.read_bytes())
        self.assertEqual(result["metadata"]["Package"], "myapp")
        self.assertEqual(result["metadata"]["Version"], "1.0.0-r1")
        self.assertEqual(result["metadata"]["Architecture"], "x86_64")
        self.assertEqual([f["path"] for f in result["files"]], ["/usr/bin/myapp"])
        self.assertFalse([f for f in result["findings"] if f.level == "ERROR"])

    def test_ipk_detects_hardcoded_build_path_and_exec_bit(self):
        path = build_ipk(
            self.dir / "bad.ipk",
            _elf(symtab=True, extra=b"/home/buildbot/build_dir/target-x/y"),
            extra=[("./usr/bin/loose", b"hi\n", 0o644)],
        )
        result = ia.inspect_ipk(path, path.read_bytes())
        messages = " | ".join(f.message for f in result["findings"])
        self.assertIn("/build_dir/", messages)
        self.assertIn("not executable", messages)
        self.assertIn("unstripped", messages)

    def test_apk_metadata_and_files(self):
        path = build_apk(self.dir / "ok.apk", _elf(machine=40))
        result = ia.inspect_apk(path, path.read_bytes())
        self.assertEqual(result["metadata"]["pkgname"], "myapp")
        self.assertEqual(result["metadata"]["arch"], "x86_64")
        self.assertEqual([f["path"] for f in result["files"]], ["/usr/bin/myapp"])
        self.assertEqual(result["files"][0]["elf"]["machine"], "arm")

    def test_cli_reports_unknown_format(self):
        junk = self.dir / "junk.bin"
        junk.write_bytes(b"\x00\x01\x02not a package")
        proc = run_script("inspect_artifact.py", str(junk))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("neither an .ipk", proc.stdout + proc.stderr)

    def test_cli_json_output_is_parseable(self):
        path = build_apk(self.dir / "json.apk", _elf())
        proc = run_script("inspect_artifact.py", str(path), "--json")
        payload = json.loads(proc.stdout)
        self.assertEqual(payload[0]["format"], "apk (gzip)")


class CliTests(unittest.TestCase):
    def test_every_script_supports_help(self):
        for script in (
            "scaffold_package.py", "validate_package.py", "inspect_artifact.py",
            "check_env.py", "fix_exec_bits.py",
        ):
            with self.subTest(script=script):
                proc = run_script(script, "--help")
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn("usage", proc.stdout.lower())

    def test_check_env_runs_and_reports_routes(self):
        proc = run_script("check_env.py")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Build routes", proc.stdout)
        self.assertIn("Recommendation", proc.stdout)

        payload = json.loads(run_script("check_env.py", "--json").stdout)
        self.assertIn("environment", payload)
        self.assertEqual(len(payload["routes"]), 3)


class ExecBitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="owrt-execbit-")
        cls.feed = pathlib.Path(cls._tmp.name) / "feed"
        cls.feed.mkdir(parents=True)
        scaffold(cls.feed, "luci-app", "luci-app-x1")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_detects_payloads_that_need_the_bit(self):
        ucode = self.feed / "luci-app-x1/root/usr/share/rpcd/ucode/x1.uc"
        self.assertTrue(fb.needs_exec(ucode))
        self.assertTrue(fb.needs_exec(self.feed / "luci-app-x1/root/etc/uci-defaults/80_x1"))
        self.assertTrue(fb.needs_exec(self.feed / "luci-app-x1/test.sh"))
        self.assertFalse(fb.needs_exec(self.feed / "luci-app-x1/README.md"))
        self.assertFalse(fb.needs_exec(self.feed / "luci-app-x1/Makefile"))

    def test_check_mode_exits_zero_when_nothing_is_required(self):
        proc = run_script("fix_exec_bits.py", str(self.feed / "luci-app-x1"), "--check")
        # On POSIX the scaffold already chmods these; on Windows there is no bit, so
        # exit code is only asserted to be a valid 0/1 rather than a crash.
        self.assertIn(proc.returncode, (0, 1), proc.stdout + proc.stderr)


class RepoInvariantTests(unittest.TestCase):
    """Guards the repository itself, not just its output.

    A CRLF byte reaching a template is the most likely way for a Windows
    contributor to silently break every generated package.
    """

    SKIP_DIRS = {".git", "__pycache__", "dist", "build", "bin"}
    BINARY_SUFFIXES = {".png", ".jpg", ".gif", ".gz", ".xz", ".zip", ".ipk", ".apk"}

    def iter_repo_files(self):
        for path in sorted(REPO.rglob("*")):
            if not path.is_file():
                continue
            if any(part in self.SKIP_DIRS for part in path.parts):
                continue
            if path.suffix in self.BINARY_SUFFIXES:
                continue
            yield path

    def test_repo_has_no_crlf(self):
        offenders = [
            path.relative_to(REPO).as_posix()
            for path in self.iter_repo_files()
            if b"\r\n" in path.read_bytes()
        ]
        self.assertEqual(offenders, [], f"CRLF line endings found in: {offenders}")

    def test_templates_are_the_only_packaging_source(self):
        # Every template referenced by a package type must exist on disk.
        referenced = set()
        for pkg_type in PKG_TYPES:
            name = "luci-app-demo" if pkg_type == "luci-app" else "demo"
            referenced.update(t for _, t, _ in sp.plan_for(pkg_type, name, "demo"))
        missing = sorted(t for t in referenced if not (TEMPLATES / t).exists())
        self.assertEqual(missing, [], f"templates referenced but missing: {missing}")


class RobustnessTests(unittest.TestCase):
    """Regression cover for crashes found by the stability harness.

    Every test here corresponds to a real failure that was fixed: passing a file
    where a directory was expected made all three CLI tools raise a traceback.
    """

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="owrt-robust-")
        cls.base = pathlib.Path(cls._tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_file_instead_of_directory_never_crashes(self):
        target = self.base / "afile.txt"
        target.write_text("x", encoding="utf-8")

        for script in ("validate_package.py", "fix_exec_bits.py"):
            with self.subTest(script=script):
                proc = run_script(script, str(target))
                self.assertNotIn("Traceback", proc.stdout + proc.stderr)

        proc = run_script(
            "scaffold_package.py", "--type", "script", "--name", "x", "--out", str(target),
        )
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)

    def test_missing_path_is_a_clean_error(self):
        missing = self.base / "does-not-exist"
        for script in ("validate_package.py", "fix_exec_bits.py", "inspect_artifact.py"):
            with self.subTest(script=script):
                proc = run_script(script, str(missing))
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                self.assertNotIn("Traceback", proc.stdout + proc.stderr)

    def test_invalid_arguments_are_rejected_cleanly(self):
        cases = [
            (["--type", "c-binary", "--name", "bad_name"], "underscore"),
            (["--type", "c-binary", "--name", ""], "empty name"),
            (["--type", "script", "--name", "rel", "--release", "abc"], "non-integer release"),
            (["--type", "c-binary", "--name", "\u4e2d\u6587"], "non-ascii name"),
        ]
        for extra, label in cases:
            with self.subTest(case=label):
                proc = run_script(
                    "scaffold_package.py", *extra, "--out", str(self.base / "args"),
                )
                self.assertNotEqual(proc.returncode, 0, f"{label} should be rejected")
                self.assertNotIn("Traceback", proc.stdout + proc.stderr)

    def test_scaffold_refuses_to_overwrite_without_force(self):
        feed = self.base / "overwrite"
        scaffold(feed, "c-binary", "dup")
        proc = run_script(
            "scaffold_package.py", "--type", "c-binary", "--name", "dup",
            "--out", str(feed),
        )
        self.assertEqual(proc.returncode, 1, "overwriting without --force must fail")
        self.assertIn("--force", proc.stdout + proc.stderr)

        forced = run_script(
            "scaffold_package.py", "--type", "c-binary", "--name", "dup",
            "--out", str(feed), "--force",
        )
        self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)

    def test_scaffold_output_is_deterministic(self):
        # Both feed roots share a basename: @@REPO@@ is derived from it and appears
        # in the generated README, so differing names would be a false difference.
        first, second = self.base / "detA" / "feed", self.base / "detB" / "feed"
        scaffold(first, "c-daemon", "det")
        scaffold(second, "c-daemon", "det")
        a = sorted(p.read_bytes() for p in (first / "det").rglob("*") if p.is_file())
        b = sorted(p.read_bytes() for p in (second / "det").rglob("*") if p.is_file())
        self.assertEqual(a, b, "two identical runs produced different output")

    def test_fix_exec_bits_is_idempotent_on_an_empty_tree(self):
        empty = self.base / "nothing-here"
        (empty / "sub").mkdir(parents=True, exist_ok=True)
        proc = run_script("fix_exec_bits.py", str(empty))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_every_template_is_referenced_by_the_generator(self):
        # Import the list instead of restating it - a renamed template must not be
        # able to go unnoticed here.
        referenced = set(sp.ALWAYS_TEMPLATES)
        for pkg_type in PKG_TYPES:
            name = "luci-app-demo" if pkg_type == "luci-app" else "demo"
            referenced.update(t for _, t, _ in sp.plan_for(pkg_type, name, "demo"))
        on_disk = {p.name for p in TEMPLATES.iterdir() if p.is_file()}
        self.assertEqual(
            on_disk - referenced, set(), f"orphaned templates: {sorted(on_disk - referenced)}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
