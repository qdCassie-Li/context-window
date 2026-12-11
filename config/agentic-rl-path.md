# Agentic RL 学习路径

按「先能跑通、再懂原理、最后做研究」排序。每条都标了为什么排在这个位置。

---

## 阶段 0：先建立正确的心智模型（半天）

**要读的第一句话**：一次 rollout 是 `s0 → a0 → tool → o0 → a1 → tool → o1 → … → done`，
奖励通常只在 `done` 时到来。这比 RLHF 更接近经典 RL——部分可观测、长时程、稀疏奖励。

**要理解的核心错觉**：那些观测不是世界，是**被你的 rollout 外壳格式化之后的世界**——
工具 schema 的方言、错误消息的确切文本、在哪里截断大结果、超时怎么处理、允许多少步。
策略分不清「任务约定」和「外壳约定」，所以两者都会学。你本想训工具使用，不可避免也训了外壳使用。

这一条决定了后面所有工程决策：**环境固定什么、变化什么，是有意识的设计选择，不是默认。**

- [Anthropic: Building effective agents](https://www.anthropic.com/research/building-effective-agents)
- [面向工具使用与多步任务的强化学习](https://menuagentic.com/zh/deep-dives/training-agentic-models/rl-for-tool-use)（中文，写得比多数英文综述清楚）

---

## 阶段 1：跑通最小闭环（1–2 周）

**目标**：在自己的机器上，把一个 3B–7B 模型训出「会用搜索」的行为。不求 SOTA，求整条链路跑通。

**选 Search-R1 作为第一个项目**，理由：
- 奖励就是最终答案的 EM，**没有任何过程奖励**，最简单的 verifier
- 检索到的 token 在策略梯度里被 mask 掉（loss masking），这个技巧必须亲手做一遍才懂
- 训练集就是 NQ + HotpotQA 合并，单节点 8×H100 跑 500 步
- 有大量复现笔记可对照，卡住时容易排错

**关键实验（不要跳过）**：
1. **消融 loss masking**：带掩码 vs 不带，7B-base 上平均 EM 0.431 vs 0.343。看懂为什么。
2. **PPO vs GRPO**：GRPO 收敛更快，但长训练后奖励坍塌；PPO 更稳。这个结论和直觉相反，值得自己复现一遍。
3. **有效搜索次数随训练单调增加**——确认 RL 真的教会了模型「何时需要外部信息」，而不是学会了固定套路。

- [Search-R1 论文](https://arxiv.org/abs/2503.09516) ｜ [代码](https://github.com/PeterGriffinJin/Search-R1)
- [框架选型](#阶段-2)

---

## 阶段 2：选对框架，理解 async（1 周）

2026 年的现状：**算法层已经不是难的部分了**。序列级重要性加权（GSPO）七个主流框架全都支持，
差别只是配置键的名字。真正的分水岭是**同步 vs 异步**。

| 框架 | 适合什么 | 备注 |
|---|---|---|
| **verl** | 通用起点，生态最成熟 | `AgentLoopBase` 抽象清晰，`ToolAgentLoop` 直接可用；v0.7 后默认 rollout server 模式，多轮吞吐显著提升 |
| **slime** | 已有 Megatron/SGLang 栈 | GLM-4.6 用过 300B+ MoE |
| **AReaL** | agentic 工作负载重、长尾失控 | 异步 RL 出身，对策略陈旧程度有明确控制 |
| **NeMo-RL** | NVIDIA 栈 / 需要 speculative decoding | |
| **OpenRLHF** | 团队小、刚开始 | Ray 原生，代码量薄，上手最快 |
| **SkyRL** | 训练系统与环境层要分开开发 | 分库 / Agent / Gym 三层 |

**建议路径**：先用 verl 跑 Search-R1（生态最全、出问题好搜），跑通后再评估要不要换 async。
异步能带来 1.3–2.8× 提速（AReaL 2.77×、PipelineRL 1.3–1.6×、Laminar 再 1.5–2×），
但代价是工程复杂度——**先证明你的瓶颈在 rollout 长尾，再上 async**。

关键概念要弄明白：`AgentLoopBase.run()` 的契约、TITO（token-in-token-out，
**永远不要重新编码你已经解码过的 token**）、TransferQueue 为什么把控制流与数据流分离。

- [verl 扩展指南](https://verl.readthedocs.io/en/latest/extend_guide.html)
- [verl v0.7 release blog](https://verl.readthedocs.io/en/latest/blog/v0.7.html)
- [RL 框架横向对比（2026 春）](https://zhangshuibai.github.io/paper-notes/models/notes/19_RL_Frameworks_Comparison.html)

---

## 阶段 3：迁移到你的方向 —— Agent Memory（2–4 周）

这是你的主场，也是最可能有产出的地方。

**现状判断（很重要）**：
- **评测已经相对成熟**：LoCoMo 已被打穿（生产级普遍 90%+），LongMemEval 还有区分度，
  **BEAM 公开最高分约 64** —— 说明真正的长程记忆仍未解决。
- **训练数据刚刚出现但很薄**：只有 Mem-α（2025）和 MemComposer（2026）两个像样的。
  这和 agentic search 那边（Search-R1 之后满地都是）形成鲜明对比。

**这意味着**：记忆方向的 RL 训练数据是**明显的空地**。你的 APRIL 工作本来就在这条线上，
现在多了一个「用 RL 直接训记忆策略」的切口。

**建议的读法**：
1. 先读 **Mem-α**——它把记忆构建形式化成序列决策：何时写、写哪一层（core/episodic/semantic）、何时更新，
   奖励来自下游问答。这是范式级别的定义，你要么follow要么反对。
2. 再读 **MemComposer**——它不解「怎么记」，而解「给 agent 哪些记忆、几条、什么顺序」。
   这是更工程化、更容易做出 delta 的切口（选择器训练，freely pluggable）。
3. **PABU** 的步级信念状态是个被低估的思路：不在轨迹级、而在**单步**粒度上学「保留什么、丢什么」。
   如果你的 APRIL 是路径级的，步级可能是下一个自然延伸。

- [Mem-α: Learning Memory Construction via RL](https://arxiv.org/abs/2509.25911) ｜ [数据](https://huggingface.co/datasets/YuWangX/Memalpha)
- [MemComposer Data](https://huggingface.co/datasets/Makrrr/MemComposer-data)
- [PABU-Data](https://huggingface.co/datasets/HunterJiang97/PABU-Data)

---

## 阶段 4：造数据的能力（长期）

CUA-Gym 最大的贡献不是那 32,112 条数据，而是**自动造可验证数据的流水线**：
Generator agent 造初始态与目标态 → Discriminator agent 只凭任务描述写奖励函数 →
Orchestrator 迭代到「奖励函数能区分初始态与目标态」→ 最后用 LLM 多数投票 + rollout 过滤。

这个「生成器与判别器分离」的模式可以直接搬到记忆方向：
把「记忆写入操作」当作动作，把「下游问答能否答对」当作 verifier，就能自动造记忆任务的训练数据。

**这是我认为你最该投入的方向**——因为造数据的能力比用数据的能力更有复利。

- [CUA-GYM](https://arxiv.org/abs/2605.25624)

---

## 常见坑

| 坑 | 表现 | 处理 |
|---|---|---|
| 训练了外壳而非能力 | 换个工具 schema 就崩 | 训练时随机化工具文档格式、错误消息措辞、截断长度 |
| 奖励 hacking | 分数涨但人工看是垃圾 | 用确定性 verifier，别用 LLM-as-judge 当主奖励 |
| 长尾拖死训练 | GPU 利用率骤降 | 检查 rollout 长度分布；考虑 async 或按长度分桶 |
| 环境不稳定被当成策略失败 | 训练不稳、方差大 | 基础设施失败要按规则排除出策略更新，但评测报告要保留其数量 |
| 重新编码已解码 token | 概率错位、训练崩溃 | 严格 TITO |
| 只报平均分 | 看不出退化 | 按维度/长度分桶看；记忆方向尤其要看「历史越长是否越差」 |

---

## 四个必读的「反直觉」结论

1. **GRPO 收敛快但会坍塌**，PPO 更稳，最终收益相当。（Search-R1）
2. **loss masking 不是可选项**，是训练能否稳定的前提。（Search-R1 消融：0.431 vs 0.343）
3. **算法已经是配置项**，框架差异在 async 与工程，不在目标函数。（2026 框架综述）
4. **多数记忆基准已饱和，但 BEAM 才 64 分** —— 真正的长程记忆是未解决问题。

---

*最后更新：2026-12-11。这个方向变化很快，半年后建议重新核对框架与基准的现状。*
