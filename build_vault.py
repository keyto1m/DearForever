#!/usr/bin/env python3
"""
DearForever — 将 ChatGPT、Claude 与 Claude Code (CC) 导出记录一键做成
100% 本地离线、类原生 App 体验的私人记忆档案馆。

用法：
    python build_vault.py chatgpt_export.zip [claude_export.zip cc_sessions/] -o ./my-vault [--merge]
"""

import argparse
import html
import json
import os
import re
import shutil
import sys
from collections import defaultdict

from adapters.extra import parse_extra
from adapters import (
    is_chatgpt_export,
    is_claude_code_export,
    is_claude_export,
    parse_chatgpt_export,
    parse_claude_code_export,
    parse_claude_export,
)


def _configure_cli_output():
    # Windows pipes can default to a legacy ANSI code page.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")


def _log(*parts):
    # Imported callers own their streams. Never reconfigure the host process.
    stream = sys.stdout
    if stream is None:
        return
    line = " ".join(map(str, parts)) + "\n"
    try:
        stream.write(line)
    except UnicodeEncodeError:
        if hasattr(stream, "buffer"):
            stream.flush()
            stream.buffer.write(line.encode("utf-8", "backslashreplace"))
        else:
            stream.write(line.encode("ascii", "backslashreplace").decode("ascii"))


RE_TAG = re.compile(r"<[^>]+>")
RE_WS = re.compile(r"\s+")
RE_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")


def render_inline_md(s):
    s = html.escape(s)
    s = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*\*([^\*\n]+)\*\*\*", r"<strong><em>\1</em></strong>", s)
    s = re.sub(r"\*\*([^\*\n]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^\*\n]+)\*(?!\*)", r"<em>\1</em>", s)
    return s


def _split_table_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip() for cell in s.split("|")]


def md_to_html(text):
    blocks = re.split(r"(```[\s\S]*?```)", text)
    out = []
    for b in blocks:
        if b.startswith("```") and b.endswith("```"):
            inner = b[3:-3]
            inner = re.sub(r"^[a-zA-Z0-9_+-]*\n", "", inner)
            out.append(f"<pre><code>{html.escape(inner)}</code></pre>")
            continue
        lines = b.split("\n")
        in_ul = False
        in_bq = False
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            st = line.strip()

            if "|" in st and i + 1 < n and RE_TABLE_SEP.match(lines[i + 1].strip()):
                if in_ul:
                    out.append("</ul>"); in_ul = False
                if in_bq:
                    out.append("</blockquote>"); in_bq = False
                headers = _split_table_row(st)
                i += 2
                rows = []
                while i < n and "|" in lines[i].strip() and lines[i].strip():
                    rows.append(_split_table_row(lines[i]))
                    i += 1
                th_html = "".join(f"<th>{render_inline_md(h)}</th>" for h in headers)
                tr_html = []
                for r in rows:
                    cells = r + [""] * max(0, len(headers) - len(r))
                    tds = "".join(f"<td>{render_inline_md(c)}</td>" for c in cells[:len(headers)])
                    tr_html.append(f"<tr>{tds}</tr>")
                out.append(
                    f'<div class="table-wrap"><table><thead><tr>{th_html}</tr></thead>'
                    f'<tbody>{"".join(tr_html)}</tbody></table></div>'
                )
                continue

            i += 1
            if not st:
                if in_ul:
                    out.append("</ul>"); in_ul = False
                if in_bq:
                    out.append("</blockquote>"); in_bq = False
                continue
            if re.match(r"^[-*_]{3,}$", st):
                if in_ul:
                    out.append("</ul>"); in_ul = False
                if in_bq:
                    out.append("</blockquote>"); in_bq = False
                out.append("<hr>")
                continue
            hm = re.match(r"^(#{1,4})\s+(.*)$", st)
            if hm:
                if in_ul:
                    out.append("</ul>"); in_ul = False
                if in_bq:
                    out.append("</blockquote>"); in_bq = False
                lvl = len(hm.group(1))
                out.append(f"<h{lvl + 1}>{render_inline_md(hm.group(2))}</h{lvl + 1}>")
                continue
            if st.startswith(">"):
                if in_ul:
                    out.append("</ul>"); in_ul = False
                if not in_bq:
                    out.append("<blockquote>"); in_bq = True
                out.append(f"<p>{render_inline_md(st.lstrip('>').strip())}</p>")
                continue
            lm = re.match(r"^[-*•]\s+(.*)$", st)
            if lm:
                if in_bq:
                    out.append("</blockquote>"); in_bq = False
                if not in_ul:
                    out.append("<ul>"); in_ul = True
                out.append(f"<li>{render_inline_md(lm.group(1))}</li>")
                continue
            if in_ul:
                out.append("</ul>"); in_ul = False
            if in_bq:
                out.append("</blockquote>"); in_bq = False
            out.append(f"<p>{render_inline_md(st)}</p>")
        if in_ul:
            out.append("</ul>")
        if in_bq:
            out.append("</blockquote>")
    return "\n".join(out)


def render_chat_html(msgs, c_date, source):
    dates = []
    parts = []
    last_date = ""
    if source == "claude":
        avatar_char, avatar_cls = "✳", "asst-avatar claude-av"
    elif source == "cc":
        avatar_char, avatar_cls = "⌘", "asst-avatar cc-av"
    else:
        avatar_char, avatar_cls = "✦", "asst-avatar"

    for idx, m in enumerate(msgs):
        d = m["date"] or last_date or c_date
        if d and d != last_date:
            last_date = d
            dates.append(d)
            parts.append(f'<div class="date-divider" id="day-{d}"><span>{d}</span></div>')

        img_html = ""
        for src in (m.get("images") or []):
            safe_src = html.escape(src, quote=True)
            img_html += f'<div class="chat-img-wrap"><img class="chat-img" src="{safe_src}" loading="lazy" alt="附件图片" /></div>'
        body_html = (md_to_html(m["text"]) if m.get("text") else "") + img_html
        nid = html.escape(str(m.get("node_id") or f"m_{idx}"), quote=True)

        if m["role"] == "user":
            parts.append(
                f'<div class="msg-row user-row" data-node-id="{nid}"><div class="user-bubble">'
                f'<div class="bubble-content">{body_html}</div>'
                f'<div class="msg-time">{m["time"]}</div></div></div>'
            )
        else:
            parts.append(
                f'<div class="msg-row asst-row" data-node-id="{nid}"><div class="{avatar_cls}">{avatar_char}</div>'
                f'<div class="asst-body"><div class="asst-content">{body_html}</div>'
                f'<div class="msg-time">{m["time"]}</div></div></div>'
            )
    return "".join(parts), dates


def strip_html(h):
    return RE_WS.sub(" ", html.unescape(RE_TAG.sub(" ", h))).strip()


def _load_existing_index_strict(data_dir):
    """Strictly load existing index.js. Raises RuntimeError if corrupted."""
    idx_path = os.path.join(data_dir, "index.js")
    if not os.path.isfile(idx_path):
        return {}
    try:
        with open(idx_path, "r", encoding="utf-8") as f:
            raw = f.read()
        if "=" not in raw:
            raise ValueError("Missing assignment '=' in index.js")
        obj = json.loads(raw.split("=", 1)[1].strip().rstrip(";"))
        if not isinstance(obj, dict) or not isinstance(obj.get("folders"), list):
            raise ValueError("Invalid index.js structure: missing 'folders' list")
        existing = {}
        for fld in obj["folders"]:
            for c in fld.get("chats", []):
                existing[c["id"]] = (fld["id"], fld["name"], c)
        return existing
    except Exception as exc:
        raise RuntimeError(f"增量合并中止：读取现有索引 {idx_path} 失败，已停止写入以防数据丢失：{exc}") from exc


def _load_existing_fulltext_strict(data_dir):
    ft_map = {}
    if not os.path.isdir(data_dir):
        return ft_map
    for fn in sorted(os.listdir(data_dir)):
        if fn.startswith("ft_") and fn.endswith(".js"):
            fp = os.path.join(data_dir, fn)
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    raw = f.read()
                arr = json.loads(raw[raw.find(",") + 1 : raw.rfind(")")])
                for it in arr:
                    ft_map[it["id"]] = it["t"]
            except Exception as exc:
                raise RuntimeError(f"增量合并中止：读取现有全文分片 {fp} 失败：{exc}") from exc
    return ft_map


def _outside_source(out_dir):
    from pathlib import Path
    target = Path(out_dir).resolve()
    src = Path(__file__).resolve().parent
    if src == target or src in target.parents or target in src.parents:
        raise ValueError("馆藏与程序必须放在相互独立的目录中")
    return target


def update_reader(out_dir):
    from pathlib import Path
    import uuid
    target = _outside_source(out_dir)
    _load_existing_index_strict(str(target / "_data"))
    if not (target / "_data/index.js").is_file():
        raise ValueError("没有找到已有馆藏")
    entry = target / "index.html"
    tmp = target / ("reader-" + uuid.uuid4().hex + ".tmp")
    shutil.copyfile(Path(__file__).parent / "template/vault.html", tmp)
    if entry.exists():
        shutil.copy2(entry, target / ("reader-" + uuid.uuid4().hex + ".bak"))
    os.replace(tmp, entry)


def build_vault(inputs, out_dir, *args, **kwargs):
    """Stage updates outside the active library. Keep the last complete data tree."""
    import inspect
    import uuid
    target = _outside_source(out_dir)
    opts = inspect.signature(_build).bind(inputs, out_dir, *args, **kwargs)
    opts.apply_defaults()
    data = target / "_data"
    if not data.exists():
        if target.exists() and any(target.iterdir()):
            raise ValueError("请使用空目录，或选择已有馆藏并使用 --merge")
        return _build(inputs, out_dir, *args, **kwargs)
    if not opts.arguments["merge"]:
        raise ValueError("已有馆藏，请使用 --merge")
    if (data / "selection.json").exists() and opts.arguments["selection_state"] is None:
        raise ValueError("此馆已启用精选更新，请使用 curated.py")
    old = _load_existing_index_strict(str(data))
    if not old or set(old) != set(_load_existing_fulltext_strict(str(data))):
        raise RuntimeError("原索引不完整，未更新")
    if any(not (data / ("c_" + m["safe_id"] + ".js")).is_file() for _, _, m in old.values()):
        raise RuntimeError("缺少对话文件，未更新")
    token = uuid.uuid4().hex[:12]
    stage = target / ("staging-" + token)
    previous = target / ("previous-" + token)
    shutil.copytree(data, stage / "_data")
    _build(inputs, str(stage), *args, **kwargs)
    new = _load_existing_index_strict(str(stage / "_data"))
    if not old.keys() <= new.keys() or set(new) != set(_load_existing_fulltext_strict(str(stage / "_data"))):
        raise RuntimeError("更新未通过完整性检查，旧馆未动")
    previous.mkdir()
    entry = target / "index.html"
    if entry.exists():
        shutil.copy2(entry, previous / "index.html")
    data.rename(previous / "_data")
    try:
        (stage / "_data").rename(data)
        os.replace(stage / "index.html", entry)
    except BaseException:
        if data.exists():
            data.rename(stage / "_data")
        (previous / "_data").rename(data)
        raise
    stage.rmdir()
    _log("更新完成", entry, "原数据快照", previous)


def _build(
    inputs,
    out_dir,
    projects_only=False,
    include_archived=True,
    chunks=6,
    merge=False,
    extract_images=True,
    folder_name_map=None,
    priority_folders=None,
    extra_include_ids=None,
    chat_folder_overrides=None,
    selected_ids=None,
    selection_state=None,
):
    folder_name_map = folder_name_map or {}
    priority_folders = priority_folders or []
    chat_folder_overrides = chat_folder_overrides or {}

    data_dir = os.path.join(out_dir, "_data")
    images_dir = os.path.join(data_dir, "images") if extract_images else None

    # Step 1: If --merge, strictly validate existing index BEFORE parsing or touching any files
    groups = defaultdict(dict)  # fid -> { cid: meta }
    chat_to_folder = {}         # cid -> fid (strict deduplication across folders!)
    folder_hints = dict(folder_name_map)
    ft_map = {}

    if merge and os.path.isdir(data_dir):
        existing = _load_existing_index_strict(data_dir)
        ft_map = _load_existing_fulltext_strict(data_dir)
        # Backup index.js before writing anything
        idx_path = os.path.join(data_dir, "index.js")
        if os.path.isfile(idx_path):
            shutil.copy2(idx_path, idx_path + ".bak")
        for cid, (fid, fname, meta) in existing.items():
            # Deduplicate if existing somehow had dupes
            old_fid = chat_to_folder.get(cid)
            if old_fid and old_fid != fid:
                groups[old_fid].pop(cid, None)
            groups[fid][cid] = meta
            chat_to_folder[cid] = fid
            if fid not in folder_hints:
                folder_hints[fid] = fname
        _log(f"[Merge]   已安全载入 {len(existing)} 条既有对话（已备份 index.js.bak）。")

    # Step 2: Parse all inputs
    all_convs = []
    for path in inputs:
        if not os.path.exists(path):
            raise FileNotFoundError(f"输入路径不存在：{path}")
        extra = parse_extra(path)
        if extra is not None:
            _log(f"[{extra[0]['source']}] {len(extra)} conversations")
            all_convs.extend(extra)
        elif is_chatgpt_export(path):
            _log(f"[ChatGPT] 解析：{path}")
            convs = parse_chatgpt_export(
                path,
                include_loose=not projects_only,
                include_archived=(not projects_only) and include_archived,
                images_out_dir=images_dir,
                extra_include_ids=extra_include_ids,
                selected_ids=selected_ids,
                expected_hashes=selection_state["hashes"] if selection_state is not None else None,
            )
            _log(f"  -> {len(convs)} 条 ChatGPT 对话")
            all_convs.extend(convs)
        elif is_claude_export(path):
            _log(f"[Claude]  解析：{path}")
            convs = parse_claude_export(path)
            if projects_only:
                convs = [c for c in convs if ":proj:" in c["folder_id"]]
            _log(f"  -> {len(convs)} 条 Claude 对话")
            all_convs.extend(convs)
        elif is_claude_code_export(path):
            _log(f"[CC]      解析：{path}")
            convs = parse_claude_code_export(path)
            _log(f"  -> {len(convs)} 条 Claude Code 会话")
            all_convs.extend(convs)
        else:
            raise ValueError(f"无法识别的导出格式：{path}")

    os.makedirs(data_dir, exist_ok=True)
    if selection_state is not None:
        if {c["raw_id"] for c in all_convs} != set(selected_ids):
            raise RuntimeError("候选与实际解析结果不一致")
        with open(os.path.join(data_dir, "selection.json"), "w", encoding="utf8") as sf:
            json.dump(selection_state, sf, ensure_ascii=False)

    # Step 3: Write per-chat files and apply strict cross-folder deduplication
    for c in all_convs:
        cid = c["id"]
        raw_id = c["raw_id"]
        fid = chat_folder_overrides.get(raw_id) or chat_folder_overrides.get(cid) or c["folder_id"]

        # If this chat previously lived in another folder, remove from old folder!
        prev_fid = chat_to_folder.get(cid)
        if prev_fid and prev_fid != fid:
            groups[prev_fid].pop(cid, None)

        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", cid)
        msgs = c["messages"]
        alt_branches_raw = c.get("alt_branches") or []
        chars = sum(len(m["text"]) for m in msgs)
        body_html, dates = render_chat_html(msgs, c["c_date"], c["source"])

        rendered_alts = []
        ft_texts = [strip_html(body_html)]
        for b_idx, ab in enumerate(alt_branches_raw, 2):
            ab_msgs = ab.get("messages") or []
            if not ab_msgs:
                continue
            ab_html, ab_dates = render_chat_html(ab_msgs, c["c_date"], c["source"])
            ab_chars = sum(len(m["text"]) for m in ab_msgs)
            ft_texts.append(strip_html(ab_html))
            rendered_alts.append({
                "label": f"版本 {b_idx}（自第 {ab.get('fork_after', 0)} 条分叉 · {len(ab_msgs)} 条）",
                "fork_after": ab.get("fork_after", 0),
                "msgs": len(ab_msgs),
                "chars": ab_chars,
                "dates": ab_dates,
                "html": ab_html,
            })

        export_cnt = c.get("export_msg_count", len(msgs))
        inc_cnt = c.get("included_msg_count", len(msgs))
        diff_reasons = c.get("diff_reasons") or {}

        payload = {
            "id": cid,
            "source": c["source"],
            "title": c["title"],
            "c_date": c["c_date"],
            "u_date": c["u_date"],
            "msgs": len(msgs),
            "export_msgs": export_cnt,
            "included_msgs": inc_cnt,
            "diff_reasons": diff_reasons,
            "chars": chars,
            "dates": dates,
            "html": body_html,
            "alt_branches": rendered_alts,
        }
        dest = os.path.join(data_dir, f"c_{safe_id}.js")
        if os.path.isfile(dest):
            with open(dest, encoding="utf-8") as fh:
                prior = json.loads(fh.read().split("(", 1)[1].rsplit(")", 1)[0])
            if prior["id"] != cid:
                raise RuntimeError("文件标识冲突，停止更新")
            if c["source"] in ("chatgpt", "gemini", "grok", "codex"):
                def nodes(doc):
                    markup = doc["html"] + "".join(a["html"] for a in doc.get("alt_branches", []))
                    return set(re.findall(r'data-node-id="([^"]+)"', markup))
                if nodes(prior) - nodes(payload):
                    raise RuntimeError("新导出缺少旧消息，停止覆盖，请核对版本")
        with open(dest, "w", encoding="utf-8") as cf:
            cf.write("window.__ACV_LOAD_CHAT__(")
            json.dump(payload, cf, ensure_ascii=False, separators=(",", ":"))
            cf.write(");\n")

        ft_map[cid] = " ".join(t for t in ft_texts if t)

        if c["folder_hint"] and fid not in folder_hints:
            folder_hints[fid] = c["folder_hint"]
        groups[fid][cid] = {
            "id": cid,
            "safe_id": safe_id,
            "source": c["source"],
            "title": c["title"],
            "c_date": c["c_date"],
            "u_date": c["u_date"],
            "u_ts": c["u_ts"],
            "msgs": len(msgs),
            "export_msgs": export_cnt,
            "included_msgs": inc_cnt,
            "branch_count": 1 + len(rendered_alts),
            "chars": chars,
        }
        chat_to_folder[cid] = fid

    # Step 4: Build folder list (skip empty folders left behind after moves)
    folder_list = []
    total_chats = 0
    total_chars = 0
    for fid, cmap in groups.items():
        if not cmap:
            continue
        items = sorted(cmap.values(), key=lambda x: x["u_ts"], reverse=True)
        total_chats += len(items)
        total_chars += sum(x["chars"] for x in items)
        fname = folder_hints.get(fid)
        if not fname:
            if fid.startswith("chatgpt:"):
                prefix = "🟢 ChatGPT · "
            elif fid.startswith("claude:"):
                prefix = "🟣 Claude · "
            else:
                prefix = "💻 CC · "
            sample = items[0]["title"][:18] if items else fid[-6:]
            fname = f"{prefix}{sample}"
        folder_list.append({
            "id": fid,
            "name": fname,
            "count": len(items),
            "chats": items,
        })

    def sort_key(f):
        if f["id"] in priority_folders:
            return (0, priority_folders.index(f["id"]), -f["count"])
        return (1, 0, -f["count"], f["name"])

    folder_list.sort(key=sort_key)

    # Clean old ft_*.js shards before writing new ones
    for fn in os.listdir(data_dir):
        if fn.startswith("ft_") and fn.endswith(".js"):
            os.remove(os.path.join(data_dir, fn))

    ft_entries = [{"id": cid, "t": txt} for cid, txt in ft_map.items() if cid in chat_to_folder]
    num_chunks = max(1, min(chunks, len(ft_entries) or 1))
    chunk_size = (len(ft_entries) + num_chunks - 1) // num_chunks
    for i in range(num_chunks):
        chunk = ft_entries[i * chunk_size : (i + 1) * chunk_size]
        with open(os.path.join(data_dir, f"ft_{i}.js"), "w", encoding="utf-8") as ff:
            ff.write(f"window.__ACV_FT_CHUNK__({i},")
            json.dump(chunk, ff, ensure_ascii=False, separators=(",", ":"))
            ff.write(");\n")

    index_payload = {
        "total_chats": total_chats,
        "total_folders": len(folder_list),
        "total_chars": total_chars,
        "ft_chunks": num_chunks,
        "folders": folder_list,
    }
    with open(os.path.join(data_dir, "index.js"), "w", encoding="utf-8") as idxf:
        idxf.write("window.__ACV_ARCHIVE_INDEX__ = ")
        json.dump(index_payload, idxf, ensure_ascii=False, separators=(",", ":"))
        idxf.write(";\n")

    tpl_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "template", "vault.html")
    with open(tpl_path, "r", encoding="utf-8") as tf:
        tpl_html = tf.read()
    entry_path = os.path.join(out_dir, "index.html")
    with open(entry_path, "w", encoding="utf-8") as ef:
        ef.write(tpl_html)

    _log(f"\n完成！离线档案馆已生成：{entry_path}")
    _log(f"  文件夹：{len(folder_list)} | 对话：{total_chats} | 总字数：{total_chars:,}")


def main():
    parser = argparse.ArgumentParser(
        description="将 ChatGPT、Claude 与 Claude Code 导出记录打包为离线记忆档案馆。"
    )
    parser.add_argument("inputs", nargs="*", help="一个或多个 ChatGPT / Claude / CC 导出路径")
    parser.add_argument("-o", "--out", required=True, help="独立数据目录")
    parser.add_argument("--projects-only", action="store_true", help="仅导出文件夹（Projects）里的对话")
    parser.add_argument("--no-archived", action="store_true", help="排除 ChatGPT 已归档对话")
    parser.add_argument("--no-images", action="store_true", help="不提取 .dat 图片附件")
    parser.add_argument("--merge", action="store_true", help="增量更新：保留旧对话、按 ID 去重并自动备份旧索引")
    parser.add_argument("--chunks", type=int, default=6, help="全文搜索索引分片数（默认：6）")
    parser.add_argument("--reader-only", action="store_true", help="只升级阅读器，保持原数据")
    args = parser.parse_args()
    if args.reader_only:
        if args.inputs or args.merge:
            parser.error("升级阅读器无需输入数据")
        return update_reader(args.out)
    if not args.inputs or args.chunks < 1:
        parser.error("需要输入文件且分片数为正整数")

    build_vault(
        args.inputs,
        args.out,
        projects_only=args.projects_only,
        include_archived=not args.no_archived,
        chunks=args.chunks,
        merge=args.merge,
        extract_images=not args.no_images,
    )


if __name__ == "__main__":
    _configure_cli_output()
    main()
