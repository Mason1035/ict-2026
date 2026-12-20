"""Check repository-relative Markdown links in the Git index, including sparse checkouts.

Run after git add. Reads staged blobs only. Does not fetch, resolve external URLs
or run project code. Handles inline links/images and the heading anchors in use here.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys
import unicodedata
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
GIT = ["git", "--no-lazy-fetch", "-C", str(ROOT)]
LINK = re.compile(r'\]\(\s*(?:<([^>\n]+)>|((?:[^()\s]|\([^()\n]*\))+))(?:\s+"[^"\n]*")?\s*\)')
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*$")
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
ANCHOR = re.compile(r"""<a\s+(?:name|id)=["']([^"']+)["']""", re.I)


def staged_documents():
    paths, names, ids = set(), [], []
    entries = subprocess.check_output(GIT + ["ls-files", "-sz"]).split(b"\0")
    for entry in filter(None, entries):
        meta, raw_path = entry.split(b"\t", 1)
        _, oid, stage = meta.split()
        if stage != b"0":
            raise ValueError("Resolve Git conflicts before checking links.")
        name = raw_path.decode("utf-8")
        paths.add(name)
        paths.update(p.as_posix() for p in PurePosixPath(name).parents)
        if name.lower().endswith(".md"):
            names.append(name)
            ids.append(oid)
    data = subprocess.check_output(GIT + ["cat-file", "--batch"], input=b"\n".join(ids) + b"\n")
    docs = {}
    pos = 0
    for name, oid in zip(names, ids):
        end = data.index(b"\n", pos)
        actual, kind, size = data[pos:end].split()
        if actual != oid or kind != b"blob":
            raise ValueError(f"Cannot read {name}")
        pos = end + 1
        docs[name] = data[pos:pos + int(size)].decode("utf-8-sig")
        pos += int(size) + 1
    return paths, docs


def lines(text):
    fence = ""
    for number, line in enumerate(text.splitlines(), 1):
        marker = FENCE.match(line)
        if fence:
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
        elif marker:
            fence = marker.group(1)
        else:
            yield number, line


def anchors(text):
    seen = Counter()
    result = set()
    for _, line in lines(text):
        result.update(ANCHOR.findall(line))
        match = HEADING.match(line)
        if match:
            title = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", match.group(1)).lower()
            slug = "".join(ch for ch in title if ch in "-_ " or
                           unicodedata.category(ch)[0] in "LMN").replace(" ", "-")
            result.add(slug + (f"-{seen[slug]}" if seen[slug] else ""))
            seen[slug] += 1
    return result


def audit(paths, docs):
    stats = Counter(documents=len(docs))
    headings, failures = {}, []
    for name, text in docs.items():
        for lineno, line in lines(text):
            for match in LINK.finditer(line):
                url = urlsplit(match.group(1) or match.group(2))
                if url.scheme or url.netloc:
                    continue
                path = unquote(url.path)
                target = posixpath.join(posixpath.dirname(name), path) if path else name
                target = posixpath.normpath(target.lstrip("/"))
                stats["links"] += 1
                if target not in paths:
                    failures.append(f"{name}:{lineno} missing {target}")
                elif url.fragment and target in docs:
                    stats["anchors"] += 1
                    if target not in headings:
                        headings[target] = anchors(docs[target])
                    if unquote(url.fragment) not in headings[target]:
                        failures.append(f"{name}:{lineno} missing {target}#{url.fragment}")
    return stats, failures


def main():
    stats, failures = audit(*staged_documents())
    for issue in failures:
        print(issue)
    print(f"Git index: {stats['documents']} Markdown files, {stats['links']} relative links, "
          f"{stats['anchors']} anchors, {len(failures)} issues.")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
