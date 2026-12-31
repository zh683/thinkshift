<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/banner-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/banner-light.svg" />
    <img alt="ThinkShift — Shift thinking effort per agent stage, escalate only when the lead reviewer rejects." src="./assets/banner-dark.svg" width="100%" />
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

**ThinkShift** is a lightweight Python runtime, CLI, and MCP review-gate server for **dual-process, tiered thinking-effort multi-agent orchestration** — with only 3 core dependencies (`pydantic`, `pyyaml`, `rich`).

**Diverge Low, Converge High.** Running maximum reasoning effort on every stage doesn't just waste money and latency—recent research shows it actively **collapses creative diversity into a rigid "reasoning monoculture"** and triggers agentic overthinking. ThinkShift lets creative & ideation stages run at **low/medium effort (`mode: divergent`)** to preserve bold, non-cliché exploration, gates output behind a **context-isolated high-effort Lead Reviewer**, enforces **`global_invariants`**, and **surgically patches only rejected items in parallel at an escalated effort tier**—leaving the creative gems untouched.

👉 **[Explore the Interactive Trace & Diff Demo (zero install)](https://zh683.github.io/thinkshift)** · **[Read the Research Foundations (8 Papers)](./docs/research.md)**

---

## Try It in 10 Seconds (Zero API Keys Required)

Run directly from GitHub via [`uvx`](https://docs.astral.sh/uv/) — no clone, no API keys needed:

```bash
# 1. Watch the flagship short-film storyboard pipeline (LOW -> MED -> HIGH isolated review -> parallel MED->HIGH patch)
uvx --from git+https://github.com/zh683/thinkshift thinkshift demo storyboard --async

# 2. Run the built-in standalone YAML example (zero Python code, no clone required)
uvx --from git+https://github.com/zh683/thinkshift thinkshift run --example storyboard --task "Harbor blackout rescue" --async

# 3. Benchmark all-low vs all-high vs thinkshift on the same isolated judge
uvx --from git+https://github.com/zh683/thinkshift thinkshift bench storyboard
```

<p align="center">
  <img alt="ThinkShift animated CLI demo showing tiered effort waterfall, isolated lead reviewer blockers, parallel MED->HIGH escalation, and surgical shot patch diff" src="./assets/demo-terminal.gif" width="820" />
</p>

Run with live cloud or local models:

```bash
# Google Gemini (Interactions API thinking_level)
GEMINI_API_KEY=... uvx --from "thinkshift[gemini] @ git+https://github.com/zh683/thinkshift.git" thinkshift demo storyboard --provider gemini --async

# DeepSeek (NONE/LOW/MED -> deepseek-flash, HIGH/MAX -> deepseek-v4-pro)
DEEPSEEK_API_KEY=... uvx --from "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git" thinkshift demo storyboard --provider deepseek --async

# Local Ollama (zero API cost: qwen3:8b -> deepseek-r1:14b)
uvx --from "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git" thinkshift demo storyboard --provider ollama --async
```

Or install into your Python project:

```bash
pip install "thinkshift @ git+https://github.com/zh683/thinkshift.git"             # core runtime + CLI + MCP server + mock
pip install "thinkshift[gemini] @ git+https://github.com/zh683/thinkshift.git"     # Google Gemini (google-genai)
pip install "thinkshift[openai] @ git+https://github.com/zh683/thinkshift.git"     # OpenAI / DeepSeek / Ollama / OpenRouter
pip install "thinkshift[anthropic] @ git+https://github.com/zh683/thinkshift.git"  # Anthropic Claude adaptive thinking + effort
```

---

## Why ThinkShift? (Better Creativity *and* Lower Cost)

| Pattern | Creative Divergence & Design | Continuity / QA | Cost & Latency | Failure Mode |
| --- | --- | --- | --- | --- |
| **All-High Reasoning** | **Low** — correctness-driven reasoning sharpens probability mass into safe clichés (*diversity collapse*) | High, yet still misses cross-stage slips | Expensive & slow on every step | Overthinks simple ideation; full reruns wipe out good creative choices |
| **All-Low / Fast Models** | **High** — broader semantic entropy & bolder design leaps | Low on multi-step constraints | Cheap & fast | Silent drift & continuity breaks compound downstream |
| **Same-Thread Self-Review** | Moderate | Unreliable | Moderate | Context coherence bias — authors rationalize their own mistakes |
| **ThinkShift (Diverge Low, Converge High)** | **High — preserves divergent leaps (`LOW`, `mode: divergent`) & untouched items** | **Strict isolated lead-model QA + Global Invariants** | **Cuts cost & wall latency vs All-High** | **Surgically patches only failing items (`shots[2]`, `shots[4]`) in parallel at escalated effort** |

---

## Research Foundations: Why Not Just Run High Effort Everywhere?

ThinkShift's architecture is grounded in recent empirical and theoretical findings on reasoning models, creativity, and self-correction (full breakdown in [`docs/research.md`](./docs/research.md)):

| Finding | Verified Paper | Takeaway for ThinkShift |
| --- | --- | --- |
| **Correctness-driven reasoning causes diversity collapse** | Luyten & van der Schaar (Cambridge, 2026), [*The Reasoning-Creativity Trade-off*](https://arxiv.org/abs/2601.00747) (`arXiv:2601.00747`) | Proves the *Diversity Decay Theorem*: RL/reasoning loops slash semantic entropy into a **"reasoning monoculture"**. Keep ideation stages at `LOW` effort (`mode: divergent`). |
| **Reasoning narrows multi-path exploration (`Pass@k`)** | Dang, Baek, Kolter & Raghunathan (CMU, 2025), [*Assessing Diversity Collapse in Reasoning*](https://arxiv.org/abs/2501.12948) · [*When Reasoning Narrows the Move*](https://arxiv.org/abs/2607.19523) | High-reasoning post-training boosts narrow single-path convergence while collapsing alternative creative trajectories. |
| **Decoupling divergence from convergence boosts creativity ~1.6×** | Nguyen & Singla (MPI-SWS, 2025), [*CreativeDC*](https://arxiv.org/abs/2512.23601) (`arXiv:2512.23601`) | Splitting open-ended divergent drafting from strict convergent verification yields **~1.6× more distinct high-utility creative outputs** than single-pass constrained generation. |
| **Overthinking hurts agentic tasks (~3× paralysis)** | Cuadron, Li, Gonzalez et al. (UC Berkeley / ETH / CMU, 2025), [*The Danger of Overthinking*](https://arxiv.org/abs/2502.08235) · Chen et al. (ICML 2025), [*Do NOT Think That Much for 2+3=?*](https://arxiv.org/abs/2412.21187) | Curbing unnecessary reasoning in agentic workflows improved task performance by **~30%** while cutting compute by **43%**. |
| **Same-thread self-correction fails without external verification** | Huang et al. (DeepMind, ICLR 2024), [*LLMs Cannot Self-Correct Reasoning Yet*](https://arxiv.org/abs/2310.01798) · Kamoi et al. (TACL 2024), [*Critical Survey*](https://arxiv.org/abs/2406.01297) | Justifies ThinkShift's **zero-leak context-isolated Lead Reviewer** backed by explicit `ChecklistRule` and `global_invariants`. |

---

## How It Works

```mermaid
flowchart LR
    S1["1. Beat Sheet<br/>effort: LOW"] --> S2["2. Script<br/>effort: MEDIUM"]
    S2 --> S3["3. Storyboard (6 shots)<br/>effort: MEDIUM"]
    S3 -->|"Contracts + Global Invariants + JSON<br/>(zero author chat history)"| R["4. Lead Reviewer<br/>effort: HIGH (isolated)"]
    R -->|"APPROVED"| DONE["Verified Artifact<br/>+ Cost/Savings Waterfall"]
    R -->|"REJECT shots[2], shots[4]"| P["5. Parallel Surgical Patch<br/>⚡ ESCALATE: MED → HIGH"]
    P -->|"merge 2/6 shots"| R
```

1. **Unified Thinking Effort Across Providers** — Declare `none | low | medium | high | max` once across Gemini, OpenAI, Anthropic, DeepSeek, Ollama, and OpenRouter.
2. **Zero-Leak Lead Reviewer Gate + Global Invariants** — `ProviderRequest` structurally carries **no conversation history** between author and reviewer. Optional `global_invariants` propagate into every stage, review, and local patch so fixing item `k` never breaks global rules.
3. **Async DAG Waves + Parallel Surgical Item Rework** — `await pipeline.arun(..., parallel_patches=True)` runs independent DAG branches concurrently and fans out rejected `item_field` items in parallel at the next escalated tier (`escalate_to: [high, max]`), preserving untouched items verbatim.
4. **Zero-Python Standalone YAML & Stdio MCP Server** — Define inline schemas right in YAML (`thinkshift run pipeline.yaml --task "..."`), or attach ThinkShift directly to Claude Code / Cursor / Codex as an isolated MCP review-gate server (`thinkshift mcp`).

---

## Zero-Python Standalone YAML (`thinkshift run`)

No Pydantic boilerplate needed — declare `global_invariants` and inline `output_schema` directly in YAML ([`examples/short_film_storyboard/standalone.yaml`](./examples/short_film_storyboard/standalone.yaml)):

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

Run the built-in copy from anywhere (no clone required), your own YAML file, or from Python (`await pipeline.arun(...)` / `pipeline.run(...)`):

```bash
thinkshift run --example storyboard --task "Harbor blackout rescue" --async
thinkshift run path/to/your-pipeline.yaml --task "Harbor blackout rescue" --async
```

---

## Native Agent Integrations (Codex CLI & Google Antigravity)

ThinkShift works **in both directions** with **OpenAI Codex CLI** and **Google Antigravity**:

### 1. Use Codex CLI or Antigravity Managed Agent as a ThinkShift Backend
```bash
# Orchestrate non-interactive `codex exec` stages (`--output-schema`, read-only review sandbox)
thinkshift demo storyboard --provider codex --async

# Orchestrate Google Antigravity Managed Agent (`antigravity-preview-09-2026` on v1beta)
GEMINI_API_KEY=... thinkshift demo storyboard --provider antigravity --async
```

### 2. Attach ThinkShift inside Codex CLI & Antigravity (Skill + MCP Review Gate)
- **Portable Skill**: [`.agents/skills/thinkshift/SKILL.md`](./.agents/skills/thinkshift/SKILL.md) (auto-discovered by Antigravity workspaces; installable into `~/.codex/skills/thinkshift/SKILL.md` for Codex).
- **One-command config generator**:
  ```bash
  thinkshift setup codex --provider openai        # codex mcp add + ~/.codex/config.toml
  thinkshift setup antigravity --provider gemini  # ~/.gemini/config/mcp_config.json
  ```
- Full guides & drop-in config files: [`integrations/codex/`](./integrations/codex/) · [`integrations/antigravity/`](./integrations/antigravity/)

---

## MCP Review-Gate Server (Claude Code / Cursor / Codex / Antigravity)

ThinkShift ships with a zero-dependency stdio MCP server (`thinkshift mcp`) exposing three tools:
- `isolated_lead_review` — black-box lead-model review with zero author chat history
- `run_yaml_pipeline` — execute a standalone YAML pipeline end-to-end from inline YAML text
- `list_effort_tiers` — inspect cross-provider effort mappings

The MCP server defaults to a real provider (`--provider gemini`) so the review gate never silently approves with scripted mock verdicts; `--provider mock` is for local demos only and its verdicts are flagged `"mock": true` with a warning. `run_yaml_pipeline` accepts inline YAML only — local file paths are rejected unless the server operator sets `THINKSHIFT_MCP_YAML_ROOT` to an allowlist directory containing the pipeline file.

Add to your MCP config (e.g. Claude Code / Cursor):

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

## Cross-Provider Effort Mapping

| ThinkShift `Effort` | Gemini model (`thinking_level`) | Antigravity Agent (`agent_config.model`) | Codex CLI model (`model_reasoning_effort`) | OpenAI model (`reasoning_effort`) | Anthropic model (`thinking` / `output_config.effort`) | DeepSeek model (thinking / `reasoning_effort`) / Ollama |
| --- | --- | --- | --- | --- | --- | --- |
| `none` | `gemini-3.5-flash-lite` (`minimal`) | `gemini-3.5-flash-lite` | `gpt-6.1-terra` (`none`) | `gpt-6.1-terra` (`none`) | `claude-haiku-5-5` (`disabled` / `low`) | `deepseek-flash` (`disabled`) / `qwen3:8b` |
| `low` | `gemini-helium` (`low`) | `gemini-3.5-flash-lite` | `gpt-6.1-terra` (`low`) | `gpt-6.1-terra` (`low`) | `claude-haiku-5-5` (`adaptive` / `low`) | `deepseek-flash` (`low`) / `qwen3:8b` |
| `medium` | `gemini-helium` (`medium`) | `gemini-4-hydrogen` | `gpt-6.1-terra` (`medium`) | `gpt-6.1-terra` (`medium`) | `claude-sonnet-5-6` (`adaptive` / `medium`) | `deepseek-flash` (`high`) / `qwen3:8b` |
| `high` | `gemini-4-neon` (`high`) | `gemini-4-neon` | `gpt-6.2-sol` (`high`) | `gpt-6.2-sol` (`high`) | `claude-sonnet-5-6` (`adaptive` / `high`) | `deepseek-v4-pro` (`high`) / `deepseek-r1:14b` |
| `max` | `gemini-4-carbon` (`high`, capped) | `gemini-4-carbon` | `gpt-6.2-sol` (`xhigh`) | `gpt-6.2-sol` (`xhigh`) | `claude-opus-5-6` (`adaptive` / `max`) | `deepseek-v4-pro` (`max`) / `deepseek-r1:14b` |

Notes: `gemini-4-carbon` supports only `low`/`medium`/`high`, so MAX clamps `xhigh` to `high` instead of failing with HTTP 400 (levels are clamped per model, including user overrides). `gpt-6.2-sol` rejects `reasoning_effort=none`, so `none`/`low`/`medium` run on `gpt-6.1-terra`, which accepts `none` explicitly (omitting the parameter would default to `medium`). DeepSeek thinking mode has only `low`/`high`/`max`, so `medium` sends `high` on `deepseek-flash` and `high` escalates the model to `deepseek-v4-pro`.

All providers accept either a single model override (`--model ...`) or a per-effort routing map (`model_by_effort={...}`).

---

## CLI Reference & Sample Benchmark

```bash
thinkshift list                                                       # Show demos & cross-provider effort mappings
thinkshift demo storyboard --async                                    # Instant zero-key waterfall + surgical patch diff
thinkshift run --example storyboard --task "..." --async            # Run the built-in YAML example (no clone needed)
thinkshift run pipeline.yaml --task "..." --async --html-out out.html # Run your own standalone YAML & export HTML report
thinkshift bench storyboard --md-out bench.md                         # Compare all-low vs all-high vs thinkshift
thinkshift mcp --provider gemini                                      # Start stdio MCP review-gate server
thinkshift setup codex / antigravity                                  # Print copy-paste MCP + Skill setup snippets
```

### Sample Benchmark Output (`thinkshift bench storyboard`)

> ⚠️ **Mock self-check, not a real-model result.** The table below is generated by the built-in deterministic zero-key `MockProvider` purely to verify the harness and telemetry pipeline end to end. The scores, latencies, and costs (including the `-40%` figure) come from scripted mock behavior — they do **not** measure real model quality or real savings, and should not be quoted as benchmark results. Pass `--provider gemini|openai|anthropic|deepseek|ollama` to benchmark live models, or [propose a real-world benchmark workload](https://github.com/zh683/thinkshift/issues/new?template=benchmark_workload.yml). A published multi-model real-world benchmark pack is on the roadmap.

| Strategy | QA Gate | Score | Blockers | Reworks | Tokens (Thought) | Latency | Cost | vs All-High |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| all-low | FAIL | 5.0/10 | 3 | 0 | 5,760 (780) | 4.7s | $0.0038 | -98% |
| all-high | PASS | 9.0/10 | 0 | 0 | 27,540 (13,800) | 29.4s | $0.2095 | baseline |
| **thinkshift** | PASS | **9.4/10** | **0** | **1** | **27,053 (8,997)** | **24.2s** | **$0.1254** | **-40%** |

---

## Development

```bash
uv sync --extra dev
uv run ruff check src tests examples
uv run mypy src
uv run pytest
```

## Roadmap

- [x] Async parallel DAG waves & concurrent surgical item patching (`v0.2.0`)
- [x] Global invariant anchors across stages, review, and local rework (`v0.2.0`)
- [x] Zero-Python inline YAML schemas (`thinkshift run`) & local Ollama / DeepSeek presets (`v0.2.0`)
- [x] Stdio MCP server exposing isolated lead-reviewer gates (`v0.2.0`)
- [ ] Published multi-model real-world benchmark pack (Gemini / OpenAI / Anthropic / DeepSeek / Ollama)
- [ ] Trace replay & regression diffing across prompt/model revisions

## License

MIT — see [LICENSE](./LICENSE).
