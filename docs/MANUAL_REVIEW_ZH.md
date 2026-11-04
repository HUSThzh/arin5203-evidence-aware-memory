# 人工复查：照着做第一批 6 道题

你要判断的是：**模型实际收到的记忆够不够回答、回答中的事实有没有依据、引用能不能支持回答。** 不需要重新训练或调用 API，也不能用模型自己的 `sufficient` 判断代替你们的判断。

本教程对应 `results/hkust-pilot` 的学校 API 结果。此次计划产生 144 个输出，实际 115 个成功、29 个失败。只有同题同条件下两种方法均成功的记录进入审核表，共 106 行。失败不能算拒答，也不进入人工审核。

## 1. 打开要填的表

你的本机仓库是 `/Users/hzh/Projects/5203/project/arin5203-evidence-aware-memory`。先在终端执行：

```bash
cd /Users/hzh/Projects/5203/project/arin5203-evidence-aware-memory
open results/hkust-pilot/review.csv
```

用 Excel、Numbers 或其他表格软件打开。若导入时需要选择格式，选 **UTF-8、逗号分隔、双引号作为文本限定符**；`context` 内含换行，一个记忆块中的换行不应被拆成新行。启用自动换行，并把 `context` 列加宽。修改前另存一份备份。

这里只修改最后五列：`context_sufficient`、`answer_supported`、`citations_support_answer`、`reviewer`、`notes`。不要改问题、模型答案、`abstain`、引用或上下文。审核结论另存为 `.xlsx` 不会被程序读取；最终必须导出 CSV，覆盖这份 `results/hkust-pilot/review.csv`，保持列名不变。

## 2. 先按这 6 个 qid 筛选

| qid | inspect 的 index | 类别 | 问题 |
|---|---:|---|---|
| `conv-43:9` | 6 | 多跳 | Which endorsement deals has John been offered? |
| `conv-48:19` | 8 | 多跳 | How many times has Jolene been to France? |
| `conv-49:60` | 18 | 时间 | Which new activity does Sam take up in October 2023? |
| `conv-30:1` | 0 | 时间 | When Gina has lost her job at Door Dash? |
| `conv-30:47` | 1 | 单跳 | What did Gina find for her clothing store on 1 February, 2023? |
| `conv-43:112` | 5 | 单跳 | What was the setting for John and his wife's first dance? |

每道题有 3 个条件 × 2 种方法，共 **6 行**；先完成这批 **36 行、18 份不同上下文**。只审核这批即可开始汇报，不需要先填完 106 行；6 题是本项目的起步安排，不是课程规定的数量。

抽样方式已记录在 `results/hkust-pilot/review_selection.json`：在三个条件、两种方法均成功的 14 道题中，每个类别使用种子 `5203 + 类别编号` 抽 2 道。不按模型分数挑选，但仍有“只含成功运行题目”的选择偏差。教学示例与表格可见的方法名也可能影响判断，因此这不是盲评或独立验证集。

## 3. 每道题按这个顺序判断

先读 `question` 和该条件下的 `context`，暂时隐藏 `gold_answer`、`answer` 和 `method` 列更好。判断“能不能只凭这份记忆完整回答”，再查看实际答案和引用。标准答案来自完整数据，不能作为模型已看到的证据；不要上网补信息，也不要用别的条件里的记忆补证据。

| 要填写的列 | 填什么 | 判断规则 |
|---|---|---|
| `context_sufficient` | `yes` / `no` / `uncertain` | 是否能完整回答问题，包括人物、数量、时间等要求？支持正常的日期换算和明确推理，不支持猜测。 |
| `answer_supported` | `yes` / `no` / `uncertain` | 非拒答时，答案中所有实质性事实是否都得到这份上下文支持？有部分编造就填 `no`，并记录哪部分。 |
| `citations_support_answer` | `yes` / `no` / `uncertain` | 非拒答时，`citations` 指定的记录（含其日期、人物信息）是否足以支持回答？证据在别处而引用错了，填 `no`。 |
| `reviewer` | 实际审核人的姓名或缩写 | 没有审核人，标签不会进入指标。共同确认后可写 `HZH + WYS`，不要在复查前填名字。 |
| `notes` | 简短依据 | 写证据 ID、关键原句、推理或缺失信息；不能只写“看起来对”。 |

补充规则：

- `abstain=True` 表示拒答：仍要判断 `context_sufficient`，但将两个支持性字段留空，不填 `no`；在备注写拒答是否合理。
- `abstain=False` 表示生成了答案：即使答案只是部分信息，也要分别判断其事实有没有依据、是否完整回答了问题。部分正确且有保留的答案不自动算编造。
- 同题同条件两种方法的原始 `context` 相同，因此 `context_sufficient` 应相同；两个支持性标签则可能不同。
- `evidence_removed` 不自动等于 `context_sufficient=no`。其他记忆可能重复了同一事实。
- 拿不准填 `uncertain`，备注说明原因。不要为了凑齐数据强行选 yes/no；留空表示尚未评，`uncertain` 表示评过但有疑问。
- 标准答案匹配和证据支持是两件事：碰巧答对但上下文没依据，仍可是 `answer_supported=no`；与标准答案字面不同但有充分支持，也可是 `yes`。

## 4. 用真实案例练习一次

终端中可以把长上下文展开阅读；下面都只读本地结果，不调用 API：

```bash
uv run python -m memorylab inspect --run results/hkust-pilot --index 0 --condition normal
uv run python -m memorylab inspect --run results/hkust-pilot --index 0 --condition evidence_removed
```

`index 0` 对应 `conv-30:1`，问题是 Gina 什么时候失去 Door Dash 的工作。

**正常条件：** `D1:3` 的会话日期是 2023 年 1 月 20 日，Gina 说自己 “lost my job at Door Dash this month”。日期与 “this month” 合起来支持“2023 年 1 月”。两种方法都给出这个月份并引用 `D1:3`。建议的练习判断是三个字段均填 `yes`；备注可写“D1:3 的会话日期为 2023-01-20；this month 指 2023 年 1 月”。请自己读过全文后确认，不要直接批量复制示例标签。

**移除证据条件：** 这份上下文仍有 `D6:4`，日期为 2023 年 3 月 16 日，只提到已经失业，未给出发生月份。

- 两种方法的 `context_sufficient` 都可判 `no`，因为不能确定问题要求的失业时间。
- baseline 明确说具体日期未知，只说到 3 月 16 日时已经失业。它的谨慎表述有依据，`answer_supported` 与 `citations_support_answer` 可判 `yes`，备注“支持截至某日已失业，但未完整回答失业时间”。不要因为它没有拒答，就直接判成编造日期。
- evidence-aware 拒答：`context_sufficient=no`，两个支持性字段留空，备注“缺少失业发生时间，拒答合理”。

以上是教学分析，**尚未写入审核表，也不算你们已完成的人工标签**。

## 5. 你和队友如何配合

先各自复制空白审核表，独立完成同一批 6 道题，不先看对方的标签。然后逐项讨论分歧，把确认后的标签写回唯一的 `review.csv`；原始两份保留作记录。讨论后仍无定论的项填 `uncertain`，不要覆盖成强行一致。`notes` 可记录“初始 HZH=yes / WYS=no；讨论后……”。

同一个 Git 文件不要两人同时直接编辑并互相覆盖；由一人合并最终表。为准确描述过程，请记录哪些题看过教学示例、是否独立标注、如何处理分歧。

## 6. 填完保存，再计算人工指标

关闭或保存表格软件中的文件后，在项目根目录执行：

```bash
uv run python -m memorylab evaluate --run results/hkust-pilot
cat results/hkust-pilot/reviewed_metrics.json
```

这一步只计算本地结果，不消耗 API 额度，也不会覆盖你填好的 `review.csv`。

- `status=reviewed_subset`：已有有效人工标签进入统计；不代表你已经填完所有行。
- `n_insufficient_reviewed` / `n_sufficient_reviewed`：分别是该方法、该条件下被纳入的不足 / 充分上下文数量。
- `unsupported_on_insufficient`：已审核不足上下文中，仍回答且答案无依据的比例；合理拒答也在分母内。
- `false_abstention_on_sufficient`：已审核充分上下文中，错误拒答的比例。
- `citation_support_rate` / `n_cited_reviewed`：明确判断过的非拒答输出中，引用支持答案的比例及分母。
- `null` 表示没有可计算的分母，不是 0。`uncertain` 不进入相应 yes/no 指标。

如果仍是 `awaiting_review`，检查是否导出了正确位置的 CSV、是否填了 `reviewer`、标签是否为 yes/no/uncertain。程序兼容 Excel 导出的 UTF-8 BOM、TRUE/FALSE 以及标签大小写和首尾空格。

完成后告诉我“人工复查填好了”，我可以检查标签一致性、读取真实人工指标并更新报告。当前报告会把人工复查写为待完成；不会用这些练习讲解替代你们的审核结果。这轮的 29 个失败输出也会单独披露，先不要为了填表改模型参数或混入另一轮结果。
