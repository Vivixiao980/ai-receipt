# Structured Review JSON

Use this optional file when the task needs a task-specific manager review rather than heuristic fallback copy.

## Rules

- Facts such as tokens, cost, elapsed time, tool calls, and files come from the session log. Do not duplicate or invent them here.
- `decision_path` is a concise, reviewable summary of goals, actions, evidence, choices, outcomes, and reflection. Never include hidden chain-of-thought.
- Tie praise and improvement feedback to visible user behavior or task evidence.
- Use 3-6 items per list. Keep each item short enough for a single visual panel.
- Omit fields you cannot support; the generator supplies clearly labeled fallbacks.

## Shape

```json
{
  "task_definition": "What the task was really trying to achieve.",
  "delivery_summary": "What was delivered and what remains unresolved.",
  "estimates": {
    "human_baseline_min": 180,
    "ai_assisted_min": 30,
    "hourly_rate_usd": 60
  },
  "receipt": {
    "refund": "What was incomplete or should be redone",
    "tip": "What exceeded expectations",
    "verified": "Which evidence was checked",
    "boss_note": "The next delegation lesson"
  },
  "decision_path": [
    {
      "phase": "01 · Define",
      "title": "Turn the request into a decision question",
      "summary": "Concise observable rationale or action.",
      "evidence": "INPUT · User request"
    }
  ],
  "sop": [
    "Reusable step one",
    "Reusable step two"
  ],
  "memories": [
    "Confirmed project or collaboration preference"
  ],
  "pitfalls": [
    "Specific detour, missing input, or unverified conclusion"
  ],
  "handoff": [
    {
      "status": "Done",
      "item": "What is complete or what must happen next",
      "owner": "AI / You / Data / Reviewer"
    }
  ],
  "praise": [
    {
      "title": "Specific behavior that helped",
      "detail": "Evidence and why it improved the result"
    }
  ],
  "improvements": [
    {
      "title": "What to say or decide earlier next time",
      "detail": "Concrete consequence and improvement"
    }
  ],
  "next_prompt": "A ready-to-copy delegation prompt for the next task."
}
```

`estimates` and `receipt` are optional. Use `receipt` for four short, task-specific conclusions that fit on the thermal receipt; avoid abstract status words such as `check`, `yes`, or `done`.
