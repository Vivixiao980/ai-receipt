---
name: ai-receipt
description: 生成一张任务结束后的「AI 小票」：统计 Token 与 API 等价费用，可视化 AI 的工作路径，复盘投入产出，沉淀 SOP、任务记忆、踩坑和交接材料，并给使用者具体的夸夸与协作建议。用户说“AI 小票”“今天没白干”“复盘刚才的任务”“算算 Token 或成本”，或需要老板视角复盘时使用。
---

# AI 小票

Use this skill to turn a finished AI task into a manager-facing review: what the user asked for, what the agent did, what it cost, what artifacts were created, where it got blocked, and what SOP can be reused next time. The receipt should feel like a sharp secretary or management coach helping the boss/user get better at managing AI work, not like an AI praising itself. When generating HTML, make it display-ready: fun, self-explanatory, and easy for a viewer to understand in one pass.

Default boss receipt mode: when the user says "生成老板小票", "复盘这个任务", "AI 工作小票", or similar short wording, generate the boss-view receipt bundle by default. The default output should answer three manager questions: (1) what did we spend and what did we get; (2) what SOP, memory, pitfalls, and handoff assets remain; (3) what did the human manager do well and what should improve next time. Include cost, tokens, observable AI work path, refund items, tip items, verification stamps, and one reusable next-task prompt.

Shortest user instruction: `用小票复盘法复盘刚才的任务，放到桌面。` For this wording, inspect the current conversation, create a concise structured review JSON, then run the latest relevant session with `--desktop --review-json <path>`. Return a clickable link to the generated HTML. This is manually invoked after a task; do not imply that it runs automatically after every conversation unless an explicit completion hook has been configured.

Built-in test case: when the user says `用 AI 老板小票生成内置的「社媒营销研究」模拟案例，放到桌面。` or asks for the built-in showcase, run `--demo-case social-marketing --desktop`. Keep the simulated-case label visible and return the generated HTML link.

## Workflow

1. Collect evidence before writing the debrief.
   - Prefer `scripts/extract_codex_session.py` for local Codex logs.
   - Use `--session <path>` when the user points to a specific log.
   - Use `--query "<keyword>"` when locating a past thread by topic.
   - Use `--latest` when the user means the most recent task.
   - Use `--desktop` when the user asks to put the debrief on the Desktop. This creates a timestamped folder under `~/Desktop/AI老板小票/` containing the HTML receipt plus Markdown, JSON, and text evidence.

2. Read `references/report-template.md` before drafting the final report.

3. Produce a report in the "AI employee debrief" voice:
   - Treat the AI as an employee being reviewed by a manager.
   - Let the receipt voice act like a secretary for the user: observant, supportive, specific, and focused on helping the user become better at delegation and AI collaboration.
   - Separate evidence from interpretation.
   - Label price as an "API-equivalent estimate" when calculated from token usage and published API rates. Do not present it as the user's actual Codex Desktop or ChatGPT subscription bill.
   - Do not expose hidden chain-of-thought. Explain observable work: messages, tool calls, files changed, decisions stated to the user, and blockers.
   - For a high-quality personal review, write a structured review JSON following `references/review-json-schema.md`, then pass it with `--review-json <path>`. Facts still come from logs; the JSON supplies concise decision summaries, SOP, memories, pitfalls, handoff, praise, and improvements.
   - Fill review JSON `receipt` with four short conclusions: what deserves a refund, what deserves a tip, what was verified, and what the boss should do differently next time. Never use generic values such as `check`, `+1`, `yes`, or `done`.

4. Extract one reusable SOP.
   - Make the SOP concrete enough to reuse on the next similar task.
   - Include inputs, steps, quality checks, and handoff points.

5. When the user wants a playful or visual output, include a work receipt.
   - Prefer `--boss-receipt` for the default boss-view bundle.
   - Use `--receipt-output <path>` to generate an ASCII receipt.
   - Use `--html-output <path>` to generate a standalone visual HTML receipt with manager cards.
   - Structure the HTML narrative into exactly three chapters: (1) investment vs output, plus a verifiable decision summary; (2) SOP, task memory, pitfalls, and handoff; (3) evidence-based praise, improvement reminders, and the next delegation prompt.
   - Include concrete praise tied to evidence and behavior, not generic encouragement.
   - Add `--human-baseline-min <minutes>` and `--hourly-rate-usd <rate>` when the user wants rough time-saved or dollar-value framing.
   - When those values are omitted, use the generator's labeled entertainment estimates: active AI time comes from capped log activity gaps, human baseline comes from observable workload, and labor value defaults to $60/hour. Prefer task-specific values in review JSON `estimates` when evidence supports them.
   - Treat the receipt as a motivational/managerial artifact, not an invoice.
   - Put the printable thermal receipt first. Keep dense metrics, token details, cost estimates, refund/tip items, and verification status on the receipt instead of repeating them in a second dashboard.
   - Use the XiaoVi C2 visual language for the default HTML: warm cream background, thick near-black outlines, flat fills, generous whitespace, dark brown, and Claude Coral `#D97757` as the only accent. Prefer data, timelines, ledgers, and status rows over decorative illustrations.
   - Reuse the three fixed XiaoVi illustrations bundled in `assets/xiaovi/` for the chapter headers. They are brand companions, not task-specific diagrams, so do not regenerate or replace them for each receipt.
   - Keep raw evidence links in a compact footer. Never display every review card or developer trace at once.

6. Include a "next upgrade" section.
   - Suggest what instrumentation or workflow change would make future debriefs more accurate.
   - For agent tracing products, compare against similar projects only when useful.

## Quick Commands

Latest local Codex session:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --latest --output ./ai-receipt.md
```

Default boss-view receipt bundle:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --latest --boss-receipt
```

Put the complete receipt bundle on the Desktop:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --latest --desktop
```

Generate the built-in, clearly labeled social-marketing showcase case:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" \
  --demo-case social-marketing \
  --boss-receipt
```

The demo case uses simulated startup, token, cost, research, and outcome data. Keep the simulation label visible and never present it as a real customer result.

Find a session by keyword:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --query "飞书 AI" --output ./ai-receipt.md
```

Estimate with built-in OpenAI API pricing presets when the log model is supported:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --latest
```

Override the model preset manually when needed:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --latest --pricing-model gpt-5.5
```

The script includes presets for common OpenAI API models such as `gpt-5.5`, `gpt-5.5-pro`, `gpt-5.4`, `gpt-5.4-mini`, `gpt-5`, and `gpt-5-mini`. If rates are unavailable, report token usage and mark cost as unknown.

Generate a playful receipt:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --latest \
  --receipt-output ./ai-work-receipt.txt \
  --project-name "小红书评论抓取" \
  --human-baseline-min 180 \
  --ai-assisted-min 30 \
  --hourly-rate-usd 60
```

Generate a visual HTML work receipt:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --latest \
  --html-output ./ai-work-receipt.html \
  --project-name "小红书评论抓取" \
  --human-baseline-min 180 \
  --ai-assisted-min 30 \
  --hourly-rate-usd 60
```

Generate a richer boss review from an AI-authored structured review:

```bash
python3 "$HOME/.codex/skills/ai-receipt/scripts/extract_codex_session.py" --latest \
  --boss-receipt \
  --review-json ./ai-task-review.json
```

Read `references/review-json-schema.md` before authoring that file. Keep decision-path entries concise and observable; never place hidden chain-of-thought in the JSON.

The HTML receipt includes a printable thermal receipt followed by three manager chapters: investment/output and the observable AI work path; reusable SOP/memory/pitfalls/handoff; and evidence-based personal feedback plus the next delegation prompt.

## Report Shape

Use these sections by default:

1. Boss Summary
2. Cost And Usage
3. What We Discussed
4. How The AI Employee Worked
5. Deliverables
6. Manager Review
7. Reusable SOP
8. Risks And Missing Instrumentation
9. Similar Tools Or Product References
10. AI Work Receipt

Keep the report useful rather than exhaustive. For long sessions, summarize the conversation and link to the extracted evidence file instead of pasting every message.
