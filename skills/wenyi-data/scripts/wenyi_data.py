#!/usr/bin/env python3
"""Browse Wenyi datasets and sync authorized files."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode, urlsplit
import wenyi_auth as auth


def dataset_id(value):
    if not re.fullmatch(r"[1-9][0-9]{0,18}", value):
        raise argparse.ArgumentTypeError("Expected a positive dataset or subtable ID")
    return value


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = auth.commands(cli)
    listing = sub.add_parser("list")
    listing.add_argument("--keyword", default="")
    listing.add_argument("--page", type=int, default=1)
    listing.add_argument("--size", type=int, default=10)
    sub.add_parser("my")
    for name in ("info", "preview", "manifest", "sync", "literature"):
        action = sub.add_parser(name)
        action.add_argument("id", type=dataset_id)
        if name in ("manifest", "sync"):
            action.add_argument("--subtable-id", type=dataset_id)
    return cli


def relative_name(item):
    name = item["fileName"]
    if item.get("subtableCode") and "/" not in name:
        name = item["subtableCode"] + "/" + name
    parts = name.split("/")
    if any(p in ("", ".", "..") or p.endswith((" ", ".")) or
           re.search(r'[\\:\x00-\x1f<>|"?*]', p) or re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", p)
           for p in parts):
        raise RuntimeError("Unsafe dataset file name")
    return Path(*parts)


def directory(path):
    if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
        raise RuntimeError("Unsafe dataset directory")
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def file_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.username is not None or parsed.port not in (None, 443)
            or not re.fullmatch(r"[a-z0-9-]+\.oss-[a-z0-9-]+\.aliyuncs\.com|[a-z0-9-]+\.fintextai\.com",
                                parsed.hostname or "")):
        raise RuntimeError("Expected a signed HTTPS dataset URL")
    return url


def fetch(item, dest):
    expected = int(item["fileSize"]) if item.get("fileSize") is not None else None
    checksum = (item.get("checksum") or "").strip('"').lower()
    alg = (item.get("checksumAlg") or "").lower()
    digest = None
    if alg == "sha256" or (not alg and len(checksum) == 64):
        digest = hashlib.sha256()
    elif alg in ("md5", "etag", "") and re.fullmatch("[0-9a-f]{32}", checksum):
        digest = hashlib.md5(usedforsecurity=False)
    fd, name = tempfile.mkstemp(dir=dest.parent, prefix=".sync-")
    try:
        # Signed requests are separate from the API and never carry its Bearer token.
        with os.fdopen(fd, "wb") as out, auth.HTTP.open(file_url(item["downloadUrl"]), timeout=60) as r:
            size = 0
            while True:
                block = r.read(1024 * 1024)
                if not block:
                    break
                size += len(block)
                if expected is not None and size > expected:
                    raise RuntimeError("Dataset size mismatch")
                if digest:
                    digest.update(block)
                out.write(block)
            if expected is not None and size != expected:
                raise RuntimeError("Dataset size mismatch")
            if digest and digest.hexdigest() != checksum:
                raise RuntimeError("Dataset checksum mismatch")
        os.replace(name, dest)
    finally:
        Path(name).unlink(missing_ok=True)


def sync(dataset, manifest):
    if str(manifest["datasetId"]) != dataset or not manifest.get("files"):
        raise RuntimeError("Invalid or empty sync manifest")
    home = directory(auth.AUTH.parent)
    root = directory(directory(home / "datasets") / dataset)
    plan = {}
    seen = set()
    for item in manifest["files"]:
        path = relative_name(item)
        dest = root / path
        if str(dest).casefold() in seen or dest.is_symlink():
            raise RuntimeError("Duplicate or unsafe dataset destination")
        seen.add(str(dest).casefold())
        parent = root
        for part in path.parts[:-1]:
            parent = directory(parent / part)
        if not dest.resolve().is_relative_to(root.resolve()):
            raise RuntimeError("Unsafe dataset destination")
        plan[dest] = item
    for dest, item in plan.items():
        fetch(item, dest)
    return {"datasetId": dataset, "files": [str(dest) for dest in plan], "quota": manifest.get("quota")}


def run(args):
    cmd = args.command
    if cmd == "list":
        return auth.authorized("dataset/list?" + urlencode(dict(keyword=args.keyword, page=args.page, size=args.size)))
    if cmd == "my":
        return auth.authorized("dataset/my")
    path = "dataset/" + args.id
    if cmd != "info":
        path += "/" + cmd
    if getattr(args, "subtable_id", None):
        path += "?subtableId=" + args.subtable_id
    if cmd == "sync":
        return sync(args.id, auth.authorized(path, {}))
    return auth.authorized(path)


if __name__ == "__main__":
    raise SystemExit(auth.main(parser(), run))
