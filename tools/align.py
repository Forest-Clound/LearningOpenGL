# -*- coding: utf-8 -*-
"""Align EN content blocks with CN translated blocks, emit per-page translation JSON.

Alignment = Needleman-Wunsch over ordered block sequences from both pages.
Code blocks (identical text) and images (same basename) act as high-score
anchors; text blocks pair by tag/feature/length similarity. Output only
contains pairs whose EN side carries a data-blk id.
"""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup, NavigableString, Tag

ROOT = Path(__file__).resolve().parent.parent
EN_MANI = ROOT / "manifests" / "en"
CN_DIR = ROOT / "crawl_cn"
SITE = ROOT / "site"
TRANS = SITE / "lang" / "translations"
CN_BASE = "https://learnopengl-cn.github.io"

TEXTISH = {"title", "text", "note", "li", "heading"}
GAP = -2.0

# ---------------------------------------------------------------- helpers
def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()

def strip_tags(html):
    return norm_ws(re.sub(r"<[^>]+>", " ", html))

def cn_chars(html):
    return len(re.findall(r"[\u4e00-\u9fff]", html))

def feats(html):
    def c(pat):
        return len(re.findall(pat, html, re.I))
    return {"a": c(r"<a[\s>]"), "code": c(r"<code[\s>]"), "strong": c(r"<(strong|b)[\s>]"),
            "em": c(r"<(em|i)[\s>]"), "img": c(r"<img[\s>]"), "def": c(r"<def[\s>]")}

# ---------------------------------------------------------------- CN extraction
def walk_cn(parent, out):
    for child in parent.children:
        if not isinstance(child, Tag):
            continue
        name = child.name.lower()
        if name == "h1":
            out.append({"kind": "title", "tag": "h1", "html": child.decode_contents()})
        elif name in ("h2", "h3", "h4", "h5"):
            out.append({"kind": f"heading{name[1]}", "tag": name, "html": child.decode_contents()})
        elif name == "p":
            imgs = child.find_all("img", recursive=False)
            if imgs and not child.get_text(strip=True):
                out.append({"kind": "img", "tag": "p",
                            "sig": Path(urlparse(imgs[0].get("src", "")).path).name.lower(),
                            "html": child.decode_contents()})
            else:
                out.append({"kind": "text", "tag": "p", "html": child.decode_contents()})
        elif name in ("ul", "ol"):
            for li in child.find_all("li", recursive=False):
                out.append({"kind": "li", "tag": "li", "html": li.decode_contents()})
        elif name == "pre":
            out.append({"kind": "code", "tag": "pre",
                        "sig": hashlib.md5(norm_ws(child.get_text()).encode()).hexdigest()[:16]})
        elif name == "img":
            out.append({"kind": "img", "tag": "img",
                        "sig": Path(urlparse(child.get("src", "")).path).name.lower(),
                        "html": child.decode_contents()})
        elif name == "div":
            cls = " ".join(child.get("class", []))
            if "admonition" in cls:
                parts = []
                for sub in child.children:
                    if isinstance(sub, Tag) and sub.name == "p" and "admonition-title" not in " ".join(sub.get("class", [])):
                        parts.append(sub.decode_contents())
                out.append({"kind": "note", "tag": "note", "html": "".join(parts)})
            else:
                walk_cn(child, out)
        elif name == "table":
            out.append({"kind": "other", "tag": "table", "html": ""})
        elif name in ("blockquote", "figure", "section", "article", "details"):
            walk_cn(child, out)

def load_cn_blocks(enpage):
    f = CN_DIR / (enpage.replace("/", "++") + ".html")
    if not f.exists():
        return None, None
    html = f.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")
    main = soup.select_one('div.col-md-9[role="main"]') or soup.select_one("div.col-md-9")
    if main is None:
        return None, None
    blocks = []
    walk_cn(main, blocks)
    return blocks, soup

# ---------------------------------------------------------------- scoring
def en_kind(b):
    k = b["kind"]
    if k == "heading":
        return f"heading{b['tag'][1]}"
    return k

def is_textish(k):
    return k in TEXTISH or k.startswith("heading")

def pair_score(a, b):
    ka, kb = en_kind(a), b["kind"]
    if "code" in (ka, kb):
        if ka == kb and a.get("sig") == b.get("sig"):
            return 12.0
        return -8.0
    if "img" in (ka, kb):
        if ka == kb and a.get("sig") == b.get("sig"):
            return 9.0
        return -6.0
    if is_textish(ka) and is_textish(kb):
        base = 2.0
        at, bt = a.get("tag"), b.get("tag")
        both_h = at.startswith("h") and bt.startswith("h")
        if at == bt:
            base += 1.5
        elif both_h:
            base -= 1.0
        elif at.startswith("h") != bt.startswith("h"):
            base -= 4.0
        ah, bh = a.get("html", ""), b.get("html", "")
        fa, fb = feats(ah), feats(bh)
        for key in ("a", "code", "strong", "em", "def"):
            d = abs(fa[key] - fb[key])
            base += max(0.0, 1 - d / 3) * 0.6
        ma, mb = ah.count("\\("), bh.count("\\(")
        if ma or mb:
            base += 1.5 if ma == mb else -1.5
        enw = len(strip_tags(ah).split())
        cc = cn_chars(strip_tags(bh))
        if enw and cc:
            r = cc / enw
            base += 1.0 if 0.4 <= r <= 5.0 else -1.5
        return base
    return -6.0

def nw_align(A, B):
    n, m = len(A), len(B)
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = dp[i - 1][0] + GAP
    for j in range(1, m + 1):
        dp[0][j] = dp[0][j - 1] + GAP
    for i in range(1, n + 1):
        ai = A[i - 1]
        row, prow = dp[i], dp[i - 1]
        for j in range(1, m + 1):
            s = pair_score(ai, B[j - 1])
            row[j] = max(prow[j - 1] + s, prow[j] + GAP, row[j - 1] + GAP)
    # traceback
    pairs = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and abs(dp[i][j] - (dp[i - 1][j - 1] + pair_score(A[i - 1], B[j - 1]))) < 1e-9:
            pairs.append((A[i - 1], B[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and abs(dp[i][j] - (dp[i - 1][j] + GAP)) < 1e-9:
            i -= 1
        else:
            j -= 1
    pairs.reverse()
    return pairs

# ---------------------------------------------------------------- CN html cleanup
def norm_cn_path(p):
    segs = []
    for s in urlparse(p).path.strip("/").split("/"):
        s = unquote(s)
        s = re.sub(r"^\s*\d+\s+", "", s)
        s = re.sub(r"[^a-z0-9]", "", s.lower())
        if s:
            segs.append(s)
    return tuple(segs)

class Ctx:
    def __init__(self):
        self.imgbase = {}
        for mf in EN_MANI.glob("*.json"):
            data = json.loads(mf.read_text(encoding="utf-8"))
            for b in data["blocks"]:
                if b["kind"] == "img":
                    self.imgbase.setdefault(b["sig"], b["src"] if b["src"].startswith("/") else "/" + b["src"])
        cnmap = json.loads((ROOT / "manifests" / "cn-map.json").read_text(encoding="utf-8"))
        self.cn2en = {norm_cn_path(CN_BASE + "/" + v): k for k, v in cnmap.items()}

def clean_cn_html(html, cn_url, ctx):
    soup = BeautifulSoup(html, "lxml")
    for a in soup.find_all("a", href=True):
        h = a["href"]
        if h.startswith("#"):
            continue
        absu = urljoin(cn_url, h)
        if absu.startswith(CN_BASE):
            en = ctx.cn2en.get(norm_cn_path(absu))
            a["href"] = "/" + en if en else absu
        else:
            a["href"] = absu
        a.attrs.pop("target", None)
    for img in soup.find_all("img", src=True):
        absu = urljoin(cn_url, img["src"])
        local = ctx.imgbase.get(Path(urlparse(absu).path).name.lower())
        img["src"] = local if local else absu
        img.attrs.pop("loading", None)
    for t in soup.find_all(["script", "style"]):
        t.decompose()
    # lxml wraps fragments in <html><body> (and auto-inserts <p> around loose
    # inline content) - unwrap back to the bare fragment
    body = soup.find("body")
    if body is None:
        return soup.decode()
    kids = [c for c in body.children if isinstance(c, Tag)]
    loose = [c for c in body.children if isinstance(c, NavigableString) and str(c).strip()]
    if (len(kids) == 1 and kids[0].name == "p" and not loose
            and not html.strip().lower().startswith("<p")):
        return kids[0].decode_contents()
    return body.decode_contents()

# ---------------------------------------------------------------- main
def main():
    TRANS.mkdir(parents=True, exist_ok=True)
    ctx = Ctx()
    cn_map = json.loads((ROOT / "manifests" / "cn-map.json").read_text(encoding="utf-8"))
    report = {}
    tot_en = tot_cn = 0
    for mf in sorted(EN_MANI.glob("*.json")):
        data = json.loads(mf.read_text(encoding="utf-8"))
        pageid = data["path"]
        en_blocks = data["blocks"]
        if not pageid or pageid not in cn_map:
            continue
        cn_blocks, _ = load_cn_blocks(pageid)
        if not cn_blocks:
            report[pageid or "(home)"] = [sum(1 for b in en_blocks if b["i"] is not None), 0]
            continue
        # placeholder "not yet translated" pages would produce bogus pairs
        cn_all_text = " ".join(strip_tags(b.get("html") or "") for b in cn_blocks)
        if len(cn_blocks) < 6 and ("未完成" in cn_all_text or "还没有完成" in cn_all_text):
            print(f"{pageid}: CN is an untranslated placeholder, skipped")
            stale = TRANS / (pageid.replace("/", "++") + ".json")
            if stale.exists():
                stale.unlink()
            report[pageid] = [sum(1 for b in en_blocks if b["i"] is not None and b["kind"] != "title"), 0]
            continue
        pairs = nw_align(en_blocks, cn_blocks)
        cn_url = CN_BASE + "/" + cn_map[pageid] + "/"
        out = {}
        for a, b in pairs:
            if a.get("i") is None or not is_textish(b.get("kind", "")):
                continue
            html = (b.get("html") or "").strip()
            if not html or not cn_chars(strip_tags(html)):
                continue
            out[str(a["i"])] = clean_cn_html(html, cn_url, ctx)
        (TRANS / (pageid.replace("/", "++") + ".json")).write_text(
            json.dumps({"blocks": out}, ensure_ascii=False), encoding="utf-8")
        n_en = sum(1 for b in en_blocks if b["i"] is not None and b["kind"] != "title")
        n_cn = sum(1 for k in out if k != "0")
        report[pageid] = [n_en, n_cn]
        tot_en += n_en
        tot_cn += n_cn
        print(f"{pageid}: EN blocks={n_en} translated={n_cn} ({100*n_cn//max(1,n_en)}%)")

    (ROOT / "manifests" / "coverage.json").write_text(
        json.dumps({"pages": report, "total": [tot_en, tot_cn]}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"\nTOTAL: {tot_cn}/{tot_en} = {100*tot_cn//max(1,tot_en)}%")

    # nav translation map for the UI layer
    sections = {
        "Introduction": "简介", "Getting-started": "入门", "Lighting": "光照",
        "Model-Loading": "模型加载", "Advanced-OpenGL": "高级 OpenGL",
        "Advanced-Lighting": "高级光照", "PBR": "PBR", "In-Practice": "实战",
        "In-Practice/2D-Game": "2D 游戏", "Advanced-Lighting/Shadows": "阴影",
        "PBR/IBL": "IBL", "Guest-Articles": "客座文章",
        "Guest-Articles/2020": "2020", "Guest-Articles/2020/OIT": "OIT",
        "Guest-Articles/2021": "2021", "Guest-Articles/2021/Scene": "场景",
        "Guest-Articles/2022": "2022", "Guest-Articles/2022/Compute-Shaders": "计算着色器",
        "Code-repository": "代码仓库", "Translations": "翻译", "Privacy": "隐私", "About": "关于",
    }
    titles = {}
    tf = ROOT / "manifests" / "cn-titles.json"
    if tf.exists():
        titles = json.loads(tf.read_text(encoding="utf-8"))
    (SITE / "lang").mkdir(parents=True, exist_ok=True)
    (SITE / "lang" / "nav-cn.json").write_text(
        json.dumps({"sections": sections, "pages": titles}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print("nav-cn.json written")

if __name__ == "__main__":
    main()
