#!/usr/bin/env python3
"""Copy the built site to DEST as the offline manual (ADR 0067, #277).

The site links with root paths (/docs/install/), which a browser resolves
against file:/// and so cannot follow on disk. The copy rewrites every
root path in href, src and CSS url() to a path relative to the file, with
index.html added to directory links. Links to other sites stay as they are.
The sitemap, robots file, 404 page and README are web-only and left
out.

    tools/site/offline.py SITE DEST
"""
import os
import pathlib
import re
import shutil
import sys

SKIP = {"README.md", "robots.txt", "sitemap.xml", "404.html"}
ATTR = re.compile(r'\b(href|src)="(/(?!/)[^"]*)"')
CSS_URL = re.compile(r'url\("?(/(?!/)[^")]*)"?\)')


def local(url: str, page: pathlib.Path, dest: pathlib.Path) -> str:
    """A root path (/docs/x/?v=1#y) as a path relative to page's folder."""
    path, _, frag = url.partition("#")
    path = path.split("?", 1)[0]
    if path.endswith("/"):
        path += "index.html"
    rel = os.path.relpath(dest / path.lstrip("/"), page.parent)
    return rel + ("#" + frag if frag else "")


def convert(site: pathlib.Path, dest: pathlib.Path) -> int:
    if dest.exists():
        shutil.rmtree(dest)
    count = 0
    for src in sorted(site.rglob("*")):
        rel = src.relative_to(site)
        if src.is_dir() or rel.name in SKIP:
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in (".html", ".css"):
            text = src.read_text()
            text = ATTR.sub(lambda m: f'{m.group(1)}="{local(m.group(2), out, dest)}"', text)
            text = CSS_URL.sub(lambda m: f'url("{local(m.group(1), out, dest)}")', text)
            out.write_text(text)
        else:
            shutil.copyfile(src, out)
        count += 1
    return count


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
        return 2
    site, dest = pathlib.Path(argv[0]), pathlib.Path(argv[1])
    if not (site / "docs" / "index.html").is_file():
        print(f"offline: {site} has no docs/index.html; build the site first", file=sys.stderr)
        return 1
    print(f"offline: wrote {convert(site, dest)} files to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
