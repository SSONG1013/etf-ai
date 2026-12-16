# -*- coding: utf-8 -*-
"""검사를 통과한 분석을 latest.json 과 목록에 올린다. 사용: python3 scripts/publish.py analysis/날짜.json"""
import json
import sys
from pathlib import Path

from check import check

ROOT = Path(__file__).resolve().parent.parent
p = Path(sys.argv[1])
a = json.loads(p.read_text("utf-8"))
err = check(a, json.loads((ROOT / "data" / "metrics.json").read_text("utf-8")))
if err or p.stem != a["date"]:
    sys.exit("\n".join(err) or "파일 이름은 분석 날짜여야 합니다")
(ROOT / "analysis" / "latest.json").write_text(json.dumps(a, ensure_ascii=False, indent=1), "utf-8")
idx = []
for f in sorted((ROOT / "analysis").glob("20??-??-??.json"), reverse=True)[:60]:
    x = json.loads(f.read_text("utf-8"))
    idx.append({"date": x["date"], "funds": {s: {"lean": v["chart"]["lean"], "env": v["invest"]["env"], "up": {h: k["up"] for h, k in v["outlook"]["h"].items()}}
                                             for s, v in x["funds"].items()}})
(ROOT / "analysis" / "index.json").write_text(json.dumps(idx, ensure_ascii=False), "utf-8")
print("공개 준비 완료", a["date"])
