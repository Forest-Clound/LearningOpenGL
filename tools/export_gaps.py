# -*- coding: utf-8 -*-
"""Export untranslated blocks (per page) for manual translation.

Outputs manifests/gaps/<pageid>.json = [{i, tag, html}] for every text block
without a CN translation - including pages that never had a CN counterpart.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EN_MANI = ROOT / "manifests" / "en"
TRANS = ROOT / "site" / "lang" / "translations"
GAPS = ROOT / "manifests" / "gaps"

def clean(html):
    return re.sub(r"\s+", " ", (html or "")).strip()

def main():
    GAPS.mkdir(parents=True, exist_ok=True)
    total_blocks = 0
    total_words = 0
    for mf in sorted(EN_MANI.glob("*.json")):
        data = json.loads(mf.read_text(encoding="utf-8"))
        pageid = data["path"]
        if not pageid:
            continue
        tf = TRANS / (pageid.replace("/", "++") + ".json")
        done = set()
        if tf.exists():
            done = set(json.loads(tf.read_text(encoding="utf-8"))["blocks"].keys())
        gaps = []
        for b in data["blocks"]:
            if b["i"] is None or b["kind"] not in ("title", "text", "note", "li", "heading"):
                continue
            if str(b["i"]) in done:
                continue
            h = clean(b["html"])
            if not h:
                continue
            gaps.append({"i": b["i"], "tag": b["tag"], "kind": b["kind"], "html": h})
        if gaps:
            (GAPS / (pageid.replace("/", "++") + ".json")).write_text(
                json.dumps(gaps, ensure_ascii=False, indent=1), encoding="utf-8")
            words = sum(len(g["html"].split()) for g in gaps)
            total_blocks += len(gaps)
            total_words += words
            print(f"{pageid}: {len(gaps)} blocks, ~{words} words")
    print(f"\nTOTAL: {total_blocks} blocks, ~{total_words} EN words")

if __name__ == "__main__":
    main()
