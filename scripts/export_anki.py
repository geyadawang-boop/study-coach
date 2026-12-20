#!/usr/bin/env python3
"""Export records/cards.jsonl as an Anki-importable TSV file.

Uses Anki's text-file headers (2.1.54+):

  #separator:tab / #html:true / #notetype column / #deck column
  #tags column / #guid column

New exports use a persisted knowledge-base UUID plus card ID, so moving the
knowledge base or changing decks does not change GUIDs. Legacy TSV GUIDs are
preserved in auto mode; explicit scoped migration creates new Anki notes. No API key and no AnkiConnect required.

Usage:
  python export_anki.py --chat-id '<本聊天键>' --kb '<已选绝对路径>'
  python export_anki.py --chat-id '<本聊天键>' --kb '<已选绝对路径>' --deck "考研::数学" --all --json

Then in Anki: File > Import, pick views/anki-cards.tsv.

Exit codes: 0 = exported; 2 = missing knowledge base or bad args.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import tempfile
import uuid
import html
import json
import re
import sys
from pathlib import Path
from kb_location import selected_or_explicit, scoped_path, add_chat_argument, LocationError

from export_cards import prompt_for, signal_text
from scientific_text import html_text, display_warnings

HEADERS = [
    "#separator:tab",
    "#html:true",
    "#notetype column:5",
    "#deck column:4",
    "#tags column:3",
    "#guid column:6",
]
TAG_SPACE = re.compile(r"\s+")


def one_line(value: object) -> str:
    return TAG_SPACE.sub(" ", str(value or "")).strip()


def tag_part(value: str) -> str:
    return TAG_SPACE.sub("_", value.strip()) or "未分类"


def htmlize(value: object) -> str:
    return html_text(str(value or "").replace("\t", " ").replace("\r\n", "\n").replace("\r", "\n"), mathjax=True)


def back_html(card: dict) -> str:
    lines: list[str] = []
    if card.get("method"):
        lines.append(f"<b>方法</b>：{htmlize(card['method'])}")
    steps = card.get("steps")
    if isinstance(steps, list) and steps:
        lines.append("<b>步骤</b>：")
        lines.extend(f"{i}. {htmlize(step)}" for i, step in enumerate(steps, 1))
    if card.get("boundary"):
        lines.append(f"<b>边界</b>：{htmlize(card['boundary'])}")
    evidence = card.get("evidence")
    if isinstance(evidence, list) and evidence:
        lines.append("<b>证据</b>：" + htmlize("；".join(str(e) for e in evidence)))
    return "<br>".join(lines) or "（卡片内容待补）"


def row_for(card: dict, deck: str, notetype: str, guid: str | None = None) -> tuple[list[str], bool]:
    cid = str(card.get("id"))
    signal = signal_text(card)
    prompt = prompt_for(card)
    front = htmlize(prompt)
    if signal and signal not in prompt:
        front += f"<br><br><i>信号：{htmlize(signal)}</i>"
    ctype = one_line(card.get("type")) or "未分类"
    tags = " ".join(dict.fromkeys(["study-coach", f"study-coach::{tag_part(ctype)}", "review"]))
    back = back_html(card)
    incomplete = back == "（卡片内容待补）"
    fields = [
        front,
        back,
        tags,
        one_line(deck) or "study-coach",
        one_line(notetype) or "Basic",
        guid or cid,
    ]
    if any("\t" in field or "\n" in field for field in fields):
        raise ValueError(f"卡片 {cid} 的字段含制表符或换行，会破坏 TSV")
    return fields, incomplete


def load_cards(path: Path) -> tuple[list[dict], int]:
    cards: list[dict] = []
    skipped = 0
    if not path.is_file():
        return cards, skipped
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            skipped += 1
            continue
        if isinstance(item, dict) and item.get("id"):
            cards.append(item)
        else:
            skipped += 1
    return cards, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_chat_argument(parser)
    parser.add_argument("--kb", help="学习库根目录")
    parser.add_argument("--out", help="输出文件，默认 <kb>/views/anki-cards.tsv")
    parser.add_argument("--deck", default="study-coach", help="Anki 牌组名，默认 study-coach")
    parser.add_argument("--notetype", default="Basic", help="Anki 笔记类型，默认 Basic")
    parser.add_argument("--guid-mode", choices=["auto", "scoped", "legacy"], default="auto",
                        help="auto 保留旧 TSV 的 legacy GUID；新库使用持久 UUID；scoped 迁移会产生新 Anki 笔记")
    parser.add_argument("--all", action="store_true", help="含 retired 卡片")
    parser.add_argument("--dry-run", action="store_true", help="只报告，不写文件")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        kb = selected_or_explicit(args.kb, args.chat_id)
        if args.out: args.out = str(scoped_path(args.out, kb, args.chat_id))
    except (LocationError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if not kb.is_dir():
        print(f"学习库不存在：{kb}", file=sys.stderr)
        return 2
    if "\t" in args.deck or "\n" in args.deck or "\t" in args.notetype or "\n" in args.notetype:
        print("--deck / --notetype 不能含制表符或换行", file=sys.stderr)
        return 2

    out = Path(args.out) if args.out else kb / "views/anki-cards.tsv"
    cards, skipped = load_cards(kb / "records/cards.jsonl")
    identity_path = kb / ".study-coach/anki-identity.json"
    warnings = []
    identity_existed = identity_path.is_file()
    try:
        identity = json.loads(identity_path.read_text(encoding="utf-8")) if identity_existed else {}
        if identity_existed and (not isinstance(identity, dict) or identity.get("schema") != 1 or not isinstance(identity.get("uuid"), str) or identity.get("mode") not in {"legacy", "scoped"}):
            raise ValueError("invalid identity")
        if identity_existed:
            uuid.UUID(identity["uuid"])
    except (ValueError, OSError) as exc:
        print(f"无法读取 Anki identity，拒绝改变 GUID：{exc}", file=sys.stderr)
        return 2
    old_legacy = False
    for old_export in {out, kb / "views/anki-cards.tsv"}:
        if old_export.is_file():
            for line in old_export.read_text(encoding="utf-8-sig").splitlines():
                fields = line.split("\t")
                if len(fields) == 6 and fields[-1].startswith("CARD-"):
                    old_legacy = True
    previous = identity.get("mode") or ("legacy" if old_legacy else None)
    mode = (previous or "scoped") if args.guid_mode == "auto" else args.guid_mode
    identity = {"schema": 1, "uuid": identity.get("uuid") or str(uuid.uuid4()), "mode": mode}
    if mode == "legacy":
        warnings.append("保留旧 CARD-* GUID；不同学习库仍可能碰撞。迁移 scoped 会创建新笔记，不保证旧排期关联，请先备份并在 Anki 手工迁移。")
    if previous and previous != mode:
        warnings.append("GUID 模式改变：Anki 可能创建新笔记；未自动迁移旧笔记或排期。")

    if not args.dry_run:
        # Publish a complete identity atomically without overwriting a concurrent
        # first exporter. Both processes render using the winning UUID.
        identity_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=identity_path.parent,
                                         prefix="anki-identity-", suffix=".tmp", delete=False) as handle:
            json.dump(identity, handle)
            temporary = Path(handle.name)
        try:
            if not identity_existed:
                try:
                    os.link(temporary, identity_path)
                except FileExistsError:
                    pass
                identity = json.loads(identity_path.read_text(encoding="utf-8"))
                if identity.get("mode") != mode:
                    raise ValueError("concurrent export chose another GUID mode; retry")
            elif json.loads(identity_path.read_text(encoding="utf-8")) != identity:
                os.replace(temporary, identity_path)
        finally:
            temporary.unlink(missing_ok=True)
    rows: list[str] = list(HEADERS)
    exported = 0
    retired_skipped = 0
    incomplete: list[str] = []
    try:
        for card in cards:
            if str(card.get("status", "")).lower() == "retired" and not args.all:
                retired_skipped += 1
                continue
            warnings.extend(f"{card.get('id')}: {warning}" for warning in display_warnings(card))
            guid = str(card.get("id")) if mode == "legacy" else hashlib.sha256((identity["uuid"] + ":" + str(card.get("id"))).encode()).hexdigest()[:32]
            fields, thin = row_for(card, args.deck, args.notetype, guid)
            if thin:
                incomplete.append(str(card.get("id")))
            rows.append("\t".join(fields))
            exported += 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    text = "\n".join(rows) + "\n"
    if not args.dry_run:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")

    summary = {
        "kb": kb.as_posix(),
        "out": out.as_posix(),
        "cards": len(cards),
        "exported": exported,
        "retiredSkipped": retired_skipped,
        "incomplete": incomplete,
        "skippedLines": skipped,
        "bytes": len(text.encode("utf-8")),
        "dryRun": args.dry_run,
        "guidMode": mode,
        "warnings": warnings,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(
            f"exported={exported} retired={retired_skipped} "
            f"incomplete={len(incomplete)} skipped={skipped} -> {out}"
        )
        for warning in warnings:
            print("warning: " + warning, file=sys.stderr)
        if incomplete:
            print("内容待补：" + "、".join(incomplete))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
