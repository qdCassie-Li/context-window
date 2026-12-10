"""LLM 连通性自检：配 Secret 前先验证 base_url / model / key 三者可用。

用法：
    export LLM_API_KEY=sk-xxx
    export LLM_BASE_URL=https://api.gpt.ge
    python src/check_llm.py              # 列出可用模型 + 试跑一次点睛
    python src/check_llm.py -m gpt-4o-mini
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from annotate import ANNOTATE_SYSTEM, _chat, _client_cfg, _parse_json  # noqa: E402

SAMPLE = {
    "title": "Recoverable Context Compression for Long-Horizon LLM Agents",
    "source_name": "cs.CL",
    "dims": ["memory", "long_context"],
    "abstract": ("Long-horizon agents must compress their interaction history to fit "
                 "within a bounded context, but compression is lossy and errors "
                 "compound across turns. We propose a recoverable compression scheme "
                 "that retains a lightweight index allowing the agent to restore "
                 "discarded spans on demand, reducing task failure by 14% on a "
                 "multi-session benchmark while keeping token cost flat."),
}


def list_models(cfg: dict) -> list[str]:
    req = urllib.request.Request(
        f"{cfg['base']}/models",
        headers={"Authorization": f"Bearer {cfg['key']}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            data = json.loads(r.read())
        ids = [m.get("id", "") for m in data.get("data", [])]
        return sorted(i for i in ids if i)
    except urllib.error.HTTPError as e:
        print(f"  [!] /models 返回 HTTP {e.code}: "
              f"{e.read().decode('utf-8', 'ignore')[:160]}")
    except Exception as e:  # noqa: BLE001
        print(f"  [!] /models 请求失败: {e}")
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-m", "--model", help="指定模型名覆盖 LLM_MODEL")
    ap.add_argument("--no-list", action="store_true", help="跳过模型列表")
    ap.add_argument("-g", "--grep", help="按关键词过滤模型名，逗号分隔")
    ap.add_argument("--all", action="store_true", help="打印全部模型，不截断")
    ap.add_argument("--list-only", action="store_true", help="只列模型，不试跑")
    args = ap.parse_args()

    cfg = _client_cfg()
    if not cfg:
        print("✗ 未检测到 LLM_API_KEY / DEEPSEEK_API_KEY")
        print("  先执行：export LLM_API_KEY=你的key")
        return 1
    if args.model:
        cfg["model"] = args.model

    masked = cfg["key"][:6] + "…" + cfg["key"][-4:] if len(cfg["key"]) > 12 else "…"
    print("配置：")
    print(f"  base_url : {cfg['base']}")
    print(f"  model    : {cfg['model']}")
    print(f"  api_key  : {masked}")
    print()

    models: list[str] = []
    if not args.no_list:
        print("[1/2] 拉取可用模型")
        models = list_models(cfg)
        if models:
            print(f"  共 {len(models)} 个")
            if args.grep:
                keys = [k.strip().lower() for k in args.grep.split(",") if k.strip()]
                sel = [m for m in models if any(k in m.lower() for k in keys)]
                print(f"  匹配「{args.grep}」的 {len(sel)} 个：")
            elif args.all:
                sel = models
                print("  全部：")
            else:
                sel = [m for m in models if any(
                    k in m.lower() for k in
                    ("deepseek", "gpt-4o", "gpt-5", "gpt-4.1",
                     "haiku", "qwen", "gemini", "glm", "kimi"))]
                print(f"  适合本任务的候选 {len(sel)} 个"
                      f"（看全部加 --all，按词过滤加 -g 关键词）：")
            limit = len(sel) if (args.all or args.grep) else 40
            for m in sel[:limit]:
                flag = "  ← 当前配置" if m == cfg["model"] else ""
                print(f"    {m}{flag}")
            if len(sel) > limit:
                print(f"    …还有 {len(sel) - limit} 个，加 --all 看全部")
            if cfg["model"] not in models:
                print(f"\n  [!] 当前 model「{cfg['model']}」不在列表中，会报 403/400。"
                      f"\n      用 -m 指定一个上面列出的名字再跑。")
                if args.list_only:
                    return 1
        else:
            print("  未能列出模型（部分中转站不开放 /models，可直接试跑）")
        print()

    if args.list_only:
        return 0

    print("[2/2] 试跑一次点睛")
    dims = "、".join(SAMPLE["dims"])
    user = (f"标题：{SAMPLE['title']}\n来源：{SAMPLE['source_name']}\n"
            f"命中维度：{dims}\n摘要：{SAMPLE['abstract']}")
    raw = _chat(cfg, ANNOTATE_SYSTEM, user, max_tokens=500, retry=1)
    if not raw:
        print("  ✗ 调用失败，见上方报错")
        return 1
    parsed = _parse_json(raw)
    if not parsed or not parsed.get("insight"):
        print(f"  △ 有响应但 JSON 解析失败。原始输出：\n{raw[:400]}")
        return 1

    print(f"  ✓ 成功\n")
    print(f"  点睛　 : {parsed['insight']}")
    print(f"  置信度 : {parsed.get('confidence')} — {parsed.get('why', '')}")
    print()
    print("可以配 Secret 了：")
    print(f"  gh secret set LLM_API_KEY  -R qdCassie-Li/context-window")
    print(f"  gh secret set LLM_BASE_URL -R qdCassie-Li/context-window "
          f"--body '{cfg['base']}'")
    print(f"  gh secret set LLM_MODEL    -R qdCassie-Li/context-window "
          f"--body '{cfg['model']}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
