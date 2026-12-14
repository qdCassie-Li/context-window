"""流水线编排：采集 -> 去重 -> 分类 -> LLM 点睛/札记 -> 写产物。

用法：
    python src/main.py                 # 正常每日运行
    python src/main.py --no-llm        # 跳过 LLM（省钱 / 调试）
    python src/main.py --limit 20      # 只处理前 N 篇（冒烟测试）
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import annotate  # noqa: E402
import brief  # noqa: E402
import build_catalog  # noqa: E402
import classify  # noqa: E402
import fetch_arxiv  # noqa: E402
import fetch_blogs  # noqa: E402
import fetch_hf  # noqa: E402
from common import (DAILY_DIR, DATA_DIR, dedupe, load_yaml, now_bj_iso,  # noqa: E402
                    read_json, today_bj, write_json)


def build_index(all_items: list[dict], dims_cfg: dict) -> dict:
    """汇总所有历史论文，生成全局索引与统计。"""
    dims = dims_cfg["dimensions"]
    by_dim = {d["id"]: 0 for d in dims}
    for it in all_items:
        for t in it.get("dims", []):
            if t in by_dim:
                by_dim[t] += 1
    return {
        "total": len(all_items),
        "by_dim": by_dim,
        "updated_at": now_bj_iso(),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true", help="跳过 LLM 点睛与札记")
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 篇")
    ap.add_argument("--blog-days", type=int, default=14, help="博客回溯天数")
    args = ap.parse_args()

    dims_cfg = load_yaml("dimensions.yaml")
    src_cfg = load_yaml("sources.yaml")
    rt = src_cfg["runtime"]
    date = today_bj()

    print(f"=== Context Window · {date} ===")

    print("[1/5] 采集")
    raw: list[dict] = []
    raw += fetch_arxiv.fetch(src_cfg["arxiv"], rt)
    raw += fetch_hf.fetch(src_cfg["hf_daily"], rt)
    raw += fetch_blogs.fetch(src_cfg["blogs"], rt, window_days=args.blog_days)
    print(f"  合计原始条目：{len(raw)}")

    print("[2/5] 去重")
    items = dedupe(raw)
    print(f"  去重后：{len(items)}（消除 {len(raw) - len(items)} 条重复）")

    print("[3/5] 维度分类")
    hits = classify.run(items, dims_cfg)
    cap = rt.get("max_papers_per_day", 400)
    if len(hits) > cap:
        print(f"  超过单日上限 {cap}，截断")
        hits = hits[:cap]
    if args.limit:
        hits = hits[: args.limit]

    print("[4/5] LLM 内容层")
    digest = None
    if args.no_llm:
        print("  [skip] --no-llm")
    else:
        n = annotate.annotate_items(hits, rt.get("annotate_top_n", 12))
        print(f"  点睛完成 {n} 篇")
        nb = brief.run(hits, top_n=rt.get("brief_top_n", 10))
        print(f"  中文速递完成 {nb} 篇")
        digest = annotate.make_digest(hits, date)

    print("[5/5] 写产物")
    # 当日快照
    daily = {
        "date": date,
        "generated_at": now_bj_iso(),
        "digest": digest,
        "count": len(hits),
        "dim_stats": classify.dim_stats(hits, dims_cfg["dimensions"]),
        "items": hits,
    }
    write_json(DAILY_DIR / f"{date}.json", daily)

    # 归档索引
    archive = read_json(DATA_DIR / "archive.json", {"days": []})
    days = {d["date"]: d for d in archive.get("days", [])}
    days[date] = {
        "date": date,
        "count": len(hits),
        "has_digest": bool(digest),
        "top": [{"title": h["title"], "url": h["url"]} for h in hits[:3]],
    }
    archive["days"] = sorted(days.values(), key=lambda d: d["date"], reverse=True)
    archive["updated_at"] = now_bj_iso()
    write_json(DATA_DIR / "archive.json", archive)

    # 全量论文池（跨天累积，按 url 去重）
    pool = read_json(DATA_DIR / "papers.json", {"items": []})
    seen = {i["url"]: i for i in pool.get("items", [])}
    for h in hits:
        prev = seen.get(h["url"])
        if prev and prev.get("insight") and not h.get("insight"):
            h["insight"] = prev["insight"]
            h["confidence"] = prev.get("confidence")
        h["first_seen"] = (prev or {}).get("first_seen", date)
        seen[h["url"]] = h
    merged = sorted(seen.values(), key=lambda x: (x.get("first_seen", ""), x["score"]),
                    reverse=True)
    write_json(DATA_DIR / "papers.json", {"items": merged,
                                          "updated_at": now_bj_iso()})

    # 站点元信息 + 全局统计
    meta = dict(dims_cfg["site"])
    meta["dimensions"] = [
        {k: d[k] for k in ("id", "name", "name_cn", "icon", "desc")}
        for d in dims_cfg["dimensions"]
    ]
    meta["stats"] = build_index(merged, dims_cfg)
    meta["today"] = {"date": date, "count": len(hits)}
    meta["archive_days"] = len(archive["days"])
    write_json(DATA_DIR / "meta.json", meta)

    # 人工 curated 的数据集 / 基准目录
    build_catalog.build()

    print(f"\n完成：今日 {len(hits)} 篇，累计 {len(merged)} 篇，"
          f"归档 {len(archive['days'])} 天")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
