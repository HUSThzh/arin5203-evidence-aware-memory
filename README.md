# Evidence-Aware Long-Term Memory

ARIN5203 course project · Hu Zhanhao / Wang YaoSheng

研究问题：固定长期对话检索后，额外检查证据是否充分，能否减少无依据回答，同时保留有用回答？

## 当前状态：正式实验与 AI 证据审核已完成

2026-11-16 完成冻结的四轮正式实验：**912/912 个输出成功，943 次实际 API 请求，0 次错误**。96 题主实验和 24 题消融子集的原始输出、逐题统计、区间、成本记录与图表均已保存。

- [正式实验结果与分析](docs/EXPERIMENT_RESULTS_ZH.md)：主实验、方法/检索/噪声消融和实际用量。
- [72 条 AI 证据审核](reviews/ai-review/REVIEW_SUMMARY_ZH.md)：先审上下文、隐藏方法名审输出，保留逐条依据与不确定标签。
- [组员独立复核表](reviews/ai-review/human_packets/README.md)：空白、隐藏方法名，不含 AI 答案标签。
- [预运行实验方案](docs/FINAL_PROTOCOL.md)：保留冻结前的设计和估算，不冒充已测结果。
- `output/experiment-evidence-bundle.zip`：本阶段实验与审核材料包，尚不是最终课程提交。

正常检索下，evidence-aware 的覆盖率从 baseline 的 61.46% 降到 43.75%，全体题目 token F1 从 19.14% 降到 17.06%。AI 审核子集中，明确无支持回答较少（4 条对 1 条），但充分上下文上的拒答较多（2/17 对 4/17）。这是谨慎性与覆盖率的取舍，不能概括为全面提升。

**独立人工审核尚待组员完成；最终 6–8 页 PDF 和提交仍未完成。** AI 标签仅存于独立审核目录，没有填进原人工 `review.csv`。目前 37 项本地测试通过；图表和数值另经过完整性与来源校验。

## 最短使用路径

需要 Python 3.12+ 和 uv。进入此目录后：

```bash
uv sync --locked
cp .env.example .env
uv run python -m unittest discover -s tests -v

# 全部是本地检查，不收费
uv run python scripts/run_final.py
uv run python scripts/audit_inputs.py
uv run python scripts/estimate_cost.py
```

`.env.example` 默认选择直连 DeepSeek。密钥从仓库外 `../DeepSeek_ApiKey.txt` 读取；也可设置 `DEEPSEEK_API_KEY_FILE` 为自己的路径。密钥不复制进代码、运行记录或 ZIP。

在决定启动付费实验后：

```bash
# 这条命令会消耗 API 余额；同一命令可断点续跑
uv run python scripts/run_final.py --execute
```

主入口默认只检查计划，必须显式 `--execute` 才会调用生成接口。四轮实验按顺序执行，共用一个预算账本。每轮若存在失败输出，就停止后续轮次，保留已完成输出。不要同时用两个进程写同一预算账本；主入口带进程锁。

采用 `deepseek-flash`，关闭 thinking，temperature=0，max_tokens=768，JSON 输出。服务端别名会变化；最终结论只对应实际返回的模型标识，不把历史学校 API 与新直连结果合并。

## 系统流程

```mermaid
flowchart LR
    H[LoCoMo 多会话历史] --> C[两轮一个记忆块\n保留日期、人物、对话 ID]
    C --> R[固定 MiniLM 检索]
    Q[问题] --> R
    R --> B[Baseline 直接回答或拒答]
    R --> G[检查证据是否充分]
    G -->|不足| N[拒答]
    G -->|充分| A[相同原始记忆加检查结论\n生成回答和引用]
    B --> E[配对评估与独立人工核查]
    A --> E
    N --> E
```

- **baseline**：单次回答；允许证据不足时拒答，也要求引用。
- **evidence_aware**：先检查；不足则拒答，充分则带检查结论生成答案。
- **reminder**：单次回答，加明确证据提醒，检验提升是否只是提醒作用。
- **gate_only**：先检查，但充分时生成器不接收检查结论，区分拒答门控与证据说明的贡献。

所有方法使用同一基础模型、相同检索上下文和回答 JSON 格式。Gold answer/category/evidence 不进入正常模型提示；gold evidence 仅用于离线诊断及明确标注的受控移除/噪声条件。

## 实验与分析入口

```bash
# 从已下载的固定版本数据重新准备输入（只下载/运行嵌入模型，不调用付费 API）
uv run python -m memorylab prepare --split eval --limit 96 --extended \
  --exclude-manifests results/pilot/manifest.json results/hkust-pilot/manifest.json results/dev/manifest.json \
  --out data/processed/final96.json
uv run python scripts/prepare_suite.py

# 对已完成轮次重新生成分析（本地）
uv run python -m memorylab evaluate --run results/final-main
uv run python -m memorylab analyze --run results/final-main

# 查看一题实际输入和输出（本地）
uv run python -m memorylab inspect --run results/pilot --index 0 --condition normal
```

原始数据不在补充 ZIP 中；如缺失，先运行 `uv run python -m memorylab download`。需要精确复用此次输入时直接使用随附的冻结 manifest，不必重新检索。不要在看过最终输出后改提示并继续写入同一结果目录。

`evaluate` 提供 baseline/evidence-aware 主比较和图表；`analyze` 提供所有方法分别与 baseline 的配对对比、类别分组、对话级 bootstrap 区间、完成率及审核表。多种方法分别配对，避免某个额外方法失败而删除其他有效配对。没有任何显著性保证；小对话数及多重比较限制必须保留。

## 指标与人工审核

- EM、自定义 token F1：所有有效配对题，拒答计 0；不是官方 LoCoMo 分类评分器。
- Coverage：实质回答比例；不能单独当作可靠性。
- Gold evidence recall：只说明标注 ID 覆盖，不等于语义充分。
- `review.csv`：组员填写充分性、答案支持性、引用支持性和姓名。运行重试后的新行会追加，已有标签保留。
- 人工幻觉/无依据作答指标在未审核时为空；不能把 checker 输出充当真值。
- `contrasts.csv`：method − baseline 差异和 95% 对话级 bootstrap 描述区间。
- `results/final-budget.jsonl`：每次尝试的预留、用量、错误类别和保守费用。按高峰、无缓存折扣记账；未知用量保留预留值，不冒充实际账单。

人工流程见 [原有人工复查指南](docs/MANUAL_REVIEW_ZH.md)。该指南的 6 题列表仅适用于旧学校 pilot；最终审核应使用最终实验方案中的预选样本。

## 文件结构

```text
memorylab/data.py          固定数据与对话划分、题目排除
memorylab/retrieval.py     固定嵌入检索、噪声/检索规模条件
memorylab/prompts.py       四种方法使用的提示
memorylab/llm.py           API、验证、缓存与分类失败记录
memorylab/budget.py        共享预算账本与调用前预留
memorylab/experiment.py    并发、配对条件、断点续跑
memorylab/evaluation.py    主比较、人工指标、图表
memorylab/analysis.py      多方法配对与对话 bootstrap
scripts/prepare_suite.py   冻结消融样本与实验计划
scripts/run_final.py       单入口，默认免费检查
scripts/estimate_cost.py   根据实际输入及历史用量估算
scripts/audit_inputs.py    检查划分、排除与干预一致性
scripts/package_submission.py  白名单打包与密钥扫描
```

历史里程碑见 `docs/milestone/main.pdf`；该 PDF 是旧结果，不是新最终报告。来源及许可证见 [NOTICE.md](NOTICE.md)。
