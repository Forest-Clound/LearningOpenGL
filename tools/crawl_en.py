# -*- coding: utf-8 -*-
"""Mirror learnopengl.com into a local, ad-free static site.

- Discovers all chapter pages from the site nav.
- Rewrites absolute learnopengl.com URLs to site-root-relative ones.
- Strips ads / consent / disqus / analytics.
- Tags translatable blocks with data-blk=N and writes a manifest per page.
- Downloads all referenced assets (css/js/img), including Google-Fonts css.
"""
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

BASE = "https://learnopengl.com"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site"
META = ROOT / "manifests" / "en"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) personal-offline-study mirror"}
AD_SCRIPT = re.compile(r"(ezoic|ezojs|adsbygoogle|googlesyndication|gatekeeper|ethicalads|disqus|googletagmanager|googleanalytics|analytics\.js|ethernalads)", re.I)
AD_ID = re.compile(r"^(ezoic|rightad|right\w*tenthad|left\w*tenthad|header_ad|admessage|disqus_thread|waldo)", re.I)

session = requests.Session()
session.headers.update(UA)

def fetch(url, binary=False, tries=3):
    last = None
    for i in range(tries):
        try:
            r = session.get(url, timeout=40)
            if r.status_code == 200:
                return r.content if binary else r.text
            if r.status_code == 404:
                return None
            last = f"HTTP {r.status_code}"
        except Exception as e:  # noqa: BLE001
            last = str(e)
        time.sleep(1.5 * (i + 1))
    print(f"  !! FAILED {url} ({last})")
    return None

# ---------------------------------------------------------------- block tagging
TEXT_TAGS = {"p": "text", "note": "note", "warning": "note", "tip": "note",
             "caution": "note", "important": "note"}
HEAD_TAGS = {"h2": "heading", "h3": "heading", "h4": "heading", "h5": "heading"}
RECURSE_TAGS = {"div", "figure", "blockquote", "section", "article", "details"}

def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()

def walk(parent, manifest, state, depth=0):
    """Assign data-blk ids to translatable blocks; record everything in order."""
    for child in parent.children:
        if not isinstance(child, Tag):
            continue
        name = child.name.lower()
        if name == "h1":
            if child.get("id") == "content-title":
                i = state["n"]; state["n"] += 1
                child["data-blk"] = str(i)
                manifest.append({"i": i, "tag": name, "kind": "title",
                                 "html": child.decode_contents()})
            continue  # content-url h1 stays untouched
        if name in TEXT_TAGS:
            i = state["n"]; state["n"] += 1
            child["data-blk"] = str(i)
            manifest.append({"i": i, "tag": name, "kind": TEXT_TAGS[name],
                             "html": child.decode_contents()})
        elif name in HEAD_TAGS:
            i = state["n"]; state["n"] += 1
            child["data-blk"] = str(i)
            manifest.append({"i": i, "tag": name, "kind": "heading",
                             "html": child.decode_contents()})
        elif name in ("ul", "ol"):
            for li in child.find_all("li", recursive=False):
                i = state["n"]; state["n"] += 1
                li["data-blk"] = str(i)
                manifest.append({"i": i, "tag": "li", "kind": "li",
                                 "html": li.decode_contents()})
        elif name == "pre":
            code = child.get_text()
            manifest.append({"i": None, "tag": "pre", "kind": "code",
                             "sig": norm_ws(code)[:4000]})
        elif name == "img":
            manifest.append({"i": None, "tag": "img", "kind": "img",
                             "src": child.get("src", ""),
                             "sig": Path(urlparse(child.get("src", "")).path).name.lower()})
        elif name == "table":
            manifest.append({"i": None, "tag": "table", "kind": "other"})
        elif name in RECURSE_TAGS:
            walk(child, manifest, state, depth + 1)
        # hr / br / others: ignore

# ---------------------------------------------------------------- page processing
def collect_assets(soup, page_url, assets):
    def add(raw):
        if not raw or raw.startswith(("data:", "#", "javascript:")):
            return
        if raw.startswith("//"):
            raw = "https:" + raw
        # treat site-relative refs as root-relative (mirror keeps root layout)
        if not raw.startswith(("http:", "https:")):
            raw = "/" + raw.lstrip("/")
        url = urljoin(BASE, raw)
        if url.startswith(BASE + "/") or url == BASE:
            p = urlparse(url)
            local = p.path.lstrip("/")
            # never mirror our own injected layer, and only real static assets
            if not local or local.startswith(("lang/", "translations/")):
                return
            if not re.search(r"\.(css|js|png|jpe?g|gif|svg|ico|woff2?|ttf|eot|otf|mp4|webm|zip|pdf)$", local, re.I):
                return
            assets.add((url, local))

    for tag in soup.find_all("link"):
        rel = " ".join(tag.get("rel", []))
        if tag.get("href") and ("stylesheet" in rel or "icon" in rel):
            add(tag["href"])
    for tag in soup.find_all(["script", "img", "source", "video", "audio", "track"]):
        if tag.get("src"):
            add(tag["src"])
        if tag.get("data-src"):
            add(tag["data-src"])
    for tag in soup.find_all("a"):
        h = tag.get("href", "")
        if re.search(r"\.(zip|7z|rar|pdf|tar|gz|mp4|webm|png|jpe?g|gif|svg|ico)$", h, re.I):
            add(h)

def strip_ads(soup):
    for s in soup.find_all("script"):
        src = s.get("src", "")
        txt = s.get_text() or ""
        if (src and AD_SCRIPT.search(src)) or (not src and txt and AD_SCRIPT.search(txt)):
            s.decompose()
    for d in soup.find_all(id=AD_ID):
        d.decompose()
    for d in soup.find_all("ins", class_=re.compile("adsbygoogle", re.I)):
        d.decompose()
    for d in soup.find_all(id="disqus_thread"):
        d.decompose()

def process_page(html, path):
    # rewrite absolute self-URLs to root-relative (fixes inline JS redirect too)
    html = (html.replace("https://learnopengl.com/", "/")
                .replace("https://www.learnopengl.com/", "/")
                .replace("http://www.learnopengl.com/", "/")
                .replace('href="https://learnopengl.com"', 'href="/"'))
    soup = BeautifulSoup(html, "lxml")
    strip_ads(soup)

    # nav imgs are referenced relative to site root -> make root-relative
    for img in soup.find_all("img"):
        src = img.get("src", "")
        if src and not src.startswith(("/", "http", "data:")):
            img["src"] = "/" + src.lstrip("/")

    content = soup.select_one("#content")
    manifest = []
    if content is not None:
        walk(content, manifest, {"n": 0})

    body = soup.find("body")
    if body is not None:
        body["data-page"] = path
    head = soup.find("head")
    if head is not None:
        # the original pages have no viewport: without it phones render the
        # 1420px layout zoomed out (see site/lang/responsive.css)
        if soup.find("meta", attrs={"name": "viewport"}) is None:
            head.insert(0, soup.new_tag("meta", attrs={"name": "viewport",
                                                       "content": "width=device-width, initial-scale=1"}))
        link = soup.new_tag("link", rel="stylesheet", href="/lang/lang.css")
        responsive = soup.new_tag("link", rel="stylesheet", href="/lang/responsive.css")
        sc = soup.new_tag("script", src="/lang/lang.js", defer=True)
        head.append(link)
        head.append(responsive)   # after lang.css: it overrides it on narrow screens
        head.append(sc)
    return soup, manifest

# ---------------------------------------------------------------- css post-processing
def localize_css(css_path: Path):
    """Download url()/@import targets referenced by a local css file."""
    try:
        text = css_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    css_url_root = "/" + css_path.relative_to(OUT).as_posix()
    changed = False
    for m in re.finditer(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", text):
        raw = m.group(1)
        if raw.startswith("data:"):
            continue
        url = raw if raw.startswith("http") else urljoin(BASE + css_url_root, raw)
        if "fonts.googleapis.com" in url:
            try:
                r = session.get(url, timeout=30, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"})
                gcss = r.text if r.status_code == 200 else None
            except Exception:  # noqa: BLE001
                gcss = None
            if not gcss:
                continue
            gpath = OUT / "fonts" / "gudea.css"
            gpath.parent.mkdir(parents=True, exist_ok=True)
            # inline the woff files
            def font_repl(fm):
                furl = fm.group(1)
                fname = "fonts/files/" + Path(urlparse(furl).path).name
                fdest = OUT / fname
                if not fdest.exists():
                    data = fetch(furl, binary=True)
                    if data:
                        fdest.parent.mkdir(parents=True, exist_ok=True)
                        fdest.write_bytes(data)
                return f"url(/{fname})" if (OUT / fname).exists() else fm.group(0)
            gcss = re.sub(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", font_repl, gcss)
            gpath.write_text(gcss, encoding="utf-8")
            text = text.replace(m.group(0), "url(/fonts/gudea.css)")
            changed = True
            continue
        if not url.startswith(BASE):
            continue
        p = urlparse(url)
        local = p.path.lstrip("/")
        if not local:
            continue
        dest = OUT / local
        if not dest.exists():
            data = fetch(url, binary=True)
            if data is None:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        # normalise ref to root-relative so it works from any css location
        new_ref = f"url(/{local})"
        if m.group(0) != new_ref:
            text = text.replace(m.group(0), new_ref)
            changed = True
    if changed:
        css_path.write_text(text, encoding="utf-8")

# ---------------------------------------------------------------- main
def main():
    META.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    home = fetch(BASE + "/")
    if not home:
        sys.exit("cannot fetch homepage")
    home_soup = BeautifulSoup(home, "lxml")  # raw nav: hrefs still absolute
    nav = home_soup.select_one("#nav")
    if nav is None:
        sys.exit("no nav on homepage")
    pages = [""]
    for a in nav.find_all("a", href=True):
        href = a["href"]
        if href.startswith("https://learnopengl.com/"):
            p = urlparse(href).path.strip("/")
            if p and p not in pages:
                pages.append(p)
    print(f"discovered {len(pages)} pages")

    assets = set()
    for idx, path in enumerate(pages):
        url = BASE + "/" + path
        html = fetch(url)
        if html is None:
            print(f"  !! page failed: {url}")
            continue
        soup, manifest = process_page(html, path)
        collect_assets(soup, url, assets)
        dest = OUT / path / "index.html" if path else OUT / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(str(soup), encoding="utf-8")
        mname = path if path else "_home"
        (META / (mname.replace("/", "++") + ".json")).write_text(
            json.dumps({"path": path, "blocks": manifest}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        ntext = sum(1 for b in manifest if b["i"] is not None)
        print(f"[{idx+1}/{len(pages)}] {path or '(home)'}  blocks={ntext}")
        time.sleep(0.25)

    print(f"downloading {len(assets)} assets ...")
    ok = fail = 0
    for url, local in sorted(assets):
        dest = OUT / local
        if dest.exists():
            ok += 1
            continue
        data = fetch(url, binary=True)
        if data is None:
            fail += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        ok += 1
        time.sleep(0.1)
    print(f"assets ok={ok} fail={fail}")

    for css in [OUT / "layout.css", OUT / "js/styles/obsidian.css"]:
        if css.exists():
            localize_css(css)
    print("done")

if __name__ == "__main__":
    main()
