"""HuggingFace Daily Papers 采集：社区精选，带 upvotes / github 仓库。"""
from __future__ import annotations

import json

from common import http_get, make_item


def fetch(cfg: dict, rt: dict) -> list[dict]:
    url = f"{cfg['api']}?limit={cfg.get('limit', 100)}"
    raw = http_get(url, ua=rt["user_agent"], timeout=rt["request_timeout"],
                   retry=rt["retry"], backoff=rt["retry_backoff_seconds"])
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        print(f"  [warn] HF Daily 解析失败: {e}")
        return []

    out: list[dict] = []
    for entry in data:
        p = entry.get("paper") or {}
        pid = p.get("id") or ""
        if not pid:
            continue
        published = (p.get("submittedOnDailyAt") or p.get("publishedAt")
                     or entry.get("publishedAt") or "")[:10]
        out.append(make_item(
            source="hf_daily",
            source_name="HF Daily",
            item_id=pid,
            title=p.get("title") or entry.get("title") or "",
            abstract=p.get("summary") or entry.get("summary") or "",
            url=f"https://huggingface.co/papers/{pid}",
            date=published,
            authors=[a.get("name", "") for a in (p.get("authors") or [])][:12],
            categories=[],
            extra={
                "upvotes": p.get("upvotes") or 0,
                "num_comments": entry.get("numComments") or 0,
                "github_repo": p.get("githubRepo") or "",
                "project_page": p.get("projectPage") or "",
                "arxiv_url": f"https://arxiv.org/abs/{pid}",
            },
        ))
    print(f"  HF Daily: {len(out)} 篇")
    return out
