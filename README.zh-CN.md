<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/banner-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/banner-light.svg" />
    <img alt="ThinkShift — 按 agent 阶段切换思考强度，只在主审拒绝时才升级。" src="./assets/banner-dark.svg" width="100%" />
  </picture>
</p>

<p align="center">
  <a href="https://github.com/zh683/thinkshift/actions/workflows/ci.yml">
    <img alt="CI" src="https://github.com/zh683/thinkshift/actions/workflows/ci.yml/badge.svg" />
  </a>
  <a href="https://github.com/zh683/thinkshift/releases/latest">
    <img alt="Latest Release" src="https://img.shields.io/github/v/release/zh683/thinkshift?style=flat-square&amp;color=18181b&amp;labelColor=27272a" />
  </a>
  <a href="https://zh683.github.io/thinkshift">
    <img alt="Live Demo" src="https://img.shields.io/badge/Interactive_Demo-Live-18181b?style=flat-square" />
  </a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-18181b?style=flat-square&amp;logo=python&amp;logoColor=fafafa" />
  <img alt="Pydantic v2" src="https://img.shields.io/badge/Pydantic-v2-18181b?style=flat-square&amp;logo=pydantic&amp;logoColor=fafafa" />
  <img alt="mypy strict" src="https://img.shields.io/badge/mypy-strict-18181b?style=flat-square" />
  <img alt="License MIT" src="https://img.shields.io/badge/License-MIT-fafafa?style=flat-square&amp;labelColor=18181b" />
</p>

<p align="center"><a href="./README.md">English</a> · <a href="./README.zh-CN.md">简体中文</a></p>

**ThinkShift** 是一个轻量 Python 运行时、CLI 和 MCP 评审门服务器，用于**双过程、分级思考强度的多 agent 编排**——核心依赖只有 3 个（`pydantic`、`pyyaml`、`rich`）。

**低强度发散，高强度收敛（Diverge Low, Converge High）。** 每个阶段都跑最高推理强度，不只是浪费钱和延迟——近期研究表明，它还会把创意多样性压塌成僵硬的“推理单一文化”（reasoning monoculture），并触发 agent 过度思考。ThinkShift 让创意与构思阶段跑**低/中强度（`mode: divergent`）**，保留大胆、非套路的探索；产出经**上下文隔离的高强度主审（Lead Reviewer）**把关，强制执行 **`global_invariants`（全局不变量）**，只对被拒绝的条目**并行外科式修补并升级强度**——好的创意部分原样保留。

👉 **[在线交互 Trace 与 Diff 演示（零安装）](https://zh683.github.io/thinkshift)** · **[研究基础（8 篇论文）](./docs/research.md)**

---

## 10 秒上手（无需 API Key）

通过 [`uvx`](https://docs.astral.sh/uv/) 直接从 GitHub 运行——不用克隆，不用 API key：

```bash
# 1. 观看旗舰短片分镜流水线（LOW -> MED -> HIGH 隔离评审 -> 并行 MED->HIGH 修补）
uvx --from git+https://github.com/zh683/thinkshift thinkshift demo storyboard --async

# 2. 运行内置的独立 YAML 示例（零 Python 代码，无需克隆仓库）
uvx --from git+https://github.com/zh683/thinkshift thinkshift run --example storyboard --task "Harbor blackout rescue" --async

# 3. 在同一隔离评审下对比 all-low / all-high / thinkshift
uvx --from git+https://github.com/zh683/thinkshift thinkshift bench storyboard
```

<p align="center">
  <img alt="ThinkShift CLI 演示：分级强度瀑布、隔离主审阻断项、并行 MED->HIGH 升级与外科式镜头修补 diff" src="./assets/demo-terminal.gif" width="820" />
</p>

接真实云端或本地模型运行：

```bash
# Google Gemini（Interactions API thinking_level）
GEMINI_API_KEY=... uvx --from "thinkshift[gemini] @ git+https://github.com/zh683/thinkshift.git" thinkshift demo storyboard --provider gemini --async

# DeepSeek（NONE/LOW/MED -> deepseek-flash，HIGH/MAX -> deepseek-v4-pro）
DEEPSEEK_API_KEY=... uvx --from "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git" thinkshift demo storyboard --provider deepseek --async

# 本地 Ollama（零 API 成本：qwen3:8b -> deepseek-r1:14b）
uvx --from "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git" thinkshift demo storyboard --provider ollama --async
```

或安装到你的 Python 项目：

```bash
pip install "thinkshift @ git+https://github.com/zh683/thinkshift.git"             # 核心运行时 + CLI + MCP 服务器 + mock
pip install "thinkshift[gemini] @ git+https://github.com/zh683/thinkshift.git"     # Google Gemini（google-genai）
pip install "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git"     # OpenAI / DeepSeek / Ollama / OpenRouter
pip install "thinkshift[anthropic] @ git+https://github.com/zh683/thinkshift.git"  # Anthropic Claude adaptive thinking + effort
```

---

## 为什么用 ThinkShift？（创意更好，成本更低）

| 模式 | 创意发散与设计 | 连续性 / QA | 成本与延迟 | 失效方式 |
| --- | --- | --- | --- | --- |
| **全程高推理** | **低** — 以正确为导向的推理把概率质量压向安全套路（*多样性塌缩*） | 高，但仍漏跨阶段问题 | 每一步都贵且慢 | 简单构思也过度思考；全量重跑抹掉好的创意 |
| **全程低强度 / 快模型** | **高** — 语义熵更宽、设计跳跃更大胆 | 多步约束下低 | 便宜且快 | 静默漂移与连续性断裂在下游累积 |
| **同线程自审** | 中 | 不可靠 | 中 | 上下文连贯性偏差——作者为自己的错误辩护 |
| **ThinkShift（低发散、高收敛）** | **高 — 保留发散跳跃（`LOW`、`mode: divergent`）与未动条目** | **严格的隔离主模型 QA + 全局不变量** | **相对全程高强度降低成本与墙钟延迟** | **只外科式修补失败条目（`shots[2]`、`shots[4]`），并行升级强度** |

---

## 研究基础：为什么不全程高强度？

ThinkShift 的架构建立在近期关于推理模型、创意与自纠错的实证与理论发现之上（完整拆解见 [`docs/research.md`](./docs/research.md)）：

| 发现 | 已核实论文 | 对 ThinkShift 的启示 |
| --- | --- | --- |
| **以正确为导向的推理导致多样性塌缩** | Luyten & van der Schaar（Cambridge, 2026），[*The Reasoning-Creativity Trade-off*](https://arxiv.org/abs/2601.00747)（`arXiv:2601.00747`） | 证明了 *Diversity Decay Theorem*：RL/推理循环把语义熵压成 **“推理单一文化”**。构思阶段保持 `LOW` 强度（`mode: divergent`）。 |
| **推理收窄多路径探索（`Pass@k`）** | Dang, Baek, Kolter & Raghunathan（CMU, 2025），[*Assessing Diversity Collapse in Reasoning*](https://arxiv.org/abs/2501.12948) · [*When Reasoning Narrows the Move*](https://arxiv.org/abs/2607.19523) | 高推理后训练提升单路径收敛，同时压塌其他创意轨迹。 |
| **发散与收敛解耦，创意提升约 1.6×** | Nguyen & Singla（MPI-SWS, 2025），[*CreativeDC*](https://arxiv.org/abs/2512.23601)（`arXiv:2512.23601`） | 把开放式发散起草与严格收敛验证分开，产出**约 1.6× 更多**有区分度、高效用的创意结果。 |
| **过度思考损害 agent 任务（约 3× 瘫痪）** | Cuadron, Li, Gonzalez et al.（UC Berkeley / ETH / CMU, 2025），[*The Danger of Overthinking*](https://arxiv.org/abs/2502.08235) · Chen et al.（ICML 2025），[*Do NOT Think That Much for 2+3=?*](https://arxiv.org/abs/2412.21187) | 抑制 agent 工作流中的不必要推理，任务表现提升**约 30%**，算力降低 **43%**。 |
| **无外部验证时同线程自纠错失效** | Huang et al.（DeepMind, ICLR 2024），[*LLMs Cannot Self-Correct Reasoning Yet*](https://arxiv.org/abs/2310.01798) · Kamoi et al.（TACL 2024），[*Critical Survey*](https://arxiv.org/abs/2406.01297) | 支撑 ThinkShift 的**零泄漏上下文隔离主审**，并以显式 `ChecklistRule` 与 `global_invariants` 为据。 |

---

## 工作原理

```mermaid
flowchart LR
    S1["1. 节拍表<br/>effort: LOW"] --> S2["2. 剧本<br/>effort: MEDIUM"]
    S2 --> S3["3. 分镜（6 镜头）<br/>effort: MEDIUM"]
    S3 -->|"契约 + 全局不变量 + JSON<br/>（零作者聊天历史）"| R["4. 主审<br/>effort: HIGH（隔离）"]
    R -->|"APPROVED"| DONE["已验证产物<br/>+ 成本/节省瀑布"]
    R -->|"REJECT shots[2], shots[4]"| P["5. 并行外科式修补<br/>⚡ 升级：MED → HIGH"]
    P -->|"合并 2/6 镜头"| R
```

1. **跨 provider 统一思考强度** — 一次声明 `none | low | medium | high | max`，通用于 Gemini、OpenAI、Anthropic、DeepSeek、Ollama 与 OpenRouter。
2. **零泄漏主审门 + 全局不变量** — `ProviderRequest` 在结构上**不携带**作者与评审之间的聊天历史。可选的 `global_invariants` 贯穿每个阶段、评审与局部修补，修第 `k` 项不会破坏全局规则。
3. **异步 DAG 波次 + 并行外科式条目返工** — `await pipeline.arun(..., parallel_patches=True)` 并发运行独立 DAG 分支，并把被拒的 `item_field` 条目按下一升级档（`escalate_to: [high, max]`）并行分发，未动条目逐字保留。
4. **零 Python 独立 YAML 与 stdio MCP 服务器** — 直接在 YAML 里声明内联 schema（`thinkshift run pipeline.yaml --task "..."`），或把 ThinkShift 作为隔离 MCP 评审门接进 Claude Code / Cursor / Codex（`thinkshift mcp`）。

---

## 零 Python 独立 YAML（`thinkshift run`）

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

---

## 原生 Agent 集成（Codex CLI 与 Google Antigravity）

ThinkShift 与 **OpenAI Codex CLI** 和 **Google Antigravity** **双向**工作：

### 1. 用 Codex CLI 或 Antigravity Managed Agent 作 ThinkShift 后端
```bash
# 编排非交互式 `codex exec` 阶段（`--output-schema`、只读评审沙盒）
thinkshift demo storyboard --provider codex --async

# 编排 Google Antigravity Managed Agent（v1beta 上的 `antigravity-preview-09-2026`）
GEMINI_API_KEY=... thinkshift demo storyboard --provider antigravity --async
```

### 2. 把 ThinkShift 接进 Codex CLI 与 Antigravity（Skill + MCP 评审门）
- **可移植 Skill**：[`.agents/skills/thinkshift/SKILL.md`](./.agents/skills/thinkshift/SKILL.md)（Antigravity 工作区自动发现；可安装到 `~/.codex/skills/thinkshift/SKILL.md` 供 Codex 使用）。
- **一条命令生成配置**：
  ```bash
  thinkshift setup codex --provider openai        # codex mcp add + ~/.codex/config.toml
  thinkshift setup antigravity --provider gemini  # ~/.gemini/config/mcp_config.json
  ```
- 完整指南与即插即用配置：[`integrations/codex/`](./integrations/codex/) · [`integrations/antigravity/`](./integrations/antigravity/)

---

## MCP 评审门服务器（Claude Code / Cursor / Codex / Antigravity）

ThinkShift 内置零依赖 stdio MCP 服务器（`thinkshift mcp`），暴露三个工具：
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
        "thinkshift[gemini] @ git+https://github.com/zh683/thinkshift.git",
        "thinkshift",
        "mcp",
        "--provider",
        "gemini"
      ]
    }
  }
}
```

---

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

---

## CLI 参考与示例 Benchmark

```bash
thinkshift list                                                       # 查看演示与跨 provider 强度映射
thinkshift demo storyboard --async                                    # 零 key 瀑布 + 外科式修补 diff
thinkshift run --example storyboard --task "..." --async              # 运行内置 YAML 示例（无需克隆）
thinkshift run pipeline.yaml --task "..." --async --html-out out.html # 运行自己的独立 YAML 并导出 HTML 报告
thinkshift bench storyboard --md-out bench.md                         # 对比 all-low / all-high / thinkshift
thinkshift mcp --provider gemini                                      # 启动 stdio MCP 评审门服务器
thinkshift setup codex / antigravity                                  # 打印可复制的 MCP + Skill 配置片段
```

### 示例 Benchmark 输出（`thinkshift bench storyboard`）

> ⚠️ **这是 mock 自检，不是真实模型成绩。** 下表由内置的确定性零 key `MockProvider` 生成，仅用于端到端验证 harness 与遥测管道。分数、延迟与成本（包括 `-40%` 这个数字）都来自脚本化的 mock 行为——**不**衡量真实模型质量或真实节省，不应作为 benchmark 结果引用。加 `--provider gemini|openai|anthropic|deepseek|ollama` 可测真实模型，或[提议一个真实世界 benchmark 工作负载](https://github.com/zh683/thinkshift/issues/new?template=benchmark_workload.yml)。多模型真实世界 benchmark 包已在路线图上。

| 策略 | QA 门 | 分数 | 阻断项 | 返工 | Tokens（思考） | 延迟 | 成本 | 相对 All-High |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| all-low | FAIL | 5.0/10 | 3 | 0 | 5,760 (780) | 4.7s | $0.0038 | -98% |
| all-high | PASS | 9.0/10 | 0 | 0 | 27,540 (13,800) | 29.4s | $0.2095 | baseline |
| **thinkshift** | PASS | **9.4/10** | **0** | **1** | **27,053 (8,997)** | **24.2s** | **$0.1254** | **-40%** |

---

## 开发

```bash
uv sync --extra dev
uv run ruff check src tests examples
uv run mypy src
uv run pytest
```

## 路线图

- [x] 异步并行 DAG 波次与并发外科式条目修补（`v0.2.0`）
- [x] 跨阶段、评审与局部返工的全局不变量锚点（`v0.2.0`）
- [x] 零 Python 内联 YAML schema（`thinkshift run`）与本地 Ollama / DeepSeek preset（`v0.2.0`）
- [x] 暴露隔离主审门的 stdio MCP 服务器（`v0.2.0`）
- [ ] 发布多模型真实世界 benchmark 包（Gemini / OpenAI / Anthropic / DeepSeek / Ollama）
- [ ] 跨 prompt/模型版本的 trace 回放与回归 diff

## 许可证

MIT — 见 [LICENSE](./LICENSE)。
