"""Claude.ai official data export parser (supports ZIP archive, folder, or conversations.json)."""

import json
import os
import zipfile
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


def _load_json_from_source(path, filename):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            for name in zf.namelist():
                if name == filename or name.endswith("/" + filename):
                    return json.loads(zf.read(name).decode("utf-8"))
        return None
    if os.path.isdir(path):
        fp = os.path.join(path, filename)
        if os.path.isfile(fp):
            with open(fp, "r", encoding="utf-8") as f:
                return json.load(f)
        return None
    if os.path.basename(path).lower() == filename.lower():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def is_claude_export(path):
    try:
        data = _load_json_from_source(path, "conversations.json")
        if isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, dict) and ("chat_messages" in first or ("uuid" in first and "name" in first)):
                return True
    except Exception:
        return False
    return False


def _extract_message_text(msg):
    parts = []
    content = msg.get("content")
    if isinstance(content, list) and content:
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "text" and isinstance(block.get("text"), str) and block["text"].strip():
                parts.append(block["text"].strip())
            elif btype == "tool_use":
                tname = block.get("name") or "tool"
                parts.append(f"🔧 [Tool: {tname}]")
    if not parts and isinstance(msg.get("text"), str) and msg["text"].strip():
        txt = msg["text"].strip()
        if txt != "This block is not supported on your current device yet":
            parts.append(txt)

    for att in (msg.get("attachments") or []):
        if isinstance(att, dict):
            fn = att.get("file_name") or att.get("name") or "Attachment"
            parts.append(f"📎 [{fn}]")
    for fobj in (msg.get("files") or []):
        if isinstance(fobj, dict):
            fn = fobj.get("file_name") or fobj.get("name")
            if fn:
                parts.append(f"📄 [{fn}]")

    return "\n\n".join(parts).strip()


def parse_claude_export(path):
    """Return normalized conversations list from a Claude.ai export (.zip, folder, or conversations.json)."""
    convs = _load_json_from_source(path, "conversations.json") or []
    projects_raw = _load_json_from_source(path, "projects.json") or []
    project_names = {}
    if isinstance(projects_raw, list):
        for p in projects_raw:
            if isinstance(p, dict) and p.get("uuid"):
                project_names[p["uuid"]] = p.get("name") or "Untitled Project"

    results = []
    seen = set()

    for c in convs:
        if not isinstance(c, dict):
            continue
        cid = c.get("uuid") or c.get("id")
        if not cid or cid in seen:
            continue
        seen.add(cid)

        proj_uuid = c.get("project_uuid") or (c.get("project") or {}).get("uuid")
        if proj_uuid:
            pname = project_names.get(proj_uuid) or (c.get("project") or {}).get("name") or f"Project {proj_uuid[:6]}"
            folder_id = f"claude:proj:{proj_uuid}"
            folder_hint = f"🟣 Claude · {pname}"
        else:
            folder_id = "claude:__general__"
            folder_hint = "🟣 Claude · General Chats"

        c_ts, c_date, _ = _parse_iso(c.get("created_at"))
        last_msg_ts = 0.0
        last_msg_date = ""

        msgs = []
        raw_msg_cnt = 0
        empty_skipped = 0
        for m in (c.get("chat_messages") or []):
            if not isinstance(m, dict):
                continue
            raw_msg_cnt += 1
            sender = (m.get("sender") or "").lower()
            role = "user" if sender in ("human", "user") else "assistant"
            text = _extract_message_text(m)
            if not text:
                empty_skipped += 1
                continue
            mts, md, mt = _parse_iso(m.get("created_at"))
            if mts > last_msg_ts:
                last_msg_ts = mts
                last_msg_date = md
            msgs.append({"node_id": m.get("uuid") or f"cl_{len(msgs)}", "role": role, "date": md, "time": mt, "text": text})

        u_ts_raw, u_date_raw, _ = _parse_iso(c.get("updated_at") or c.get("created_at"))
        u_ts = last_msg_ts or u_ts_raw or c_ts
        u_date = last_msg_date or u_date_raw or c_date

        results.append({
            "source": "claude",
            "id": f"claude_{cid}",
            "raw_id": cid,
            "folder_id": folder_id,
            "folder_hint": folder_hint,
            "title": (c.get("name") or "(Untitled)").strip(),
            "c_date": c_date,
            "u_date": u_date,
            "u_ts": u_ts,
            "messages": msgs,
            "alt_branches": [],
            "export_msg_count": raw_msg_cnt,
            "included_msg_count": len(msgs),
            "diff_reasons": {"空消息/未支持块": empty_skipped} if empty_skipped else {},
        })

    return results
