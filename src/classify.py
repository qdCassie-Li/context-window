"""维度分类：strong/weak 两档关键词规则。

规则：
  - strong 命中 1 次即入选该维度
  - weak 需命中 >= 2 个不同词才入选（避免 "memory" "benchmark" 这类泛词误收）
  - 标题命中权重是摘要的 2 倍
  - exclude 命中即整篇丢弃
"""
from __future__ import annotations

import re

_WORD_CACHE: dict[str, re.Pattern] = {}


def _pat(kw: str) -> re.Pattern:
    p = _WORD_CACHE.get(kw)
    if p is None:
        # 词边界匹配，连字符/空格互换容错
        esc = re.escape(kw.lower()).replace(r"\-", r"[\s\-]").replace(r"\ ", r"[\s\-]")
        p = re.compile(rf"(?<![a-z0-9]){esc}(?![a-z0-9])")
        _WORD_CACHE[kw] = p
    return p


def _hits(text: str, kws: list[str]) -> list[str]:
    return [k for k in kws if _pat(k).search(text)]


def classify(item: dict, dims: list[dict], excludes: list[str],
             boosts: dict, upvote_cap: float = 5.0) -> dict | None:
    """给 item 打维度标签并计算命中分。返回 None 表示被丢弃。

    准入规则：必须至少命中一个 role=primary 的维度。
    role=modifier 的维度（如 Benchmark & Eval）只做补充标注。
    """
    title = (item.get("title") or "").lower()
    abstract = (item.get("abstract") or "").lower()
    blob = f"{title} . {abstract}"

    if _hits(blob, excludes):
        return None

    tags: list[str] = []
    detail: dict[str, dict] = {}
    score = 0.0
    has_primary = False

    for d in dims:
        s_title = _hits(title, d.get("strong", []))
        s_abs = _hits(abstract, d.get("strong", []))
        w_title = _hits(title, d.get("weak", []))
        w_abs = _hits(abstract, d.get("weak", []))

        strong_all = set(s_title) | set(s_abs)
        weak_all = set(w_title) | set(w_abs)

        selected = bool(strong_all) or len(weak_all) >= 2
        if not selected:
            continue

        d_score = (3.0 * len(set(s_title)) * 2 + 3.0 * len(set(s_abs))
                   + 1.0 * len(set(w_title)) * 2 + 1.0 * len(set(w_abs)))
        is_primary = d.get("role", "primary") == "primary"
        if is_primary:
            has_primary = True
        else:
            d_score *= 0.3  # modifier 维度对总分只有轻微影响
        tags.append(d["id"])
        detail[d["id"]] = {
            "score": round(d_score, 1),
            "matched": sorted(strong_all | weak_all)[:6],
            "role": "primary" if is_primary else "modifier",
        }
        score += d_score

    # 只命中 modifier（如仅命中 Benchmark）不构成收录理由
    if not has_primary:
        return None

    # 来源加权：HF Daily 社区精选 / 官方博客加分
    score += boosts.get(item.get("source"), 0)
    # HF upvotes 轻度加权，开方抑制头部
    up = item.get("upvotes") or 0
    if up:
        score += min(up ** 0.5, upvote_cap)
    # 多个 primary 维度交叉命中，说明更贴近核心关注
    primary_tags = [t for t in tags if detail[t]["role"] == "primary"]
    if len(primary_tags) >= 2:
        score += 2

    item["dims"] = tags
    item["primary_dims"] = primary_tags
    item["dim_detail"] = detail
    item["score"] = round(score, 1)
    return item


def run(items: list[dict], cfg: dict) -> list[dict]:
    dims = cfg["dimensions"]
    excludes = [e.lower() for e in cfg.get("exclude", [])]
    boosts = cfg.get("source_boost", {})
    upvote_cap = float(cfg.get("upvote_cap", 5))

    kept: list[dict] = []
    for it in items:
        r = classify(it, dims, excludes, boosts, upvote_cap)
        if r is not None:
            kept.append(r)

    kept.sort(key=lambda x: (-x["score"], x["title"]))
    print(f"  分类：{len(items)} 篇输入 -> {len(kept)} 篇命中 "
          f"（命中率 {len(kept) / max(len(items), 1) * 100:.1f}%）")
    return kept


def dim_stats(items: list[dict], dims: list[dict]) -> list[dict]:
    """每个维度的命中统计与 top 条目，供首页趋势网格用。"""
    out = []
    for d in dims:
        hit = [i for i in items if d["id"] in i.get("dims", [])]
        hit.sort(key=lambda x: -x["score"])
        out.append({
            "id": d["id"],
            "name": d["name"],
            "name_cn": d["name_cn"],
            "icon": d["icon"],
            "desc": d["desc"],
            "count": len(hit),
            "top": [{"title": h["title"], "url": h["url"],
                     "score": h["score"], "source": h["source_name"]}
                    for h in hit[:3]],
        })
    out.sort(key=lambda x: -x["count"])
    return out
