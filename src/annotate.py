"""LLM 内容层：点睛锐评 + 置信度 + 每日跨源札记。

走 OpenAI 兼容接口，默认 DeepSeek。无 API Key 时整层降级跳过，
流水线仍能产出论文列表与统计，只是没有解读。
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

DEFAULT_BASE = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"

ANNOTATE_SYSTEM = """你是一位挑剔的 AI 研究者，方向是 LLM 智能体记忆与检索。
你在为自己的论文追踪站写"点睛"——每篇一段话，给未来的自己看。

硬性要求：
1. 不要复述摘要。读者已经看过标题和摘要了。
2. 指出**非显然**的那一点：被作者轻描淡写的真实瓶颈、某个数字背后的含义、
   方法与它声称解决的问题之间的落差、或者这篇为什么现在才出现。
3. 如果论文平庸，直说平庸在哪，不要客套。
4. 用中文，60-120 字，一段，不分点，不用"本文""该研究"开头。
5. 允许带判断和语气，但判断必须落在具体证据上。

同时给出置信度，依据是：方法是否可复现、实验是否充分、结论是否被证据支撑。
  high   = 证据扎实，结论可信
  medium = 有价值但实验或论证有缺口
  low    = 想法有趣但验证薄弱，或明显过度声称

只输出 JSON：{"insight": "...", "confidence": "high|medium|low", "why": "置信度理由，20字内"}"""

DIGEST_SYSTEM = """你是一位 AI 研究者，为自己的论文追踪站写每日札记。

给你今天命中的若干条目（论文/博客）。你要做的不是逐条总结，而是：
找出其中**两到三条指向同一件事的不同侧面**，把它们串成一个观察。

要求：
- 中文，150-250 字，一到两段。
- 开头直接进入观察，不要"今天"之类的铺垫词开场。
- 必须点名具体条目（用标题里的关键词，不用写全名）。
- 结尾落在一个判断或一个悬而未决的问题上。
- 如果今天的条目确实没有共同主线，就诚实说"今天是散的"，然后挑最值得记的一条展开。

只输出正文，不要标题，不要 JSON。"""


def _norm_base(base: str) -> str:
    """规范化 base_url。

    OpenAI 兼容服务的 chat 端点一律是 <base>/chat/completions，其中 base 通常
    以 /v1 结尾。但中转站的主域名往往是前端页面（例如 https://api.gpt.ge/
    返回 HTML），漏掉 /v1 会把请求打到网页上、拿到一堆 HTML 而非 JSON。
    这里统一补齐，避免配置时踩坑。
    """
    base = (base or "").strip().rstrip("/") or DEFAULT_BASE
    # 已显式带版本段（/v1、/v1beta、/api/v3 等）则原样保留
    if re.search(r"/v\d+[a-z]*$", base):
        return base
    # DeepSeek 官方域名裸用也可以，但补 /v1 同样有效，统一处理
    return base + "/v1"


def _client_cfg() -> dict | None:
    key = (os.getenv("LLM_API_KEY") or os.getenv("DEEPSEEK_API_KEY") or "").strip()
    if not key:
        return None
    return {
        "key": key,
        "base": _norm_base(os.getenv("LLM_BASE_URL") or DEFAULT_BASE),
        "model": (os.getenv("LLM_MODEL") or DEFAULT_MODEL).strip(),
    }


def _chat(cfg: dict, system: str, user: str, *, max_tokens: int = 700,
          retry: int = 3) -> str | None:
    payload = json.dumps({
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.7,
        "max_tokens": max_tokens,
    }).encode("utf-8")

    for attempt in range(retry):
        req = urllib.request.Request(
            f"{cfg['base']}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {cfg['key']}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read())
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:200]
            print(f"  [warn] LLM HTTP {e.code}: {body}")
            if e.code in (429, 500, 502, 503, 529):
                time.sleep(6 * (attempt + 1))
                continue
            return None
        except Exception as e:  # noqa: BLE001
            print(f"  [warn] LLM 调用异常: {e}")
            time.sleep(4 * (attempt + 1))
    return None


def _parse_json(text: str) -> dict | None:
    """从模型输出中抠出 JSON。

    兼容三种常见情况：
      1. 裸 JSON 或 ```json 代码块包裹
      2. 推理模型（R1 / *-thinking）前置的 <think>…</think> 段
      3. 思考过程未闭合就被 max_tokens 截断
    """
    if not text:
        return None

    # 去掉推理模型的思考段（含未闭合的情况）
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    if "<think>" in text:
        text = text.split("<think>")[0]
    text = re.sub(r"```(?:json)?|```", "", text)

    # 取最后一个完整的 JSON 对象（思考段里可能有示例 JSON 干扰）
    candidates = re.findall(r"\{[^{}]*\}", text, re.S)
    for raw in reversed(candidates):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict) and obj.get("insight"):
                return obj
        except Exception:  # noqa: BLE001
            continue

    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:  # noqa: BLE001
            pass

    # 兜底：JSON 结构坏了（最常见是 insight 内含未转义的英文引号），
    # 直接按字段名正则抽取，总比整条丢弃强。
    ins = re.search(
        r'"insight"\s*:\s*"(.+?)"\s*,\s*"(?:confidence|why)"', text, re.S)
    if not ins:
        ins = re.search(r'"insight"\s*:\s*"(.+?)"\s*[,}]', text, re.S)
    if ins:
        conf = re.search(r'"confidence"\s*:\s*"(high|medium|low)"', text)
        why = re.search(r'"why"\s*:\s*"(.+?)"\s*[,}]', text, re.S)
        return {
            "insight": ins.group(1).replace('\\"', '"').strip(),
            "confidence": conf.group(1) if conf else "medium",
            "why": why.group(1).strip() if why else "",
        }
    return None


def annotate_items(items: list[dict], top_n: int) -> int:
    """对 top_n 篇做点睛。就地修改 items，返回成功条数。"""
    cfg = _client_cfg()
    if not cfg:
        print("  [skip] 未配置 LLM_API_KEY / DEEPSEEK_API_KEY，跳过点睛")
        return 0

    targets = items[:top_n]
    ok = 0
    for i, it in enumerate(targets, 1):
        dims = "、".join(it.get("dims", []))
        user = (f"标题：{it['title']}\n"
                f"来源：{it['source_name']}\n"
                f"命中维度：{dims}\n"
                f"摘要：{it['abstract'][:1600]}")
        raw = _chat(cfg, ANNOTATE_SYSTEM, user, max_tokens=800)
        parsed = _parse_json(raw or "")
        if parsed and parsed.get("insight"):
            it["insight"] = parsed["insight"].strip()
            it["confidence"] = parsed.get("confidence", "medium")
            it["confidence_why"] = (parsed.get("why") or "").strip()
            ok += 1
            print(f"  点睛 {i}/{len(targets)}: ok - {it['title'][:48]}")
        else:
            # 失败时打印原始返回，否则线上只能看到一个 fail，无从排查
            why = "无响应（HTTP 失败）" if not raw else "JSON 解析失败"
            print(f"  点睛 {i}/{len(targets)}: fail({why}) - {it['title'][:48]}")
            if raw:
                snippet = raw.replace("\n", " ⏎ ")[:260]
                print(f"      原始返回: {snippet}")
        time.sleep(0.8)
    return ok


def make_digest(items: list[dict], date: str) -> str | None:
    """生成每日跨源札记。"""
    cfg = _client_cfg()
    if not cfg:
        print("  [skip] 未配置 API Key，跳过札记")
        return None
    if len(items) < 2:
        return None

    lines = []
    for it in items[:14]:
        lines.append(f"- [{it['source_name']}] {it['title']}\n  {it['abstract'][:300]}")
    user = f"日期：{date}\n\n今日条目：\n" + "\n".join(lines)

    text = _chat(cfg, DIGEST_SYSTEM, user, max_tokens=900)
    if text:
        print("  札记：生成成功")
        return text.strip()
    print("  札记：生成失败")
    return None
