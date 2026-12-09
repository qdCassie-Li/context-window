"""公共工具：配置加载、HTTP 重试、统一 item schema、去重。"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import time
import zlib
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
DAILY_DIR = DATA_DIR / "daily"

BEIJING = timezone(timedelta(hours=8))


def load_yaml(name: str) -> dict:
    with open(CONFIG_DIR / name, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def today_bj() -> str:
    return datetime.now(BEIJING).strftime("%Y-%m-%d")


def now_bj_iso() -> str:
    return datetime.now(BEIJING).strftime("%Y-%m-%d %H:%M")


def http_get(url: str, *, ua: str, timeout: int = 40, retry: int = 3,
             backoff: int = 5) -> bytes | None:
    """带重试的 GET。429/5xx 退避重试，4xx 直接放弃。"""
    last = None
    for attempt in range(retry):
        req = urllib.request.Request(url, headers={
            "User-Agent": ua,
            "Accept": "*/*",
            "Accept-Encoding": "gzip, deflate",
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                enc = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in enc:
                    body = gzip.decompress(body)
                elif "deflate" in enc:
                    body = zlib.decompress(body, -zlib.MAX_WBITS)
                return body
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(backoff * (attempt + 1))
                continue
            break
        except Exception as e:  # noqa: BLE001
            last = str(e)
            time.sleep(backoff * (attempt + 1))
    print(f"  [warn] 拉取失败 {url} -> {last}")
    return None


def clean_text(s: str | None) -> str:
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    s = s.replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", s).strip()


def norm_title(t: str) -> str:
    """标题归一化，用于跨源去重。"""
    return re.sub(r"[^a-z0-9]", "", t.lower())


def make_item(*, source: str, source_name: str, item_id: str, title: str,
              abstract: str, url: str, date: str, authors: list[str] | None = None,
              categories: list[str] | None = None, extra: dict | None = None) -> dict:
    return {
        "id": item_id,
        "source": source,            # arxiv | hf_daily | blog
        "source_name": source_name,  # cs.CL | HF Daily | OpenAI ...
        "title": clean_text(title),
        "abstract": clean_text(abstract)[:2400],
        "url": url,
        "date": date,                # YYYY-MM-DD
        "authors": authors or [],
        "categories": categories or [],
        **(extra or {}),
    }


def arxiv_base_id(raw: str) -> str:
    """2612.11742v2 -> 2612.11742，用于版本合并。"""
    m = re.search(r"(\d{4}\.\d{4,5})", raw or "")
    return m.group(1) if m else (raw or "")


def dedupe(items: list[dict]) -> list[dict]:
    """跨源去重：arXiv id 优先，其次标题指纹。保留来源优先级高的那条，并合并来源。"""
    priority = {"hf_daily": 3, "blog": 2, "arxiv": 1}
    buckets: dict[str, dict] = {}
    for it in items:
        if it["source"] in ("arxiv", "hf_daily") and arxiv_base_id(it["id"]):
            key = "ax:" + arxiv_base_id(it["id"])
        else:
            key = "t:" + norm_title(it["title"])[:80]
        if not key or key in ("ax:", "t:"):
            key = "h:" + hashlib.md5(it["url"].encode()).hexdigest()
        cur = buckets.get(key)
        if cur is None:
            it["also_in"] = []
            buckets[key] = it
            continue
        merged = list({*cur.get("also_in", []), cur["source_name"], it["source_name"]})
        if priority.get(it["source"], 0) > priority.get(cur["source"], 0):
            it["also_in"] = [m for m in merged if m != it["source_name"]]
            # 保留更长的摘要
            if len(cur["abstract"]) > len(it["abstract"]):
                it["abstract"] = cur["abstract"]
            buckets[key] = it
        else:
            cur["also_in"] = [m for m in merged if m != cur["source_name"]]
            if len(it["abstract"]) > len(cur["abstract"]):
                cur["abstract"] = it["abstract"]
    return list(buckets.values())


def read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
