# AI Employee Debrief Template

Use this template after extracting evidence from the session log.

## Boss Summary

State the assignment, the outcome, and whether the AI employee was worth using. Use plain manager language:

- Assignment:
- Outcome:
- Manager verdict:
- Best use of the AI employee:
- Where the manager still had to intervene:

## Cost And Usage

Report only what is supported by evidence.

- Exact cost: use only if the log contains cost fields or verified provider billing data.
- API-equivalent estimate: use when token usage is available and model rates are known. State that this is not necessarily the user's actual Codex Desktop or ChatGPT bill.
- Unknown cost: say so directly, then report tokens, elapsed time, tool calls, and artifacts as proxy metrics.

Useful metrics:

- Total input tokens
- Cached input tokens
- Output tokens
- Reasoning/output tokens when available
- Wall-clock duration
- Number of user turns
- Number of assistant turns
- Tool calls by type
- Created/edited files

For OpenAI API-style pricing, calculate:

```text
uncached_input_cost = (input_tokens - cached_input_tokens) / 1,000,000 * input_rate
cached_input_cost = cached_input_tokens / 1,000,000 * cached_input_rate
output_cost = output_tokens / 1,000,000 * output_rate
total = uncached_input_cost + cached_input_cost + output_cost
```

Do not add reasoning tokens again when `output_tokens` already includes them.

## What We Discussed

Summarize the conversation in phases:

1. User goal
2. Clarifications or constraints
3. Work performed
4. Final result
5. Follow-up ideas

## How The AI Employee Worked

Describe observable work, not hidden reasoning:

- Context gathered
- Tools used
- Files read or written
- External sources checked
- Decisions explained to the user
- Blockers encountered
- How the AI recovered from mistakes

## Manager Review

Score with short evidence:

- ROI:
- Reliability:
- Communication:
- Initiative:
- Reusability:
- Risk control:

Use a 1-10 score only when helpful. The point is to teach the user how to manage AI employees better.

## Reusable SOP

Extract one SOP that a human or AI can reuse.

SOP format:

1. Trigger: when to use this workflow
2. Inputs: what to prepare
3. Steps: the repeatable process
4. Quality checks: how to know it is good
5. Handoff points: when the manager should review or decide
6. Better prompt next time: a reusable prompt

## Similar Tools Or Product References

Position this skill against tracing/observability tools:

- OpenAI Agents SDK tracing: useful for built-in traces, spans, tool calls, handoffs, guardrails, and custom events.
- Langfuse: useful for LLM traces, prompts, responses, token usage, latency, tool/retrieval steps, costs, evaluations, and self-hosting.
- LangSmith: useful for LLM/agent traces, production metrics, monitoring, feedback, and automations.
- Arize Phoenix: useful for OpenTelemetry/OpenInference tracing, evals, prompt iteration, datasets, and experiments.
- W&B Weave: useful for tracing, metrics, evaluations, prompt/model experiments, monitoring, and feedback.
- AgentOps: useful for agent sessions, waterfall timelines, LLM calls, action events, tool calls, and errors.

Explain the difference: those tools are developer observability platforms; this skill is a personal manager-facing debrief layer that turns traces and chats into ROI, work logic, and SOP.

## AI Work Receipt

Use this format when the user wants the output to feel fun, printable, or shareable.

Good receipt fields:

- Task name
- AI employee role
- Model
- API-equivalent estimate
- Input/cached/output tokens
- Session span
- Tool calls
- Output files
- Human baseline estimate
- Time saved
- Human value estimate
- Boss verdict
- What to review before relying on it
- One SOP dropped

Tone: compact, slightly playful, but still honest. Use labels like "API estimate", "rough baseline", "needs manager review", and "not a bill" so the receipt does not pretend to be more precise than the evidence supports.
