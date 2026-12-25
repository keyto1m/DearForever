"""Claude Code (CC) session transcript parser (.jsonl files or directory of .jsonl files)."""

import json
import os
from datetime import datetime, timezone


def _parse_iso(val):
    if not val:
        return (0.0, "", "")
    try:
        s = str(val).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (dt.timestamp(), dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M"))
    except Exception:
        return (0.0, str(val)[:10], "")


def _iter_jsonl_files(path):
    if os.path.isfile(path) and path.lower().endswith(".jsonl"):
        yield path
    elif os.path.isdir(path):
        for root, _, files in os.walk(path):
            for f in sorted(files):
                if f.lower().endswith(".jsonl"):
                    yield os.path.join(root, f)


def is_claude_code_export(path):
    try:
        for fp in _iter_jsonl_files(path):
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                for _ in range(10):
                    line = f.readline().strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(obj, dict) and ("sessionId" in obj or obj.get("type") in ("user", "assistant")):
                        return True
    except Exception:
        return False
    return False


def _extract_cc_text(message_obj):
    if not isinstance(message_obj, dict):
        return ""
    content = message_obj.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, str) and b.strip():
                parts.append(b.strip())
            elif isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str) and b["text"].strip():
                parts.append(b["text"].strip())
        return "\n\n".join(parts).strip()
    return ""


def parse_claude_code_export(path):
    """Return normalized conversations list from Claude Code .jsonl transcript file(s)."""
    results = []
    for fp in _iter_jsonl_files(path):
        session_id = os.path.splitext(os.path.basename(fp))[0]
        proj_dir = os.path.basename(os.path.dirname(fp)) or "Claude Code"
        msgs = []
        raw_msg_cnt = 0
        empty_skipped = 0
        first_ts = 0.0
        last_ts = 0.0
        first_date = ""
        last_date = ""
        title = ""

        with open(fp, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                mtype = obj.get("type")
                if mtype not in ("user", "assistant"):
                    continue
                if obj.get("isMeta"):
                    continue
                raw_msg_cnt += 1
                txt = _extract_cc_text(obj.get("message"))
                if not txt:
                    empty_skipped += 1
                    continue
                ts, d, t = _parse_iso(obj.get("timestamp"))
                if ts > 0:
                    if first_ts == 0.0 or ts < first_ts:
                        first_ts = ts; first_date = d
                    if ts > last_ts:
                        last_ts = ts; last_date = d
                if mtype == "user" and not title:
                    title = txt.replace("\n", " ")[:40]
                msgs.append({"node_id": obj.get("uuid") or f"cc_{len(msgs)}", "role": mtype, "date": d, "time": t, "text": txt})

        if not msgs:
            continue
        results.append({
            "source": "cc",
            "id": f"cc_{session_id}",
            "raw_id": session_id,
            "folder_id": f"cc:{proj_dir}",
            "folder_hint": f"💻 CC · {proj_dir}",
            "title": title or session_id,
            "c_date": first_date,
            "u_date": last_date or first_date,
            "u_ts": last_ts or first_ts,
            "messages": msgs,
            "alt_branches": [],
            "export_msg_count": raw_msg_cnt,
            "included_msg_count": len(msgs),
            "diff_reasons": {"空消息/纯工具调用": empty_skipped} if empty_skipped else {},
        })
    return results
