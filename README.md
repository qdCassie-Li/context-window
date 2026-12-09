# Context Window

个人研究追踪站：每日汇总 arXiv / HuggingFace Daily / 官方技术博客，
按 8 个维度归类，LLM 逐篇点睛。零服务器，GitHub Actions + Pages 驱动。

**方向**：LLM · Agent Memory · Agentic Search · Retrieval & Embedding

## 维度体系

| 维度 | role | 说明 |
|---|---|---|
| Agent Memory | primary | 记忆架构 / 写入遗忘更新 / 情景记忆 / 个性化 |
| Agentic Search | primary | 搜索智能体 / 深度研究 / 多跳 / Web Agent |
| RAG | primary | 检索增强 / 知识注入 / 幻觉抑制 / 引用溯源 |
| Embedding & Rerank | primary | 表示学习 / 稠密检索 / 重排序 / 向量索引 |
| Agent RL | primary | 多轮 RL / 信用分配 / 可验证奖励 / 自我进化 |
| Long Context | primary | 上下文扩展 / KV Cache / 压缩 / 上下文工程 |
| Multi-Agent | primary | 协作 / 角色分工 / 通信 / 智能体框架 |
| Benchmark & Eval | modifier | 评测基准 / 诊断分析 / 失败归因 |

`primary` 是准入维度，一篇必须至少命中一个才会被收录；
`modifier` 只做补充标注，不能单独让一篇入选 —— 否则 `benchmark`
这类裸词会把整站淹没（实测会从 69 篇膨胀到 116 篇，且混入大量 3D / 图形论文）。

## 流水线

```
采集 → 去重 → 维度分类 → LLM 点睛/札记 → 写 JSON → Pages 发布
```

| 步骤 | 文件 | 说明 |
|---|---|---|
| 采集 | `src/fetch_arxiv.py` | `rss.arxiv.org` 当日新提交为主，`export` API 为备用 |
| | `src/fetch_hf.py` | HF Daily Papers，带 upvotes / github 仓库 |
| | `src/fetch_blogs.py` | 14 个官方博客 RSS/Atom，兼容两种格式 + gzip |
| 去重 | `src/common.py:dedupe` | arXiv id 优先，其次标题指纹；合并来源、保留更长摘要 |
| 分类 | `src/classify.py` | strong/weak 两档关键词；标题权重 ×2 |
| 内容 | `src/annotate.py` | 点睛锐评 + 置信度 + 每日跨源札记 |
| 编排 | `src/main.py` | 串起全流程，写 `data/*.json` |

## 本地运行

```bash
pip install -r requirements.txt

python src/main.py --no-llm        # 不花钱，验证采集与分类
python src/main.py --limit 20      # 冒烟测试
python src/main.py                 # 完整运行（需 API Key）

python -m http.server 8000         # 浏览 http://localhost:8000
```

## 配置

- `config/dimensions.yaml` — 维度词表、排除词、来源加权。**调站点质量主要改这里**
- `config/sources.yaml` — 数据源地址、采集上限、点睛篇数

## Secrets

| 名称 | 必需 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 是 | 点睛与札记。不配则降级跳过，仍能出论文列表 |
| `LLM_BASE_URL` | 否 | 换其他 OpenAI 兼容服务时设置 |
| `LLM_MODEL` | 否 | 默认 `deepseek-chat` |

## 调优记录

- `eval` 维度初版用了 `benchmark` / `evaluation` 裸词，吞掉全站 46% 条目，
  且混入 3D 生成、视频合成等无关论文 → 改为 `modifier` 并删掉裸词，降到 6%。
- HF Daily 来源加权初版 `boost=6` + `upvotes**0.5` 无上限，社区热度压过维度相关性
  → 降到 `boost=3`，upvotes 加分封顶 5。
- `ai.meta.com/blog/rss/` 与 `qwen.ai/blog/feed.xml` 返回 HTML 而非 RSS，
  已换为 `engineering.fb.com/feed/` 与 `qwenlm.github.io/blog/index.xml`。
- `deepmind.google` 返回 gzip，`http_get` 已加解压。

## License

MIT
