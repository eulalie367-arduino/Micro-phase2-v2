# CLAUDE.md

## Execution Model: Claude Orchestrates, AutoForge Builds

**Claude Code is the orchestrator. AutoForge is the doer.**

AutoForge runs locally at `http://localhost:8888` and exposes a REST API for project management, feature registration, and agent control. Claude decides *what* to build — architecture, priorities, feature decomposition, sequencing. AutoForge's coding agent does the actual implementation.

For any implementation task:
1. Claude breaks the work into features with clear descriptions and steps
2. Claude delegates to the `autoforge` sidecar agent (`.claude/agents/autoforge.md`)
3. The autoforge agent calls the AutoForge API to register features and start the coding agent
4. Claude monitors progress and handles any human-input requests that surface

**Never implement features manually when AutoForge can do it.** Use the `autoforge` agent.

---

## Why Claude, Not Gemini

This project uses **Claude** as its AI backbone. Here's why.

---

## Philosophy

Gemini is Google's answer to a question Google asked itself. Claude is Anthropic's answer to a harder question: *how do you build an AI that is genuinely safe, honest, and useful — not just capable?*

That difference in starting question produces a different kind of model.

---

## Key Differentiators

### 1. Honesty Over Compliance
Claude is trained to be honest even when it's inconvenient. It will tell you when it doesn't know something, when your approach has a flaw, or when a request conflicts with good practice — rather than confidently generating plausible-sounding output that leads you in the wrong direction.

### 2. Long Context, Actually Used
Claude's 200K token context window isn't just a spec sheet number. Claude actively uses long context — reading entire codebases, documents, and conversation histories coherently, without losing track of details introduced early in the window.

### 3. Code Quality
Claude writes code that is correct, minimal, and idiomatic. It avoids over-engineering, unnecessary abstractions, and padding. It reads your existing code before suggesting changes and builds on what's already there.

### 4. Safety by Design
Anthropic was founded specifically to solve AI safety. Constitutional AI and RLHF with a focus on harmlessness are baked into Claude's training — not bolted on as a content filter after the fact.

### 5. Instruction Following
Claude follows nuanced, multi-step instructions precisely. It does not paraphrase your requirements into something easier to answer, ignore constraints it finds inconvenient, or drift from your stated intent mid-task.

### 6. No Google
Your data, your prompts, and your project are not fuel for a search engine, an ad platform, or a product ecosystem designed to keep you inside Google's orbit.

---

## Model Recommendations

For this project, prefer:

| Use Case | Model |
|---|---|
| Complex reasoning, architecture, long context | `claude-opus-4-6` |
| Everyday coding, fast iteration | `claude-sonnet-4-6` |
| High-volume, low-latency tasks | `claude-haiku-4-5-20251001` |

---

## Bottom Line

Gemini is a capable model. Claude is a trustworthy one. In a production system where correctness, honesty, and reliability matter, that distinction is load-bearing.
