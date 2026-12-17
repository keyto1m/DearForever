"""Compare message IDs and attachment indicators without exporting chat content."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import zipfile


def classify(message):
    content = message.get("content") or {}
    kind = content.get("content_type")
    parts = content.get("parts") or []
    for part in parts:
        if isinstance(part, str) and part.strip():
            return "visible_text"
        if isinstance(part, dict) and (str(part.get("text") or "").strip() or part.get("asset_pointer")):
            return "text_or_asset"
    if (message.get("metadata") or {}).get("attachments"):
        return "attachment_metadata"
    if any(isinstance(p, dict) and p.get("content_type") == "real_time_user_audio_video_asset_pointer" for p in parts):
        return "audio_video_reference"
    if kind in ("thoughts", "reasoning_recap"):
        return kind
    if kind in ("text", "multimodal_text"):
        return "no_visible_parts"
    return "other"


def audit(archive, vault):
    data = Path(vault) / "_data"
    index = json.loads((data / "index.js").read_text("utf8").split("=", 1)[1].strip().rstrip(";"))
    rows = [c for folder in index["folders"] for c in folder["chats"] if c["id"].startswith("chatgpt_")]
    chats = {c["id"]: c for c in rows}
    seen, missing = set(), Counter()
    count = Counter(index_duplicates=len(rows)-len(chats))
    with zipfile.ZipFile(archive) as z:
        for name in sorted(z.namelist()):
            if not re.fullmatch(r"(.*/)?conversations(-\d+)?\.json", name):
                continue
            for raw in json.loads(z.read(name)):
                cid = "chatgpt_" + (raw.get("conversation_id") or raw["id"])
                if cid not in chats:
                    count["outside_selection"] += 1
                    continue
                if cid in seen:
                    count["duplicate_sources"] += 1
                    continue
                seen.add(cid)
                safe = chats[cid]["safe_id"]
                if not re.fullmatch("[a-zA-Z0-9_-]+", safe):
                    raise ValueError("Unexpected file identifier")
                js = (data / ("c_" + safe + ".js")).read_text("utf8")
                doc = json.loads(js.split("(", 1)[1].rsplit(")", 1)[0])
                if doc["id"] != cid:
                    raise ValueError("Mismatched conversation")
                markup = doc["html"] + "".join(b["html"] for b in doc.get("alt_branches", []))
                nodes = set(re.findall(r'data-node-id="([^"]+)"', markup))
                source = {}
                for key, node in raw["mapping"].items():
                    msg = node.get("message") or {}
                    if (msg.get("author") or {}).get("role") in ("user", "assistant"):
                        source[key] = msg
                for key in source.keys() - nodes:
                    missing[classify(source[key])] += 1
                count.update(source_nodes=len(source), matched_nodes=len(nodes & source.keys()),
                             library_only_nodes=len(nodes-source.keys()),
                             count_mismatches=int(len(source)!=doc["export_msgs"] or len(nodes)!=doc["included_msgs"]))
    count.update(matched_chats=len(seen), unmatched_chats=len(chats.keys()-seen))
    return dict(counts=dict(count), missing_by_type=dict(missing))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("zip")
    parser.add_argument("vault")
    args = parser.parse_args()
    print(json.dumps(audit(args.zip, args.vault), indent=2))
