# -*- coding: utf-8 -*-
"""Merge manual translation patches into site/lang/translations/*.json.

Patch files live in manifests/patches/<pageid ++-sep>.json as
{"blocks": {"<blk-id>": "<cn html>", ...}} and override existing entries.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATCH = ROOT / "manifests" / "patches"
TRANS = ROOT / "site" / "lang" / "translations"

def main():
    TRANS.mkdir(parents=True, exist_ok=True)
    tot = 0
    for pf in sorted(PATCH.glob("*.json")):
        # long chapters may be split as <page>@2.json, <page>@3.json ...
        target_name = re.sub(r"@\d+$", "", pf.name)
        pageid = target_name[:-5].replace("++", "/")
        patch = json.loads(pf.read_text(encoding="utf-8"))["blocks"]
        tf = TRANS / target_name
        data = {"blocks": {}}
        if tf.exists():
            data = json.loads(tf.read_text(encoding="utf-8"))
        data["blocks"].update(patch)
        tf.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tot += len(patch)
        print(f"{pageid}: +{len(patch)} blocks (total {len(data['blocks'])})")
    print(f"\nmerged {tot} translated blocks")

if __name__ == "__main__":
    main()
