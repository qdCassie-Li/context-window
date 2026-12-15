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
| 内容 | `src/brief.py` | 中文速递：意译标题 + 摘要转述（聚焦 memory，多模态排后） |
| 目录 | `src/build_catalog.py` | 编译 `config/datasets.yaml` / `benchmarks.yaml` → `catalog.json` |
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

点睛与札记走 OpenAI 兼容接口，官方 API 和中转站都支持。
不配 key 则整层降级跳过，仍能正常产出论文列表与统计。

| 名称 | 必需 | 说明 |
|---|---|---|
| `LLM_API_KEY` | 是 | API Key。兼容旧名 `DEEPSEEK_API_KEY` |
| `LLM_BASE_URL` | 否 | 默认 `https://api.deepseek.com`。中转站填其 API 域名 |
| `LLM_MODEL` | 否 | 默认 `deepseek-chat`。中转站需填其实际支持的模型名 |

### base_url 的 `/v1`

代码会自动补齐 `/v1`，所以 `https://api.gpt.ge` 和 `https://api.gpt.ge/v1`
等价。已带版本段的（`/v1`、`/v1beta`、`/api/v3`）原样保留。

这个坑值得记一笔：中转站的主域名通常是**前端页面**而非 API 入口——
`https://api.gpt.ge/chat/completions` 返回的是 HTML，只有
`https://api.gpt.ge/v1/chat/completions` 才是真接口。漏掉 `/v1` 会拿到一堆
HTML 然后 JSON 解析失败，报错信息还很难指向真正的原因。

### 配置前自检

别盲配 Secret——workflow 跑一轮要几分钟，模型名错了还得翻日志。
先在本地验明三者可用：

```bash
export LLM_API_KEY=sk-xxx
export LLM_BASE_URL=https://api.gpt.ge
python src/check_llm.py                 # 列可用模型 + 试跑一次点睛
python src/check_llm.py -m gpt-4o-mini  # 指定模型名
```

脚本会拉 `/models` 列表、比对当前模型名是否在其中，再用一篇真实论文摘要
试跑点睛，最后打印可直接粘贴的 `gh secret set` 命令。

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

## 点睛 vs 中文速递

两者服务不同场景，别混：

| | 中文速递（`#/brief`） | 点睛（卡片内） |
|---|---|---|
| 回答什么 | 这篇**讲了什么** | 这篇**值不值得信** |
| 语气 | 中性转述，保留关键数字 | 批判，指出非显然的缺口 |
| 用途 | 30 秒扫标题决定要不要精读 | 决定是否把结论当真 |
| 数量 | 每日 10 篇（memory 优先） | 每日 12 篇（全维度） |

### verdict 三分类

速递强制输出 `新范式` / `增量` / `存疑` 之一，前端按此排序（新范式与存疑置顶，增量沉底）。

这个字段是为了解决一个真实问题：早期 prompt 只写了「禁止泛泛褒扬」，
结果连续多条 why 都写成「工程向」——**根因是三类判断里只有「增量」给了具体措辞**
（「增量」「工程向」），另外两类只有抽象要求，模型自然向有例子的那一类坍缩。

修法是三类各给正反例 + 两个完整 few-shot，并强制输出 verdict 便于统计分布。
修完实测 `新范式 2 / 增量 5`，且五条「增量」措辞各不相同
（「在已有 KV 缓存框架内补充分层压缩」vs「存储前加门控而非记忆结构创新」）。

**教训可迁移**：要求模型「分类判断」时，每一类都必须给具体例子，
只给其中一类会导致全部坍缩到那一类。日志里的「判断分布」就是为了持续监控这件事。

速递会**把多模态论文排到队尾**（不硬排除，因为部分多模态记忆工作的方法仍可借鉴）。
判定规则在 `src/brief.py:_is_multimodal`，命中 2 个以上多模态标记词即视为多模态。

## 常驻精读清单与收藏

### 精读清单（学习路径页 `#/learn`）

`config/pinned-papers.yaml` 手工维护「正在读」的几篇 paper，由 `src/build_catalog.py`
编译进 `data/catalog.json` 的 `pinned` 字段，在 `#/learn` 顶部常驻展示。
它和每日抓取的 `papers.json` 是两套数据：前者不随流水线轮换，只手动增删。
新增一篇就往 YAML 的 `pinned` 列表里加一条，重跑 `python src/build_catalog.py` 即可。

### 收藏（`#/favorites`）

收藏按钮挂在「中文速递」和「Daily」卡片上。写入路径：

1. 点 ☆ → 若本机没有 token，弹出配置框；
2. token 存在浏览器 `localStorage`（键 `cw_gh_token`），不进代码、不上传第三方；
3. 前端 `GET /repos/{owner}/{repo}/contents/data/favorites.json` 拿当前 `sha` 和 base64 内容；
4. 增删后 `PUT` 回去，带 `sha` 和 commit message。

**权限边界**：写操作依赖 GitHub 仓库写权限——classic token 勾 `public_repo`，
或 fine-grained token 给本仓库 Contents: write。别人没有有效 token 时 PUT 会被 GitHub
返回 401/403，所以「只有本人能收藏」由 GitHub 权限体系保证，不是前端硬编码判断。
token 在 GitHub → Settings → Developer settings → Personal access tokens 生成。

**为什么走 Contents API 而不是静态 JSON**：GitHub Pages 从 main 分支 serve 文件，
commit 后有部署延迟；Contents API 读的是仓库当前状态，收藏后即时可见。

**隐私边界**：`favorites.json` 在 public 仓库里，收藏列表对所有访客只读可见，
只有增删需要 token。若希望列表也仅自己可见，把读取路径同样改为带 token 的 API 请求即可。

## 本地调试的坑

`python src/main.py --no-llm` 会**覆盖** `data/daily/*.json`，把已生成的点睛和速递抹掉。
本地调完如果只想推代码，记得先还原数据：

```bash
git checkout -- data/
```

否则会把线上带解读的版本换成无解读版本。`data/catalog.json` 不受影响，可保留。
