"""中文速递：把小论文摘要翻成中文卡片，模仿优质学术号的信息密度。

与 annotate.py 的区别：
  annotate.py = 「点睛」，带批判判断，回答"这篇值不值得信"
  brief.py    = 「速递」，中性转述，回答"这篇讲了什么"

两者服务不同场景：扫标题时看速递，决定精读后看点睛。
"""
from __future__ import annotations

import json
import re
import time

from annotate import _chat, _client_cfg

BRIEF_SYSTEM = """你在为一个中文 AI 研究速递写卡片。读者是研究者，三十秒扫一眼决定要不要精读。

给你论文标题和摘要，输出三部分：

1. title_cn —— 中文标题。要求：
   · 意译，不要逐词直译。「Role-Owned Memory with Collaboration Traces」→「RoMem：按角色保存记忆」
   · 保留方法名原文（如 RoMem / TIMA / MemGPT 不要翻）
   · 说清它做了什么，而不是它叫什么
   · 不超过 22 个字

2. summary_cn —— 中文摘要。要求：
   · 2–4 句，把「问题 → 做法 → 结果」讲清楚
   · 保留关键数字（提升几个点、多大规模、什么基准）
   · 用研究者的语气，不用科普语气，不解释常识概念
   · 专有名词保留英文（LoCoMo / τ²-bench / RLVR 不要翻）
   · 150–220 字

3. why —— 一句话判断，不超过 30 字。**必须给真实的取舍判断，不是夸奖**。
   · 真正有新范式的：说出它打破的旧假设
   · 只是增量/工程优化：直接说「增量」「工程向」，不要用「值得关注」「充分」这类空话
   · 方法可疑或实验不足：指出缺口
   禁止使用：值得关注、值得一看、效果显著、充分、有价值 等泛泛褒扬。

只输出 JSON：{"title_cn": "...", "summary_cn": "...", "why": "..."}"""


def _parse(raw: str) -> dict | None:
    if not raw:
        return None
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.S)
    raw = re.sub(r"```(?:json)?|```", "", raw)
    m = re.search(r"\{.*\}", raw, re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict) and obj.get("title_cn"):
                return obj
        except Exception:  # noqa: BLE001
            pass
    # 兜底：字段级正则，容忍未转义引号
    t = re.search(r'"title_cn"\s*:\s*"(.+?)"\s*,\s*"', raw, re.S)
    s = re.search(r'"summary_cn"\s*:\s*"(.+?)"\s*,\s*"', raw, re.S)
    w = re.search(r'"why"\s*:\s*"(.+?)"\s*[,}]', raw, re.S)
    if t and s:
        return {"title_cn": t.group(1), "summary_cn": s.group(1),
                "why": w.group(1) if w else ""}
    return None


# 多模态标记词：命中则排到队尾（不硬排除——部分多模态记忆工作的方法仍然可借鉴）
_MM_MARKS = (
    "multimodal", "multi-modal", "omnimodal", "vision-language", "vlm",
    "image", "images", "video", "videos", "visual", "pdf", "screenshot",
    "gui", "audio", "speech", "3d",
)


def _is_multimodal(it: dict) -> bool:
    blob = ((it.get("title") or "") + " " + (it.get("abstract") or "")).lower()
    hits = sum(1 for m in _MM_MARKS if re.search(rf"(?<![a-z]){re.escape(m)}(?![a-z])", blob))
    return hits >= 2


def run(items: list[dict], top_n: int = 10, focus_dims: tuple[str, ...] = ("memory",),
        prefer_text_only: bool = True) -> int:
    """为指定维度的论文生成中文速递，就地写入 item['brief']。"""
    cfg = _client_cfg()
    if not cfg:
        print("  [skip] 未配置 API Key，跳过中文速递")
        return 0

    pool = [i for i in items if set(i.get("dims", [])) & set(focus_dims)]
    if prefer_text_only:
        text_only = [i for i in pool if not _is_multimodal(i)]
        others = [i for i in pool if _is_multimodal(i)]
        pool = text_only + others
        n_mm = len(others)
        if n_mm:
            print(f"  [info] 候选 {len(pool)} 篇，其中 {n_mm} 篇含多模态，已排到队尾")
    targets = pool[:top_n]
    if not targets:
        print(f"  [skip] 无 {'/'.join(focus_dims)} 维度论文")
        return 0

    ok = 0
    for n, it in enumerate(targets, 1):
        user = (f"标题：{it['title']}\n"
                f"来源：{it['source_name']}\n"
                f"摘要：{it['abstract'][:1800]}")
        raw = _chat(cfg, BRIEF_SYSTEM, user, max_tokens=700)
        parsed = _parse(raw or "")
        if parsed:
            it["brief"] = {
                "title_cn": parsed["title_cn"].strip(),
                "summary_cn": parsed["summary_cn"].strip(),
                "why": (parsed.get("why") or "").strip(),
            }
            ok += 1
            print(f"  速递 {n}/{len(targets)}: ok - {it['brief']['title_cn'][:26]}")
        else:
            print(f"  速递 {n}/{len(targets)}: fail - {it['title'][:44]}")
            if raw:
                print(f"      原始: {raw.replace(chr(10), ' ')[:200]}")
        time.sleep(0.7)
    return ok
