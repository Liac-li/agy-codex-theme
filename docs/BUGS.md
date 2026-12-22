# Bug 记录与排查笔记（Ghostty / Herdr / agy-codex）

本文记录在 **macOS + Ghostty + Herdr + Antigravity CLI (`agy`)** 组合下遇到的渲染与集成问题、根因分析以及对应的修复/规避方案。

---

## BUG-001：Herdr + Ghostty 下切窗口 / 滚动后出现大面积叠字与尾部灰底残留

- **环境**：macOS + Ghostty 1.4.0 + Herdr 0.9.5 + `agyc`
- **现象**：
  - 切换窗口或 pane 刷新后，屏幕上半区出现新旧两帧叠字（例如 `原因` + `态栏识别不到的原因...`、`生效方式` + `我也可以顺手...`、行首多出 `─` / `CL` / `>`）；
  - 非用户消息行（例如 `● Edited 1 file (test_filter.py)`）文字右侧空白区域残留一整条 `#262b36` 浅灰底色；
  - 滚动几行或强制全屏重绘后立刻恢复正常。
- **定位与根因**：
  - 通过 `herdr pane read <pane_id> --source recent --format ansi` 检查 Herdr 内部虚拟终端缓冲，确认上述行在 Herdr 内部状态里是干净的（没有叠字、也没有残留 `#262b36` 背景）。
  - 根因在 `~/.config/herdr/config.toml` 配置了 `panel_bg = "reset"`（透明底色）：当空白单元格为 `(' ', bg = Reset)` 时，恰好等同于差分渲染引擎的默认空单元格；在切窗口 / `redraw_on_focus_gained` / 局部重绘周期中，Herdr 的外层差分渲染会跳过这些 `bg = Reset` 的空白格，导致空白格“透明”，把上一帧留在 Ghostty 表面上的旧文字和旧 `#262b36` 背景透了出来。
- **解决方案**：
  1. **内置 `agy` 侧自愈（推荐，无需修改用户 Herdr 配置）**：
     - `bin/agy-codex` 在检测到 `HERDR_ENV=1` 时默认自动开启普通行实底色填充（`AGY_HERDR_FILL_BG=1`，读取 `themes/ghostty-codex.json` 的 `colors.bg`，或用 `AGY_SCREEN_BG` 覆盖），在保留行内代码背景（如 `48;5;236`）、跳过局部光标定位帧与 alt-screen 的前提下，将 `agy` 内部普通行与空白格显式填充为终端底色而非 `Reset`，使 Herdr 差分引擎每次都完整覆盖旧格。
     - 安装时可通过 `./install.sh --set-theme --bg auto`（或由负责安装的 `agy` 读取用户终端配置并传入 `--bg "#RRGGBB"`）自动对齐终端底色。
  2. **可选的 Herdr 全局配置规避（若非 `agy` 的其他 shell pane 也有叠字）**：
     - 在 `~/.config/herdr/config.toml` 的 `[theme.custom]` 中，将 `panel_bg` / `sidebar_bg` 从 `"reset"` 改为与 Ghostty 一致的实底色（例如 `#161922`），并运行 `herdr server reload-config` 热重载生效。

---

## BUG-002：宽松 `userFg` 匹配误伤动态行（如 `@文件` 加载行）导致内联 TUI 错位

- **环境**：`bin/agy-codex` 初始版本
- **现象**：
  - 发送带 `@文件` 引用的消息（如 `> @~/Downloads/tokenizer.json ...`）时，上方横线被截断成半截、动态加载行 `⡇ [tokenizer.json] ...` 被刷上灰底且未擦除、下一行横线右侧残留半截灰底，底部光标偏移停在 `esc` 的 `c` 上。
- **根因**：
  - `agy`（Bubbletea）提交已发送的 `> ...` 历史消息时在动态区上方输出到 scrollback，对 `> ...` 加留白行不会破坏动态区计数；但 `_is_user_message_line()` 之前仅检测颜色是否为 `userFg`（`#f3f6fb`），没有要求以 `> ` 开头、也没有跳过带列定位（`CHA`/`CUF`/`CUP`）的局部差分重绘，导致动态区内部同样使用 `userFg` 的状态行（如 `[tokenizer.json] ...`）被误判并额外插入留白行，破坏了动态区行数计数。
- **修复**：
  - 在 `bin/agy-codex` 中收紧匹配：用户消息块必须由 `> ` 开头（只允许紧随其后的连续多行作为同一块续行），且跳过前导含光标定位序列（`H` / `f` / `G` / `C` / `d`）的局部差分更新；在安全前提下继续默认保留上下留白条（`AGY_USER_BG_PAD=1`）。
  - 在 `tests/test_filter.py` 补充了忽略非 `> ` 动态行及忽略光标列定位帧的单元测试。

---

## BUG-004：PTY 分片截断多字节 UTF-8 / OSC 序列时，插入 `screen_bg` 导致出现 `` 乱码尾巴

- **环境**：开启 `HERDR_ENV=1` 自动实底色填充（`screen_bg`）后的 `bin/agy-codex`
- **现象**：
  - 长文本行尾或整行横线中间偶发出现两个替换符 ``（例如 `）。` 变成 `）`，横线 `─` 变成 `` 并导致多出 1 列自动折行）。
- **根因**：
  - `os.read(master_fd, 65536)` 可能把 3 字节 UTF-8 字符（如 `。` `\xe3\x80\x82`、`─` `\xe2\x94\x80`）或 OSC 8 超链接（`\x1b]...`）劈在两次读取之间；旧逻辑直接吐出未完整尾部，下一帧开头又插入 `\x1b[48;2;...m`，将单个字符拆成两段非法 UTF-8 字节。
- **修复**：
  - 在 `bin/agy-codex` 新增 `trailing_incomplete_utf8_len()` 与 `trailing_incomplete_esc_len()`，将尾部未完整的多字节 UTF-8 与未闭合的 CSI/OSC 序列暂存至 `self.partial` 拼接完整后再输出，并用 `self.in_mid_line` 保证绝不在已输出半截的行中插入 `prime_bg`。
  - 在 `tests/test_filter.py` 补充了 UTF-8 分片（中文句号与横线）及 OSC 8 超链接分片的回归测试。

---

## BUG-005：普通行凭空追加 `\x1b[K` 导致 action 列表与思考流光局部刷新被擦断

- **环境**：开启 `screen_bg` 填充后，`bin/agy-codex` 在非用户行末尾主动追加 `\x1b[K` 的版本
- **现象**：
  - `agy` 刷新 action 圆点（`●`）或思考流光动画（如 `Memory bandwi`、`⠟  Ru`）时，更新点右侧的文字与底部输入框横线被整段擦空。
- **根因**：
  - `agy` 的流光动画与 action 状态点采用**局部差分覆盖**（常在 `\x1b[0m` 后接光标定位，故意不发 `\x1b[K`）；外部 PTY 代理在普通行末尾凭空追加 `\x1b[K` 会把光标右侧原有内容全部抹掉。
- **修复**：
  - 移除普通行末尾额外追加的 `\x1b[K` 与 `\x1b[0m`：仅在 `agy` 自身发出的 `\x1b[0m` / `\x1b[49m` 后补 `screen_bg`，在 `agy` 自身发出的 `\x1b[...K` / `\x1b[...J` 前挂 `screen_bg`（并在 `run_pty` 启动、用户消息块结束及退出 alt-screen 时维持 `screen_bg`）。
  - 在 `tests/test_filter.py` 补充了流光局部刷新（`bandwi`）、action 圆点（`●`）及空换行绝不凭空注入 `\x1b[K` 的回归测试。

---

## BUG-006：大段多行粘贴（含空行或超过 1KB）在 macOS PTY 分片处灰底中断

- **环境**：macOS PTY（单次内核读缓冲 ~1024 字节）下粘贴数十行代码 / `py-spy` 多线程堆栈
- **现象**：
  - 大段用户输入的前若干行有浅灰底，到了约 1KB 处提前插入底栏，紧接着的后续帧（哪怕中间没有空行）以及顶格行（如 `Thread 181543`）全部失去浅灰背景。
- **根因**：
  1. 之前每次 `feed()` 结束都强制闭合用户块，且 chunk 末尾落在下一行前缀（`userFg` 标记未到齐）时会吐出残片并置 `in_mid_line = True`，直接清空跨 chunk 续行状态；
  2. 多行用户输入中的顶格行（无前导 2 空格）与内部空行跨越 chunk 边界时也被打断。
- **修复**：
  - 将 `in_user_block`、`last_user_eol`、`pending_blanks` 提升为 `AnsiUserBlockFilter` 的跨 chunk 流级状态；在用户块内时，`tail` 始终暂存 `self.partial` 绝不触发 `mid_line`，遇到真正的非用户行或 25ms 空闲 `flush()` 再统一闭合唯一的下留白条。
  - 在 `run_pty()` 中新增 `read_pty_burst()`（1.5ms 微窗口合并连续就绪的 1KB PTY 内核包）。
  - 在 `tests/test_filter.py` 补充了 60+ 行多线程 `py-spy` 堆栈在 `13/64/257/1024` 字节切分下保持完整单一灰底块的回归测试。

---

## BUG-007：最新一条用户消息偶发未触发浅灰背景条

- **环境**：`bin/agy-codex` 增加 `in_mid_line` 与 `CURSOR_POS_RE` 保护后
- **现象**：
  - 偶发某条最新发送的用户消息（如 `> OK，  如何做探针？`）保持粗体白字 `userFg`，但没有铺上 `#262b36` 浅灰背景与上下留白条。
- **根因**：
  1. 底部状态栏（`« ? for shortcuts ...`）不以 `\n` 结尾，作为 `tail` 输出后会置 `in_mid_line = True`；若下一帧恰好以 `\x1b[4A\x1b[2K\r> ...` 作为 chunk 首行，旧逻辑直接按 `mid_line = True` 跳过；
  2. 旧 `CURSOR_POS_RE` 对整行任意位置的 `H/f/G/C/d` 一刀切拒绝，把合法的第 1 列定位（`\x1b[1G`、`\x1b[row;1H`）以及消息正文内的多空格光标前移（`\x1b[2C`）也误拒了；
  3. 当 chunk 在 `\x1b[2K\r` 与未完整的 `userFg` SGR 之间切分时，纯控制序列 `emit_tail` 误置了 `in_mid_line = True`。
- **修复**：
  - 新增 `lead_column_state()` 精确区分第 1 列定位与第 2+ 列局部差分定位；前导序列回到第 1 列时自动清除 `mid_line`，且 `emit_tail` 仅在含可见文字时才置 `in_mid_line = True`。
  - 在 `_paint_user_line()` 内将用户消息正文里的 `\x1b[NC` 展开为带浅灰背景的空格，避免灰条中间留黑洞。
  - 在 `tests/test_filter.py` 补充了无换行 footer 后首行消息、`\x1b[12;1H` / `\x1b[1G`、正文 `\x1b[2C` 及 SGR 切分的回归测试。

---

## BUG-003：Herdr 侧边栏无法识别 `agyc` 进程导致状态栏不显示 `agy`

- **环境**：Herdr 0.9.5 + `alias agy="agyc"` + `herdr integration install antigravity-cli`
- **现象**：
  - 安装 `antigravity-cli` 集成并设置 `alias agy="agyc"` 后，Herdr 重启能自动恢复 `agyc --conversation <id>`，但左侧 `agents` 状态栏为空，执行 `herdr agent explain <pane_id>` 返回 `agent_not_found`。
- **根因**：
  - Herdr 的 `antigravity-cli` hook 仅负责上报 `conversationId`（用于重启恢复），不负责声明活跃 agent；左侧状态栏依赖前台进程检测（`herdr pane process-info`）。
  - 通过 `agyc` 启动时，Herdr 看到的 pane 前台进程为 `Python /Users/.../.local/bin/agyc ...`（`argv0 = Python`、脚本 basename 为 `agyc`），而 Herdr 只识别 `agy` / `antigravity` / `antigravity-cli`。
- **修复**：
  - 在 `bin/agy-codex` 新增 `ensure_agent_process_identity()` 并增加软链 `bin/agy -> agy-codex`：进入交互式 TUI 前原地 `os.execve` 自身，将 `argv[0]` 设为 `agy`、脚本路径设为 `bin/agy`（非 TUI 子命令仍直接直通原版 `agy`）。
  - 实测 `herdr agent explain <pane_id>` 已正确识别为 `agent: agy` 并加载 `agy.toml` 状态检测规则。
