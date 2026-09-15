<p align="center">
  <img src="assets/branding/packwrt-hero.png" alt="PackWrt — 更有把握地构建 OpenWrt 软件包" width="100%">
</p>

<p align="center">
  <a href="https://github.com/cndoin/packwrt/actions/workflows/ci.yml"><img src="https://github.com/cndoin/packwrt/actions/workflows/ci.yml/badge.svg" alt="持续集成"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e.svg" alt="MIT 许可证"></a>
  <img src="https://img.shields.io/badge/Python-3.8%2B-38bdf8.svg" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/dependencies-zero-10b981.svg" alt="零依赖">
  <img src="https://img.shields.io/badge/OpenWrt-24.10%20%7C%2025.12%2B-00b5e2.svg" alt="OpenWrt 24.10 与 25.12+">
</p>

<p align="center">
  <strong>生成 · 校验 · 构建 · 测试</strong><br>
  一套零依赖、重可靠性的 OpenWrt 软件包开发 AI 技能。
</p>

<p align="center">
  <a href="#快速开始">快速开始</a> ·
  <a href="INSTALL.md">安装说明</a> ·
  <a href="README.md">English</a> ·
  <a href="CONTRIBUTING.md">参与贡献</a>
</p>

一个用于 **开发、打包、测试 OpenWrt 插件** 的 AI 技能 —— 覆盖命令行工具、常驻服务、
内核模块和 LuCI 网页应用，目标是让整条链路尽量少出岔子。

给编程 Agent 装上这个技能之后，一句「帮我写个 LuCI 应用显示各网口流量并打包」就能直接得到：
正确的包目录结构、正确的 Makefile、能用的 ACL 权限接线、在编译前就拦下错误的静态检查，
以及一个可以直接安装的产物。

English docs: [README.md](README.md).

## 为什么需要它

OpenWrt 插件开发有三个高频翻车点，而且都是「不撞上去不知道」：

1. **包管理器换代了。** OpenWrt **24.10 及更早用 `opkg`，产物是 `.ipk`**；
   **25.12 起用 `apk`，产物是 `.apk`**。同一份 Makefile 两种都能出，但目标版本选错，
   后面全白做。
2. **Makefile 的命令行必须用真正的 TAB 缩进。** 用空格会报 `missing separator`，
   更糟的是有时看着像能跑。
3. **Windows 和 macOS 编不了 OpenWrt 包。** 一定要有 Linux 工具链 ——
   但生成脚手架、静态校验、解析产物这三件事完全不需要，真正的编译可以交给 Docker 或 CI。

这个技能把这些全部固化下来，另外还包括许可证元数据规则，以及一个能在花掉编译时间之前
拦下大约 25 类真实故障的校验器。

## 环境要求

| 部分 | 要求 |
| --- | --- |
| Python | 3.8 以上，**只用标准库** |
| 技能自带工具 | Windows / macOS / Linux 都能跑，不需要 Docker、不联网 |
| 编译软件包 | 以下任选其一：Docker、GitHub Actions、原生 Linux 主机 |

本项目不安装任何东西，没有 `pip install` 步骤。

实测（Windows + Python 3.13，该机器上单是解释器启动就要约 0.32 秒）：
`scaffold_package.py` 约 0.31 秒，`validate_package.py` 校验 20 个包约 0.32 秒，
44 项自测全套约 6 秒。也就是说耗时几乎全部来自 Python 进程启动，而不是本工具的代码。

## 安装

> 完整安装说明（各平台、验证、更新、卸载、常见问题）见 [INSTALL.md](INSTALL.md)。
> **AI Agent 请改读 [AGENTS.md](AGENTS.md)** —— 同样的命令，外加「不许编造信息」的执行规则。

**方式 A —— 放进技能目录**（推荐，Agent 会自动识别）

```sh
git clone https://github.com/cndoin/packwrt.git
cp -r REPO ~/.workbuddy/skills/packwrt
```

Windows PowerShell：

```powershell
git clone https://github.com/cndoin/packwrt.git
Copy-Item -Recurse REPO "$HOME\.workbuddy\skills\packwrt"
```

**方式 B —— 用打包好的 zip**（解压到 `~/.workbuddy/skills/`）

```sh
make package     # 生成 dist/packwrt.zip
```

**方式 C —— 直接克隆到技能目录**

```sh
git clone https://github.com/cndoin/packwrt.git ~/.workbuddy/skills/packwrt
```

验证安装：

```sh
python ~/.workbuddy/skills/packwrt/scripts/check_env.py
```

## 快速开始

```sh
# 1. 先搞清楚这台机器到底能干什么
python scripts/check_env.py

# 2. 生成包目录（选一种类型）
python scripts/scaffold_package.py \
    --type luci-app --name luci-app-myapp --title "MyApp" \
    --version 1.0.0 --license GPL-2.0-only \
    --maintainer "Your Name <you@example.com>" \
    --out ./my-feed

# 3. 花编译时间之前先拦错
python scripts/validate_package.py ./my-feed

# 4. 编译 —— Linux/macOS/WSL/Git Bash
./my-feed/build-in-docker.sh
#    Windows PowerShell
.\my-feed\build-in-docker.ps1
#    完全没有 Docker：推到 GitHub，用生成的 CI 工作流编译

# 5. 不用设备也能检查产物
python scripts/inspect_artifact.py my-feed/bin/packages/*/*/*.apk
```

生成的包类型：

| `--type` | 产出内容 |
| --- | --- |
| `luci-app` | LuCI 应用：JS 视图、`menu.d`、`acl.d`、ucode rpcd 后端、`uci-defaults`、配置文件 |
| `c-binary` | 纯 C 命令行工具，源码随包 |
| `c-daemon` | C 常驻服务 + procd 服务脚本 + UCI 配置 + `uci-defaults` + `postinst` 开机启用 |
| `script` | Shell/Python 脚本包（`PKGARCH:=all`） |
| `library` | 共享库，带 `Build/InstallDev`，别的包可以链接它 |
| `kernel-module` | 内核模块包（必须用完整 buildroot，SDK 编不出来） |

## 工具说明

| 脚本 | 作用 | 需要 Docker? |
| --- | --- | --- |
| `scripts/check_env.py` | 报告本机可用的编译路线 | 不需要 |
| `scripts/scaffold_package.py` | 用 27 个模板生成完整包目录 | 不需要 |
| `scripts/validate_package.py` | 静态校验，发现真问题就返回非零退出码 | 不需要 |
| `scripts/inspect_artifact.py` | 解析已编译的 `.ipk`/`.apk`，跑官方 CI 的通用检查 | 不需要 |
| `scripts/fix_exec_bits.py` | 修正可执行位（同时改文件系统和 git 索引） | 不需要 |

所有脚本都是纯标准库 Python，写出的文件统一 LF + UTF-8。

## 三条编译路线

| 路线 | 适用场景 | 代价 |
| --- | --- | --- |
| **Docker SDK 容器** | 有 Docker（任意系统） | 首次拉取 1–2 GB |
| **GitHub Actions** | 没有 Docker / 没有 Linux 主机 | 需要一个 GitHub 仓库 |
| **原生 Linux buildroot/SDK** | Linux 上的重复构建 | 占磁盘大，要编工具链 |

`scaffold_package.py` 会把三条路线的可用示例一起生成出来：`build-in-docker.sh`
（Linux/macOS/WSL/Git Bash）、`build-in-docker.ps1`（Windows）、
`.github/workflows/build-package.yml`（GitHub Actions，内部用 `openwrt/gh-action-sdk`）。

## 跨平台注意点

下面这些是真正会因系统而异的坑，以及本技能的处理方式：

| 坑 | 处理方式 |
| --- | --- |
| 控制台代码页遇到非 ASCII 路径会崩 | 所有脚本把 stdout/stderr 重设为 UTF-8 且 `errors="replace"` |
| CRLF 混进生成的 Makefile/脚本 | 输出统一用 `newline="\n"` 写入；`.gitattributes` 规范化仓库；有测试断言仓库无 CRLF |
| Windows 没有 POSIX 权限位 | `fix_exec_bits.py` 直接改 **git 索引**（`update-index --chmod=+x`），这才是能带到 GitHub 上的东西 |
| LuCI 的 `root/` 内容是用 `cp -pR` 复制的 | 少一个可执行位，设备上的 init 或 `uci-defaults` 脚本就是静默不执行 —— 所以才有上面那条检查 |
| 报告和挂载路径里的 Windows 分隔符 | 报告统一输出 POSIX 路径；`build-in-docker.sh` 在 MSYS/Cygwin 下用 `cygpath` 转换挂载路径 |
| macOS/Windows 跑不了 Linux 工具链 | `check_env.py` 直接把这一点说清楚并指向 CI，而不是等你编译到一半才失败 |
| `docker` 命令在但引擎没启动 | 单独探测这种情况 —— 只检查 `which docker` 会通过，然后每次构建都失败 |

## 仓库结构

```
.
├── SKILL.md                     # 面向 Agent 的技能正文（五阶段工作流）
├── references/                  # 按需加载的参考资料
│   ├── makefile-reference.md
│   ├── luci-app-guide.md
│   ├── build-and-test.md
│   ├── licensing.md
│   └── troubleshooting.md
├── scripts/                     # 纯标准库 Python 工具
├── samples/                     # 示例软件包（luci-app-netmon, netmon-agent）
├── tests/test_skill.py          # 44 项自测，三个平台都能跑
├── assets/templates/            # 27 个模板，打包逻辑的唯一事实来源
└── .github/workflows/ci.yml     # Ubuntu + macOS + Windows，Python 3.10 与 3.13
```

## 设计约束

贡献必须保持以下约束，其中大部分由 CI 强制：

- 只用标准库；不 `pip install`，运行时不联网。
- 模板必须是纯 ASCII + LF，因为它们会被原样复制进生成的包里。
- Makefile 命令行必须用 TAB 缩进。
- `SKILL.md` 保持精简，细节放 `references/`。
- 校验器对刚生成的脚手架零误报，且每条规则都要有对应的反向测试。

详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 范围与实话

- 已在 OpenWrt **24.10**（`opkg`/`.ipk`）与 **25.12+**（`apk`/`.apk`）上核对。
- 内核模块必须用完整 buildroot，独立 SDK 编不出来。
- 本工具做的是静态检查和产物解析，**不能替代在真实设备上安装验证**。
  校验器全绿只代表「值得去编译」，不代表「已验证可用」。

## 许可证

[MIT](LICENSE)。
