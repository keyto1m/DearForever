"""ChatGPT official data export parser with multi-branch recovery, message accounting, and .dat image extraction."""

import json
import os
import re
import zipfile
from collections import Counter
from datetime import datetime, timezone

SHARD_RE = re.compile(r"(?:^|/)conversations(?:-\d+)?\.json$")


def _fmt_ts(ts):
    if not ts:
        return ("", "")
    try:
        dt = datetime.fromtimestamp(float(ts), tz=timezone.utc)
        return (dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M"))
    except Exception:
        return ("", "")


def _detect_img_ext(magic_bytes):
    if magic_bytes.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if magic_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if magic_bytes.startswith(b"RIFF") and magic_bytes[8:12] == b"WEBP":
        return ".webp"
    if magic_bytes.startswith(b"GIF87a") or magic_bytes.startswith(b"GIF89a"):
        return ".gif"
    return None


def _build_zip_asset_index(zf):
    idx = {}
    for name in zf.namelist():
        base = os.path.basename(name)
        low = base.lower()
        if not (low.endswith(".dat") or low.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))):
            continue
        stem = os.path.splitext(base)[0]
        idx[stem] = name
        m = re.match(r"^(file[-_][a-zA-Z0-9]+)", base)
        if m and m.group(1) not in idx:
            idx[m.group(1)] = name
    return idx


def _iter_raw_conversations(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            names = sorted(n for n in zf.namelist() if SHARD_RE.search(n))
            for name in names:
                data = json.loads(zf.read(name).decode("utf-8"))
                if isinstance(data, list):
                    for item in data:
                        yield item
    elif os.path.isdir(path):
        names = sorted(f for f in os.listdir(path) if SHARD_RE.search(f))
        for name in names:
            with open(os.path.join(path, name), "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    for item in data:
                        yield item
    else:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                for item in data:
                    yield item


def is_chatgpt_export(path):
    try:
        for item in _iter_raw_conversations(path):
            if isinstance(item, dict) and "mapping" in item:
                return True
            return False
    except Exception:
        return False
    return False


def _parse_node_message(node, asset_resolver=None):
    """Return (parsed_msg_dict_or_None, skip_reason_or_None) for a user/assistant node."""
    msg = node.get("message")
    if not msg:
        return None, None
    role = (msg.get("author") or {}).get("role")
    if role not in ("user", "assistant"):
        return None, None

    content = msg.get("content") or {}
    ctype = content.get("content_type") or ""
    parts = content.get("parts") or []
    p_strs = []
    images = []
    for p in parts:
        if isinstance(p, str) and p.strip():
            p_strs.append(p.strip())
        elif isinstance(p, dict):
            if isinstance(p.get("text"), str) and p["text"].strip():
                p_strs.append(p["text"].strip())
            elif p.get("content_type") == "image_asset_pointer":
                ap = str(p.get("asset_pointer") or "")
                fid = ap.replace("file-service://", "").replace("sediment://", "").strip()
                rel_img = asset_resolver(fid) if (asset_resolver and fid) else None
                if rel_img:
                    images.append(rel_img)
                else:
                    p_strs.append("🖼️ [图片附件]")

    attachments = (msg.get("metadata") or {}).get("attachments") or []
    for attachment in attachments:
        if isinstance(attachment, dict):
            name = attachment.get("name") or attachment.get("filename") or "未命名"
            p_strs.append(f"[附件记录 · {name} · 仅保留元数据，未提取原文件]")
    if any(isinstance(p, dict) and p.get("content_type") == "real_time_user_audio_video_asset_pointer" for p in parts):
        p_strs.append("[音视频引用 · 未提取媒体]")
    text = "\n\n".join(p_strs).strip()
    if not text and not images:
        if ctype in ("thoughts", "reasoning_recap"):
            return None, "纯思考过程节点"
        if ctype in ("code", "execution_output", "tether_browsing_display", "tether_quote", "system_error"):
            return None, "工具/系统中间节点"
        return None, "空消息/隐藏占位"

    mts = float(msg.get("create_time") or 0)
    d_str, t_str = _fmt_ts(mts)
    return {
        "node_id": node.get("id") or "",
        "role": role,
        "date": d_str,
        "time": t_str,
        "ts": mts,
        "text": text,
        "images": images,
    }, None


def _extract_all_branches(conv, asset_resolver=None):
    """
    Extract ALL root-to-leaf branches from ChatGPT mapping tree.
    - Branch 0 (main): the longest branch by (message_count, total_chars).
    - alt_branches: unique diverged tails from all other leaves (deduplicated).
    - Full accounting: export_msg_count, included_msg_count, diff_reasons.
    """
    mapping = conv.get("mapping") or {}
    children = {k: [] for k in mapping}
    for k, nd in mapping.items():
        p = nd.get("parent")
        if p in children:
            children[p].append(k)

    # Pre-parse every node once
    parsed_nodes = {}
    export_msg_count = 0
    skip_reasons = Counter()
    for nid, nd in mapping.items():
        msg = nd.get("message")
        if not msg:
            continue
        role = (msg.get("author") or {}).get("role")
        if role not in ("user", "assistant"):
            continue
        export_msg_count += 1
        pm, reason = _parse_node_message(nd, asset_resolver=asset_resolver)
        if pm:
            pm["node_id"] = nid
            parsed_nodes[nid] = pm
        elif reason:
            skip_reasons[reason] += 1

    leaves = [k for k, ch in children.items() if not ch]
    if not leaves and conv.get("current_node") in mapping:
        leaves = [conv["current_node"]]

    # Walk each leaf to root
    raw_branches = []
    seen_sigs = set()
    for lf in leaves:
        chain_ids = []
        cur = lf
        cseen = set()
        while cur and cur in mapping and cur not in cseen:
            cseen.add(cur)
            if cur in parsed_nodes:
                chain_ids.append(cur)
            cur = mapping[cur].get("parent")
        chain_ids.reverse()
        if not chain_ids:
            continue
        sig = tuple(chain_ids)
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
        msgs = [parsed_nodes[nid] for nid in chain_ids]
        chars = sum(len(m["text"]) for m in msgs)
        raw_branches.append((len(msgs), chars, chain_ids, msgs))

    # Pick the longest branch as main (default display)
    raw_branches.sort(key=lambda x: (x[0], x[1]), reverse=True)

    if not raw_branches:
        diff_dict = dict(skip_reasons)
        return [], [], 0.0, 0.0, export_msg_count, 0, diff_dict

    main_ids = raw_branches[0][2]
    main_msgs = raw_branches[0][3]
    main_id_set = set(main_ids)
    included_node_ids = set(main_ids)

    # Collect unique diverged tails from other branches
    alt_branches = []
    seen_tail_sigs = set()
    for _, _, b_ids, b_msgs in raw_branches[1:]:
        # Find first index where this branch diverges from main_ids
        fork_idx = 0
        while fork_idx < len(b_ids) and fork_idx < len(main_ids) and b_ids[fork_idx] == main_ids[fork_idx]:
            fork_idx += 1
        tail_ids = b_ids[fork_idx:]
        if not tail_ids:
            continue
        tsig = tuple(tail_ids)
        if tsig in seen_tail_sigs:
            continue
        seen_tail_sigs.add(tsig)
        tail_msgs = b_msgs[fork_idx:]
        included_node_ids.update(tail_ids)
        alt_branches.append({
            "fork_after": fork_idx,
            "total_branch_msgs": len(b_msgs),
            "messages": tail_msgs,
        })

    # Check if any valid parsed node was unreachable from leaves (broken parent chain)
    unreachable = len(parsed_nodes) - len(included_node_ids)
    if unreachable > 0:
        skip_reasons["断链孤立节点"] += unreachable

    # Compute true first/last message timestamps across all included messages
    all_ts = [parsed_nodes[nid]["ts"] for nid in included_node_ids if parsed_nodes[nid]["ts"] > 0]
    first_ts = min(all_ts) if all_ts else 0.0
    last_ts = max(all_ts) if all_ts else 0.0

    return (
        main_msgs,
        alt_branches,
        first_ts,
        last_ts,
        export_msg_count,
        len(included_node_ids),
        dict(skip_reasons),
    )


def parse_chatgpt_export(
    path,
    include_loose=True,
    include_archived=True,
    images_out_dir=None,
    extra_include_ids=None,
    selected_ids=None,
    expected_hashes=None,
):
    """Return normalized conversations list from a ChatGPT export (.zip, folder, or .json)."""
    results = []
    seen = set()
    extra_include_ids = set(extra_include_ids or [])

    zf = zipfile.ZipFile(path, "r") if zipfile.is_zipfile(path) else None
    asset_idx = _build_zip_asset_index(zf) if zf else {}
    extracted_cache = {}

    def resolve_asset(fid):
        if not zf or not images_out_dir or not fid:
            return None
        if fid in extracted_cache:
            return extracted_cache[fid]
        member = asset_idx.get(fid)
        if not member:
            extracted_cache[fid] = None
            return None
        try:
            raw = zf.read(member)
            ext = _detect_img_ext(raw[:16])
            if not ext:
                orig_ext = os.path.splitext(member)[1].lower()
                ext = orig_ext if orig_ext in (".png", ".jpg", ".jpeg", ".webp", ".gif") else None
            if not ext:
                extracted_cache[fid] = None
                return None
            os.makedirs(images_out_dir, exist_ok=True)
            safe_name = re.sub(r"[^a-zA-Z0-9_-]", "", fid) + ext
            out_fp = os.path.join(images_out_dir, safe_name)
            if not os.path.isfile(out_fp):
                with open(out_fp, "wb") as outf:
                    outf.write(raw)
            rel = f"_data/images/{safe_name}"
            extracted_cache[fid] = rel
            return rel
        except Exception:
            extracted_cache[fid] = None
            return None

    try:
        for c in _iter_raw_conversations(path):
            if not isinstance(c, dict) or "mapping" not in c:
                continue
            cid = c.get("conversation_id") or c.get("id")
            if not cid or cid in seen:
                continue
            if selected_ids is not None and cid not in selected_ids:
                continue
            if expected_hashes is not None:
                import hashlib
                value = json.dumps(c, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                if hashlib.sha256(value.encode()).hexdigest() != expected_hashes.get(cid):
                    raise RuntimeError("构建时对话已变化，请重新预览")
            seen.add(cid)

            is_archived = bool(c.get("is_archived"))
            tid = str(c.get("conversation_template_id") or "")
            gid = str(c.get("gizmo_id") or "")
            is_folder = (c.get("gizmo_type") == "snorlax") or tid.startswith("g-p-") or gid.startswith("g-p-")

            if is_folder:
                folder_id = "chatgpt:" + (tid if tid.startswith("g-p-") else (gid or "project"))
                folder_hint = None
            elif cid in extra_include_ids:
                folder_id = "chatgpt:__recovered__"
                folder_hint = "补回的对话"
            elif is_archived:
                if not include_archived:
                    continue
                folder_id = "chatgpt:__archived__"
                folder_hint = "📦 ChatGPT · 已归档"
            else:
                if not include_loose:
                    continue
                folder_id = "chatgpt:__general__"
                folder_hint = "💬 ChatGPT · 普通对话"

            main_msgs, alt_branches, first_ts, last_ts, export_cnt, inc_cnt, diff_reasons = _extract_all_branches(
                c, asset_resolver=resolve_asset
            )
            c_ts = first_ts or float(c.get("create_time") or 0)
            u_ts = last_ts or c_ts or float(c.get("update_time") or 0)
            c_date, _ = _fmt_ts(c_ts)
            u_date, _ = _fmt_ts(u_ts)

            results.append({
                "source": "chatgpt",
                "id": f"chatgpt_{cid}",
                "raw_id": cid,
                "folder_id": folder_id,
                "folder_hint": folder_hint,
                "title": (c.get("title") or "(无标题)").strip(),
                "c_date": c_date,
                "u_date": u_date,
                "u_ts": u_ts,
                "messages": main_msgs,
                "alt_branches": alt_branches,
                "export_msg_count": export_cnt,
                "included_msg_count": inc_cnt,
                "diff_reasons": diff_reasons,
            })
    finally:
        if zf:
            zf.close()

    return results
