# -*- coding: utf-8 -*-
"""Build the GitHub Pages artifact (dist/) from site/.

site/ mirrors learnopengl.com with root-relative URLs (href="/img/..."), which
only resolve when the site is served from a domain root. A GitHub Pages project
site lives under a sub-path (/LearningOpenGL/), so this step copies site/ into
dist/ and prefixes every root-relative reference inside HTML tags and CSS
url() with that base path. site/ itself stays untouched, so previewing it
locally (http.server from site/) keeps working.

Only tag attributes and CSS url() are rewritten; text, code blocks and scripts
are copied byte-for-byte. Files that must not be republished are skipped.

usage: python -I tools/build_pages.py [--base /LearningOpenGL] [--out dist]
"""
import argparse
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DEFAULT_BASE = "/LearningOpenGL"
VENDOR = "js/mathjax/"     # third-party tree: copied as is, never rewritten

# not republished here (the print-edition book is ALL RIGHTS RESERVED);
# links to these are pointed at the author's own copy instead
EXTERNAL = {
    "book/book_pdf.pdf": "https://learnopengl.com/book/book_pdf.pdf",
}

ATTR = re.compile(r"""(\s[a-zA-Z_:][-\w:.]*\s*=\s*)(["'])(/(?!/)[^"']*)\2""")
CSS_URL = re.compile(r"""url\(\s*(["']?)(/(?!/)[^"')]*)\1\s*\)""")

ROBOTS = "User-agent: *\nDisallow: /\n"

NOT_FOUND_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>404 - LearnOpenGL 双语镜像</title>
<style>
body { margin: 0; font: 16px/1.6 "Segoe UI", "Microsoft YaHei", sans-serif; background: #f3f3f3; color: #333; }
main { box-sizing: border-box; max-width: 560px; margin: 14vh auto 0; padding: 28px 36px; background: #fff; border-radius: 6px; box-shadow: 0 1px 4px rgba(0, 0, 0, .15); }
h1 { margin: 0 0 10px; font-size: 26px; font-weight: normal; }
p { margin: 0 0 18px; color: #666; }
a { color: #df783c; }
@media (max-width: 620px) { main { margin: 8vh 12px 0; padding: 20px 18px; } }
</style>
</head>
<body>
<main>
<h1>404 · 页面不存在</h1>
<p>镜像里没有这个页面。部分指向原站动态页面（如代码查看器）的链接无法离线提供。</p>
<p><a href="{base}/">返回首页 / Back to the home page</a></p>
</main>
</body>
</html>
"""

# ---------------------------------------------------------------- rewriting
class StartTags(HTMLParser):
    """Collect the source offset and name of every start tag in the document."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.spans = []        # [(offset of '<', tag name), ...]
        self._line_starts = [0]

    def feed(self, text):
        self._line_starts = [0] + [m.end() for m in re.finditer("\n", text)]
        super().feed(text)
        super().close()

    def handle_starttag(self, tag, attrs):
        line, col = self.getpos()
        self.spans.append((self._line_starts[line - 1] + col, tag))

def tag_end(text, start):
    """Index just past the '>' that closes the tag opened at `start`."""
    quote = None
    for i in range(start + 1, len(text)):
        c = text[i]
        if quote:
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == ">":
            return i + 1
    raise ValueError(f"unterminated tag at offset {start}")

def prefix_value(value, prefix):
    """Rewrite one root-relative reference ('/img/a.png' -> '/<prefix>/img/a.png')."""
    target = unquote(urlsplit(value).path).lstrip("/")
    if target in EXTERNAL:
        return EXTERNAL[target]
    return prefix + value

def rewrite_html(text, prefix):
    parser = StartTags()
    parser.feed(text)
    out, pos, n = [], 0, 0
    for start, tag in parser.spans:
        end = tag_end(text, start)
        src = text[start:end]
        if src[:1] != "<" or not src[1:].lower().startswith(tag):
            raise ValueError(f"tag offset mismatch for <{tag}>")
        new, k = ATTR.subn(
            lambda m: m.group(1) + m.group(2) + prefix_value(m.group(3), prefix) + m.group(2), src)
        if k:
            out.append(text[pos:start])
            out.append(new)
            pos = end
            n += k
    out.append(text[pos:])
    return "".join(out), n

def rewrite_css(text, prefix):
    return CSS_URL.subn(
        lambda m: "url(" + m.group(1) + prefix_value(m.group(2), prefix) + m.group(1) + ")", text)

def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()

def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Build the GitHub Pages artifact from site/.")
    ap.add_argument("--base", default=DEFAULT_BASE,
                    help="sub-path the site is served from, e.g. /LearningOpenGL (default: %(default)s)")
    ap.add_argument("--out", default="dist", help="output directory (default: dist)")
    args = ap.parse_args()

    base = "/" + args.base.strip("/")
    prefix = "" if base == "/" else base
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = (ROOT / out_dir).resolve()
    if out_dir == ROOT or out_dir in ROOT.parents or out_dir == SITE or SITE in out_dir.parents:
        sys.exit(f"refusing to use {out_dir} as the output directory")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    files = size = html = html_refs = css = css_refs = 0
    skipped = []
    for src in sorted(SITE.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(SITE).as_posix()
        if rel in EXTERNAL:
            skipped.append(rel)
            continue
        dst = out_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        lower = rel.lower()
        if lower.endswith(".html") and not rel.startswith(VENDOR):
            text, n = rewrite_html(read(src), prefix)
            write(dst, text)
            html, html_refs = html + 1, html_refs + n
        elif lower.endswith(".css") and not rel.startswith(VENDOR):
            text, n = rewrite_css(read(src), prefix)
            write(dst, text)
            css, css_refs = css + 1, css_refs + n
        else:
            shutil.copy2(src, dst)
        files += 1
        size += dst.stat().st_size

    write(out_dir / ".nojekyll", "")
    write(out_dir / "404.html", NOT_FOUND_PAGE.replace("{base}", base.rstrip("/") or "/"))
    write(out_dir / "robots.txt", ROBOTS)

    where = out_dir.relative_to(ROOT).as_posix() if out_dir.is_relative_to(ROOT) else str(out_dir)
    print(f"built {where}/ from site/ with base {base}")
    print(f"  {files} files, {size / 1048576:.1f} MB"
          + (f" (not published: {', '.join(skipped)})" if skipped else ""))
    print(f"  html: {html} files, {html_refs} references prefixed")
    print(f"  css:  {css} files, {css_refs} url() prefixed")

if __name__ == "__main__":
    main()
