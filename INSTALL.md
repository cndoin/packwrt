# PackWrt - Installation

> The canonical install guide. Both READMEs link here so the instructions exist
> in exactly one place.
>
> [中文说明](#安装中文) 在下方。

---

## Install (English)

### Requirements

| Item | Requirement |
| --- | --- |
| Python | **3.8 or newer** |
| Dependencies | **none** - standard library only, no `pip install`, no network |
| Skill host | WorkBuddy (`~/.workbuddy/skills/`) |
| Compiling packages | one of: Docker, GitHub Actions, or a native Linux host (not needed to install) |

Check Python first:

```sh
python3 --version     # Linux / macOS
python --version      # Windows
```

### Linux / macOS

```sh
git clone https://github.com/cndoin/packwrt.git
mkdir -p ~/.workbuddy/skills
cp -R REPO ~/.workbuddy/skills/packwrt
```

No git? Download the zip from GitHub Releases and unzip:

```sh
unzip packwrt.zip -d ~/.workbuddy/skills/
# it expands to ~/.workbuddy/skills/packwrt/
```

### Windows (PowerShell)

```powershell
git clone https://github.com/cndoin/packwrt.git
New-Item -ItemType Directory -Force -Path "$HOME\.workbuddy\skills" | Out-Null
Copy-Item -Recurse -Force REPO "$HOME\.workbuddy\skills\packwrt"
```

### Windows (cmd.exe)

```bat
git clone https://github.com/cndoin/packwrt.git
mkdir "%USERPROFILE%\.workbuddy\skills" 2>nul
xcopy /E /I /Y REPO "%USERPROFILE%\.workbuddy\skills\packwrt"
```

### Clone straight in (any platform)

```sh
git clone https://github.com/cndoin/packwrt.git ~/.workbuddy/skills/packwrt
```

### Verify

```sh
python3 ~/.workbuddy/skills/packwrt/scripts/check_env.py
```

You should see an "Environment" block, a "Build routes" block with one route marked
`[OK  ]`, and a "Recommendation". Exit code is `0` when Python is new enough.

Optional - run the self-test (about 15 seconds, no Docker needed):

```sh
cd ~/.workbuddy/skills/packwrt
python3 -m unittest discover -s tests -v
# expected: Ran 44 tests ... OK
```

### Update

```sh
cd ~/.workbuddy/skills/packwrt && git pull
```

If you installed by copying a zip instead, delete the directory and reinstall.

### Uninstall

```sh
rm -rf ~/.workbuddy/skills/packwrt
```

```powershell
Remove-Item -Recurse -Force "$HOME\.workbuddy\skills\packwrt"
```

### Troubleshooting

| Symptom | Fix |
| --- | --- |
| `python3: command not found` | use `python` instead; on Windows the launcher is usually `python` |
| `python` reports 3.7 or older | install Python 3.8+; the tooling uses nothing older-compatible |
| The skill never triggers | the directory must be exactly `~/.workbuddy/skills/packwrt` and must contain `SKILL.md` at its root |
| `Permission denied` on `scripts/*.py` | invoke them with `python3 scripts/<name>.py`; they are not meant to be executed directly |
| `check_env.py` says every route is unavailable | normal on a machine with no Docker and no Linux; use the generated GitHub Actions workflow |

---

## 安装（中文）

### 环境要求

| 项目 | 要求 |
| --- | --- |
| Python | **3.8 及以上** |
| 依赖 | **无** —— 只用标准库，不需要 `pip install`，不联网 |
| 技能宿主 | WorkBuddy（`~/.workbuddy/skills/`） |
| 编译软件包 | Docker / GitHub Actions / 原生 Linux 主机 三者之一（安装时不需要） |

先确认 Python 版本：

```sh
python3 --version     # Linux / macOS
python --version      # Windows
```

### Linux / macOS

```sh
git clone https://github.com/cndoin/packwrt.git
mkdir -p ~/.workbuddy/skills
cp -R REPO ~/.workbuddy/skills/packwrt
```

不想用 git？从 GitHub Releases 下载压缩包解压：

```sh
unzip packwrt.zip -d ~/.workbuddy/skills/
# 会解压出 ~/.workbuddy/skills/packwrt/
```

### Windows（PowerShell）

```powershell
git clone https://github.com/cndoin/packwrt.git
New-Item -ItemType Directory -Force -Path "$HOME\.workbuddy\skills" | Out-Null
Copy-Item -Recurse -Force REPO "$HOME\.workbuddy\skills\packwrt"
```

### Windows（cmd.exe）

```bat
git clone https://github.com/cndoin/packwrt.git
mkdir "%USERPROFILE%\.workbuddy\skills" 2>nul
xcopy /E /I /Y REPO "%USERPROFILE%\.workbuddy\skills\packwrt"
```

### 直接克隆到技能目录（任意平台）

```sh
git clone https://github.com/cndoin/packwrt.git ~/.workbuddy/skills/packwrt
```

### 验证

```sh
python3 ~/.workbuddy/skills/packwrt/scripts/check_env.py
```

正常会看到「Environment」段、「Build routes」段（其中至少一条标记为 `[OK  ]`），以及
「Recommendation」。Python 版本够新时退出码为 `0`。

可选：跑一遍自测（约 15 秒，不需要 Docker）：

```sh
cd ~/.workbuddy/skills/packwrt
python3 -m unittest discover -s tests -v
# 预期：Ran 44 tests ... OK
```

### 更新

```sh
cd ~/.workbuddy/skills/packwrt && git pull
```

如果是解压 zip 安装的，删掉目录重装即可。

### 卸载

```sh
rm -rf ~/.workbuddy/skills/packwrt
```

```powershell
Remove-Item -Recurse -Force "$HOME\.workbuddy\skills\packwrt"
```

### 常见问题

| 现象 | 处理 |
| --- | --- |
| `python3: command not found` | 改用 `python`；Windows 上一般用 `python` |
| Python 报 3.7 或更低 | 装 Python 3.8+；工具不兼容更老的版本 |
| 技能不触发 | 目录名必须正好是 `~/.workbuddy/skills/packwrt`，且根目录下有 `SKILL.md` |
| `scripts/*.py` 提示权限不足 | 用 `python3 scripts/<名字>.py` 调用，这些脚本不需要直接执行 |
| `check_env.py` 说三条路线都不可用 | 没有 Docker 且不是 Linux 时属正常；改用生成的 GitHub Actions 工作流 |

---

## For AI agents

Agents installing or using this skill should read [AGENTS.md](AGENTS.md) - it
contains the exact install commands, the verification contract, and the rules for
avoiding invented facts.

给 AI Agent：安装或使用本技能请阅读 [AGENTS.md](AGENTS.md)，里面有精确的安装命令、
验证方式，以及防止编造信息的执行规则。
