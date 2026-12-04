# AGENTS.md

Instructions for AI coding agents that install or use **PackWrt**.

Read this before touching anything. It is short on purpose: every rule here exists
because breaking it produced a real, hard-to-debug failure.

---

## 1. What PackWrt is

A skill that turns "I need an OpenWrt package" into a correct package tree, a
static check, and an installable artifact (`.ipk` on OpenWrt 24.10 and older,
`.apk` on 25.12 and newer).

Use it for: OpenWrt / ImmortalWrt / LEDE package and plugin development, LuCI web
apps, `package` Makefile authoring, `.ipk`/`.apk` builds, OpenWrt SDK / Docker /
GitHub Actions pipelines, custom feeds, procd init scripts, UCI config and
`uci-defaults`, rpcd + ACL wiring, and installing or testing a package on a device
or in a QEMU / rootfs container.

---

## 2. Install

The skill must end up at **exactly** `~/.workbuddy/skills/packwrt/` with `SKILL.md`
at its root. Any other name or a nested layout means it will not load.

```sh
# Linux / macOS
git clone https://github.com/cndoin/packwrt.git
mkdir -p ~/.workbuddy/skills
cp -R REPO ~/.workbuddy/skills/packwrt

# Windows PowerShell
git clone https://github.com/cndoin/packwrt.git
New-Item -ItemType Directory -Force -Path "$HOME\.workbuddy\skills" | Out-Null
Copy-Item -Recurse -Force REPO "$HOME\.workbuddy\skills\packwrt"
```

Verify (must print "Build routes" and exit 0):

```sh
python3 ~/.workbuddy/skills/packwrt/scripts/check_env.py
```

Second verification, stronger (about 15 s, no Docker):

```sh
cd ~/.workbuddy/skills/packwrt && python3 -m unittest discover -s tests
# expect: Ran 45 tests ... OK
```

Do **not**:

- rename the directory - the load path is `~/.workbuddy/skills/packwrt`
- flatten it (drop `scripts/`, `references/`, `assets/` into the skills root)
- run `pip install` - there are no dependencies, and adding one violates the design
- install it into the user's project workspace - skills live under `~/.workbuddy/skills/`

If the self-test fails after install, the checkout is broken: report the output
rather than "fixing" the tests.

---

## 3. What to load, and when

`SKILL.md` is loaded on every trigger and must stay small. Load the reference files
only when the task actually needs them:

| Need | Load |
| --- | --- |
| `PKG_*` variables, `Build/*` and `Package/*` macros, install patterns | `references/makefile-reference.md` |
| LuCI app layout, JS views, `menu.d`, `acl.d`, ucode rpcd | `references/luci-app-guide.md` |
| ipk vs apk, build routes, install commands, `test.sh` contract | `references/build-and-test.md` |
| SPDX ids, OpenWrt licence policy, compliance audit | `references/licensing.md` |
| A concrete error message you cannot explain | `references/troubleshooting.md` |

---

## 4. The five-phase workflow

1. **Fix the target** - release, target, subtarget, architecture, package type,
   dependency set, and where it will be tested.
2. **Scaffold** - `python3 scripts/scaffold_package.py --type <t> --name <n> ... --out <feed>`
3. **Validate** - `python3 scripts/validate_package.py <feed>`; fix every ERROR.
4. **Build** - `build-in-docker.sh` / `build-in-docker.ps1` / the generated GitHub
   Actions workflow.
5. **Verify** - `python3 scripts/inspect_artifact.py <artifact>`, then install and
   run `test.sh`.

Exit-code contract (rely on it; do not parse prose):

| Script | 0 | 1 | 2 |
| --- | --- | --- | --- |
| `check_env.py` | report produced | Python too old, or `--strict` with no route | - |
| `scaffold_package.py` | package created | invalid name/option, or target exists without `--force` | bad CLI usage |
| `validate_package.py` | no ERROR findings | at least one ERROR | - |
| `inspect_artifact.py` | no ERROR findings | findings, or not an `.ipk`/`.apk` | - |
| `fix_exec_bits.py` | nothing to fix, or fixed | `--check` found a problem, or bad path | - |

---

## 5. Operating rules (anti-hallucination)

These are mandatory. They exist because guessing in this domain produces packages
that build, install, and then silently do nothing.

### Rule 1 - Plan before acting

Before creating or editing a file, write a numbered plan and state your
assumptions. Keep it short:

```
Plan
1. Target: OpenWrt <release> / <target> / <subtarget> / <arch>   [source: user | device]
2. Artifact: .ipk | .apk                                          [derived from release]
3. Package type: <type>                                           [source: user]
4. Scaffold to <path>
5. Validate, fix ERRORs
6. Build via <route>
7. Verify: inspect artifact, then install and run test.sh
Assumptions to confirm: <anything not supplied by the user>
```

If the plan needs a fact you do not have, stop and ask. Do not proceed on a guess.

### Rule 2 - Never invent these

| Fact | Where it must come from |
| --- | --- |
| OpenWrt release / target / subtarget / arch | the user, or `cat /etc/openwrt_release` on the device |
| `PKG_HASH` | **compute it** (`sha256sum` on the downloaded tarball); never guess |
| Licence and SPDX id | the upstream `LICENSE`/`COPYING` file - read it |
| SDK container tag | `references/build-and-test.md` or `openwrt.org` |
| LuCI API names, `menu.d`/`acl.d` keys | `references/luci-app-guide.md` |
| Dependency package names | grep the feed - do not assume `libfoo` exists |
| Whether the artefact is `.ipk` or `.apk` | derive from the release: <=24.10 ipk, >=25.12 apk |

If a source is unavailable, say "I could not verify this" and ask. A wrong
`PKG_HASH` or a made-up dependency fails only after a full build.

### Rule 3 - Cite where a fact came from

When you state a version-sensitive fact, say which file or command it came from
(`references/build-and-test.md`, `git.openwrt.org`, the device). One short
attribution is enough.

### Rule 4 - Verify, then report real output

Never say "done" or "should work". Run the command and paste the actual output.

- Scaffolded? run `validate_package.py` and quote `0 error(s)`.
- Built? run `inspect_artifact.py` and quote the checks.
- Installed? run the package's `test.sh` and quote the exit status.

If a step cannot be run in this environment (for example no Docker, no device), say
so explicitly and name the step the user must run. Do not simulate the result.

### Rule 5 - Failure protocol

1. Read the actual error. Do not guess.
2. Look it up in `references/troubleshooting.md`.
3. Apply the fix and re-run.
4. After **two** failed attempts, stop and report: the exact command, the exact
   error, what you tried, and what you need. Do not keep trying variants at random,
   and do not invent a plausible-sounding explanation for an error you have not read.

### Rule 6 - Definition of done

- [ ] Target release and architecture confirmed with the user or the device
- [ ] `validate_package.py` reports **0 errors** (quote it)
- [ ] `PKG_LICENSE` and `PKG_MAINTAINER` set, licence verified against upstream
- [ ] Artifact inspected with `inspect_artifact.py` (quote it)
- [ ] `test.sh` exists and exercises the feature, not just the file list
- [ ] Executable bits checked with `fix_exec_bits.py` if the package ships `root/`
- [ ] Anything not verifiable here is named explicitly as a follow-up for the user

---

## 6. Anti-patterns

- Picking a default release ("I'll assume 24.10") instead of asking.
- Hand-writing an `.ipk`/`.apk` instead of letting the build system produce it.
- Indenting Makefile recipe lines with spaces. They need a real TAB.
- Adding a `BuildPackage` call to a LuCI app Makefile - `luci.mk` already does it.
- Copying files by hand to a device and calling the package "tested".
- Assuming `.ipk` works on OpenWrt 25.12+ (it does not; that release uses `apk`).
- Editing templates inside `assets/templates/` without re-running the tests - they
  are copied verbatim into every generated package.

---

## 7. Quick commands

```sh
python3 scripts/check_env.py                                  # which build route works here
python3 scripts/scaffold_package.py --type luci-app --name luci-app-x \
        --version 1.0.0 --license GPL-2.0-only \
        --maintainer "N <e@x.com>" --out ./feed               # generate
python3 scripts/validate_package.py ./feed                    # static check
python3 scripts/inspect_artifact.py feed/bin/packages/*/*/*.apk
python3 scripts/fix_exec_bits.py ./feed --check               # exec-bit gate
```

---

## 中文要点（给中文 Agent）

- 技能必须装在 **`~/.workbuddy/skills/packwrt/`**，目录名不能改、不能打平、不能装到项目目录里。
- 安装后用 `python3 .../scripts/check_env.py` 验证，退出码 0 且出现 "Build routes" 才算装好。
- **动手前先写编号计划**并写出假设；缺信息就问，不要猜。
- **绝不能编造**：目标版本/架构、`PKG_HASH`（必须算）、许可证（必须读上游文件）、
  依赖包名（要去 feed 里 grep）、产物是 `.ipk` 还是 `.apk`（由版本推导：≤24.10 是 ipk，≥25.12 是 apk）。
- **不许说「应该可以」**：每一步都要跑真命令并贴真实输出，包括 `0 error(s)` 这样的原文。
- **失败两次就停**，报告精确命令 + 精确错误 + 已尝试的方法 + 需要什么，不要瞎试变体。
- Makefile 命令行必须用真实 TAB；LuCI 应用 Makefile 不要自己加 `BuildPackage`；
  不能手工打 `.ipk`/`.apk`；不能靠手动拷文件就算「测试通过」。
