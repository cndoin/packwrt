#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Probe the local machine and report which OpenWrt build route is usable.

OpenWrt packages cannot be compiled on Windows/macOS without a Linux toolchain,
so before promising a build, find out what is actually available:

    python check_env.py            # human-readable report
    python check_env.py --json     # machine-readable
    python check_env.py --strict   # exit 1 when no build route is available

Standard library only; safe to run on Windows, macOS and Linux.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys

MIN_PYTHON = (3, 8)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - not a TextIOWrapper (redirected/pipe)
        pass


def run(cmd: list[str], timeout: int = 15) -> tuple[bool, str]:
    """Run a probe command, returning (succeeded, first non-empty line)."""
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False,
            encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return False, ""
    for stream in (proc.stdout, proc.stderr):
        for line in (stream or "").splitlines():
            if line.strip():
                return proc.returncode == 0, line.strip()
    return proc.returncode == 0, ""


def probe() -> dict:
    info: dict = {
        "os": platform.system() or "unknown",
        "release": platform.release(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "python_ok": sys.version_info[:2] >= MIN_PYTHON,
        "wsl": "microsoft" in platform.release().lower() or "WSL_DISTRO_NAME" in os.environ,
        "shell_hint": "powershell" if os.name == "nt" else "sh",
    }

    for name, cmd in (
        ("git", ["git", "--version"]),
        ("docker", ["docker", "--version"]),
        ("make", ["make", "--version"]),
        ("gcc", ["gcc", "--version"]),
    ):
        path = shutil.which(name)
        info[name] = path or None
        info[f"{name}_version"] = run(cmd)[1] if path else ""

    # A docker CLI without a reachable engine is the most common trap: the command
    # exists, so naive checks pass, but every build fails at `docker run`.
    if info["docker"]:
        ok, line = run(["docker", "version", "--format", "{{.Server.Version}}"], timeout=20)
        info["docker_daemon"] = bool(ok and line)
        info["docker_server"] = line if info["docker_daemon"] else ""
    else:
        info["docker_daemon"] = False
        info["docker_server"] = ""
    return info


def routes(info: dict) -> list[dict]:
    if info["docker"] and info["docker_daemon"]:
        a_state, a_note = "ready", f"engine {info['docker_server']}"
    elif info["docker"]:
        a_state = "blocked"
        a_note = "docker CLI found but the engine is not running - start Docker Desktop"
    else:
        a_state, a_note = "unavailable", "no docker on PATH"

    b_state = "ready" if info["git"] else "needs git"
    b_note = (
        "no local toolchain needed; push and download the artifact from the run"
        if info["git"]
        else "install git, publish the feed to GitHub, then use the generated workflow"
    )

    if info["os"] == "Linux" and info["make"] and info["gcc"]:
        c_state, c_note = "ready", "native buildroot/SDK build possible"
    else:
        c_state = "unavailable"
        c_note = f"needs a Linux host with make+gcc (this is {info['os']})"

    return [
        {"id": "A", "name": "Docker SDK container", "state": a_state, "note": a_note,
         "detail": "openwrt/sdk:<arch>-<release>"},
        {"id": "B", "name": "GitHub Actions (openwrt/gh-action-sdk)", "state": b_state,
         "note": b_note, "detail": ".github/workflows/build-package.yml"},
        {"id": "C", "name": "local Linux buildroot/SDK", "state": c_state, "note": c_note,
         "detail": "make package/<name>/{clean,compile} V=s"},
    ]


def render(info: dict, route_list: list[dict]) -> None:
    print("Environment")
    print(f"  OS           : {info['os']} {info['release']} ({info['machine']})")
    print(f"  WSL          : {'yes' if info['wsl'] else 'no'}")
    py = f"{info['python']}" + ("" if info["python_ok"] else "  <-- need 3.8+")
    print(f"  Python       : {py}")
    for name in ("git", "docker", "make", "gcc"):
        version = info.get(f"{name}_version") or ""
        where = info.get(name)
        if where:
            print(f"  {name:<12} : {version or 'present'}")
        else:
            print(f"  {name:<12} : not found")
    if info["docker"]:
        state = f"reachable ({info['docker_server']})" if info["docker_daemon"] else "NOT reachable"
        print(f"  docker engine: {state}")

    print("\nBuild routes")
    for route in route_list:
        mark = {"ready": "OK  ", "blocked": "BLK ", "unavailable": "--  "}.get(route["state"], "?   ")
        print(f"  [{mark}] {route['id']}. {route['name']}")
        print(f"         {route['note']}")
        print(f"         e.g. {route['detail']}")

    ready = [r for r in route_list if r["state"] == "ready"]
    print("\nRecommendation")
    if ready:
        best = ready[0]
        print(f"  Use route {best['id']} - {best['name']}.")
        if best["id"] == "B" and info["os"] != "Linux":
            print("  This machine cannot compile OpenWrt packages locally; route B is the way.")
    else:
        print("  No route is ready. Install Docker Desktop, or publish the feed to GitHub")
        print("  and build with the generated workflow (route B needs only git + a repo).")

    print("\nThis skill's own tooling (scaffold / validate / inspect) needs nothing but")
    print("Python 3.8+ - it works on Windows, macOS and Linux with no Docker at all.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Report usable OpenWrt build routes.")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--strict", action="store_true", help="exit 1 when no route is ready")
    args = ap.parse_args()

    info = probe()
    route_list = routes(info)

    if args.json:
        print(json.dumps({"environment": info, "routes": route_list}, indent=2, ensure_ascii=False))
    else:
        render(info, route_list)

    if not info["python_ok"]:
        return 1
    if args.strict and not any(r["state"] == "ready" for r in route_list):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
