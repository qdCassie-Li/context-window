"""把 config/datasets.yaml、benchmarks.yaml、pinned-papers.yaml 编译成 site 用 JSON。

三份都是人工 curated 的，不随每日流水线更新，但随仓库一起发布，
所以在 main.py 里顺带重算一次，保证站点数据永远与 YAML 同步。
pinned-papers.yaml 是「正在精读」清单，手动增删，不被每日抓取覆盖。

单独跑：
    python src/build_catalog.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import DATA_DIR, load_yaml, now_bj_iso, write_json  # noqa: E402


def build() -> dict:
    ds = load_yaml("datasets.yaml").get("datasets", [])
    bm = load_yaml("benchmarks.yaml").get("benchmarks", [])
    pinned_cfg = load_yaml("pinned-papers.yaml")
    pinned = pinned_cfg.get("pinned", [])

    # about 里的长文本折叠成单段，便于前端直接渲染
    def clean(rows: list[dict]) -> list[dict]:
        out = []
        for r in rows:
            r = dict(r)
            for k in ("desc", "summary_cn", "note"):
                if r.get(k):
                    r[k] = " ".join(str(r[k]).split())
            out.append(r)
        return out

    ds, bm, pinned = clean(ds), clean(bm), clean(pinned)

    track_order = {"rlvr": 0, "both": 1, "sft": 2, "profile": 3}
    ds.sort(key=lambda d: (track_order.get(d.get("track"), 9), d.get("name", "")))

    kind_order = {"memory": 0, "search": 1, "tool": 2, "env": 3, "code": 4}
    bm.sort(key=lambda b: (kind_order.get(b.get("kind"), 9), b.get("name", "")))

    # pinned 保持 YAML 里的手工排序（精读优先级），不重排

    catalog = {
        "updated_at": now_bj_iso(),
        "datasets": ds,
        "benchmarks": bm,
        "pinned": {
            "note": " ".join(str(pinned_cfg.get("note", "")).split()),
            "items": pinned,
        },
        "stats": {
            "datasets": len(ds),
            "benchmarks": len(bm),
            "pinned": len(pinned),
            "rlvr": sum(1 for d in ds if d.get("track") in ("rlvr", "both")),
            "commercial_ok": sum(
                1 for d in ds
                if any(k in str(d.get("license", ""))
                       for k in ("可商用", "CC-BY", "MIT", "Apache", "ODC"))),
        },
    }
    write_json(DATA_DIR / "catalog.json", catalog)
    print(f"  catalog: {catalog['stats']['datasets']} 个数据集 / "
          f"{catalog['stats']['benchmarks']} 个基准 / "
          f"{catalog['stats']['pinned']} 篇精读 "
          f"（其中 {catalog['stats']['rlvr']} 个数据集可直接 RL）")
    return catalog


if __name__ == "__main__":
    build()
