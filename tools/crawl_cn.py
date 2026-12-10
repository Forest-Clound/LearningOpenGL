# -*- coding: utf-8 -*-
"""Download the LearnOpenGL-CN pages that correspond to EN chapters.

Builds an EN-pageid -> CN-url map by normalising URL segments
(strip leading "NN " numbers, drop non-alphanumerics), then saves each
CN page raw HTML to crawl_cn/<enpageid>.html plus a titles manifest.
"""
import json
import re
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from bs4 import BeautifulSoup

CN_BASE = "https://learnopengl-cn.github.io"
OUT = Path(r"F:\workspace\LearnOpenGL\crawl_cn")
MANI = Path(r"F:\workspace\LearnOpenGL\manifests")

# EN-segment-normalised -> CN segment (special cases)
SPECIAL = {"introduction": "intro", "coderepository": "code_repo"}

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0 personal-offline-study mirror"})

def fetch(url, tries=3):
    last = None
    for i in range(tries):
        try:
            r = session.get(url, timeout=40)
            if r.status_code == 200:
                return r.text
            last = f"HTTP {r.status_code}"
        except Exception as e:  # noqa: BLE001
            last = str(e)
        time.sleep(1.5 * (i + 1))
    print(f"  !! FAILED {url} ({last})")
    return None

def norm_seg(s):
    s = unquote(s)
    s = re.sub(r"^\s*\d+\s+", "", s)      # "01 Getting started" -> "Getting started"
    s = s.lower()
    s = re.sub(r"[^a-z0-9]", "", s)
    return s

def norm_path(path):
    segs = [norm_seg(s) for s in path.strip("/").split("/") if s]
    return tuple(segs)

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    MANI.mkdir(parents=True, exist_ok=True)

    # ---- EN page list (from the raw sample page nav)
    en_nav_src = Path(r"F:\workspace\LearnOpenGL\crawl_en\_sample.html").read_text(encoding="utf-8", errors="replace")
    en_pages = sorted({urlparse(a).path.strip("/") for a in
                       re.findall(r'href="https://learnopengl\.com/([^"]+)"', en_nav_src)})

    # ---- CN link universe: homepage + one chapter page
    cn_paths = set()
    for url in [CN_BASE + "/", CN_BASE + "/01%20Getting%20started/01%20OpenGL/"]:
        html = fetch(url)
        if not html:
            continue
        soup = BeautifulSoup(html, "lxml")
        for a in soup.find_all("a", href=True):
            h = a["href"]
            if h.startswith(("http://", "https://", "#", "mailto:")):
                if not h.startswith(CN_BASE):
                    continue
                p = urlparse(h).path.strip("/")
            else:
                base_dir = url.rsplit("/", 1)[0] + "/"
                from urllib.parse import urljoin
                p = urlparse(urljoin(base_dir, h)).path.strip("/")
            if p and p not in ("legacy",) and unquote(p) and not p.endswith((".css", ".js", ".png", ".jpg", ".ico", ".xml")):
                cn_paths.add(p)

    cn_index = {}
    for p in cn_paths:
        key = norm_path(p)
        if key and key not in cn_index:
            cn_index[key] = p

    mapping = {}
    for en in en_pages:
        key = tuple(SPECIAL.get(s, s) for s in norm_path(en))
        cn = cn_index.get(key)
        if cn:
            mapping[en] = cn
    (MANI / "cn-map.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"EN pages: {len(en_pages)}, CN matched: {len(mapping)}")
    missing = [e for e in en_pages if e not in mapping]
    print("no CN match for:", ", ".join(missing) or "(none)")

    # ---- download CN pages, grab h1 titles
    titles = {}
    for i, (en, cn) in enumerate(sorted(mapping.items())):
        url = CN_BASE + "/" + cn + "/"
        html = fetch(url)
        if not html:
            continue
        (OUT / (en.replace("/", "++") + ".html")).write_text(html, encoding="utf-8")
        soup = BeautifulSoup(html, "lxml")
        main_col = soup.select_one('div.col-md-9[role="main"]') or soup.select_one("div.col-md-9")
        h1 = main_col.find("h1") if main_col else soup.find("h1")
        if h1:
            titles[en] = h1.get_text(strip=True)
        print(f"[{i+1}/{len(mapping)}] {en} <- {cn}")
        time.sleep(0.25)

    (MANI / "cn-titles.json").write_text(
        json.dumps(titles, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done")

if __name__ == "__main__":
    main()
