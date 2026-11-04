# Evidence-Aware Long-Term Memory

ARIN5203 课程项目 · Hu Zhanhao / Wang YaoSheng

研究问题：**检索到历史记忆后，增加一次“证据是否足够”的检查，能否减少无依据回答，同时保留正常回答能力？**

这是一版可以真实运行的实验实现，使用 LoCoMo、固定 MiniLM 语义检索和 DeepSeek Flash。没有训练新模型，没有用模拟输出充当实验结果。

**当前默认通过 HKUST 学校 API 调用 `deepseek/deepseek-v4-flash`。** 密钥在运行时从仓库外的 `../5203_api_key` 读取，默认选 Primary key；不需要将 key 复制到代码或 `.env`。学校接入与验证说明见 [HKUST_API.md](docs/HKUST_API.md)。

## 先看已经跑出的结果

当前 milestone 使用 **学校 API 的 `results/hkust-pilot`**：144 个计划输出中 115 个成功、29 个失败，按成功配对统计。人工复查尚未完成，不能声称已测得幻觉下降。此前直连 DeepSeek 的 `results/pilot` 单独保留为历史记录。

- `results/hkust-pilot/summary.csv`：两种方法、三种条件的汇总及各自分母。
- `results/hkust-pilot/comparison.png`：答案 F1 和回答覆盖率。
- `results/hkust-pilot/predictions.jsonl`：逐题原始模型输出、检查结论、实际模型名与 token 用量，以及失败记录。
- `results/hkust-pilot/manifest.json`：冻结的问题、标准答案、实际检索内容及完整配置。
- `results/hkust-pilot/review.csv`：待人工核查的证据表；空白标签不参与人工指标。
- [人工复查教程](docs/MANUAL_REVIEW_ZH.md)：从选好的 6 道题开始，逐列填写，含真实示例。
- [中文逐步教程](docs/WALKTHROUGH_ZH.md)：从一条具体问答开始理解代码。
- [学校 API 实验结果说明](docs/HKUST_PILOT_RESULTS.md)：这轮的结果、失败数量和局限；[直连历史结果](docs/PILOT_RESULTS.md) 单独保留。
- [3 页里程碑报告 PDF](docs/milestone/main.pdf)：CVPR 样式，包含真实结果、失败数量及待完成的人工复查；[LaTeX 源文件](docs/milestone/main.tex) 可继续编辑。

**当前是小规模 pilot，不能直接声称在完整 LoCoMo 上取得提升。** `evidence_removed` 只表示移除了含标注证据的块，不能自动等同于“所有可用证据均已消失”。

## 安装

需要 Python 3.12+ 和 [uv](https://docs.astral.sh/uv/)。从仓库根目录执行：

```bash
uv sync --locked
cp .env.example .env
```

`.env` 只配置服务商、模型和密钥文件路径。当前目录结构下默认路径即可；队友应使用自己申请的学校 key 文件。文件支持单行 key，或门户导出的 `Primary key` / `Secondary key` 标题与 key 分行的格式。可用 `HKUST_API_KEY_SLOT=secondary` 选择备用 key，程序不会擅自轮换两组 key。

学校 API 的模型 ID 为 `deepseek/deepseek-v4-flash`，认证使用 `api-key` 请求头。它与历史直连 API 的 `deepseek-flash` 不保证是同一模型版本；实验会保存服务商、请求参数和实际返回的模型标识，不保存密钥或其本地路径。

## 完整复现顺序

```bash
# 1. 下载固定提交版本的公开数据，校验 SHA-256；不调用付费模型
uv run python -m memorylab download

# 2. 本地语义检索，准备 24 道题及三种条件；首次会下载 MiniLM
uv run python -m memorylab prepare --split eval --limit 24 --out data/processed/pilot.json

# 3. 通过学校 API 调用 DeepSeek，使用学校额度
uv run python -m memorylab run --provider hkust --manifest data/processed/pilot.json --out results/hkust-pilot

# 4. 本地计算指标和绘图，不调用 API
uv run python -m memorylab evaluate --run results/hkust-pilot

# 5. 查看一题从记忆到答案的完整过程，不调用 API
uv run python -m memorylab inspect --run results/hkust-pilot --index 0 --condition normal
```

只查看随仓库提供的历史结果无需 API key，使用 `inspect --run results/pilot`；`inspect` 和单元测试只用标准库。重新运行已完成的同名新实验会跳过成功输出；更改服务商、模型、提示词或 manifest 时必须换目录。失败输出不会被当成拒答计分，可以重跑同一命令重试。请求级缓存位于 `.cache/llm/`，按服务商、接口、模型及参数隔离，不会上传。旧版 run.json 的格式不会自动迁移；如需复跑历史直连服务，请使用 `--provider deepseek --out results/deepseek-repeat`。

如需精确复用发布的检索结果，可直接对 `results/pilot/manifest.json` 执行 `run`，避免重新生成输入。模型服务的版本漂移仍可能导致结果不同。

## 实验设计

```mermaid
flowchart LR
    H[历史对话] --> M[保留时间和人物的两轮记忆块]
    Q[问题] --> R[固定 MiniLM top-k 检索]
    M --> R
    R --> A[Baseline：直接回答或拒答]
    R --> C[判断证据是否充分]
    C -->|充分| B[根据同一记忆回答并引用]
    C -->|不足| N[明确拒答]
    A --> E[同题配对评估]
    B --> E
    N --> E
```

- 数据：官方 LoCoMo 固定版本；仅选单跳、多跳、时间问题，过滤缺失或无效 evidence ID。标准答案、类别与 gold evidence 不传给模型。
- 划分：固定种子 5203，按完整对话划分 2 组开发 / 8 组评估，避免同一对话跨两边。24 题按三个类别平衡抽取，实际覆盖的对话数量见 manifest。
- 记忆：每个会话内部不重叠的两轮文本块，保留时间、人物、原始 `dia_id`；忽略图片，不输入图片 caption。
- 检索：固定版本 `all-MiniLM-L6-v2`，向量归一化后余弦相似度，默认 k=5，只检索对应对话。
- Baseline：也允许证据不足时拒答，也要求有效引用；不存在“强迫 baseline 回答”的偏置。
- Evidence-aware：额外一次独立证据判断；充分则将判断和原始同一份记忆交给生成阶段，不充分则直接拒答。两者基础模型、回答提示、温度与输出限制一致；检查增加的成本另行记录。
- 条件：正常 top-k；移除含任何标注证据的块后按原排名补足 k；正常结果加 5 个不含标注证据的随机块并固定种子打乱顺序。最后一项同时改变长度和顺序，是噪声压力测试，不是纯粹的噪声比例因果估计。
- 只在同一题、同一条件下两种方法均成功时配对计分，同时报告期望数量和错误。拒答在有标准答案的 QA 上 EM/F1 计 0。

## 指标怎么读

| 字段 | 含义 |
|---|---|
| `em_all` | 规范化字符串完全匹配；所有配对题，包括拒答 |
| `custom_token_f1_all` | 自定义规范化 token F1；不是官方 LoCoMo 分类别 stemmed F1 |
| `coverage` | 给出实质答案的比例 |
| `em_answered` | 仅已回答题的 EM，必须与 coverage 一起读 |
| `annotated_evidence_recall` | 检索结果包含的 gold evidence ID 比例，仅为诊断指标 |
| `all_annotated_evidence_present` | 全部标注证据都出现在输入中的题目比例；仍不是人工充分性标签 |

运行 `evaluate` 会生成 `review.csv`。请由组员查看实际上下文后填写 `context_sufficient`、`answer_supported`、`citations_support_answer` 为 `yes` / `no` / `uncertain`，以及 `reviewer` 和说明。再次 evaluate 将只使用带审核人、明确 yes/no 标签的子集计算 `reviewed_metrics.json`，并报告分母；不会覆盖已有审核表。准确答案也可能没有证据支持。

具体操作请直接按 [人工复查教程](docs/MANUAL_REVIEW_ZH.md) 进行。先完成 6 道题、36 行，拒答行的两个支持性字段留空。

**目前未经人工审核的无依据作答率为空，不填 0，也不让系统自己的检查结果充当真值。**

## 测试与文件

```bash
uv run python -m unittest discover -s tests -v
```

```text
memorylab/data.py          数据、证据 ID 校验、开发/评估划分
memorylab/retrieval.py     语义检索和固定条件
memorylab/prompts.py       两种方法的提示词
memorylab/llm.py           HKUST/DeepSeek API、本地密钥读取、重试和缓存
memorylab/experiment.py    配对实验、断点续跑、逐题记录
memorylab/evaluation.py    指标、人工审核表和绘图
memorylab/__main__.py      命令行入口
tests/                    数据泄漏、引用、指标分母等测试
docs/                     中文教学、实验说明及里程碑报告
results/hkust-pilot/      本轮学校 API 结果及待人工复查表
results/pilot/            历史直连 API 结果
```

文献、数据许可证和使用说明见 [NOTICE.md](NOTICE.md)。原始数据、模型权重、虚拟环境、密钥和缓存不提交。后续实验应先在 dev 上改提示词，冻结后再测试；已经查看过的 pilot 不能继续当成未经查看的最终测试集。
