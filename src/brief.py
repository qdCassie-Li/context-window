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

3. verdict —— 从三者里选一个，不要造新词：
   · "新范式"  —— 它打破了某个此前被默认成立的前提，或把老问题重新形式化
   · "增量"    —— 方向对，做法是已有框架内的改良、工程优化或规模扩大
   · "存疑"    —— 想法可能有价值，但实验不足、假设过强、或结论超出证据支撑

4. why —— 一句话，不超过 30 字，必须和 verdict 对应，且**说出具体的那一点**。

   verdict=新范式 → 说出它打破的旧假设，或它重新定义了什么。
     好："把记忆构建变成可被 RL 优化的决策问题，不再靠人写规则"
     好："验收从检索命中率改为任务完成质量，评测口径变了"
     坏："提出了新颖的框架"（没说新在哪）

   verdict=增量 → 说清在谁的基础上改了什么，别只扣帽子。
     好："在 GraphRAG 上补了时间衰减与撤回，治理做扎实了但机制是已知的"
     好："ColBERT 晚期交互换到对话记忆场景，迁移而非创新"
     坏："工程向。"（等于没说）
     坏："增量改进，可暂缓"（空话）

   verdict=存疑 → 指出具体缺口，不要泛泛说"实验不足"。
     好："9.6% 投毒比例现实中难达成，威胁模型假设过强"
     好："只在单一 benchmark 上验证，跨域迁移性未测"
     坏："实验不够充分"（哪里不充分？）

   三类不是均匀分布——大多数论文确实是增量，但**增量也要说清改了什么**，
   不能用同一个词打发所有论文。

只输出 JSON：{"title_cn": "...", "summary_cn": "...", "verdict": "...", "why": "..."}

---

两个完整示例，注意它们的 why 都落在具体机制上，而不是形容词：

输入：Mem-α: Learning Memory Construction via Reinforcement Learning
输出：
{"title_cn": "Mem-α：用强化学习训练智能体自己管记忆",
 "summary_cn": "现有记忆系统（MemGPT、MIRIX）依赖开发者预写的 prompt 规则决定存什么、何时更新，规则覆盖不全时就会漏记错记。本文把记忆构建形式化为序列决策问题：模型自主选择写入 core / episodic / semantic 哪一层、何时更新，奖励直接来自下游问答正确性。开源 Qwen3-4B 量级模型与训练集，配套 MemoryAgentBench 评测记忆策略而非检索命中。",
 "verdict": "新范式",
 "why": "记忆管理从人写规则变成可被 RL 优化的策略，这是定义层面的改变"}

输入：EdgeMem: LLM-free Agentic Memory via Evidence-Preserving Multi-Anchor Hypergraph
输出：
{"title_cn": "EdgeMem：不调用 LLM 的记忆构建与检索",
 "summary_cn": "多数记忆系统靠反复调用 LLM 做摘要与整合，既贵又会在压缩时丢掉当时看着不重要、后来才关键的细节。EdgeMem 反其道而行：保留原始交互轮次，用内容、时间、情节三类锚点组织成多锚点超图，构建与检索全程不调用生成式 LLM，只在最终答案生成时用一次。LoCoMo 上统一 prompt 下严格评分 61.01，为七个复现系统中最高。",
 "verdict": "增量",
 "why": "把 GraphRAG 的图结构换成超图并去掉生成式调用，省钱但检索范式未变"}"""


def _norm_verdict(v) -> str:
    v = (str(v or "")).strip()
    return v if v in ("新范式", "增量", "存疑") else "增量"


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
                obj["verdict"] = _norm_verdict(obj.get("verdict"))
                obj.setdefault("why", "")
                return obj
        except Exception:  # noqa: BLE001
            pass
    # 兜底：字段级正则，容忍未转义引号
    t = re.search(r'"title_cn"\s*:\s*"(.+?)"\s*,\s*"', raw, re.S)
    s = re.search(r'"summary_cn"\s*:\s*"(.+?)"\s*,\s*"', raw, re.S)
    v = re.search(r'"verdict"\s*:\s*"(新范式|增量|存疑)"', raw)
    w = re.search(r'"why"\s*:\s*"(.+?)"\s*[,}]', raw, re.S)
    if t and s:
        return {"title_cn": t.group(1), "summary_cn": s.group(1),
                "verdict": _norm_verdict(v.group(1) if v else None),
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
            verdict = _norm_verdict(parsed.get("verdict"))
            it["brief"] = {
                "title_cn": parsed["title_cn"].strip(),
                "summary_cn": parsed["summary_cn"].strip(),
                "verdict": verdict,
                "why": (parsed.get("why") or "").strip(),
            }
            ok += 1
            print(f"  速递 {n}/{len(targets)}: ok [{verdict}] {it['brief']['title_cn'][:24]}")
        else:
            print(f"  速递 {n}/{len(targets)}: fail - {it['title'][:44]}")
            if raw:
                print(f"      原始: {raw.replace(chr(10), ' ')[:200]}")
        time.sleep(0.7)

    if ok:
        from collections import Counter
        dist = Counter(i["brief"]["verdict"] for i in targets if i.get("brief"))
        print(f"  判断分布：{dict(dist)}")
    return ok
