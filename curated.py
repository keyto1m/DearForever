"""Interactive local selection for an existing ChatGPT library."""
import argparse
import hashlib
import json
import os
import re
import uuid
import zipfile
from pathlib import Path

from adapters.chatgpt import _iter_raw_conversations
from build_vault import _configure_cli_output, _log
from build_vault import _load_existing_index_strict, _outside_source, build_vault

STATE = "selection.json"


def fingerprint(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def safe(text):
    return "".join(ch if ch.isprintable() else " " for ch in str(text)).strip()


def messages(chat):
    for node in chat["mapping"].values():
        msg = node.get("message") or {}
        role = (msg.get("author") or {}).get("role")
        if role not in ("user", "assistant") or (msg.get("metadata") or {}).get("is_visually_hidden_from_conversation"):
            continue
        for part in (msg.get("content") or {}).get("parts") or []:
            text = part if isinstance(part, str) else part.get("text") if isinstance(part, dict) else None
            if isinstance(text, str) and text.strip():
                yield role, text, msg.get("create_time")


def date(value):
    from datetime import datetime, timezone
    try:
        return datetime.fromtimestamp(float(value), timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (ValueError, TypeError, OSError, OverflowError):
        return "时间未知"


def match(text, terms):
    for term in terms:
        pattern = re.escape(term)
        if term.isascii():
            pattern = r"(?<![a-z0-9_])" + pattern + r"(?![a-z0-9_])"
        found = re.search(pattern, text, re.I)
        if found:
            return term, found.start()


def describe(chat, names, phrases):
    title = chat.get("title") or ""
    hit = match(title, names)
    first = None
    for role, text, stamp in messages(chat):
        if not first:
            first = (text, stamp)
        if hit:
            break
        found = match(text, names)
        reason = "主题词"
        if not found and role == "user":
            found = match(text, phrases)
            reason = "本人用语"
        if found:
            term, pos = found
            start = max(0, pos-32)
            excerpt = ("…" if start else "") + safe(text[start:pos+64])
            return reason, term, excerpt, stamp
    if hit:
        text, stamp = first or ("无可显示的对话文字", None)
        return "标题", hit[0], safe(text[:96]), stamp


def show_original(plan, cid):
    for chat in _iter_raw_conversations(str(plan["archive"])):
        if (chat.get("conversation_id") or chat.get("id")) != cid:
            continue
        if fingerprint(chat) != plan["candidates"][cid][2]:
            raise RuntimeError("原文已变化，请重新预览")
        _log("原文 · 含分支，按导出节点顺序显示")
        for role, text, stamp in messages(chat):
            _log(date(stamp), "我" if role == "user" else "AI", safe(text))
        return
    raise RuntimeError("会话已消失，请重新预览")


def signature(path):
    stat = path.stat()
    digest = None if path.suffix.lower() == ".zip" else hashlib.sha256(path.read_bytes()).hexdigest()
    return stat.st_size, stat.st_mtime_ns, digest


def check_contents(plan, expected):
    pending = dict(expected)
    if not pending:
        return
    for chat in _iter_raw_conversations(str(plan["archive"])):
        cid = chat.get("conversation_id") or chat.get("id")
        if cid in expected and pending.pop(cid, None) != fingerprint(chat):
            raise RuntimeError("会话内容或版本已变，请重新预览")
    if pending:
        raise RuntimeError("会话已消失，请重新预览")


def preview(archive, vault, names, phrases):
    archive = Path(archive).resolve()
    if not zipfile.is_zipfile(archive):
        raise ValueError("请选择官方 ZIP 导出")
    vault = _outside_source(vault)
    data = vault / "_data"
    state_file = data / STATE
    index = data / "index.js"
    guards = {p: signature(p) if p.exists() else None for p in (archive, state_file, index)}
    old = _load_existing_index_strict(str(data))
    if not old:
        raise ValueError("未找到已有馆藏")
    state = json.loads(state_file.read_text("utf8")) if state_file.exists() else {}
    names = names if names is not None else state.get("names", [])
    phrases = phrases if phrases is not None else state.get("phrases", [])
    if not any([names, phrases]) or not all(isinstance(t,str) and t.strip() for t in names+phrases):
        raise ValueError("首次使用请指定 --name 主题词 或 --phrase 本人用语")
    excluded = set(state.get("excluded", []))
    known = state.get("hashes", {})
    candidates, updates, seen, existing = {}, {}, set(), {}
    labels = dict(state.get("excluded_titles", {}))
    detail = {}
    counts = dict(unchanged=0, excluded=0, ordinary=0, baseline=0, changed=0)
    for chat in _iter_raw_conversations(str(archive)):
        cid = chat.get("conversation_id") or chat.get("id")
        if not cid or "mapping" not in chat or cid in seen:
            raise ValueError("导出数据格式错误或 ID 重复")
        seen.add(cid)
        key = "chatgpt_" + cid
        if key in old:
            digest = fingerprint(chat)
            if known.get(cid) == digest:
                counts["unchanged"] += 1
            else:
                counts["changed" if cid in known else "baseline"] += 1
                updates[cid] = digest
                existing[key] = old[key][0]
        elif cid in excluded:
            labels[cid] = safe(chat.get("title") or "无标题")
            counts["excluded"] += 1
        else:
            reason = describe(chat, names, phrases)
            if reason:
                title = "".join(c for c in str(chat.get("title") or "无标题") if c.isprintable())
                why, term, excerpt, stamp = reason
                detail[cid] = (date(chat.get("create_time") or stamp), safe(term), excerpt)
                candidates[cid] = (title, why, fingerprint(chat))
            else:
                counts["ordinary"] += 1
    if not seen:
        raise ValueError("导出中没有会话")
    return dict(archive=archive, vault=vault, names=names, phrases=phrases, guards=guards,
                known=known, excluded=excluded, updates=updates, existing=existing,
                candidates=candidates, counts=counts, detail=detail, labels=labels)


def apply(plan, approve, reject, undo=()):
    approve, reject = set(approve), set(reject)
    candidates = plan["candidates"]
    if approve & reject or not (approve | reject) <= candidates.keys():
        raise ValueError("候选选择冲突或超出范围")
    for path, before in plan["guards"].items():
        if (signature(path) if path.exists() else None) != before:
            raise RuntimeError("预览后数据已变化，请重新预览")
    if not set(undo) <= plan["excluded"]:
        raise ValueError("排除记录无效")
    selected = set(plan["updates"]) | approve
    expected = {**plan["updates"], **{cid: candidates[cid][2] for cid in approve | reject}}
    check_contents(plan, expected)
    excluded = (plan["excluded"] - set(undo)) | reject
    labels = {cid: candidates[cid][0] if cid in reject else plan["labels"].get(cid, "未命名") for cid in excluded}
    hashes = dict(plan["known"])
    hashes.update(plan["updates"])
    hashes.update({cid: candidates[cid][2] for cid in approve})
    state = dict(names=plan["names"], phrases=plan["phrases"], hashes=hashes,
                 excluded=sorted(excluded), excluded_titles=labels)
    if selected:
        build_vault([str(plan["archive"])], str(plan["vault"]), merge=True, selected_ids=selected,
                    chat_folder_overrides=plan["existing"], selection_state=state)
    else:
        dest = plan["vault"] / "_data" / STATE
        tmp = dest.with_suffix("." + uuid.uuid4().hex + ".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), "utf8")
        os.replace(tmp, dest)


def review(plan, ask=input):
    items = list(plan["candidates"])
    n = plan["counts"]
    _log(f"原馆首次比对 {n['baseline']}，更新 {n['changed']}，未变 {n['unchanged']}，"
          f"候选 {len(items)}，普通跳过 {n['ordinary']}，已排除 {n['excluded']}")
    for num, cid in enumerate(items, 1):
        title, reason, _ = plan["candidates"][cid]
        when, term, excerpt = plan["detail"][cid]
        _log(f"{num}. {when} | {title} | {reason}「{term}」 | {fingerprint(cid)[:8]}\n   {excerpt}")
    if not ask:
        return
    undo = set()
    def choose(prompt):
        while True:
            raw = ask(prompt + "（V 编号看原文，U 管理排除） ").strip()
            if raw.upper() == "U":
                hidden = sorted(plan["excluded"])
                for i, cid in enumerate(hidden, 1):
                    _log(i, safe(plan["labels"].get(cid, "未命名")), fingerprint(cid)[:8])
                if hidden:
                    pick = ask("撤销排除的编号，空格分开，回车返回 ").split()
                    if any(not n.isdigit() or not 1 <= int(n) <= len(hidden) for n in pick):
                        raise ValueError("排除编号越界")
                    undo.update(hidden[int(n)-1] for n in pick)
                else:
                    _log("暂无排除记录")
                continue
            view = re.fullmatch(r"[vV]\s*(\d+)", raw)
            if not view:
                break
            n = int(view[1])
            if 1 <= n <= len(items):
                show_original(plan, items[n-1])
            else:
                _log("编号越界")
        if raw.lower() == "q":
            raise KeyboardInterrupt
        indices = {int(i) for i in re.split(r"[,，\s]+", raw) if i}
        if not all(1 <= i <= len(items) for i in indices):
            raise ValueError("编号超出范围")
        return {items[i-1] for i in indices}
    yes = choose("收录编号（空格分开，回车留待下次，Q 取消） ") if items or plan["excluded"] else set()
    no = choose("以后不再提醒的编号（回车跳过，Q 取消） ") if items else set()
    if yes & no:
        raise ValueError("同一条不能同时收录和排除")
    if ask(f"同步已有 {len(plan['updates'])}，收录 {len(yes)}，永久排除 {len(no)}，撤销排除 {len(undo)}（下次预览生效）。输入 YES 确认，其他取消 ").strip() == "YES":
        apply(plan, yes, no, undo)
        _log("已保存本馆规则及选择")
    else:
        _log("已取消，没有写入")


if __name__ == "__main__":
    _configure_cli_output()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive")
    cli.add_argument("-o", "--out", required=True)
    cli.add_argument("--name", action="append")
    cli.add_argument("--phrase", action="append")
    cli.add_argument("--review", action="store_true", help="进入交互确认，默认只预览")
    args = cli.parse_args()
    try:
        review(preview(args.archive, args.out, args.name, args.phrase), input if args.review else None)
    except (EOFError, KeyboardInterrupt):
        _log("操作中断，请检查馆藏与快照")
