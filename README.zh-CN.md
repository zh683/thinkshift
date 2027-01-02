<p align="center">
  <a href="https://zh683.github.io/thinkshift/?lang=zh">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/banner-dark.svg" />
      <source media="(prefers-color-scheme: light)" srcset="./assets/banner-light.svg" />
      <img alt="ThinkShift · 自动分工与独立复核" src="./assets/banner-dark.svg" width="100%" />
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://zh683.github.io/thinkshift/?lang=zh#replay"><strong>交互回放</strong></a> ·
  <a href="https://zh683.github.io/thinkshift/?lang=zh#examples">示例</a> ·
  <a href="https://zh683.github.io/thinkshift/?lang=zh#install">安装</a> ·
  <a href="./CONTRIBUTING.md">参与贡献</a> ·
  <a href="./README.md">English</a>
</p>

# 让 Agent 低思考大胆发散，再请一位新鲜主审红笔只改错行

<p align="left">
  <a href="https://github.com/zh683/thinkshift/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/zh683/thinkshift/ci.yml?branch=main&amp;style=flat-square&amp;label=CI&amp;labelColor=121316&amp;color=18181b" /></a>
  <a href="https://github.com/zh683/thinkshift/releases/latest"><img alt="最新版本" src="https://img.shields.io/github/v/release/zh683/thinkshift?style=flat-square&amp;label=release&amp;labelColor=121316&amp;color=ff5a26" /></a>
  <a href="#3-只安装-skill"><img alt="支持 12 个主流 Agent" src="https://img.shields.io/badge/works_with-12_agents-18181b?style=flat-square&amp;labelColor=121316" /></a>
  <a href="https://zh683.github.io/thinkshift/?lang=zh"><img alt="交互回放" src="https://img.shields.io/badge/%E4%BA%A4%E4%BA%92%E5%9B%9E%E6%94%BE-live-18181b?style=flat-square&amp;labelColor=121316" /></a>
  <a href="./LICENSE"><img alt="许可证：MIT" src="https://img.shields.io/badge/license-MIT-fafafa?style=flat-square&amp;labelColor=121316" /></a>
  <a href="https://github.com/zh683"><img alt="Crafted by Zeno (@zh683)" src="https://img.shields.io/badge/by-Zeno_%28%40zh683%29-18181b?style=flat-square&amp;labelColor=121316" /></a>
</p>

> **为什么需要 ThinkShift：** 全员高思考不仅又贵又慢，还会把创意磨成四平八稳的模板（*多样性塌缩*）；同线程自查则会替自己圆谎，或者整篇重写把原本写得很好的段落改坏。**ThinkShift** 让 Agent **低思考大胆发散（`diverge`）**，再交给**零聊天记录的新鲜主审（`review`）**把关，最后**只对出错条目精准修补（`patch`）**。

> **安装前先看：** ThinkShift 运行在宿主 Agent 中——**支持 12 款主流编码 Agent**（Codex、Claude Code、Cursor、Antigravity、Gemini CLI、OpenCode、GitHub Copilot CLI、Windsurf、Kiro、Trae、Qwen Code、Kimi Code），需宿主允许原生子代理。消耗现有套餐额度（默认每任务最多 8 次子调用）；简单任务留在主模型直出。

<p align="center">
  <a href="https://zh683.github.io/thinkshift/?lang=zh#replay">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/compare-dark.svg" />
      <source media="(prefers-color-scheme: light)" srcset="./assets/compare-light.svg" />
      <img alt="不用 ThinkShift 与使用 ThinkShift 的实测对照：真实 5 次 Codex 调用只修错行 B，A 与 C 逐字保留" src="./assets/compare-dark.svg" width="100%" />
    </picture>
  </a>
</p>

### 四个张口就来的动词模式

| 动词 | 行为 |
| --- | --- |
| `diverge` | 先以 `low` 强度大胆发散多版创意/设计方案，再请全新 `high` 主审择优收敛。 |
| `review` | 跳过起草与改稿，直接派发零聊天记录的 `high` 独立主审，按条目 ID 列出具体问题。 |
| `patch` | 只针对被圈出的条目按规则精准返工，已通过条目逐字保留并重新独立复核。 |
| `auto` | 默认自适应模式：简单修改留在主模型直出，多交付/多约束任务再自动拆给原生子代理。 |

**ThinkShift** 是一款适用于编程、研究、写作和策划的 [Agent Skill](./.agents/skills/thinkshift/SKILL.md)。它在现有对话中运行，**无需另配模型 API Key**。在 Codex 启用自动分工后，简单修改由主模型直接完成。复杂任务可以交给多个原生子代理，按职责分配推理强度，最后由新的子代理独立复核。

[![ThinkShift 真实终端实机演示：thinkshift install --list 展示 12 款宿主支持，随后运行 thinkshift demo release-notes 展示隔离主审标出 lines[1] 并精准修补 1/3。](./assets/replay.gif)](https://zh683.github.io/thinkshift/?lang=zh#replay)

<p align="center">
  <a href="https://zh683.github.io/thinkshift/?lang=zh#replay"><strong>交互式四轮回放</strong></a> ·
  <a href="https://zh683.github.io/thinkshift/thinkshift-demo.mp4">观看高清实机录屏（MP4）</a> ·
  <sub>真实终端输出 · 确定性 mock 自检演示</sub>
</p>

**调用五次，只改一行。** 这次 [Codex 实测](./examples/native-review/)使用了一款虚构应用的更新公告。原稿说所有人都能离线使用，评审发现只有 Pro 用户享有该权限。修订代理只改了 B 这一句，搜索标题和导出说明都逐字保留。

[逐轮回放](https://zh683.github.io/thinkshift/?lang=zh#replay) · [查看五次调用的结果](./examples/native-review/record.json) · [对比三组模拟示例](https://zh683.github.io/thinkshift/?lang=zh#examples)

## 先试用 · v0.6.0——不改全局配置

按你愿意投入的程度选一步。下面三步都不会改你的用户级 Agent 指令。

### 1. 临时用一次，不安装

把下面这句话连同草稿和规则发给能读取 GitHub 的 Agent。若无法打开链接，可直接粘贴 [Skill 正文](./.agents/skills/thinkshift/SKILL.md)。

> 请读取 https://github.com/zh683/thinkshift/blob/main/.agents/skills/thinkshift/SKILL.md ，在当前对话里按它的流程核对草稿，只改不符合要求的条目，最后告诉我改了哪里。

**成功的样子：** Agent 报告检查了什么，只改不符合规则的条目，已通过的条目逐字保留；若只能自查，会明确说明。

### 2. 确定性演示——预设数据，无需 Key、不耗额度

装有 [uv](https://docs.astral.sh/uv/) 时运行内置的更新公告演示。它使用脚本化的模拟数据，不消耗模型额度，每次行为一致：

```sh
uvx --from git+https://github.com/zh683/thinkshift@v0.6.0 thinkshift demo release-notes
```

**成功的样子：** 评审标出“所有人都能离线使用”那一行，修订差异显示 `1/3 touched`（只改这一行，改为仅 Pro 可用），第二轮评审显示 `PASS`。输出中的成本和耗时是模拟值，不是真实模型用量。

### 3. 只安装 Skill

**一行自动探测安装（覆盖 12 款主流编码 Agent）**——自动扫描本机已安装的 Codex、Claude Code、Cursor、Antigravity、Gemini CLI、OpenCode、Copilot CLI、Windsurf、Kiro、Trae、Qwen Code、Kimi Code，不改动全局指令：

```sh
uvx --from git+https://github.com/zh683/thinkshift@v0.6.0 thinkshift install
```

可先用 `--dry-run` 预览、用 `--list` 查看 12 款宿主路径，或用 `--host codex --host claude` 定向安装。

**或下载压缩包** · [下载 v0.6.0 Skill 压缩包](https://github.com/zh683/thinkshift/releases/download/v0.6.0/thinkshift-skill-v0.6.0.zip)，解压后将整个 `thinkshift` 文件夹放进 [Agent 的技能目录](./integrations/codex/README.md)。直接使用无需 Python 或 uv。

**或按单个宿主安装**：

```sh
uvx --from git+https://github.com/zh683/thinkshift@v0.6.0 thinkshift setup codex --install
uvx --from git+https://github.com/zh683/thinkshift@v0.6.0 thinkshift setup claude --install
uvx --from git+https://github.com/zh683/thinkshift@v0.6.0 thinkshift setup cursor --install
uvx --from git+https://github.com/zh683/thinkshift@v0.6.0 thinkshift setup antigravity --install --skill-only
```

**成功的样子：** 命令输出 `Installed ThinkShift skill in <路径>`。然后**新开对话**，用一个包含多份交付物或多条互相影响规则的任务显式调用——Codex 输入 `$thinkshift`，Claude Code 输入 `/thinkshift`。简单修改由主模型直接完成、不启动子代理是正常现象，不代表没装上。原版 v0.3.0 和 v0.4.0 可重复执行安装命令升级，请先备份自定义修改。[安装位置与排查方法](./integrations/codex/README.md)

## 进阶：在 Codex 启用自动分工

确认 Skill 好用之后，可以让 Codex 自己判断何时分工。这一步**会**改用户级配置：它安装 Skill，并在 `$CODEX_HOME/AGENTS.md`（通常是 `~/.codex/AGENTS.md`，或当前生效的覆盖文件）中添加一段带标记、可移除的规则，你的其他指令不受影响。

```sh
uvx --from git+https://github.com/zh683/thinkshift@v0.6.0 thinkshift setup codex --install --auto
```

**验证是否生效**——下面这条状态命令只读取配置：

```sh
uvx --from git+https://github.com/zh683/thinkshift@v0.5.0 thinkshift setup codex --auto-status
```

成功时输出 `Automatic routing enabled in <路径>/AGENTS.md`。若输出 `disabled`，说明自动分工未开启，只能显式输入 `$thinkshift` 调用。

然后**新开对话**，不用输入 `$thinkshift`，像平常一样描述一个复杂任务：

> 给社区活动中心写场地预约首页标题、前台操作清单和边界验收表。只有会员能预约，每人每天累计最多两小时。断网只登记意向。纠正旧文案“断网也能锁定名额”，原样保留“请携带会员卡。”

简单任务不启动子代理是预期行为。要确认自动分工真的触发，用上面这种多份独立交付物加多条互相影响规则的任务，看主代理是否报告了子代理调用；若宿主禁止分工，它应明确标明是自查。

**关闭方法：** 把 `--install --auto` 换成 `--no-auto`，即可移除自动分工规则并保留 Skill。完全卸载时再删除已安装的 `thinkshift` Skill 文件夹（Codex 为 `~/.agents/skills/thinkshift`）。[配置范围、覆盖规则和限制](./integrations/codex/README.md#automatic-routing-in-codex)

## 还可以拿它检查什么？

| 任务 | 可以直接对 Agent 说 |
| --- | --- |
| 代码审查 | 核对界面和 API 是否都要求确认后才能删除记录，只报告问题。 |
| 迁移方案 | 找出缺少回滚说明的步骤，已确认的负责人和日期不要动。 |
| 调研报告 | 对照给定资料逐条核对结论，缺证据的标出来，不要编引用。 |
| 产品需求 | 每条需求都要有可验证的验收条件，只改含糊的条目。 |
| 短片分镜 | 检查每个镜头里是否都有黄铜灯，保留已确认的对白。 |

欢迎[分享使用案例](https://github.com/zh683/thinkshift/issues/new?template=share_example.yml)。附上提示词、一条规则和实际结果即可，提交前请先替换隐私信息。

## 工作原理

1. **判断是否分工。** 能独立交付的部分可以并行处理。即使只有一份交付物，多条规则互相影响时也可以单独安排复核。要求主代理独立完成即可跳过分工，要求只审不改则只返回问题清单。
2. **按任务分配推理强度。** 短标题可用 `low`，起草正文可用 `medium`，复核可用 `high`。Skill 会核对当前模型支持的档位，包括可用时的 `xhigh`、`max` 和 `ultra`。无法确认时沿用宿主默认值。仅凭请求档位无法推断实际费用。
3. **复核完整结果。** 新评审只看任务、资料、规则和合并稿。主代理核对每次修改的差异，逐字保留已通过的条目，再请另一位评审复查全文。

Skill 默认最多允许**两个子代理并发、共八次调用、两轮修订**。用户或宿主设定的更严限制优先。无法分工时会标明“自查”，评审共用上下文时也会说明。若任务明确要求独立复核而宿主无法提供，该项会保留为待核验。

<a id="研究基础为什么不全程高强度"></a>

[阅读分工规则](./.agents/skills/thinkshift/SKILL.md) · [用 Python 3.11+ 离线核对记录](./examples/native-review/#reproduce-or-inspect) · [阅读设计依据](./docs/research.md) · [更新日志](./CHANGELOG.md)


## 证据与当前状态

[Codex 实测记录](./examples/native-review/)和[自动分工测试](./examples/auto-routing/)是真实运行记录；自动分工那次宿主限制了文件读取，主代理仅依据用户级指令完成了分工。它们证明的是机制能跑通，不是已测得的节省：目前还没有对照验证能说明 ThinkShift 在成本或质量上优于全程低强度或全程高强度。仓库自带的 benchmark 是脚本化的模拟自检，不应作为结果引用（见下方模拟评测）。[证据索引](./docs/evidence.md)把真实运行记录、脚本演示与 mock benchmark 分开列明，并说明每层能证明什么、不能证明什么。

## 可选的 Python 和 MCP 工具

需要重复运行 YAML 流程、指定模型参数、记录用量或导出执行轨迹时，可以使用 Python 3.11+ 运行时。原生 Skill 可独立运行。

<details>
<summary>体验命令行演示与安装模型扩展</summary>

### 看看 Python 流程怎么运行

以下命令默认使用预设数据，展示局部修订过程和模拟用量。要核对自己的草稿，直接用上面的 Skill 即可。

```sh
uvx --from git+https://github.com/zh683/thinkshift@v0.5.0 thinkshift demo release-notes
uvx --from git+https://github.com/zh683/thinkshift@v0.5.0 thinkshift demo api-spec --async
uvx --from git+https://github.com/zh683/thinkshift@v0.5.0 thinkshift demo storyboard --async
```

<p align="center">
  <img alt="分镜模拟演示，展示复核与镜头修订过程" src="./assets/demo-terminal.gif" width="820" />
</p>

接真实云端或本地模型运行：

```bash
# Google Gemini（Interactions API thinking_level）
GEMINI_API_KEY=... uvx --from "thinkshift[gemini] @ git+https://github.com/zh683/thinkshift.git@v0.5.0" thinkshift demo release-notes --provider gemini --async

# DeepSeek（NONE/LOW/MED -> deepseek-flash，HIGH/MAX -> deepseek-v4-pro）
DEEPSEEK_API_KEY=... uvx --from "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git@v0.5.0" thinkshift demo release-notes --provider deepseek --async

# 本地 Ollama（零 API 成本：qwen3:8b -> deepseek-r1:14b）
uvx --from "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git@v0.5.0" thinkshift demo release-notes --provider ollama --async
```

或安装到你的 Python 项目：

```bash
pip install "thinkshift @ git+https://github.com/zh683/thinkshift.git@v0.5.0"             # 核心运行时 + CLI + MCP 服务器 + mock
pip install "thinkshift[gemini] @ git+https://github.com/zh683/thinkshift.git@v0.5.0"     # Google Gemini（google-genai）
pip install "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git@v0.5.0"     # OpenAI / DeepSeek / Ollama / OpenRouter
pip install "thinkshift[anthropic] @ git+https://github.com/zh683/thinkshift.git@v0.5.0"  # Anthropic Claude adaptive thinking + effort
```

</details>

<details>
<summary>配置 YAML 流程、重试和进度回调</summary>

- 按阶段设置 `none | low | medium | high | max`，用 `global_invariants` 将全局规则传给起草、评审和修订阶段。隔离评审请求不携带作者的对话历史。
- 使用 `await pipeline.arun(..., parallel_patches=True)` 并行执行独立分支，并行修订 `item_field` 中被驳回的条目。`escalate_to` 指定返工时可提升到的档位，`context_window` 提供相邻条目。
- 用 `RetryPolicy` 设置校验反馈、指数退避和异步超时，通过 `Pipeline(max_concurrency=...)` 限制并发调用。

交互式 `thinkshift demo` 与 `thinkshift run` 命令会显示实时状态，
包含当前波次、effort 档位与评审/返工轮次。重定向输出与 `--json-out`
运行不显示实时指示。Python 调用方也可向 `Pipeline.run` 或
`Pipeline.arun` 传入 `on_event=callback`。每个不可变的
`PipelineEvent` 只含阶段 ID 与 effort 档位、波次与轮次编号，
不含任务提示词或产物。回调在对应 provider 调用之前同步执行，
包括返工后重跑的下游阶段。回调抛出的异常会中断本次运行。

<a id="零-python-独立-yamlthinkshift-run"></a>

## 独立 YAML 配置（`thinkshift run`）

不用写 Pydantic 样板——直接在 YAML 里声明 `global_invariants` 与内联 `output_schema`（[`examples/short_film_storyboard/standalone.yaml`](./examples/short_film_storyboard/standalone.yaml)）：

```yaml
name: short-film-storyboard

global_invariants:
  - Setting stays strictly in a stormy blackout night harbor.
  - Protagonist Mina wears a drenched yellow raincoat and carries a dented brass lantern.

stages:
  - id: beat_sheet
    role: Story Architect
    effort: low
    mode: divergent            # preserves broad, non-cliché ideation
    prompt: "Break the premise into 4 tight dramatic beats."
    output_schema:
      title: str
      logline: str
      beats:
        type: list
        item: { beat_number: int, name: str, summary: str }

  - id: storyboard
    role: Cinematographer
    effort: medium
    depends_on: [beat_sheet]
    prompt: "Translate beats into a 6-shot shootable storyboard."
    item_field: shots          # enables surgical item-level rework
    escalate_to: [high, max]   # auto-upshift only rejected shots
    context_window: 1          # pass neighboring shots read-only
    output_schema:
      title: str
      shots:
        type: list
        item: { shot_number: int, framing: str, visual: str, wardrobe_props: str }

review:
  id: director_gate
  role: Lead Film Director
  target_stage: storyboard
  effort: high
  isolate_context: true
  max_reworks: 2
  min_score: 8.5
  checklist:
    - id: continuity
      description: "Props, wardrobe, lighting, and time-of-day stay consistent."
```

在任意目录运行内置示例（无需克隆）、你自己的 YAML 文件，或在 Python 里运行（`await pipeline.arun(...)` / `pipeline.run(...)`）：

```bash
thinkshift run --example storyboard --task "Harbor blackout rescue" --async
thinkshift run path/to/your-pipeline.yaml --task "Harbor blackout rescue" --async
```

</details>

<details>
<summary>集成 Codex CLI、Antigravity 和 MCP 服务</summary>

## 原生 Agent 集成（Codex CLI 与 Google Antigravity）

ThinkShift 与 **OpenAI Codex CLI** 和 **Google Antigravity** **双向**工作：

### 1. 用 Codex CLI 或 Antigravity Managed Agent 作 ThinkShift 后端
```bash
# 编排非交互式 `codex exec` 阶段（`--output-schema`、只读评审沙盒）
thinkshift demo release-notes --provider codex --async

# 编排 Google Antigravity Managed Agent（v1beta 上的 `antigravity-preview-09-2026`）
GEMINI_API_KEY=... thinkshift demo release-notes --provider antigravity --async
```

### 2. 原生 Skill 和可选 MCP 服务

默认的 [Skill](./.agents/skills/thinkshift/) 在当前 Agent 中运行。只有需要外部模型或 YAML 流水线时才需另配服务。[Antigravity 插件](./.agents/plugins/thinkshift/) 也包含这套流程。

  ```bash
  thinkshift setup codex --install
  thinkshift setup antigravity --install --skill-only               # 仅安装原生 Skill
  thinkshift setup antigravity --provider gemini --local --install  # 完整插件 + 本地 Python MCP 服务
  thinkshift setup codex --provider openai                          # codex mcp add + ~/.codex/config.toml
  ```
- 完整指南与即插即用配置：[`integrations/codex/`](./integrations/codex/) · [`integrations/antigravity/`](./integrations/antigravity/)

---

## MCP 评审门服务器（Claude Code / Cursor / Codex / Antigravity）

ThinkShift 内置 stdio MCP 服务器（`thinkshift mcp`），暴露三个工具：
- `isolated_lead_review` — 零作者聊天历史的黑盒主模型评审
- `run_yaml_pipeline` — 以内联 YAML 文本端到端执行独立 YAML 流水线
- `list_effort_tiers` — 查看跨 provider 强度映射

MCP 服务器默认使用真实 provider（`--provider gemini`），评审门不会用脚本化的 mock 裁决悄悄放行；`--provider mock` 仅供本地演示，其裁决会标 `"mock": true` 并附警告。`run_yaml_pipeline` 只接受内联 YAML——本地文件路径会被拒绝，除非服务器运营者设置 `THINKSHIFT_MCP_YAML_ROOT` 为包含流水线文件的白名单目录。

加入你的 MCP 配置（例如 Claude Code / Cursor）：

```json
{
  "mcpServers": {
    "thinkshift": {
      "command": "uvx",
      "args": [
        "--from",
        "thinkshift[gemini] @ git+https://github.com/zh683/thinkshift.git@v0.5.0",
        "thinkshift",
        "mcp",
        "--provider",
        "gemini"
      ]
    }
  }
}
```

</details>

<details>
<summary>对照各模型的推理强度设置</summary>

下表列出 Python 运行时的预设。原生子代理使用当前宿主和模型提供的选项。

## 跨 Provider 强度映射

| ThinkShift `Effort` | Gemini 模型（`thinking_level`） | Antigravity Agent（`agent_config.model`） | Codex CLI 模型（`model_reasoning_effort`） | OpenAI 模型（`reasoning_effort`） | Anthropic 模型（`thinking` / `output_config.effort`） | DeepSeek 模型（thinking / `reasoning_effort`）/ Ollama |
| --- | --- | --- | --- | --- | --- | --- |
| `none` | `gemini-3.5-flash-lite`（`minimal`） | `gemini-3.5-flash-lite` | `gpt-6.1-terra`（`none`） | `gpt-6.1-terra`（`none`） | `claude-haiku-5-5`（`disabled` / `low`） | `deepseek-flash`（`disabled`）/ `qwen3:8b` |
| `low` | `gemini-helium`（`low`） | `gemini-3.5-flash-lite` | `gpt-6.1-terra`（`low`） | `gpt-6.1-terra`（`low`） | `claude-haiku-5-5`（`adaptive` / `low`） | `deepseek-flash`（`low`）/ `qwen3:8b` |
| `medium` | `gemini-helium`（`medium`） | `gemini-4-hydrogen` | `gpt-6.1-terra`（`medium`） | `gpt-6.1-terra`（`medium`） | `claude-sonnet-5-6`（`adaptive` / `medium`） | `deepseek-flash`（`high`）/ `qwen3:8b` |
| `high` | `gemini-4-neon`（`high`） | `gemini-4-neon` | `gpt-6.2-sol`（`high`） | `gpt-6.2-sol`（`high`） | `claude-sonnet-5-6`（`adaptive` / `high`） | `deepseek-v4-pro`（`high`）/ `deepseek-r1:14b` |
| `max` | `gemini-4-carbon`（`high`，已钳制） | `gemini-4-carbon` | `gpt-6.2-sol`（`xhigh`） | `gpt-6.2-sol`（`xhigh`） | `claude-opus-5-6`（`adaptive` / `max`） | `deepseek-v4-pro`（`max`）/ `deepseek-r1:14b` |

注：`gemini-4-carbon` 只支持 `low`/`medium`/`high`，MAX 把 `xhigh` 钳制为 `high`，避免 HTTP 400（按模型钳制，用户 override 同样生效）。`gpt-6.2-sol` 拒绝 `reasoning_effort=none`，所以 `none`/`low`/`medium` 用接受显式 `none` 的 `gpt-6.1-terra`（省略该参数会默认 `medium`）。DeepSeek thinking 只有 `low`/`high`/`max` 三档，`medium` 在 `deepseek-flash` 上发 `high`，`high` 升级模型到 `deepseek-v4-pro`。

所有 provider 都接受单个模型覆盖（`--model ...`）或按强度路由映射（`model_by_effort={...}`）。

</details>

<details>
<summary>命令行速查与模拟评测</summary>

## CLI 参考与示例 Benchmark

```bash
thinkshift list                                                       # 查看演示与跨 provider 强度映射
thinkshift list --json                                                # JSON 格式的演示与强度映射
thinkshift install --list --json                                      # JSON 格式的宿主检测（不安装）
thinkshift demo release-notes --async                                 # 查看模拟审查和局部修订
thinkshift run --example release-notes --task "..." --async              # 运行内置 YAML 示例（无需克隆）
thinkshift run pipeline.yaml --task "..." --async --html-out out.html # 运行自己的独立 YAML 并导出 HTML 报告
thinkshift bench storyboard --md-out bench.md                         # 对比 all-low / all-high / thinkshift
thinkshift mcp --provider gemini                                      # 启动 stdio MCP 评审门服务器
thinkshift setup codex                                                # 打印可复制的 MCP + Skill 配置片段
```

### 示例 Benchmark 输出（`thinkshift bench storyboard`）

> ⚠️ **下表仅供模拟自检。** 下表由内置的确定性零 key `MockProvider` 生成，仅用于端到端验证 harness 与遥测管道。分数、延迟与成本（包括 `-40%` 这个数字）都来自脚本化的 mock 行为——**不**衡量真实模型质量或真实节省，不应作为 benchmark 结果引用。加 `--provider gemini|openai|anthropic|deepseek|ollama` 可测真实模型，或[提议一个真实世界 benchmark 工作负载](https://github.com/zh683/thinkshift/issues/new?template=benchmark_workload.yml)。多模型真实世界 benchmark 包已在路线图上。

| 策略 | QA 门 | 分数 | 阻断项 | 返工 | Tokens（思考） | 延迟 | 成本 | 相对 All-High |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| all-low | FAIL | 5.0/10 | 3 | 0 | 5,760 (780) | 4.7s | $0.0038 | -98% |
| all-high | PASS | 9.0/10 | 0 | 0 | 27,540 (13,800) | 29.4s | $0.2095 | baseline |
| **thinkshift** | PASS | **9.4/10** | **0** | **1** | **27,053 (8,997)** | **24.2s** | **$0.1254** | **-40%** |

</details>

## 翻车拦截墙与真实运行记录

你的 Agent 曾在哪一步悄悄翻车、直到换一个新鲜主审才一眼抓包？欢迎查看 [真实实测与投稿规范](./benchmarks/real-runs/README.md)，或直接 [提交脱敏后的真实拦截案例](https://github.com/zh683/thinkshift/issues/new?template=share_example.yml)（支持中英文）。

## 开发

阅读[贡献指南](./CONTRIBUTING.md)，或[提交一个评测任务](https://github.com/zh683/thinkshift/issues/new?template=benchmark_workload.yml)。

```bash
uv sync --extra dev
uv run ruff check src tests examples
uv run mypy src
uv run pytest
```

<details>
<summary>路线图与版本记录</summary>

## 路线图

- [x] 异步并行 DAG 波次与并发外科式条目修补（`v0.2.0`）
- [x] 跨阶段、评审与局部返工的全局不变量锚点（`v0.2.0`）
- [x] 内联 YAML schema（`thinkshift run`）与本地 Ollama / DeepSeek preset（`v0.2.0`）
- [x] 暴露隔离主审门的 stdio MCP 服务器（`v0.2.0`）
- [x] 原生 Codex CLI 与 Google Antigravity 适配器及 `thinkshift setup`（`v0.2.1`）
- [x] 阶段认知模式（`divergent | balanced | convergent`）、9 篇论文研究基础与中英双语文档（`v0.2.2`）
- [x] 免 Key Antigravity 自动发现工作区插件（`--skill-only` / `--local --install`）、安全加固 MCP 评审门与 `RetryPolicy` / 并发弹性层（`v0.2.2`）
- [x] 通用 Agent Skill、产品公告示例和流水线实时进度（`v0.3.0`）
- [x] 原生子代理按任务分配思考强度、隔离复核、定向返工及本地回执校验（`v0.4.0`）
- [x] Codex 自动分工、按当前模型能力分配推理强度（`v0.5.0`）
- [x] 12 款主流编码 Agent 自动探测安装（`thinkshift install`）、四大动词模式（`diverge`/`review`/`patch`/`auto`）、实测并排对照图与 Zeno 手绘视觉统一（`v0.6.0`）
- [ ] 发布多模型真实世界 benchmark 包（Gemini / OpenAI / Anthropic / DeepSeek / Ollama）
- [ ] 跨 prompt/模型版本的 trace 回放与回归 diff

</details>

## 许可证

MIT — 见 [LICENSE](./LICENSE)。
