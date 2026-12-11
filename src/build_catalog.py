"""把 config/datasets.yaml 与 config/benchmarks.yaml 编译成 site 用 JSON。

这两份是人工 curated 的，不随每日流水线更新，但随仓库一起发布，
所以在 main.py 里顺带重算一次，保证站点数据永远与 YAML 同步。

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

    # about 里的长文本折叠成单段，便于前端直接渲染
    def clean(rows: list[dict]) -> list[dict]:
        out = []
        for r in rows:
            r = dict(r)
            for k in ("desc",):
                if r.get(k):
                    r[k] = " ".join(str(r[k]).split())
            out.append(r)
        return out

    ds, bm = clean(ds), clean(bm)

    track_order = {"rlvr": 0, "both": 1, "sft": 2, "profile": 3}
    ds.sort(key=lambda d: (track_order.get(d.get("track"), 9), d.get("name", "")))

    kind_order = {"memory": 0, "search": 1, "tool": 2, "env": 3, "code": 4}
    bm.sort(key=lambda b: (kind_order.get(b.get("kind"), 9), b.get("name", "")))

    catalog = {
        "updated_at": now_bj_iso(),
        "datasets": ds,
        "benchmarks": bm,
        "stats": {
            "datasets": len(ds),
            "benchmarks": len(bm),
            "rlvr": sum(1 for d in ds if d.get("track") in ("rlvr", "both")),
            "commercial_ok": sum(
                1 for d in ds
                if any(k in str(d.get("license", ""))
                       for k in ("可商用", "CC-BY", "MIT", "Apache", "ODC"))),
        },
    }
    write_json(DATA_DIR / "catalog.json", catalog)
    print(f"  catalog: {catalog['stats']['datasets']} 个数据集 / "
          f"{catalog['stats']['benchmarks']} 个基准 "
          f"（其中 {catalog['stats']['rlvr']} 个可直接 RL）")
    return catalog


if __name__ == "__main__":
    build()
