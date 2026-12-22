# agy-codex-theme

> 让 Google Antigravity CLI (`agy`) 的用户消息拥有类似 Codex CLI 的**整行浅灰背景条**（可选上下留白条），在多轮长对话中一眼区分「人发的消息」与「AI 的回复」，且不修改 `agy` 二进制，支持跨版本复用。

---

## 为什么做这个项目（目的）

在终端（尤其是深色主题如 Ghostty）里使用 `agy` 进行多轮对话时，用户输入（`> ...`）和 Agent 回复之间如果只靠文字颜色区分，向上回翻历史时很容易看花眼。

而 `agy` CLI 原生自定义主题（`~/.gemini/antigravity-cli/themes/*.json`）目前只暴露了用户消息的前景色键 `userFg`，没有提供独立的背景色键 `userBg`。

本项目采用**外置主题 + 轻量 PTY 包装器**的插件式思路解决这个问题：
1. **高辨识度用户消息块**：为每条用户消息自动铺满整行柔和浅灰背景（默认 `#262b36`，适配深石板灰/深色终端背景），严格保持原始行数不破坏内联 TUI 光标定位（也支持按需开启上下留白条）。
2. **清晰的输入框分隔线**：提亮 `border`（`#4c566e`），让底部输入框上下线条更醒目，同时不改动输入框本身，避免重绘错位。
3. **跨版本免重装**：完全不修改 `~/.local/bin/agy` 二进制，随时执行 `agy update` 升级都不会覆盖你的配置。
4. **零侵入、可一键卸载**：全部通过软链安装，默认提供独立命令 `agyc` 试用，原版 `agy` 保持不动；想还原时一条命令即可清理干净。

---

## 工作原理

```text
agy-codex-theme/
├── plugin.json                 # 插件元数据清单
├── themes/ghostty-codex.json   # CLI 原生深色主题（约定唯一 userFg 标记色 #f3f6fb）
├── bin/agy-codex               # Python 标准库 PTY 代理（零第三方依赖）
├── bin/agy -> agy-codex        # 供 Herdr 等终端复用器识别前台进程为 `agy`
├── install.sh                  # 一键软链安装 / 校验 / 卸载脚本
├── docs/BUGS.md                # Ghostty / Herdr 渲染与集成 Bug 记录
└── tests/test_filter.py        # 单元测试
```

1. `themes/ghostty-codex.json` 软链到 `~/.gemini/antigravity-cli/themes/`，将用户消息前景色 `userFg` 固定为全界面唯一的 24-bit RGB 标记色 `#f3f6fb`。
2. `bin/agy-codex`（安装为 `~/.local/bin/agyc`）在 PTY 中启动真正的 `agy`，只拦截输出流中以 `> ` 开头（含同块续行）且纯 `userFg` 的用户消息行，为其叠加 `#262b36` 整行背景；自动跳过底部输入框、动态状态行、带列定位的局部差分刷新、回复内容以及 `/config`、`/theme`、`/diff` 等 alt-screen 页面，并在进入 TUI 时保持进程标识为 `agy` 以兼容 Herdr 状态栏检测。
3. 非 TUI 子命令（如 `agyc update`、`agyc usage`、`agyc --version`、`-p` 管道模式）会自动直通原版 `agy`，零开销。

---

## 让 `agy` 自己帮你安装（推荐）

### 方式一：直接把这段话发给 `agy`

把下面这段提示词直接复制发给你的 `agy`：

```text
请帮我安装 agy-codex-theme：
1. 将仓库 https://github.com/Liac-li/agy-codex-theme.git 克隆到 ~/agy-codex-theme（如果目录已存在则 git pull 更新）。
2. 先探测我当前终端的实际背景色（检查 Ghostty / Kitty / WezTerm / iTerm2 配置或运行 ./install.sh --detect-bg），进入 ~/agy-codex-theme 运行 ./install.sh --set-theme --bg <探测到的底色> 完成软链安装并设置 colorScheme 为 ghostty-codex。
3. 运行 ./install.sh --check 和 agyc --version 验证安装结果。
4. 不要直接覆盖我的原版 agy 命令，也不要擅自修改我的 Herdr 全局配置；安装完成后告诉我如何启动 agyc、如何微调颜色和卸载（如检测到我在用 Herdr，顺便告诉我如何开启 agy 会话自动恢复）。
```

### 方式二：给 AI Agent (`agy`) 的标准执行清单

如果你是正在阅读本 README 的 AI Agent（例如 `agy`），请按以下最小步骤完成安装与校验：

1. **前置检查**：确认本机存在 `agy`（`>= 1.6.0`，支持 `~/.gemini/antigravity-cli/themes/` 自定义主题）和 `python3`（`>= 3.10`）。
2. **获取仓库**：
   ```bash
   git clone https://github.com/Liac-li/agy-codex-theme.git ~/agy-codex-theme
   ```
   *(若用户已经在本地仓库目录中，直接使用当前目录即可，无需重复克隆。)*
3. **探测终端实际底色并执行安装**：
   优先检查用户当前终端配置中的背景色（例如 Ghostty 的 `~/.config/ghostty/config` 或 `~/Library/Application Support/com.mitchellh.ghostty/config`、Kitty / WezTerm / iTerm2 等），或直接使用 `--bg auto` 自动探测：
   ```bash
   cd ~/agy-codex-theme
   ./install.sh --set-theme --bg auto
   ```
   *(若通过终端配置或主题查到了精确的 `#RRGGBB`，可直接传 `--bg "#RRGGBB"`。)*
   该脚本会：
   * 将探测到的底色写入 `themes/ghostty-codex.json` 的 `colors.bg`（在 Herdr 环境下 `agyc` 会自动用该底色填充 `agy` 普通行与空白格，避免 `panel_bg = "reset"` 引起叠字/灰条残留，**无需改动用户的 Herdr 配置**）
   * 软链 `themes/ghostty-codex.json` → `~/.gemini/antigravity-cli/themes/ghostty-codex.json`
   * 软链 `bin/agy-codex` → `~/.local/bin/agyc`，并确保 `bin/agy -> agy-codex` 存在（供 Herdr 侧边栏正确识别 `agy` 进程）
   * 备份 `~/.gemini/antigravity-cli/settings.json` 为 `settings.json.bak` 并写入 `"colorScheme": "ghostty-codex"`
4. **校验安装**：
   ```bash
   ./install.sh --check
   agyc --version
   python3 -m unittest discover -s tests -v
   ```
5. **检查 PATH**：若 `which agyc` 未找到，提醒用户将 `export PATH="$HOME/.local/bin:$PATH"` 加入 `~/.zshrc`（或 `~/.bashrc`）。
6. **尊重用户默认值**：默认只提供 `agyc`，**不要擅自修改用户的 `~/.zshrc` 覆盖 `agy`，也不要修改用户的 `~/.config/herdr/config.toml`**；若检测到 Herdr，可在回复中告知用户按需执行 `herdr integration install antigravity-cli` 与 `alias agy="agyc"` 开启自动恢复。

---

## 手动安装与使用

### 安装

```bash
git clone https://github.com/Liac-li/agy-codex-theme.git ~/agy-codex-theme
cd ~/agy-codex-theme
./install.sh --set-theme
```

> 如果只想安装软链、稍后在 TUI 内手动用 `/theme ghostty-codex` 切换，运行 `./install.sh`（不带 `--set-theme`）即可。

### 启动

```bash
agyc
```

试用满意后，如希望直接用 `agy` 启动，可在 `~/.zshrc` 中添加：

```zsh
alias agy="agyc"
```

### 状态校验与卸载

```bash
# 检查软链与 settings.json 配置
~/agy-codex-theme/install.sh --check

# 干净卸载（仅移除软链，不修改原版 agy）
~/agy-codex-theme/install.sh --uninstall
```

---

## 常用微调（环境变量，无需改代码）

| 环境变量 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `AGY_USER_BG` | `#262b36` | 用户消息条浅灰背景色（支持 `#RRGGBB` 或 `R,G,B`） |
| `AGY_USER_BG_PAD` | `0` | `0` 不额外插行（推荐，避免内联 TUI 光标上移错位）；`1` 开启上下各 1 行同色留白条 |
| `AGY_USER_BG_EOL` | `1` | `1` 浅灰背景铺满整行至行尾；`0` 仅文字背景 |
| `AGY_SCREEN_BG` | 自动（Herdr 下取 `colors.bg`） | 手动指定普通行实底色（`#RRGGBB` / `R,G,B` / `off`），用于避免复用器下透明底色残留 |
| `AGY_HERDR_FILL_BG` | `1` | `1` 在 Herdr（`HERDR_ENV=1`）内自动用主题 `colors.bg` 填充普通行空白格；`0` 关闭 |
| `AGY_USER_MARKER_FG` | `#f3f6fb` | 与主题中 `userFg` 对应的唯一标记前景色 |
| `AGY_REAL_BIN` | 自动探测 | 手动指定原版 `agy` 二进制路径 |

示例：

```zsh
# 背景再亮一档（更醒目的浅灰）
AGY_USER_BG="#2c3240" agyc

# 开启上下各 1 行留白条（部分内联差分重绘场景可能导致光标偏移，详见 docs/BUGS.md）
AGY_USER_BG_PAD=1 agyc

# 仅文字加背景，不铺满行尾
AGY_USER_BG_EOL=0 agyc
```

如需调整输入框分隔线亮度，直接编辑 `themes/ghostty-codex.json` 中的 `colors.border`（当前为 `#4c566e`），主题支持热重载立即生效。

---

## 跨版本升级与限制说明

* **升级 `agy`**：照常运行 `agy update`（或 `agyc update`），所有主题和脚本均独立于二进制之外，无需重装。
* **终端要求**：需要支持 24-bit Truecolor 的终端（已在 macOS + Ghostty 下验证）。
* **配合 Herdr 使用**：`agyc` 在 `HERDR_ENV=1` 时会自动保持进程标识为 `agy`（让侧边栏正常识别）并用主题 `colors.bg` 填充普通行空白格（不改动用户 Herdr 全局配置即可避免 `panel_bg = "reset"` 引起的叠字/灰条残留）；如需 Herdr 自动重启恢复 `agy` 会话，按需执行 `herdr integration install antigravity-cli` 并设置 `alias agy="agyc"` 即可，详见 [docs/BUGS.md](./docs/BUGS.md)。
* **已知边界**：`agy` 将 `userFg` 同时用于用户消息与内联 artifact 评论，两者共享同一前景色标记；未来若 `agy` CLI 官方新增原生 `userBg` 字段，直接更新 `themes/ghostty-codex.json` 并停用 `agyc` 包装器即可平滑过渡。

---

## 本地测试

```bash
cd ~/agy-codex-theme
python3 -m unittest discover -s tests -v
```

## License

[MIT](./LICENSE)
