#!/usr/bin/env python3
"""Wenyi literature search, citations and reference verification."""
import argparse
import json
from pathlib import Path
import sys
import wenyi_auth as auth

PRESETS = ("ALL", "ECON_MGMT_FEATURED", "T0_FLAGSHIP", "ECON_TOP5", "FIN_TOP3", "ACCT_TOP3",
           "UTD24", "FT50", "PHBS50", "CSSCI", "CSSCI_EXT", "PKU_CORE", "AMI", "ECON_MGMT_CLC")
REFERENCE_FIELDS = {"index", "title", "doi", "workId", "firstAuthor", "authors", "year", "venue", "rawText"}


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = auth.commands(cli)
    search = sub.add_parser("search")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--scope", choices=("auto", "zh", "en", "all"), default="auto")
    search.add_argument("--limit", type=int, choices=range(1, 31), default=10)
    search.add_argument("--cursor")
    search.add_argument("--sort", choices=("relevance", "year", "citations"), default="relevance")
    search.add_argument("--preset", type=str.upper, choices=PRESETS)
    search.add_argument("--year-from", type=int)
    search.add_argument("--year-to", type=int)
    search.add_argument("--venue", action="append")
    search.add_argument("--author")
    search.add_argument("--core-tag", action="append")
    search.add_argument("--clc-prefix", action="append")
    search.add_argument("--exclude-retracted", action=argparse.BooleanOptionalAction)
    detail = sub.add_parser("detail")
    detail.add_argument("--work-id", action="append", required=True)
    detail.add_argument("--citation-style", choices=("all", "gbt7714", "bibtex", "none"), default="all")
    cite = sub.add_parser("citations")
    cite.add_argument("--work-id", required=True)
    cite.add_argument("--direction", choices=("both", "incoming", "outgoing"), default="both")
    cite.add_argument("--limit", type=int, default=20)
    for cmd in ("verify", "resolve"):
        ref = sub.add_parser(cmd)
        ref.add_argument("--doi")
        ref.add_argument("--title")
        ref.add_argument("--authors")
        ref.add_argument("--year", type=int)
        ref.add_argument("--venue")
        if cmd == "resolve":
            ref.add_argument("--work-id")
        else:
            batch = ref.add_mutually_exclusive_group()
            batch.add_argument("--file", type=Path, help="UTF-8 JSON array or JSONL (1–20 references)")
            batch.add_argument("--stdin", action="store_true", help="Read JSON or JSONL from standard input")
    for command in (cli, *sub.choices.values()):
        command.add_argument("--compact", action="store_true", default=argparse.SUPPRESS,
                             help="Emit one-line JSON without empty fields")
    return cli


def read_references(args):
    try:
        text = sys.stdin.read() if args.stdin else args.file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        raise RuntimeError("无法读取参考文献，请检查文件路径、权限及 UTF-8 编码。") from None
    text = text.lstrip("\ufeff").strip()
    try:
        rows = json.loads(text) if text.startswith("[") else [
            json.loads(line) for line in text.splitlines() if line.strip()
        ]
    except ValueError:
        raise RuntimeError("请提供 JSON 数组或每行一个 JSON 对象的 JSONL。") from None
    if not 1 <= len(rows) <= 20:
        raise RuntimeError("每次核验 1–20 条参考文献，请分批提交。")
    indices = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or row.keys() - REFERENCE_FIELDS:
            raise RuntimeError(f"第 {i + 1} 条须为仅含题录字段的 JSON 对象。")
        for key, value in row.items():
            expected = int if key in ("index", "year") else str
            if value is not None and type(value) is not expected:
                raise RuntimeError(f"第 {i + 1} 条的 {key} 类型不正确。")
        if not any((row.get(k) or "").strip() for k in ("title", "doi", "workId")):
            raise RuntimeError(f"第 {i + 1} 条需要 title、doi 或 workId。")
        index = row.setdefault("index", i)
        if index is None or index in indices:
            raise RuntimeError("index 必须是互不重复的整数。")
        indices.add(index)
    return rows


def run(args):
    cmd = args.command
    if cmd == "search":
        if not args.query.strip() and args.preset in (None, "ALL") and not any(v.strip() for v in args.venue or []):
            raise RuntimeError("请提供检索词，或指定期刊或非 ALL 预设。")
        if args.year_from is not None and args.year_to is not None and args.year_from > args.year_to:
            raise RuntimeError("--year-from 不能晚于 --year-to。")
        filters = dict(yearFrom=args.year_from, yearTo=args.year_to, venues=args.venue, author=args.author,
                       coreTags=args.core_tag, clcPrefixes=args.clc_prefix, excludeRetracted=args.exclude_retracted)
        filters = {k: v for k, v in filters.items() if v is not None}
        body = dict(query=args.query.strip(), scope=args.scope, limit=args.limit, cursor=args.cursor,
                    sort=args.sort, preset=args.preset, filters=filters or None)
    elif cmd == "detail":
        body = dict(workIds=args.work_id, citationStyle=args.citation_style)
    elif cmd == "citations":
        if not 1 <= args.limit <= 200:
            raise RuntimeError("Use a limit between 1 and 200")
        body = dict(workIds=[args.work_id], direction=args.direction, limit=args.limit)
    else:
        ref = dict(doi=args.doi, title=args.title, authors=args.authors, year=args.year, venue=args.venue)
        ref = {k: v for k, v in ref.items() if v is not None}
        if cmd == "verify" and (args.file or args.stdin):
            if ref:
                raise RuntimeError("--file 或 --stdin 不能与单条题录参数混用。")
            references = read_references(args)
        else:
            if cmd == "resolve":
                ref["workId"] = args.work_id
            if not any((ref.get(k) or "").strip() for k in ("title", "doi", "workId")):
                raise RuntimeError("Provide a DOI or title, or use resolve with a work ID")
            references = [dict(index=0, **ref)]
        body = {"references": references, "includeCandidates": True} if cmd == "verify" else ref
    return auth.authorized("literature/v2/" + cmd, {k: v for k, v in body.items() if v is not None})


if __name__ == "__main__":
    raise SystemExit(auth.main(parser(), run))
