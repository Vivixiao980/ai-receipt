#!/usr/bin/env python3
"""Extract a manager-friendly evidence summary from Codex session JSONL logs."""

from __future__ import annotations

import argparse
import base64
import html as html_lib
import json
import mimetypes
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_ROOT = Path.home() / ".codex" / "sessions"
DEFAULT_BOSS_PREFIX = "AI老板小票"
SKILL_ROOT = Path(__file__).resolve().parent.parent
OPENAI_API_PRICING_USD_PER_MTOK = {
    "gpt-5.6": {"input": 5.00, "cached": 0.50, "output": 30.00, "label": "GPT-5.6 Sol", "source": "https://developers.openai.com/api/docs/models/gpt-5.6-sol"},
    "gpt-5.6-sol": {"input": 5.00, "cached": 0.50, "output": 30.00, "label": "GPT-5.6 Sol", "source": "https://developers.openai.com/api/docs/models/gpt-5.6-sol"},
    "gpt-5.6-terra": {"input": 2.50, "cached": 0.25, "output": 15.00, "label": "GPT-5.6 Terra", "source": "https://developers.openai.com/api/docs/models/gpt-5.6-terra"},
    "gpt-5.6-luna": {"input": 1.00, "cached": 0.10, "output": 6.00, "label": "GPT-5.6 Luna", "source": "https://developers.openai.com/api/docs/models/gpt-5.6-luna"},
    "gpt-5.5": {"input": 5.00, "cached": 0.50, "output": 30.00, "label": "GPT-5.5", "source": "https://developers.openai.com/api/docs/models/compare"},
    "gpt-5.5-pro": {"input": 30.00, "cached": None, "output": 180.00, "label": "GPT-5.5 Pro", "source": "https://developers.openai.com/api/docs/models/compare"},
    "gpt-5.4": {"input": 2.50, "cached": 0.25, "output": 15.00, "label": "GPT-5.4", "source": "https://developers.openai.com/api/docs/models/gpt-5.4"},
    "gpt-5.4-pro": {"input": 30.00, "cached": None, "output": 180.00, "label": "GPT-5.4 Pro", "source": "https://openai.com/index/introducing-gpt-5-4/"},
    "gpt-5.4-mini": {"input": 0.75, "cached": 0.075, "output": 4.50, "label": "GPT-5.4 mini", "source": "https://openai.com/index/introducing-gpt-5-4-mini-and-nano/"},
    "gpt-5": {"input": 1.25, "cached": 0.125, "output": 10.00, "label": "GPT-5", "source": "https://developers.openai.com/api/docs/models/gpt-5"},
    "gpt-5-mini": {"input": 0.25, "cached": 0.025, "output": 2.00, "label": "GPT-5 mini", "source": "https://developers.openai.com/api/docs/models/gpt-5-mini"},
}
DEFAULT_REFERENCE_PRICING_MODEL = "gpt-5.4"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract a Codex task debrief evidence file.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--session", help="Path to a specific Codex session .jsonl file")
    source.add_argument("--latest", action="store_true", help="Use the most recently modified session log")
    source.add_argument("--query", help="Use the most recent session log containing this text")
    source.add_argument(
        "--demo-case",
        choices=["social-marketing"],
        help="Generate a clearly labeled simulated showcase case without reading a real session log",
    )
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="Codex sessions root")
    parser.add_argument("--output", "-o", help="Write Markdown evidence summary to this path")
    parser.add_argument("--json-output", help="Write structured JSON summary to this path")
    parser.add_argument("--receipt-output", help="Write a compact ASCII work receipt to this path")
    parser.add_argument("--html-output", help="Write a standalone visual HTML work receipt to this path")
    parser.add_argument(
        "--review-json",
        help="Optional AI-authored structured review JSON for decision path, SOP, memory, handoff, praise, and improvements",
    )
    parser.add_argument("--boss-receipt", action="store_true", help="Generate the default boss-view bundle: Markdown evidence, JSON evidence, ASCII receipt, and visual HTML receipt")
    parser.add_argument(
        "--desktop",
        action="store_true",
        help="Generate the boss-view bundle in a timestamped folder under ~/Desktop/AI老板小票",
    )
    parser.add_argument(
        "--output-dir",
        help="Generate the boss-view bundle in this directory",
    )
    parser.add_argument("--receipt-title", default="AI WORK RECEIPT", help="Title for the ASCII receipt")
    parser.add_argument("--human-baseline-min", type=float, help="Optional rough human baseline in minutes")
    parser.add_argument("--ai-assisted-min", type=float, help="Optional rough AI-assisted working time in minutes")
    parser.add_argument("--hourly-rate-usd", type=float, help="Optional human hourly rate for value estimate")
    parser.add_argument("--project-name", help="Optional project/task name shown on the receipt")
    parser.add_argument("--max-messages", type=int, default=40, help="Maximum chat messages to include")
    parser.add_argument("--max-tools", type=int, default=80, help="Maximum tool calls to include")
    parser.add_argument("--preview-chars", type=int, default=500, help="Text preview length")
    parser.add_argument("--input-rate-usd-per-mtok", type=float)
    parser.add_argument("--cached-input-rate-usd-per-mtok", type=float)
    parser.add_argument("--output-rate-usd-per-mtok", type=float)
    parser.add_argument("--pricing-model", help="Use a built-in OpenAI API price preset, e.g. gpt-5.5")
    return parser.parse_args()


def apply_boss_receipt_defaults(args: argparse.Namespace) -> None:
    if not args.boss_receipt:
        return
    args.output = args.output or f"{DEFAULT_BOSS_PREFIX}.evidence.md"
    args.json_output = args.json_output or f"{DEFAULT_BOSS_PREFIX}.evidence.json"
    args.receipt_output = args.receipt_output or f"{DEFAULT_BOSS_PREFIX}.receipt.txt"
    args.html_output = args.html_output or f"{DEFAULT_BOSS_PREFIX}.html"
    # Missing time and labor inputs use transparent entertainment estimates in _visual_metrics.


def apply_demo_case_defaults(args: argparse.Namespace) -> None:
    if args.demo_case != "social-marketing":
        return
    args.project_name = args.project_name or "MUSEBOX 社媒营销研究"
    args.human_baseline_min = args.human_baseline_min if args.human_baseline_min is not None else 360
    args.ai_assisted_min = args.ai_assisted_min if args.ai_assisted_min is not None else 38
    args.hourly_rate_usd = args.hourly_rate_usd if args.hourly_rate_usd is not None else 60


def safe_path_component(value: str, limit: int = 42) -> str:
    value = re.sub(r'[\\/:*?"<>|\r\n\t]+', "-", str(value))
    value = re.sub(r"\s+", "-", value).strip(" .-")
    return (value or "本次任务")[:limit]


def apply_output_destination(args: argparse.Namespace, summary: dict[str, Any]) -> Path | None:
    if not (args.desktop or args.output_dir):
        return None

    if args.output_dir:
        destination = Path(args.output_dir).expanduser()
    else:
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        project = safe_path_component(_display_project(summary, args))
        destination = Path.home() / "Desktop" / DEFAULT_BOSS_PREFIX / f"{stamp}-{project}"

    destination.mkdir(parents=True, exist_ok=True)
    output_names = {
        "output": "复盘证据.md",
        "json_output": "复盘证据.json",
        "receipt_output": "文本小票.txt",
        "html_output": f"{DEFAULT_BOSS_PREFIX}.html",
    }
    for attribute, default_name in output_names.items():
        current = getattr(args, attribute)
        filename = Path(current).name if current else default_name
        setattr(args, attribute, str(destination / filename))
    return destination


def write_text_file(path_value: str, content: str) -> Path:
    target = Path(path_value).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target.resolve()


def all_logs(root: Path) -> list[Path]:
    return sorted(root.glob("**/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)


def find_session(args: argparse.Namespace) -> Path:
    if args.session:
        path = Path(args.session).expanduser()
        if not path.exists():
            raise SystemExit(f"Session log not found: {path}")
        return path

    root = Path(args.root).expanduser()
    logs = all_logs(root)
    if not logs:
        raise SystemExit(f"No Codex session logs found under: {root}")

    if args.latest:
        return logs[0]

    query = args.query or ""
    for path in logs:
        try:
            if query in path.read_text(encoding="utf-8", errors="replace"):
                return path
        except OSError:
            continue
    raise SystemExit(f"No session log under {root} contains query: {query!r}")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            rows.append({"timestamp": None, "type": "parse_error", "payload": {"line": line_no, "error": str(exc)}})
    return rows


def load_review_json(path_value: str | None) -> dict[str, Any]:
    if not path_value:
        return {}
    path = Path(path_value).expanduser()
    if not path.exists():
        raise SystemExit(f"Review JSON not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid review JSON at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit("Review JSON must contain one top-level object")
    return data


def text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        for key in ("text", "input_text", "output_text"):
            val = item.get(key)
            if isinstance(val, str):
                parts.append(val)
                break
    return "\n".join(parts).strip()


def stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        extracted = text_from_content(value)
        if extracted:
            return extracted
    try:
        return json.dumps(value, ensure_ascii=False)
    except TypeError:
        return str(value)


def compact(text: Any, limit: int) -> str:
    text = stringify(text)
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def iso_to_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def ms_to_human(ms: int | float | None) -> str:
    if ms is None:
        return "unknown"
    seconds = float(ms) / 1000
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"{int(minutes)}m {int(sec)}s"
    hours, minutes = divmod(minutes, 60)
    return f"{int(hours)}h {int(minutes)}m"


def extract_paths(text: str, *, include_markdown: bool = True) -> list[str]:
    if not text:
        return []
    patterns = []
    if include_markdown:
        patterns.extend([
            r"\]\(<(/Users/[^>]+)>\)",
            r"\]\((/Users/[^)]+)\)",
        ])
    patterns.extend([
        r"(?:Saved|保存)[：:\s]+([^\n]+)",
        r"(?:Created skill directory|Created file|Updated file|Saved file):\s+([^\n]+)",
    ])
    found: list[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            val = match.group(1) if match.lastindex else match.group(0)
            val = val.strip().strip("`\"'")
            val = re.sub(r"\s+\(.*?\)$", "", val)
            if val.startswith("./") or val.startswith("../"):
                pass
            elif val.startswith("/Users/"):
                # Drop line-number suffixes from grep-style hits, then require the path to exist.
                maybe_path = re.sub(r":\d+(:.*)?$", "", val)
                if not Path(maybe_path).exists():
                    continue
                val = maybe_path
            else:
                continue
            if val and len(val) < 500 and "\n" not in val:
                found.append(val)
    return found


def resolve_pricing_preset(model: str | None) -> tuple[str | None, dict[str, Any] | None, bool]:
    requested = (model or "").lower().strip()
    for key in sorted(OPENAI_API_PRICING_USD_PER_MTOK, key=len, reverse=True):
        if requested == key or requested.startswith(f"{key}-20"):
            return key, OPENAI_API_PRICING_USD_PER_MTOK[key], False
    fallback = OPENAI_API_PRICING_USD_PER_MTOK[DEFAULT_REFERENCE_PRICING_MODEL]
    return DEFAULT_REFERENCE_PRICING_MODEL, fallback, True


def cost_from_usage(usage: dict[str, Any], args: argparse.Namespace, model: str | None = None) -> dict[str, Any]:
    exact = usage.get("exact_cost_usd")
    if exact is not None:
        return {"status": "exact_from_log", "usd": exact}

    requested_model = (args.pricing_model or model or "").lower()
    pricing_model, preset, used_reference_fallback = resolve_pricing_preset(requested_model)
    rates = {
        "input": args.input_rate_usd_per_mtok if args.input_rate_usd_per_mtok is not None else (preset or {}).get("input"),
        "cached": (
            args.cached_input_rate_usd_per_mtok
            if args.cached_input_rate_usd_per_mtok is not None
            else (preset or {}).get("cached")
        ),
        "output": args.output_rate_usd_per_mtok if args.output_rate_usd_per_mtok is not None else (preset or {}).get("output"),
    }
    if rates["input"] is None or rates["output"] is None:
        return {"status": "unknown", "reason": "Pricing rates were incomplete.", "model": model}

    input_tokens = int(usage.get("input_tokens") or 0)
    cached = int(usage.get("cached_input_tokens") or 0)
    uncached = max(0, input_tokens - cached)
    output = int(usage.get("output_tokens") or 0)
    reasoning = int(usage.get("reasoning_output_tokens") or 0)
    cached_rate = rates["cached"] if rates["cached"] is not None else rates["input"]
    input_usd = uncached * rates["input"] / 1_000_000
    cached_input_usd = cached * cached_rate / 1_000_000
    output_usd = output * rates["output"] / 1_000_000
    usd = input_usd + cached_input_usd + output_usd
    return {
        "status": "api_reference_estimate" if used_reference_fallback else "api_equivalent_estimate",
        "usd": round(usd, 6),
        "model": model or requested_model,
        "pricing_model": pricing_model,
        "pricing_label": (preset or {}).get("label") or pricing_model,
        "pricing_source_url": (preset or {}).get("source"),
        "used_reference_fallback": used_reference_fallback,
        "rates_usd_per_mtok": rates,
        "breakdown_usd": {
            "uncached_input": round(input_usd, 6),
            "cached_input": round(cached_input_usd, 6),
            "output": round(output_usd, 6),
        },
        "notes": [
            "This is an API-equivalent estimate, not a Codex Desktop or ChatGPT subscription bill.",
            "Standard token rates are used; per-request long-context premiums, cache-write premiums, and separate tool fees are not reconstructed from an aggregate session log.",
            "Reasoning tokens are reported for visibility but not added separately because output_tokens already include them in this log.",
        ],
        "reasoning_output_tokens": reasoning,
    }


def extract_summary(rows: list[dict[str, Any]], path: Path, args: argparse.Namespace) -> dict[str, Any]:
    meta: dict[str, Any] = {"session_path": str(path)}
    messages: list[dict[str, Any]] = []
    tool_calls: list[dict[str, Any]] = []
    tool_outputs: list[dict[str, Any]] = []
    agent_updates: list[dict[str, Any]] = []
    artifacts: list[str] = []
    token_snapshots: list[dict[str, Any]] = []
    task_complete: dict[str, Any] = {}
    exact_cost = 0.0
    exact_cost_seen = False

    first_ts = iso_to_dt(rows[0].get("timestamp")) if rows else None
    last_ts = iso_to_dt(rows[-1].get("timestamp")) if rows else None
    activity_times = sorted(filter(None, (iso_to_dt(row.get("timestamp")) for row in rows)))
    active_seconds = 60.0 if activity_times else 0.0
    active_bursts = 1 if activity_times else 0
    for earlier, later in zip(activity_times, activity_times[1:]):
        gap = max(0.0, (later - earlier).total_seconds())
        active_seconds += min(gap, 300.0)
        if gap > 300.0:
            active_bursts += 1
    active_work_ms = int(active_seconds * 1000) if activity_times else None

    for row in rows:
        ts = row.get("timestamp")
        typ = row.get("type")
        payload = row.get("payload") or {}

        if typ == "session_meta":
            meta.update({
                "session_id": payload.get("session_id") or payload.get("id"),
                "cwd": payload.get("cwd"),
                "originator": payload.get("originator"),
                "model_provider": payload.get("model_provider"),
                "started_at": payload.get("timestamp") or ts,
            })
            continue

        if typ == "turn_context":
            meta.update({
                "cwd": payload.get("cwd") or meta.get("cwd"),
                "model": payload.get("model") or meta.get("model"),
                "approval_policy": payload.get("approval_policy"),
            })
            continue

        if typ == "response_item":
            ptype = payload.get("type")
            if ptype == "message":
                role = payload.get("role")
                text = text_from_content(payload.get("content"))
                if text.startswith("<environment_context>"):
                    continue
                if text:
                    messages.append({
                        "timestamp": ts,
                        "role": role,
                        "phase": payload.get("phase"),
                        "text": text,
                    })
                    artifacts.extend(extract_paths(text, include_markdown=True))
                usage = payload.get("message", {}).get("usage", {}) if isinstance(payload.get("message"), dict) else {}
                cost = usage.get("cost", {}).get("total") if isinstance(usage.get("cost"), dict) else None
                if isinstance(cost, (int, float)):
                    exact_cost += float(cost)
                    exact_cost_seen = True
            elif ptype == "function_call":
                tool_calls.append({
                    "timestamp": ts,
                    "name": payload.get("name"),
                    "arguments": compact(payload.get("arguments") or "", args.preview_chars),
                    "call_id": payload.get("call_id"),
                })
            elif ptype == "function_call_output":
                output = stringify(payload.get("output") or "")
                tool_outputs.append({
                    "timestamp": ts,
                    "call_id": payload.get("call_id"),
                    "output_preview": compact(output, args.preview_chars),
                })
                artifacts.extend(extract_paths(output, include_markdown=False))
            continue

        if typ == "event_msg":
            event_type = payload.get("type")
            if event_type == "agent_message":
                text = payload.get("message") or ""
                agent_updates.append({"timestamp": ts, "phase": payload.get("phase"), "message": text})
                artifacts.extend(extract_paths(text, include_markdown=True))
            elif event_type == "token_count":
                info = payload.get("info") or {}
                total = info.get("total_token_usage") or info.get("last_token_usage") or {}
                if total:
                    token_snapshots.append(total)
            elif event_type == "task_complete":
                task_complete = {
                    "timestamp": ts,
                    "duration_ms": payload.get("duration_ms"),
                    "time_to_first_token_ms": payload.get("time_to_first_token_ms"),
                    "last_agent_message": payload.get("last_agent_message"),
                }

    latest_usage = token_snapshots[-1] if token_snapshots else {}
    if exact_cost_seen:
        latest_usage = {**latest_usage, "exact_cost_usd": round(exact_cost, 6)}

    tool_counts = Counter(call.get("name") or "unknown" for call in tool_calls)
    session_span_ms = int((last_ts - first_ts).total_seconds() * 1000) if first_ts and last_ts else None
    last_completed_duration_ms = task_complete.get("duration_ms")
    duration_ms = last_completed_duration_ms if last_completed_duration_ms is not None else session_span_ms

    return {
        "meta": meta,
        "time": {
            "first_event": rows[0].get("timestamp") if rows else None,
            "last_event": rows[-1].get("timestamp") if rows else None,
            "session_span_ms": session_span_ms,
            "session_span_human": ms_to_human(session_span_ms),
            "last_completed_duration_ms": last_completed_duration_ms,
            "last_completed_duration_human": ms_to_human(last_completed_duration_ms),
            "time_to_first_token_human": ms_to_human(task_complete.get("time_to_first_token_ms")),
            "active_work_estimate_ms": active_work_ms,
            "active_work_estimate_human": ms_to_human(active_work_ms),
            "active_bursts": active_bursts,
            "active_work_method": "Sum of observed event gaps, with idle gaps capped at 5 minutes.",
        },
        "usage": latest_usage,
        "cost": cost_from_usage(latest_usage, args, meta.get("model")),
        "counts": {
            "events": len(rows),
            "messages": len(messages),
            "user_messages": sum(1 for m in messages if m.get("role") == "user"),
            "assistant_messages": sum(1 for m in messages if m.get("role") == "assistant"),
            "tool_calls": len(tool_calls),
            "agent_updates": len(agent_updates),
        },
        "tool_counts": dict(tool_counts.most_common()),
        "messages": messages[-args.max_messages :],
        "tool_calls": tool_calls[: args.max_tools],
        "tool_outputs": tool_outputs[: args.max_tools],
        "agent_updates": agent_updates[-20:],
        "artifacts": sorted(set(artifacts)),
        "task_complete": task_complete,
    }


def build_demo_summary(case_name: str, args: argparse.Namespace) -> dict[str, Any]:
    if case_name != "social-marketing":
        raise SystemExit(f"Unsupported demo case: {case_name}")

    usage = {
        "input_tokens": 382_400,
        "cached_input_tokens": 246_000,
        "output_tokens": 29_800,
        "reasoning_output_tokens": 8_400,
        "total_tokens": 412_200,
    }
    model = "gpt-5.4"
    return {
        "meta": {
            "session_path": None,
            "session_id": "demo-social-marketing-001",
            "cwd": str(Path.cwd()),
            "originator": "AI Boss Receipt Demo",
            "model_provider": "openai",
            "started_at": "2026-07-11T09:00:00+08:00",
            "model": model,
            "approval_policy": "simulated",
            "display_date": "2026-07-11 · SIMULATED",
            "demo_case": case_name,
        },
        "time": {
            "first_event": "2026-07-11T09:00:00+08:00",
            "last_event": "2026-07-11T09:38:00+08:00",
            "session_span_ms": 38 * 60 * 1000,
            "session_span_human": "38m",
            "last_completed_duration_ms": 38 * 60 * 1000,
            "last_completed_duration_human": "38m",
            "time_to_first_token_human": "1.8s",
        },
        "usage": usage,
        "cost": cost_from_usage(usage, args, model),
        "counts": {
            "events": 268,
            "messages": 12,
            "user_messages": 5,
            "assistant_messages": 7,
            "tool_calls": 42,
            "agent_updates": 6,
        },
        "tool_counts": {
            "social_search": 18,
            "page_open": 12,
            "content_extract": 8,
            "file_write": 4,
        },
        "messages": [
            {
                "timestamp": "2026-07-11T09:00:00+08:00",
                "role": "user",
                "phase": "request",
                "text": "我们的 AI 灵感整理产品快上线了，但我不知道在社媒上应该怎么讲。请帮我找适合的营销话术、视频和选题。",
            },
            {
                "timestamp": "2026-07-11T09:04:00+08:00",
                "role": "assistant",
                "phase": "commentary",
                "text": "我会按用户痛点、视频钩子、产品承诺和可验证证据整理公开内容，而不是只收集热门帖子。",
            },
            {
                "timestamp": "2026-07-11T09:31:00+08:00",
                "role": "assistant",
                "phase": "final",
                "text": "已整理 36 个选题、12 个视频开场、4 条 Key Message 候选和 1 个发布主题；这些仍是方向假设，尚未上线验证。",
            },
            {
                "timestamp": "2026-07-11T09:36:00+08:00",
                "role": "user",
                "phase": "feedback",
                "text": "灵感很多，但四条 Key Message 我都觉得可以，还没有决定产品最应该讲哪一句。",
            },
        ],
        "tool_calls": [
            {"timestamp": "2026-07-11T09:06:00+08:00", "name": "social_search", "arguments": "搜索高互动短视频和公开营销文案"},
            {"timestamp": "2026-07-11T09:14:00+08:00", "name": "content_extract", "arguments": "提取钩子、痛点、承诺和 CTA"},
            {"timestamp": "2026-07-11T09:22:00+08:00", "name": "content_extract", "arguments": "聚类成五条叙事路线"},
            {"timestamp": "2026-07-11T09:29:00+08:00", "name": "file_write", "arguments": "输出选题库、视频脚本和 Key Message 候选"},
        ],
        "tool_outputs": [],
        "agent_updates": [
            {"timestamp": "2026-07-11T09:10:00+08:00", "phase": "research", "message": "已收集并去重 186 条公开内容样本。"},
            {"timestamp": "2026-07-11T09:23:00+08:00", "phase": "synthesis", "message": "形成 5 条叙事路线和 4 条传播承诺。"},
            {"timestamp": "2026-07-11T09:31:00+08:00", "phase": "delivery", "message": "交付方向资产，明确标注尚未产生真实增长结果。"},
        ],
        "artifacts": [
            "01-社媒语料库.csv",
            "02-五条叙事路线.md",
            "03-36个选题.md",
            "04-12个视频开场.md",
            "05-Key-Message候选.md",
        ],
        "task_complete": {
            "timestamp": "2026-07-11T09:38:00+08:00",
            "duration_ms": 38 * 60 * 1000,
            "time_to_first_token_ms": 1800,
            "last_agent_message": "研究完成，等待老板选择 Key Message 并进入内容验证。",
        },
        "demo": {
            "is_simulated": True,
            "sources_scanned": 186,
            "topics": 36,
            "video_hooks": 12,
            "message_directions": 4,
            "campaign_concepts": 1,
            "published_posts": 0,
            "verified_conversions": 0,
        },
    }


def md_table_row(cells: list[Any]) -> str:
    cleaned = [str(c).replace("\n", "<br>").replace("|", "\\|") for c in cells]
    return "| " + " | ".join(cleaned) + " |"


def render_markdown(summary: dict[str, Any], args: argparse.Namespace) -> str:
    meta = summary["meta"]
    usage = summary["usage"]
    cost = summary["cost"]
    lines: list[str] = []
    lines.append("# AI Receipt Evidence")
    lines.append("")
    lines.append("## Session")
    lines.append("")
    lines.append(f"- Session: `{meta.get('session_id') or 'unknown'}`")
    lines.append(f"- Log: `{meta.get('session_path')}`")
    lines.append(f"- CWD: `{meta.get('cwd') or 'unknown'}`")
    lines.append(f"- Model: `{meta.get('model') or 'unknown'}`")
    lines.append(f"- Session span: {summary['time']['session_span_human']}")
    lines.append(f"- Last completed task duration: {summary['time']['last_completed_duration_human']}")
    lines.append(f"- Time to first token: {summary['time']['time_to_first_token_human']}")
    lines.append("")

    lines.append("## Cost And Usage")
    lines.append("")
    if cost.get("status") == "unknown":
        lines.append(f"- Cost: unknown ({cost.get('reason')})")
    elif "usd" in cost:
        lines.append(f"- Cost: ${cost['usd']} ({cost.get('status')}, model: {cost.get('model')})")
        breakdown = cost.get("breakdown_usd") or {}
        if breakdown:
            lines.append(f"  - Uncached input: ${breakdown.get('uncached_input')}")
            lines.append(f"  - Cached input: ${breakdown.get('cached_input')}")
            lines.append(f"  - Output: ${breakdown.get('output')}")
    lines.append(f"- Input tokens: {usage.get('input_tokens', 'unknown')}")
    lines.append(f"- Cached input tokens: {usage.get('cached_input_tokens', 'unknown')}")
    lines.append(f"- Output tokens: {usage.get('output_tokens', 'unknown')}")
    lines.append(f"- Reasoning output tokens: {usage.get('reasoning_output_tokens', 'unknown')}")
    lines.append(f"- Total tokens: {usage.get('total_tokens', 'unknown')}")
    lines.append("")

    lines.append("## Counts")
    lines.append("")
    for key, value in summary["counts"].items():
        lines.append(f"- {key}: {value}")
    lines.append("")

    lines.append("## Tool Calls")
    lines.append("")
    if summary["tool_counts"]:
        for name, count in summary["tool_counts"].items():
            lines.append(f"- `{name}`: {count}")
    else:
        lines.append("- None recorded")
    lines.append("")

    if summary["artifacts"]:
        lines.append("## Artifacts And Paths Mentioned")
        lines.append("")
        for artifact in summary["artifacts"][:80]:
            lines.append(f"- `{artifact}`")
        lines.append("")

    lines.append("## Conversation Preview")
    lines.append("")
    lines.append(md_table_row(["time", "role", "phase", "message"]))
    lines.append(md_table_row(["---", "---", "---", "---"]))
    for msg in summary["messages"]:
        lines.append(md_table_row([
            msg.get("timestamp", ""),
            msg.get("role", ""),
            msg.get("phase", ""),
            compact(msg.get("text", ""), args.preview_chars),
        ]))
    lines.append("")

    lines.append("## Tool Timeline Preview")
    lines.append("")
    lines.append(md_table_row(["time", "tool", "arguments"]))
    lines.append(md_table_row(["---", "---", "---"]))
    for call in summary["tool_calls"]:
        lines.append(md_table_row([call.get("timestamp", ""), call.get("name", ""), call.get("arguments", "")]))
    lines.append("")

    lines.append("## Agent Updates")
    lines.append("")
    for update in summary["agent_updates"]:
        lines.append(f"- {update.get('timestamp')} [{update.get('phase') or ''}] {compact(update.get('message', ''), args.preview_chars)}")
    lines.append("")

    lines.append("## Debrief Draft Checklist")
    lines.append("")
    lines.append("- Boss Summary: write based on the evidence above.")
    lines.append("- ROI: use cost if known; otherwise use tokens, elapsed time, tool calls, and delivered artifacts.")
    lines.append("- Work logic: describe observable steps and tool usage only.")
    lines.append("- SOP: extract a reusable workflow from what worked.")
    lines.append("- Instrumentation gaps: note missing exact price, missing full traces, or missing quality labels.")
    lines.append("")
    return "\n".join(lines)


def _truncate_cell(text: Any, width: int) -> str:
    s = str(text or "")
    if len(s) <= width:
        return s
    return s[: max(0, width - 1)] + "…"


def _receipt_line(left: str = "", right: str = "", width: int = 38) -> str:
    left = _truncate_cell(left, width)
    right = _truncate_cell(right, width)
    if right:
        room = width - len(right)
        left = _truncate_cell(left, max(0, room)).ljust(max(0, room))
        body = left + right
    else:
        body = left.center(width)
    return f"║ {body} ║"


def _receipt_rule(width: int = 38, ch: str = "─") -> str:
    return "╟" + ch * (width + 2) + "╢"


def _fmt_usd(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    return f"${float(value):,.2f}"


def render_receipt(summary: dict[str, Any], args: argparse.Namespace) -> str:
    width = 38
    meta = summary["meta"]
    usage = summary["usage"]
    cost = summary["cost"]
    counts = summary["counts"]
    time = summary["time"]
    title = args.receipt_title.upper()
    date = datetime.now().strftime("%Y-%m-%d %H:%M")
    project = args.project_name or meta.get("cwd") or meta.get("session_id") or "AI task"
    project = Path(project).name if "/" in str(project) else str(project)

    metrics = _visual_metrics(summary, args)
    cost_usd = metrics["api_cost"]
    ai_minutes = metrics["ai_minutes"]
    baseline_min = metrics["baseline_min"]
    time_saved = metrics["time_saved"]
    saved_value = metrics["saved_value"]
    net_value = metrics["net_value"]

    status = "ROI UNKNOWN"
    if net_value is not None:
        status = "ROI POSITIVE" if net_value >= 0 else "ROI NEGATIVE"
    elif cost_usd is not None:
        status = "COST VISIBLE"

    lines = [
        "╔" + "═" * (width + 2) + "╗",
        _receipt_line(title, width=width),
        _receipt_line(date, width=width),
        _receipt_rule(width, "═"),
        _receipt_line("PROJECT", _truncate_cell(project, 16), width),
        _receipt_line("MODEL", meta.get("model") or "unknown", width),
        _receipt_line("SESSION SPAN", time.get("session_span_human") or "unknown", width),
        _receipt_line("TOOL CALLS", counts.get("tool_calls"), width),
        _receipt_line("OUTPUT FILES", len(summary.get("artifacts") or []), width),
        _receipt_rule(width),
        _receipt_line("INPUT TOKENS", f"{int(usage.get('input_tokens') or 0):,}", width),
        _receipt_line("CACHED INPUT", f"{int(usage.get('cached_input_tokens') or 0):,}", width),
        _receipt_line("OUTPUT TOKENS", f"{int(usage.get('output_tokens') or 0):,}", width),
        _receipt_line("REASONING TOK", f"{int(usage.get('reasoning_output_tokens') or 0):,}", width),
        _receipt_rule(width),
    ]

    if cost_usd is not None:
        breakdown = cost.get("breakdown_usd") or {}
        lines.extend([
            _receipt_line("UNCACHED INPUT", _fmt_usd(breakdown.get("uncached_input")), width),
            _receipt_line("CACHED INPUT", _fmt_usd(breakdown.get("cached_input")), width),
            _receipt_line("OUTPUT", _fmt_usd(breakdown.get("output")), width),
            _receipt_line("API ESTIMATE", _fmt_usd(cost_usd), width),
        ])
    else:
        lines.append(_receipt_line("API ESTIMATE", "unknown", width))

    if baseline_min is not None:
        lines.extend([
            _receipt_rule(width),
            _receipt_line("HUMAN BASELINE", f"{baseline_min:.0f}m", width),
            _receipt_line("AI ACTIVE EST.", f"{ai_minutes:.0f}m" if ai_minutes is not None else "unknown", width),
            _receipt_line("TIME SAVED", f"{time_saved:.0f}m" if time_saved is not None else "unknown", width),
        ])
    if saved_value is not None:
        lines.extend([
            _receipt_line("SAVED VALUE", _fmt_usd(saved_value), width),
            _receipt_line("NET VALUE", _fmt_usd(net_value), width),
        ])

    lines.extend([
        _receipt_rule(width),
        _receipt_line(status, width=width),
        _receipt_line("NOT A BILL - API EQUIVALENT", width=width),
        "╚" + "═" * (width + 2) + "╝",
        "",
    ])
    return "\n".join(lines)


def _html(value: Any) -> str:
    return html_lib.escape(str(value if value is not None else ""))


def _file_href(path_value: str | None) -> str | None:
    if not path_value:
        return None
    try:
        path = Path(path_value).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        return path.resolve().as_uri()
    except Exception:
        return None


def _image_data_uri(path: Path) -> str:
    if not path.exists():
        return ""
    if path.suffix == ".b64":
        payload = "".join(path.read_text(encoding="ascii").split())
        return f"data:image/png;base64,{payload}"
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{payload}"


def _html_link(label: str, href: str | None) -> str:
    if not href:
        return ""
    return f'<a href="{_html(href)}">{_html(label)}</a>'


def _evidence_cards(summary: dict[str, Any], args: argparse.Namespace) -> str:
    links: list[str] = []
    file_items = [
        ("原始 session 日志", summary["meta"].get("session_path")),
        ("证据 Markdown", args.output),
        ("证据 JSON", args.json_output),
        ("文本小票", args.receipt_output),
    ]
    for label, path_value in file_items:
        link = _html_link(label, _file_href(path_value))
        if link:
            links.append(f"<li>{link}</li>")
    if not links:
        links.append("<li>本次未指定额外证据文件输出。</li>")

    artifact_items = summary.get("artifacts") or []
    artifact_lines = "".join(f"<li>{_html(Path(item).name or item)}</li>" for item in artifact_items[:6])
    if not artifact_lines:
        artifact_lines = "<li>日志里未识别到明确文件路径。</li>"

    return f"""
      <article class="card source" data-code="RAW"><span class="tag">证据</span><h3>原始数据在哪</h3><ul>{''.join(links)}</ul></article>
      <article class="card source" data-code="OUT"><span class="tag">产物</span><h3>这次交付了什么</h3><ul>{artifact_lines}</ul></article>
    """


def _evidence_inline(summary: dict[str, Any], args: argparse.Namespace) -> str:
    items = [
        ("原始日志", summary["meta"].get("session_path")),
        ("证据 Markdown", args.output),
        ("证据 JSON", args.json_output),
        ("文本小票", args.receipt_output),
    ]
    links = [_html_link(label, _file_href(path_value)) for label, path_value in items]
    return " · ".join(link for link in links if link) or "本次未生成额外凭证文件"


def _reference_cards() -> str:
    refs = [
        ("Claude Receipts", "HTML/实体热敏小票，按模型拆 token 和费用。", "https://github.com/chrishutchinson/claude-receipts"),
        ("cc-receipt", "把 Claude Code 用量做成可分享小票，支持图片/Slack。", "https://github.com/yurukusa/cc-receipt"),
        ("EHS AI Work Receipt", "用小票证明 AI 带来的时间和价值。", "https://www.pocketknifegroup.com/posts/the-ehs-ai-work-receipt-a-prompt-for-demonstrating-the-value-of-your-ai-use"),
        ("Agent Receipts", "把 agent 过程做成可追溯、可审查的收据。", "https://agentreceipts.ai/"),
    ]
    return "".join(
        f'<article class="card source" data-code="{idx:02d}"><span class="tag">参考</span><h3>{_html(title)}</h3><ul><li>{_html(desc)}</li><li><a href="{_html(url)}">打开项目</a></li></ul></article>'
        for idx, (title, desc, url) in enumerate(refs, start=1)
    )


def _display_project(summary: dict[str, Any], args: argparse.Namespace) -> str:
    project = args.project_name or summary["meta"].get("cwd") or summary["meta"].get("session_id") or "AI task"
    return Path(project).name if "/" in str(project) else str(project)


def _rounded_minutes(value: float, step: int = 15) -> float:
    return max(float(step), round(float(value) / step) * step)


def _estimated_human_baseline(summary: dict[str, Any], ai_minutes: float | None) -> tuple[float, str]:
    counts = summary.get("counts") or {}
    tool_calls = int(counts.get("tool_calls") or 0)
    user_messages = int(counts.get("user_messages") or 0)
    artifacts = len(summary.get("artifacts") or [])
    workload_minutes = 30 + min(tool_calls, 200) * 2 + min(artifacts, 12) * 20 + min(user_messages, 30) * 3
    productivity_floor = (ai_minutes or 0) * 2.5
    estimate = _rounded_minutes(min(2400, max(45, workload_minutes, productivity_floor)))
    method = (
        f"娱乐估算：30m 任务理解 + {min(tool_calls, 200)} 个工具动作×2m + "
        f"{min(artifacts, 12)} 个交付物×20m + {min(user_messages, 30)} 轮反馈×3m，"
        "并保证不少于 AI 活跃时间的 2.5 倍。"
    )
    return estimate, method


def _visual_metrics(summary: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    meta = summary["meta"]
    usage = summary["usage"]
    cost = summary["cost"]
    counts = summary["counts"]
    time = summary["time"]
    cost_usd = cost.get("usd") if isinstance(cost, dict) else None
    review_estimates = (summary.get("review") or {}).get("estimates") or {}
    ai_minutes = args.ai_assisted_min
    if ai_minutes is not None:
        ai_method = "使用调用时手动填写的 AI 协作用时。"
    elif review_estimates.get("ai_assisted_min") is not None:
        ai_minutes = float(review_estimates["ai_assisted_min"])
        ai_method = "使用任务复盘中填写的 AI 协作用时估算。"
    else:
        ai_minutes = (time.get("active_work_estimate_ms") or 0) / 60000 if time.get("active_work_estimate_ms") else None
        ai_method = f"按日志活跃区间估算：相邻事件间隔最多计 5 分钟，跨天和长时间空闲不累计；共识别 {time.get('active_bursts') or 0} 个工作片段。"

    baseline_min = args.human_baseline_min
    if baseline_min is not None:
        baseline_method = "使用调用时手动填写的真人基线。"
    elif review_estimates.get("human_baseline_min") is not None:
        baseline_min = float(review_estimates["human_baseline_min"])
        baseline_method = "使用任务复盘中填写的真人工作量估算。"
    else:
        baseline_min, baseline_method = _estimated_human_baseline(summary, ai_minutes)

    if args.hourly_rate_usd is not None:
        hourly_rate = args.hourly_rate_usd
        hourly_method = "使用调用时填写的岗位时薪。"
    elif review_estimates.get("hourly_rate_usd") is not None:
        hourly_rate = float(review_estimates["hourly_rate_usd"])
        hourly_method = "使用任务复盘中填写的岗位时薪。"
    else:
        hourly_rate = 60.0
        hourly_method = "娱乐估算默认按知识工作者 / 独立顾问 $60 每小时计算。"
    time_saved = baseline_min - ai_minutes if baseline_min is not None and ai_minutes is not None else None
    saved_value = (time_saved / 60 * hourly_rate) if time_saved is not None and hourly_rate else None
    net_value = saved_value - cost_usd if saved_value is not None and cost_usd is not None else None
    breakdown = cost.get("breakdown_usd") or {}
    total_tokens = int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
    return {
        "project": _display_project(summary, args),
        "model": meta.get("model") or "unknown",
        "date": meta.get("display_date") or datetime.now().strftime("%Y-%m-%d %H:%M"),
        "session_span": time.get("session_span_human") or "unknown",
        "tool_calls": counts.get("tool_calls") or 0,
        "output_files": len(summary.get("artifacts") or []),
        "input_tokens": int(usage.get("input_tokens") or 0),
        "cached_input_tokens": int(usage.get("cached_input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "reasoning_output_tokens": int(usage.get("reasoning_output_tokens") or 0),
        "total_tokens": total_tokens,
        "uncached_cost": breakdown.get("uncached_input"),
        "cached_cost": breakdown.get("cached_input"),
        "output_cost": breakdown.get("output"),
        "api_cost": cost_usd,
        "baseline_min": baseline_min,
        "ai_minutes": ai_minutes,
        "baseline_method": baseline_method,
        "ai_method": ai_method,
        "hourly_rate": hourly_rate,
        "hourly_method": hourly_method,
        "time_saved": time_saved,
        "saved_value": saved_value,
        "net_value": net_value,
        "roi": "ROI POSITIVE" if net_value is not None and net_value >= 0 else ("REVIEW NEEDED" if net_value is not None else "ROI UNKNOWN"),
    }


def _clip_text(value: Any, limit: int = 180) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _message_for_role(summary: dict[str, Any], role: str, *, last: bool = False) -> str:
    messages = [item.get("text") for item in summary.get("messages") or [] if item.get("role") == role and item.get("text")]
    if not messages:
        return ""
    return _clip_text(messages[-1] if last else messages[0])


def _review_items(summary: dict[str, Any], key: str) -> list[Any]:
    value = (summary.get("review") or {}).get(key)
    return value if isinstance(value, list) else []


def _receipt_notes(summary: dict[str, Any]) -> dict[str, str]:
    review = summary.get("review") or {}
    authored = review.get("receipt") if isinstance(review.get("receipt"), dict) else {}
    improvements = _review_items(summary, "improvements")
    pitfalls = _review_items(summary, "pitfalls")
    praise = _review_items(summary, "praise")

    def item_text(items: list[Any], *keys: str) -> str:
        if not items:
            return ""
        item = items[0]
        if isinstance(item, dict):
            for key in keys:
                if item.get(key):
                    return str(item[key])
            return ""
        return str(item)

    artifacts = len(summary.get("artifacts") or [])

    def receipt_text(value: Any) -> str:
        return " ".join(str(value).split()).strip()

    return {
        "refund": receipt_text(
            authored.get("refund") or item_text(improvements, "title", "text") or item_text(pitfalls, "text", "title") or "验收标准待补",
        ),
        "tip": receipt_text(
            authored.get("tip") or item_text(praise, "title", "text") or (f"{artifacts} 个交付已留档" if artifacts else "过程证据已留档"),
        ),
        "verified": receipt_text(authored.get("verified") or "日志 · Token · 文件"),
        "boss_note": receipt_text(authored.get("boss_note") or "先定验收，再开工"),
    }


def _numbered_asset_items(items: list[Any], fallback: list[str]) -> str:
    values = items or fallback
    rows: list[str] = []
    for index, item in enumerate(values[:6], start=1):
        text = item.get("text") if isinstance(item, dict) else item
        if not text:
            continue
        rows.append(f"<li><b>{index}</b><span>{_html(_clip_text(text, 220))}</span></li>")
    return "".join(rows) or "<li><b>1</b><span>本次暂无足够记录，建议在交付时补写。</span></li>"


def _feedback_html(items: list[Any], fallback: list[tuple[str, str]]) -> str:
    values: list[Any] = items or [{"title": title, "detail": detail} for title, detail in fallback]
    rows: list[str] = []
    for item in values[:5]:
        if isinstance(item, dict):
            title = item.get("title") or item.get("text") or "本次观察"
            detail = item.get("detail") or item.get("reason") or ""
        else:
            title, detail = str(item), ""
        rows.append(
            f'<div class="feedback-item"><strong>{_html(_clip_text(title, 80))}</strong>'
            f'<p>{_html(_clip_text(detail, 240))}</p></div>'
        )
    return "".join(rows)


def _decision_path_html(summary: dict[str, Any]) -> str:
    authored = _review_items(summary, "decision_path")
    steps: list[dict[str, str]] = []
    if authored:
        for index, item in enumerate(authored[:6], start=1):
            if isinstance(item, dict):
                steps.append({
                    "phase": str(item.get("phase") or f"步骤 {index}"),
                    "title": str(item.get("title") or "工作节点"),
                    "summary": str(item.get("summary") or item.get("detail") or ""),
                    "evidence": str(item.get("evidence") or "AI 复盘摘要"),
                })
    if not steps:
        first_user = _message_for_role(summary, "user") or "读取任务目标与上下文"
        last_assistant = _message_for_role(summary, "assistant", last=True) or summary.get("task_complete", {}).get("last_agent_message") or "形成交付并说明下一步"
        tool_counts = summary.get("tool_counts") or {}
        top_tools = "、".join(name for name, _ in list(tool_counts.items())[:3]) or "对话与本地分析"
        artifacts = summary.get("artifacts") or []
        updates = summary.get("agent_updates") or []
        evidence_text = updates[-1].get("message") if updates else f"记录了 {summary.get('counts', {}).get('tool_calls', 0)} 次工具调用"
        steps = [
            {"phase": "01 · 定义目标", "title": "把原始需求改写成任务", "summary": first_user, "evidence": "INPUT · 用户原始需求"},
            {"phase": "02 · 拆解问题", "title": "确认范围、限制与验收方式", "summary": "根据上下文拆出可以执行和复核的工作节点。", "evidence": "METHOD · 决策摘要"},
            {"phase": "03 · 执行动作", "title": "调用工具并推进任务", "summary": f"本次主要使用：{top_tools}。", "evidence": f"ACTION · {summary.get('counts', {}).get('tool_calls', 0)} 次调用"},
            {"phase": "04 · 保留证据", "title": "把过程记录成可回看的节点", "summary": evidence_text, "evidence": "EVIDENCE · 日志与更新"},
            {"phase": "05 · 形成交付", "title": "把结果整理成可接手的产物", "summary": last_assistant, "evidence": f"OUTPUT · {len(artifacts)} 个文件"},
            {"phase": "06 · 复盘留白", "title": "标出风险与未验证结论", "summary": "区分已经完成的交付、仍需人工复核的判断，以及尚未出现的业务结果。", "evidence": "RISK · 不把判断当事实"},
        ]
    return "".join(
        '<article class="path-step">'
        f'<span class="phase">{_html(_clip_text(step["phase"], 40))}</span>'
        f'<h4>{_html(_clip_text(step["title"], 80))}</h4>'
        f'<p>{_html(_clip_text(step["summary"], 240))}</p>'
        f'<small>{_html(_clip_text(step["evidence"], 90))}</small>'
        '</article>'
        for step in steps
    )


def _raw_log_html(summary: dict[str, Any]) -> str:
    calls = summary.get("tool_calls") or []
    rows: list[str] = []
    for item in calls[:8]:
        timestamp = str(item.get("timestamp") or "")
        display_time = timestamp.split("T", 1)[-1][:5] if "T" in timestamp else "--:--"
        rows.append(
            f'<div class="raw-item"><time>{_html(display_time)}</time>'
            f'<code>{_html(item.get("name") or "tool")}</code>'
            f'<span>{_html(_clip_text(item.get("arguments"), 220))}</span></div>'
        )
    if not rows:
        return '<div class="raw-item"><time>--:--</time><code>log</code><span>本次日志里没有可展示的工具调用。</span></div>'
    return "".join(rows)


def _handoff_html(summary: dict[str, Any]) -> str:
    authored = _review_items(summary, "handoff")
    rows: list[tuple[str, str, str]] = []
    for item in authored[:7]:
        if isinstance(item, dict):
            rows.append((str(item.get("status") or "待确认"), str(item.get("item") or item.get("text") or ""), str(item.get("owner") or "待定")))
    if not rows:
        artifacts = summary.get("artifacts") or []
        delivery = _message_for_role(summary, "assistant", last=True) or summary.get("task_complete", {}).get("last_agent_message") or "任务已结束，交付摘要待补"
        rows = [
            ("已完成", f"识别到 {len(artifacts)} 个交付文件；{_clip_text(delivery, 150)}", "AI"),
            ("待老板", "确认核心判断、质量标准和是否进入下一轮。", "你"),
            ("待复核", "核对重要结论、外部证据和最终文件是否符合真实用途。", "AI + 你"),
            ("下一轮", "把反馈、业务结果和新的约束交回 AI，更新 SOP。", "复盘"),
        ]
    return "".join(
        f'<div class="handoff-row"><span>{_html(_clip_text(status, 30))}</span>'
        f'<p>{_html(_clip_text(item, 240))}</p><strong>{_html(_clip_text(owner, 40))}</strong></div>'
        for status, item, owner in rows
    )


def render_html(summary: dict[str, Any], args: argparse.Namespace) -> str:
    m = _visual_metrics(summary, args)
    receipt_notes = _receipt_notes(summary)
    fmt_int = lambda n: f"{int(n):,}"
    def fmt_min(value: float | None) -> str:
        if value is None:
            return "约 0m"
        minutes = int(round(float(value)))
        if minutes < 60:
            return f"约 {minutes}m"
        hours, remainder = divmod(minutes, 60)
        return f"约 {hours}h {remainder}m" if remainder else f"约 {hours}h"
    fmt_money = lambda n: "--" if n is None else f"${float(n):,.2f}"
    review = summary.get("review") or {}
    first_user = _message_for_role(summary, "user") or "本次任务目标未从日志中识别，请在复盘 JSON 中补充。"
    last_assistant = _message_for_role(summary, "assistant", last=True) or summary.get("task_complete", {}).get("last_agent_message") or "本次交付摘要未从日志中识别。"
    counts = summary.get("counts") or {}
    artifacts = summary.get("artifacts") or []
    tool_counts = summary.get("tool_counts") or {}
    top_tools = "、".join(name for name, _ in list(tool_counts.items())[:4]) or "未识别到工具调用"
    sop_fallback = [
        "先把原始需求改写成目标、受众、约束和验收标准。",
        f"按任务需要调用工具推进；本次主要使用：{top_tools}。",
        "交付前分开检查事实、判断、风险和未验证项。",
        "结束时留下文件、决策摘要、复盘和下一次可直接复用的派活方式。",
    ]
    memory_fallback = [
        f"本次任务目标：{first_user}",
        f"本次主要工具：{top_tools}。",
        f"本次识别到 {len(artifacts)} 个交付文件。",
        f"下一次优先续接：{last_assistant}",
    ]
    pitfall_fallback = [
        "人工基线和时薪若未填写，就不能把时间价值当作真实 ROI。" if m["baseline_min"] is None else "人工基线来自估算，应在真实项目中换成岗位工时或供应商报价。",
        "API 费用是等价估算，不等于 ChatGPT 或 Codex 订阅账单。",
        "日志能证明过程发生过，但不能自动证明业务结论正确。",
        "最终业务结果通常不在任务日志里，交付后仍需回收真实反馈。",
    ]
    praise_fallback = [
        ("你把任务推进到了明确交付", f"日志识别到 {len(artifacts)} 个文件和 {counts.get('tool_calls', 0)} 次工具调用，不只停在聊天建议。"),
        ("你愿意持续给反馈", f"本次有 {counts.get('user_messages', 0)} 次用户输入，说明你没有把任务一次性丢给 AI 后完全放手。"),
        ("你保留了复核空间", "任务结束后仍然可以从日志、文件和成本口径回看，而不是只剩一个无法解释的结果。"),
    ]
    improvement_fallback = [
        ("开工前先写什么算做好", "把目标受众、验收标准和必须给证据的结论集中写在第一条派活里。"),
        ("中途只守住关键拍板点", "方向选择、外部发布和不可逆动作必须回来问你，其他步骤让 AI 自主推进。"),
        ("交付后补上真实结果", "模型日志只能说明做了什么；效果、收入和用户反馈要另外回收，才能形成完整复盘。"),
    ]
    next_prompt = review.get("next_prompt") or "先别急着执行。请先复述任务目标、目标受众、验收标准、关键风险，以及哪些节点需要我决定；执行中保留证据，交付时分开说明已验证、未验证和下次可以直接复用的部分。"
    template = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AI 工作小票 - __PROJECT__</title>
  <style>
    :root { --ink:#1c1a17; --paper:#fbf5e6; --field:#151714; --panel:#1e211d; --line:#34392f; --green:#83d66f; --red:#f06f52; --blue:#64a8ff; --yellow:#f4c95d; --pink:#ff8ec7; }
    * { box-sizing: border-box; }
    body { margin:0; min-height:100vh; color:var(--paper); background:linear-gradient(90deg,rgba(255,255,255,.025) 1px,transparent 1px) 0 0/28px 28px,linear-gradient(0deg,rgba(255,255,255,.025) 1px,transparent 1px) 0 0/28px 28px,var(--field); font-family:"Courier New", Menlo, monospace; letter-spacing:0; }
    main { width:min(1280px,100%); margin:0 auto; padding:28px; display:grid; grid-template-columns:minmax(340px,440px) 1fr; gap:28px; align-items:start; }
    .receipt-wrap { position:sticky; top:24px; display:grid; justify-items:center; gap:18px; }
    .receipt { width:min(420px,100%); color:var(--ink); background:var(--paper); box-shadow:18px 18px 0 #0c0b09,0 28px 70px rgba(0,0,0,.42); padding:30px 28px 34px; position:relative; border:1px solid rgba(0,0,0,.1); transform:rotate(-.6deg); }
    .receipt:before,.receipt:after { content:""; position:absolute; left:0; right:0; height:16px; background:linear-gradient(135deg,transparent 50%,var(--paper) 50%) 0 0/16px 16px,linear-gradient(225deg,transparent 50%,var(--paper) 50%) 0 0/16px 16px; }
    .receipt:before { top:-15px; transform:rotate(180deg); } .receipt:after { bottom:-15px; }
    .logo { width:70px; height:34px; margin:0 auto 18px; background:repeating-linear-gradient(90deg,#111 0 8px,transparent 8px 12px); clip-path:polygon(18% 100%,18% 42%,31% 42%,31% 16%,43% 16%,43% 0,58% 0,58% 16%,70% 16%,70% 42%,83% 42%,83% 100%); }
    h1 { margin:0 0 8px; text-align:center; font-size:23px; line-height:1.05; }
    .sub { text-align:center; color:#7a7264; font-size:12px; line-height:1.45; margin-bottom:20px; }
    .rule { border-top:2px solid var(--ink); margin:16px 0; } .dash { border-top:1px dashed rgba(28,26,23,.55); margin:14px 0; }
    .row { display:flex; justify-content:space-between; gap:14px; padding:5px 0; font-size:14px; line-height:1.25; }
    .row small { color:#7a7264; font-size:11px; } .amount { text-align:right; white-space:nowrap; } .review-row { display:grid; grid-template-columns:1fr; gap:6px; padding:11px 0; border-bottom:1px dotted rgba(28,26,23,.35); } .review-row:last-of-type { border-bottom:0; } .review-row > span:first-child { display:flex; justify-content:space-between; align-items:baseline; gap:12px; font-weight:700; } .review-row > span:first-child br { display:none; } .review-row .amount { width:100%; max-width:none; text-align:left; white-space:normal; overflow-wrap:anywhere; font-family:var(--sans); font-size:11px; line-height:1.6; font-weight:700; } .total { font-size:21px; font-weight:800; padding-top:8px; }
    .stamp { border:2px solid var(--ink); display:inline-block; padding:6px 9px; transform:rotate(-3deg); margin:8px 0 2px; font-weight:800; background:rgba(131,214,111,.3); }
    .barcode { height:46px; margin-top:16px; background:repeating-linear-gradient(90deg,#111 0 3px,transparent 3px 7px,#111 7px 9px,transparent 9px 13px,#111 13px 18px,transparent 18px 23px); opacity:.86; }
    .actions { display:flex; gap:10px; justify-content:center; flex-wrap:wrap; } button { border:1px solid #51483d; background:#25211b; color:var(--paper); min-height:40px; padding:0 14px; border-radius:6px; cursor:pointer; font:inherit; } .primary { background:var(--green); color:var(--field); border-color:#4d9444; font-weight:800; }
    .panel { display:grid; gap:16px; } .title { display:flex; justify-content:space-between; align-items:flex-end; border-bottom:1px solid var(--line); padding-bottom:16px; }
    .eyebrow { display:block; color:var(--green); font-size:12px; font-weight:800; margin-bottom:10px; letter-spacing:0; }
    .title h2 { margin:0; font-size:clamp(34px,4.5vw,58px); line-height:.94; max-width:760px; } .pill { color:var(--field); background:var(--yellow); border:1px solid #8c6a20; padding:7px 10px; border-radius:6px; font-size:12px; font-weight:800; white-space:nowrap; }
    .briefing { border:1px solid #46503d; background:linear-gradient(135deg,rgba(100,168,255,.15),rgba(131,214,111,.09) 52%,rgba(244,201,93,.08)),var(--panel); border-radius:8px; padding:20px; display:grid; grid-template-columns:1fr 150px; gap:20px; align-items:center; }
    .brief-label { display:inline-block; color:var(--green); font-size:11px; font-weight:800; margin-bottom:10px; }
    .briefing h3 { margin:0 0 9px; color:var(--paper); font-size:23px; line-height:1.22; max-width:720px; } .briefing p { margin:0; color:#bdb4a6; line-height:1.55; font-size:13px; }
    .verdict { border-left:1px dashed #5b6254; padding-left:18px; text-align:center; } .verdict small { display:block; color:#aaa08f; font-size:10px; margin-bottom:8px; } .verdict strong { display:block; color:var(--field); background:var(--green); border-radius:6px; padding:11px 8px; font-size:14px; line-height:1.25; }
    .metrics { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; }
    .box,.card { border:1px solid var(--line); background:var(--panel); border-radius:8px; padding:15px; color:#d8cebe; }
    .box .label { color:#aaa08f; font-size:10px; margin-bottom:9px; } .box .value { font-size:21px; color:var(--paper); line-height:1.08; overflow-wrap:anywhere; } .box .hint { margin-top:8px; color:#80796d; font-size:9px; }
    .priority-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; }
    .priority { min-height:150px; border:1px solid var(--line); border-radius:8px; background:var(--panel); padding:16px; position:relative; overflow:hidden; }
    .priority:after { content:attr(data-code); position:absolute; right:10px; top:8px; color:rgba(251,245,230,.08); font-size:34px; font-weight:800; }
    .priority .kicker { display:inline-block; color:var(--field); background:var(--yellow); border-radius:4px; padding:4px 7px; font-size:10px; font-weight:800; margin-bottom:13px; }
    .priority.manager .kicker { background:var(--blue); } .priority.next .kicker { background:var(--pink); }
    .priority h3 { margin:0 0 8px; max-width:90%; font-size:17px; line-height:1.25; color:var(--paper); } .priority p { margin:0; color:#aaa294; font-size:12px; line-height:1.55; }
    .next-brief { display:grid; grid-template-columns:116px 1fr; gap:16px; align-items:center; border:1px solid #66552c; background:linear-gradient(90deg,rgba(244,201,93,.14),rgba(255,142,199,.05)),var(--panel); border-radius:8px; padding:15px 17px; }
    .next-brief span { color:var(--yellow); font-size:11px; font-weight:800; } .next-brief strong { color:var(--paper); font-size:14px; line-height:1.5; }
    .detail-drawer { border:1px solid var(--line); border-radius:8px; background:#191b18; overflow:hidden; }
    .detail-drawer > summary { list-style:none; min-height:74px; padding:15px 17px; display:grid; grid-template-columns:1fr auto 34px; gap:16px; align-items:center; cursor:pointer; user-select:none; }
    .detail-drawer > summary::-webkit-details-marker { display:none; } .summary-title small { display:block; color:var(--green); font-size:10px; font-weight:800; margin-bottom:5px; } .summary-title strong { display:block; color:var(--paper); font-size:17px; }
    .summary-meta { color:#8f887c; font-size:11px; } .chevron { width:30px; height:30px; display:grid; place-items:center; border:1px solid #4a5045; border-radius:50%; color:var(--paper); font-size:20px; transition:transform .2s ease,background .2s ease; }
    .detail-drawer[open] .chevron { transform:rotate(45deg); background:var(--green); color:var(--field); }
    .detail-shell { border-top:1px solid var(--line); padding:14px; }
    .tabbar { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:7px; padding:5px; border:1px solid var(--line); background:#121411; border-radius:7px; }
    .tab-button { min-height:48px; padding:7px 9px; border:0; border-radius:5px; background:transparent; color:#938b7f; font-size:11px; line-height:1.2; }
    .tab-button strong { display:block; color:inherit; font-size:12px; margin-bottom:4px; } .tab-button[aria-selected="true"] { background:var(--paper); color:var(--ink); }
    .tab-panel { display:none; padding-top:12px; } .tab-panel.active { display:block; animation:reveal .2s ease both; } @keyframes reveal { from { opacity:0; transform:translateY(4px); } to { opacity:1; transform:none; } }
    .detail-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; } .detail-grid.three { grid-template-columns:repeat(3,minmax(0,1fr)); }
    .token-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:8px; margin-bottom:10px; } .token { border:1px solid var(--line); border-radius:7px; background:var(--panel); padding:12px; } .token span { display:block; color:#8f887c; font-size:9px; margin-bottom:7px; } .token strong { display:block; color:var(--paper); font-size:16px; overflow-wrap:anywhere; }
    .money-list { margin:0; padding:0; list-style:none; display:grid; gap:8px; } .money-list li { display:flex; justify-content:space-between; gap:12px; border-bottom:1px dashed #3c4038; padding-bottom:7px; font-size:11px; } .money-list li:last-child { border-bottom:0; padding-bottom:0; }
    .steps { border:1px solid var(--line); border-radius:8px; overflow:hidden; background:var(--panel); } .step { display:grid; grid-template-columns:42px 1fr; border-top:1px solid var(--line); min-height:58px; } .step:first-child { border-top:0; } .step b { display:grid; place-items:center; color:var(--field); background:var(--green); } .step div { padding:12px 14px; color:#d8cebe; line-height:1.45; }
    .card { position:relative; min-height:160px; overflow:hidden; } .card:after { content:attr(data-code); position:absolute; right:10px; top:10px; color:rgba(251,245,230,.1); font-size:28px; font-weight:800; transform:rotate(6deg); }
    .tag { display:inline-block; color:var(--field); background:var(--yellow); padding:4px 7px; border-radius:5px; font-size:10px; font-weight:800; margin-bottom:12px; } .refund .tag{background:var(--red)} .tip .tag{background:var(--green)} .verify .tag{background:var(--blue)}
    .card h3 { margin:0 0 12px; font-size:16px; line-height:1.2; max-width:86%; } .card ul,.card ol { margin:0; padding-left:18px; display:grid; gap:7px; font-size:12px; line-height:1.45; }
    .card a { color:var(--blue); text-decoration:none; border-bottom:1px solid rgba(100,168,255,.55); overflow-wrap:anywhere; } .source { min-height:150px; }
    .proof-pocket { margin-top:10px; border:1px dashed #444a40; border-radius:7px; overflow:hidden; } .proof-pocket > summary { cursor:pointer; list-style:none; padding:13px 14px; color:#aaa294; font-size:11px; } .proof-pocket > summary::-webkit-details-marker { display:none; } .proof-pocket[open] > summary { color:var(--paper); border-bottom:1px dashed #444a40; } .sources { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; padding:10px; }
    @media (max-width:1120px){ .metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.priority-grid{grid-template-columns:1fr}.priority{min-height:0} }
    @media (max-width:980px){ main{display:flex;flex-direction:column;padding:18px}.panel{order:1}.receipt-wrap{order:2;position:relative;top:0}.receipt{transform:none}.title{align-items:flex-start;flex-direction:column;gap:12px}.briefing{grid-template-columns:1fr}.verdict{border-left:0;border-top:1px dashed #5b6254;padding:14px 0 0;text-align:left}.verdict strong{display:inline-block;min-width:140px;text-align:center}.detail-drawer > summary{grid-template-columns:1fr 34px}.summary-meta{display:none}.detail-grid,.detail-grid.three,.sources{grid-template-columns:1fr} }
    @media (max-width:560px){ .metrics,.token-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.next-brief{grid-template-columns:1fr;gap:6px}.tabbar{display:flex;overflow-x:auto}.tab-button{min-width:130px}.title h2{font-size:38px} }
    @media print{ body{background:white}.panel,.actions{display:none}main{display:block;padding:0}.receipt{box-shadow:none;border:0;width:80mm;margin:0 auto} }
  </style>
</head>
<body>
<main>
  <section class="receipt-wrap">
    <article class="receipt" id="receipt">
      <div class="logo"></div>
      <h1>BOSS RECEIPT</h1>
      <div class="sub">你的 AI 管理秘书已结账<br>__DATE__</div>
      <div class="rule"></div>
      <div class="row"><span>项目</span><strong>__PROJECT__</strong></div>
      <div class="row"><span>秘书</span><span class="amount">管理复盘秘书</span></div>
      <div class="row"><span>模型</span><span class="amount">__MODEL__</span></div>
      <div class="row"><span>协作时长</span><span class="amount">__SPAN__</span></div>
      <div class="row"><span>工具调用</span><span class="amount">__TOOLS__</span></div>
      <div class="row"><span>交付文件</span><span class="amount">__FILES__</span></div>
      <div class="dash"></div>
      <div class="row"><span>Input tokens<br><small>uncached + cached</small></span><span class="amount">__INPUT__</span></div>
      <div class="row"><span>Cached input</span><span class="amount">__CACHED__</span></div>
      <div class="row"><span>Output tokens</span><span class="amount">__OUTPUT__</span></div>
      <div class="row"><span>Reasoning tokens<br><small>included in output</small></span><span class="amount">__REASONING__</span></div>
      <div class="dash"></div>
      <div class="row"><span>Uncached input</span><span class="amount">__UNCACHED_COST__</span></div>
      <div class="row"><span>Cached input</span><span class="amount">__CACHED_COST__</span></div>
      <div class="row"><span>Output</span><span class="amount">__OUTPUT_COST__</span></div>
      <div class="row total"><span>API estimate</span><span class="amount">__API_COST__</span></div>
      <div class="dash"></div>
      <div class="row"><span>Human baseline</span><span class="amount">__BASELINE__</span></div>
      <div class="row"><span>AI assisted</span><span class="amount">__AI_MIN__</span></div>
      <div class="row"><span>Time saved</span><span class="amount">__SAVED__</span></div>
      <div class="row"><span>Saved value</span><span class="amount">__SAVED_VALUE__</span></div>
      <div class="row total"><span>Net value</span><span class="amount">__NET__</span></div>
      <div class="rule"></div>
      <div class="stamp">__ROI__</div>
      <div class="dash"></div>
      <div class="row review-row"><span>退款项<br><small>这次哪里没做好</small></span><span class="amount">__REFUND_ITEM__</span></div>
      <div class="row review-row"><span>小费项<br><small>哪里超出预期</small></span><span class="amount">__TIP_ITEM__</span></div>
      <div class="row review-row"><span>复核章<br><small>哪些证据已核</small></span><span class="amount">__VERIFICATION_ITEM__</span></div>
      <div class="row review-row"><span>小 V 批注<br><small>下次怎么带更好</small></span><span class="amount">__SECRETARY_NOTE__</span></div>
      <div class="barcode"></div>
      <div class="sub" style="margin-top:14px">不是账单 · 是一次 AI 管理复盘</div>
    </article>
    <div class="actions"><button class="primary" id="saveImageBtn">保存小票图片</button><button onclick="window.print()">打印小票</button></div>
  </section>
  <section class="panel">
    <div class="title"><div><span class="eyebrow">AI 管理秘书台 · 30 秒总览</span><h2>老板先看重点</h2></div><span class="pill">BOSS VIEW</span></div>
    <div class="briefing">
      <div><span class="brief-label">秘书一句话</span><h3>你把一次 AI 协作，变成了可回看、可复核、可复用的管理资产。</h3><p>先看成果、花费和风险。只有需要追责、学习或复用时，再展开下面的完整明细。</p></div>
      <div class="verdict"><small>本次老板判断</small><strong>__VERDICT__</strong></div>
    </div>
    <div class="metrics">
      <div class="box"><div class="label">交付结果</div><div class="value">__FILES__ 项</div><div class="hint">可打开 / 可保存</div></div>
      <div class="box"><div class="label">API 等价费用</div><div class="value">__COST_FOCUS__</div><div class="hint">不是订阅账单</div></div>
      <div class="box"><div class="label">协作时长</div><div class="value">__SPAN__</div><div class="hint">从任务日志计算</div></div>
      <div class="box"><div class="label">可复用资产</div><div class="value">1 份 SOP</div><div class="hint">下次可直接派活</div></div>
    </div>
    <div class="priority-grid">
      <article class="priority" data-code="01"><span class="kicker">你们做成了什么</span><h3>把协作过程做成一张管理小票</h3><p>结果、成本、证据、风险和下一步被放进同一个可展示页面，不再只剩聊天记录。</p></article>
      <article class="priority manager" data-code="02"><span class="kicker">你棒在哪里</span><h3>你主动要回了理解权和审查权</h3><p>你没有只催 AI 交结果，还要求它解释过程、留下证据，并把经验沉淀成方法。</p></article>
      <article class="priority next" data-code="03"><span class="kicker">老板最该盯</span><h3>成本是否可信，关键判断是否复核</h3><p>费用口径、核心结论和交付质量，是扩大使用前最值得追问的三件事。</p></article>
    </div>
    <div class="next-brief"><span>下次派活先说</span><strong>“这份成果给谁看、什么算做好、哪些结论必须给证据。”</strong></div>
    <details class="detail-drawer" id="detailDrawer">
      <summary><span class="summary-title"><small>老板想追细节时</small><strong>打开完整复盘</strong></span><span class="summary-meta">费用 · 路径 · 审计 · SOP · 原始凭证</span><span class="chevron">+</span></summary>
      <div class="detail-shell">
        <div class="tabbar" role="tablist" aria-label="老板复盘明细">
          <button class="tab-button" type="button" role="tab" aria-selected="true" data-tab="value"><strong>值不值</strong>费用与效率</button>
          <button class="tab-button" type="button" role="tab" aria-selected="false" data-tab="path"><strong>怎么做</strong>AI 工作路径</button>
          <button class="tab-button" type="button" role="tab" aria-selected="false" data-tab="quality"><strong>靠不靠谱</strong>退款与复核</button>
          <button class="tab-button" type="button" role="tab" aria-selected="false" data-tab="manage"><strong>下次怎么管</strong>追问与 SOP</button>
        </div>
        <section class="tab-panel active" data-panel="value">
          <div class="token-grid">
            <div class="token"><span>总 tokens</span><strong>__TOTAL_TOKENS__</strong></div>
            <div class="token"><span>Input</span><strong>__INPUT__</strong></div>
            <div class="token"><span>Cached</span><strong>__CACHED__</strong></div>
            <div class="token"><span>Output</span><strong>__OUTPUT__</strong></div>
          </div>
          <div class="detail-grid">
            <article class="card" data-code="$"><span class="tag">费用口径</span><h3>按官方 API 单价做等价估算</h3><ul class="money-list"><li><span>未缓存输入</span><strong>__UNCACHED_COST__</strong></li><li><span>缓存输入</span><strong>__CACHED_COST__</strong></li><li><span>输出</span><strong>__OUTPUT_COST__</strong></li><li><span>合计</span><strong>__API_COST__</strong></li></ul></article>
            <article class="card" data-code="ROI"><span class="tag">效率判断</span><h3>省下的不是时间，是沟通轮次</h3><ul><li>人工基线：__BASELINE__</li><li>AI 协作：__AI_MIN__</li><li>预计节省：__SAVED__</li><li>价值估算：__SAVED_VALUE__</li></ul></article>
          </div>
        </section>
        <section class="tab-panel" data-panel="path">
          <div class="detail-grid">
            <div class="steps">
              <div class="step"><b>1</b><div>读目标和上下文，把模糊意图翻译成任务。</div></div>
              <div class="step"><b>2</b><div>调用工具查证、生成，并保留过程证据。</div></div>
              <div class="step"><b>3</b><div>检查结果，把成本、风险和交付归档。</div></div>
              <div class="step"><b>4</b><div>提炼 SOP，让下一次不必从头沟通。</div></div>
            </div>
            <article class="card" data-code="LEARN"><span class="tag">老板偷师</span><h3>人可以学走的汇报逻辑</h3><ul><li>先说结论，再给过程。</li><li>事实、判断和风险分开讲。</li><li>结尾给下一步和可复用模板。</li></ul></article>
          </div>
        </section>
        <section class="tab-panel" data-panel="quality">
          <div class="detail-grid three">
            <article class="card refund" data-code="-1"><span class="tag">退款项</span><h3>这次哪里要扣分</h3><ul><li>费用是 API 等价估算，不是真实账单。</li><li>复杂判断仍要人工复核。</li><li>证据入口要持续保留。</li></ul></article>
            <article class="card tip" data-code="+1"><span class="tag">小费项</span><h3>哪里值得表扬</h3><ul><li>成本、产物和风险放在一张票。</li><li>抽象协作变成可展示页面。</li><li>一次任务沉淀成默认 Skill。</li></ul></article>
            <article class="card verify" data-code="OK"><span class="tag">复核章</span><h3>哪些已经核对</h3><ul><li>日志已读取。</li><li>工具和 token 已统计。</li><li>页面可打开，小票可保存。</li></ul></article>
          </div>
        </section>
        <section class="tab-panel" data-panel="manage">
          <div class="detail-grid three">
            <article class="card" data-code="Q"><span class="tag">老板追问</span><h3>下次开工先问 3 句</h3><ol><li>这张成果给谁看？</li><li>什么算“做得好”？</li><li>哪些判断必须有证据？</li></ol></article>
            <article class="card" data-code="AI"><span class="tag">员工档案</span><h3>这个 AI 适合怎么用</h3><ul><li>擅长结构化复盘和展示件。</li><li>需要明确的审美与验收标准。</li><li>适合做秘书，不适合无人监督。</li></ul></article>
            <article class="card" data-code="SOP"><span class="tag">可复用 SOP</span><h3>下次照这张派活</h3><ol><li>先交代用途、观众、口径。</li><li>中途保留证据、风险、版本。</li><li>结尾收小票、追问和模板。</li></ol></article>
          </div>
          <details class="proof-pocket"><summary>查看原始凭证和相似项目（需要核对时再开）</summary><div class="sources">__EVIDENCE_CARDS____REFERENCE_CARDS__</div></details>
        </section>
      </div>
    </details>
  </section>
</main>
<script>
function saveReceiptImage(){const receipt=document.getElementById('receipt');const rect=receipt.getBoundingClientRect();const width=Math.ceil(rect.width);const height=Math.ceil(rect.height);const clone=receipt.cloneNode(true);clone.style.width=width+'px';clone.style.margin='0';clone.style.boxShadow='none';const styleText=[...document.querySelectorAll('style')].map(s=>s.textContent).join('\\n').replace(/@media print[\\s\\S]*?\\}\\s*\\}/g,'');const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><foreignObject width="100%" height="100%"><div xmlns="http://www.w3.org/1999/xhtml" style="width:${width}px;height:${height}px;background:#fbf5e6;"><style>${styleText}</style>${clone.outerHTML}</div></foreignObject></svg>`;const blob=new Blob([svg],{type:'image/svg+xml;charset=utf-8'});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download='AI工作小票.svg';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
document.getElementById('saveImageBtn').addEventListener('click', saveReceiptImage);
document.querySelectorAll('.tab-button').forEach(button=>button.addEventListener('click',()=>{const target=button.dataset.tab;document.querySelectorAll('.tab-button').forEach(item=>item.setAttribute('aria-selected',String(item===button)));document.querySelectorAll('.tab-panel').forEach(panel=>panel.classList.toggle('active',panel.dataset.panel===target));}));
</script>
</body>
</html>"""
    template_name = (
        "boss-receipt-demo-social.html"
        if summary["meta"].get("demo_case") == "social-marketing"
        else "boss-receipt-template.html"
    )
    template_path = SKILL_ROOT / "assets" / template_name
    if template_path.exists():
        template = template_path.read_text(encoding="utf-8")
    replacements = {
        "__PROJECT__": _html(m["project"]),
        "__MODEL__": _html(m["model"]),
        "__DATE__": _html(m["date"]),
        "__SPAN__": _html(m["session_span"]),
        "__TOOLS__": _html(m["tool_calls"]),
        "__FILES__": _html(m["output_files"]),
        "__INPUT__": fmt_int(m["input_tokens"]),
        "__CACHED__": fmt_int(m["cached_input_tokens"]),
        "__OUTPUT__": fmt_int(m["output_tokens"]),
        "__REASONING__": fmt_int(m["reasoning_output_tokens"]),
        "__TOTAL_TOKENS__": fmt_int(m["total_tokens"]),
        "__UNCACHED_COST__": fmt_money(m["uncached_cost"]),
        "__CACHED_COST__": fmt_money(m["cached_cost"]),
        "__OUTPUT_COST__": fmt_money(m["output_cost"]),
        "__API_COST__": fmt_money(m["api_cost"]),
        "__COST_FOCUS__": fmt_money(m["api_cost"]) if m["api_cost"] is not None else "待补模型价格",
        "__BASELINE__": fmt_min(m["baseline_min"]),
        "__AI_MIN__": fmt_min(m["ai_minutes"]),
        "__SAVED__": fmt_min(m["time_saved"]),
        "__SAVED_VALUE__": fmt_money(m["saved_value"]),
        "__NET__": fmt_money(m["net_value"]),
        "__HOURLY_RATE__": fmt_money(m["hourly_rate"]),
        "__BASELINE_METHOD__": _html(m["baseline_method"]),
        "__AI_METHOD__": _html(m["ai_method"]),
        "__HOURLY_METHOD__": _html(m["hourly_method"]),
        "__COST_BASIS__": _html(
            f"{summary.get('cost', {}).get('pricing_label') or summary.get('cost', {}).get('pricing_model') or '参考模型'} 官方标准 Token 单价"
            + ("（当前模型未匹配，采用参考价）" if summary.get("cost", {}).get("used_reference_fallback") else "")
        ),
        "__REFUND_ITEM__": _html(receipt_notes["refund"]),
        "__TIP_ITEM__": _html(receipt_notes["tip"]),
        "__VERIFICATION_ITEM__": _html(receipt_notes["verified"]),
        "__SECRETARY_NOTE__": _html(receipt_notes["boss_note"]),
        "__ROI__": _html(m["roi"]),
        "__ROI_CN__": "正收益" if m["roi"] == "ROI POSITIVE" else ("需复盘" if m["roi"] == "REVIEW NEEDED" else "未知"),
        "__VERDICT__": "值得复用" if m["roi"] == "ROI POSITIVE" else ("先复核再投入" if m["roi"] == "REVIEW NEEDED" else "成果可用，费用待补"),
        "__TASK_REQUEST__": _html(_clip_text(review.get("task_definition") or first_user, 260)),
        "__DELIVERY_SUMMARY__": _html(_clip_text(review.get("delivery_summary") or last_assistant, 260)),
        "__COMMUNICATION__": _html(f"{counts.get('user_messages', 0)} 次输入 / {counts.get('assistant_messages', 0)} 次回复"),
        "__TOP_TOOLS__": _html(top_tools),
        "__DECISION_PATH__": _decision_path_html(summary),
        "__RAW_LOG_ITEMS__": _raw_log_html(summary),
        "__RAW_LOG_COUNT__": _html(min(len(summary.get("tool_calls") or []), 8)),
        "__SOP_ITEMS__": _numbered_asset_items(_review_items(summary, "sop"), sop_fallback),
        "__MEMORY_ITEMS__": _numbered_asset_items(_review_items(summary, "memories"), memory_fallback),
        "__PITFALL_ITEMS__": _numbered_asset_items(_review_items(summary, "pitfalls"), pitfall_fallback),
        "__HANDOFF_ROWS__": _handoff_html(summary),
        "__PRAISE_ITEMS__": _feedback_html(_review_items(summary, "praise"), praise_fallback),
        "__IMPROVEMENT_ITEMS__": _feedback_html(_review_items(summary, "improvements"), improvement_fallback),
        "__NEXT_PROMPT__": _html(_clip_text(next_prompt, 520)),
        "__EVIDENCE_CARDS__": _evidence_cards(summary, args),
        "__REFERENCE_CARDS__": _reference_cards(),
        "__EVIDENCE_INLINE__": _evidence_inline(summary, args),
        "__ILLUSTRATION_PRAISE__": _image_data_uri(SKILL_ROOT / "assets" / "xiaovi" / "01-praise-and-sop.b64"),
        "__ILLUSTRATION_MANAGE__": _image_data_uri(SKILL_ROOT / "assets" / "xiaovi" / "02-manage-better.b64"),
        "__ILLUSTRATION_REFS__": _image_data_uri(SKILL_ROOT / "assets" / "xiaovi" / "03-external-references.b64"),
    }
    for key, value in replacements.items():
        template = template.replace(key, value)
    return template


def main() -> None:
    args = parse_args()
    apply_demo_case_defaults(args)
    if args.desktop or args.output_dir:
        args.boss_receipt = True
    apply_boss_receipt_defaults(args)
    if args.demo_case:
        summary = build_demo_summary(args.demo_case, args)
    else:
        session_path = find_session(args)
        rows = load_jsonl(session_path)
        summary = extract_summary(rows, session_path, args)
    summary["review"] = load_review_json(args.review_json)
    apply_output_destination(args, summary)
    markdown = render_markdown(summary, args)

    written: list[Path] = []
    if args.json_output:
        written.append(write_text_file(args.json_output, json.dumps(summary, ensure_ascii=False, indent=2)))
    if args.receipt_output:
        written.append(write_text_file(args.receipt_output, render_receipt(summary, args)))
    if args.html_output:
        written.append(write_text_file(args.html_output, render_html(summary, args)))
    if args.output:
        written.append(write_text_file(args.output, markdown))
    else:
        print(markdown)
    if written:
        print("Generated files:")
        for path in written:
            print(path)


if __name__ == "__main__":
    main()
