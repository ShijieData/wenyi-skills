#!/usr/bin/env python3
"""Wenyi literature search, citations and reference verification."""
import argparse
import wenyi_auth as auth


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = auth.commands(cli)
    search = sub.add_parser("search")
    search.add_argument("query")
    search.add_argument("--scope", choices=("zh", "en", "all"), default="all")
    search.add_argument("--limit", type=int, choices=range(1, 31), default=10)
    search.add_argument("--cursor")
    search.add_argument("--sort", choices=("relevance", "year", "citations"), default="relevance")
    search.add_argument("--preset")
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
    return cli


def run(args):
    cmd = args.command
    if cmd == "search":
        body = dict(query=args.query, scope=args.scope, limit=args.limit, cursor=args.cursor,
                    sort=args.sort, preset=args.preset)
    elif cmd == "detail":
        body = dict(workIds=args.work_id, citationStyle=args.citation_style)
    elif cmd == "citations":
        if not 1 <= args.limit <= 200:
            raise RuntimeError("Use a limit between 1 and 200")
        body = dict(workIds=[args.work_id], direction=args.direction, limit=args.limit)
    else:
        body = dict(doi=args.doi, title=args.title, authors=args.authors, year=args.year, venue=args.venue)
        if cmd == "resolve":
            body["workId"] = args.work_id
        if not any(body.get(k) for k in ("title", "doi", "workId")):
            raise RuntimeError("Provide a DOI or title, or use resolve with a work ID")
    body = {k: v for k, v in body.items() if v is not None}
    if cmd == "verify":
        body = {"references": [dict(index=0, **body)], "includeCandidates": True}
    return auth.authorized("literature/v2/" + cmd, body)


if __name__ == "__main__":
    raise SystemExit(auth.main(parser(), run))
