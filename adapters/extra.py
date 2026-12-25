"""Offline text import for selected Gemini, Grok and Codex export formats."""
import hashlib
import json
import re
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

NAMES = {"gemini": "Gemini", "grok": "Grok", "codex": "Codex"}


def digest(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()[:32]


def timestamp(value):
    while isinstance(value, dict):
        value = value.get("$date", value.get("$numberLong"))
    if not value:
        return 0, "", ""
    if str(value).isdigit():
        n = int(value)
        dt = datetime.fromtimestamp(n / 1000 if n > 10**11 else n, timezone.utc)
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if not dt.tzinfo:
            dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return dt.timestamp(), dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")


def chat(source, key, title, rows):
    messages = []
    for when, role, text, identity in rows:
        if not isinstance(text, str) or not text.strip():
            continue
        ts, day, clock = timestamp(when)
        messages.append(dict(node_id=digest(source, key, identity), role=role, text=text,
                             date=day, time=clock, ts=ts))
    if not messages:
        return None
    messages.sort(key=lambda m: m["ts"])
    return dict(source=source, id=source+"_"+digest(key), raw_id=str(key),
                folder_id=source+":all", folder_hint=NAMES[source],
                title=title or messages[0]["text"].splitlines()[0][:60] or NAMES[source],
                messages=messages, alt_branches=[], c_date=messages[0]["date"],
                u_date=messages[-1]["date"], u_ts=messages[-1]["ts"],
                export_msg_count=len(messages), included_msg_count=len(messages), diff_reasons={})


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in ("p", "div", "li", "pre"):
            self.parts.append("\n")

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.parts.append("\n")


def gemini(events):
    groups = defaultdict(list)
    for event in events:
        if not isinstance(event, dict):
            continue
        url = event.get("titleUrl") or ""
        if not ("gemini" in str([event.get("header"), event.get("products")]).lower()
                or url.startswith("https://gemini.google.com/")):
            continue
        when = event.get("time")
        title = event.get("title") or ""
        match = re.search(r"gemini\.google\.com/app/(?:c/)?([\w-]+)(?:[/?#]|$)", url)
        identity = digest(when, title, event.get("details"), url)
        key = match[1] if match else identity
        pairs = []
        for item in event.get("details") or []:
            role = {"request": "user", "response": "assistant"}.get(str(item.get("name")).lower())
            if role and item.get("value"):
                pairs.append((role, item["value"]))
        if not any(r == "user" for r, _ in pairs) and title and title != "Used Gemini Apps":
            pairs.insert(0, ("user", re.sub(r"^Prompted\s+", "", title)))
        if not any(r == "assistant" for r, _ in pairs):
            blocks = event.get("safeHtmlItem") or []
            for block in ([blocks] if isinstance(blocks, dict) else blocks):
                parser = PlainText()
                parser.feed(block.get("html") or "")
                pairs.append(("assistant", "".join(parser.parts).strip()))
        if event.get("userInteractions") and not any(r == "assistant" for r, _ in pairs):
            raise ValueError("Unsupported Gemini userInteractions encoding")
        for i, (role, text) in enumerate(pairs):
            groups[key].append((when, role, text, (identity, i)))
    return [chat("gemini", k, "", rows) for k, rows in groups.items()]


def grok(data):
    result = []
    for item in data["conversations"]:
        meta = item["conversation"]
        rows = []
        for i, entry in enumerate(item.get("responses") or []):
            msg = entry.get("response", entry)
            role = {"human": "user", "user": "user", "assistant": "assistant"}.get(
                str(msg.get("sender")).lower())
            if role:
                rows.append((msg.get("create_time") or meta.get("create_time"), role,
                             msg.get("message"), msg.get("id") or i))
        result.append(chat("grok", meta["id"], meta.get("title"), rows))
    return result


def codex(path):
    rows = []
    with path.open(encoding="utf-8-sig") as stream:
        first = json.loads(next(stream, "{}"))
        if first.get("type") != "session_meta":
            return None
        key = first["payload"]["id"]
        for i, line in enumerate(stream):
            if not line.strip():
                continue
            event = json.loads(line)
            msg = event.get("payload") or {}
            if event.get("type") != "response_item" or msg.get("type") != "message":
                continue
            role = msg.get("role")
            if role not in ("user", "assistant"):
                continue
            text = "\n".join(x["text"] for x in msg.get("content", [])
                             if x.get("type") in ("input_text", "output_text") and x.get("text"))
            if text.lstrip().startswith(("<environment_context>", "# AGENTS.md instructions", "<permissions instructions>")):
                continue
            rows.append((event.get("timestamp"), role, text, msg.get("id") or i))
    return chat("codex", key, "", rows)


def parse_extra(path):
    """Return None for another adapter, never silently accept an empty import."""
    path = Path(path)
    result = []
    if path.is_dir() or path.suffix.lower() == ".jsonl":
        files = sorted(path.rglob("rollout-*.jsonl")) if path.is_dir() else [path]
        if not files:
            return None
        result = [codex(f) for f in files]
        if not any(result) and not path.is_dir() and not path.name.startswith("rollout-"):
            return None
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            # ChatGPT and Claude exports can contain uploads with "gemini" in the name.
            if any(re.search(r"(?:^|/)conversations(?:-\d+)?\.json$", n) for n in names):
                return None
            files = [n for n in names if n.lower().endswith("prod-grok-backend.json")
                     or ("gemini" in n.lower() and n.lower().endswith(".json"))]
            if not files:
                return None
            for name in files:
                data = json.loads(archive.read(name))
                if name.endswith("prod-grok-backend.json"):
                    result.extend(grok(data))
                elif isinstance(data, list):
                    result.extend(gemini(data))
    elif path.suffix.lower() == ".json":
        data = json.loads(path.read_bytes())
        if (isinstance(data, dict) and isinstance(data.get("conversations"), list)
                and data["conversations"] and "conversation" in data["conversations"][0]):
            result = grok(data)
        elif isinstance(data, list):
            result = gemini(data)
            if not result:
                return None
        else:
            return None
    else:
        return None
    result = [c for c in result if c]
    if not result:
        raise ValueError("No readable messages in selected export")
    return result

