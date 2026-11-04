# 从第一道题开始理解这个项目

本文读取 `results/pilot` 中原先直连 DeepSeek 的历史结果。当前新实验默认使用学校 API；配置与运行新实验的方法见 [HKUST_API.md](HKUST_API.md)。

## 1. 先看一条真实运行记录

在项目根目录运行：

```bash
uv run python -m memorylab inspect --run results/pilot --index 0 --condition normal
```

你会依次看到：问题、用于评价的标准答案、模型实际收到的五个记忆块、baseline 的输出、证据检查的结论，以及你们方法的输出。这个命令只读已有文件，不会调用 API。

先自己回答：这些记忆能不能回答问题？答案应该是什么？再看两个模型输出。标准答案在屏幕上显示是为了你检查，正常问答时并没有传给模型。

把最后的 `normal` 改成 `evidence_removed` 再跑一次。比较模型到底失去了什么信息，而不只是看它有没有说不知道。换成 `noisy` 则能看到新增干扰和顺序变化。

## 2. “长期记忆”在这里是什么

`data.py` 的 `chunks()` 把长聊天切成每两轮一块。每块保留日期、人物和原始 ID，例如 `D1:3`。它就是系统可检索的外部记忆。当前版本并不训练模型记住用户，也没有做跨用户混合记忆或自主记忆更新。

日期不能丢：如果聊天说“昨天”，还需要知道这次聊天是哪一天。

## 3. 检索为什么还会出错

`retrieval.py` 使用 MiniLM 把问题和记忆变成向量，通过相似度找 top-5。相似只代表文字语义接近，不保证存在答案。题目问比赛名称，记忆说喜欢打网球，也可能很相似。

先看 `annotated_evidence_recall`。如果检索漏掉必要信息，后面的模型再聪明也未必能答好。这个指标帮你区分“没找对资料”和“资料在但没用好”，但不能直接证明上下文充分。

## 4. 你们的方法究竟增加了什么

打开 `prompts.py`，阅读 `ANSWER` 和 `CHECK`。前者用于直接回答，也用于你们方法的最后回答；后者额外要求检查信息能否覆盖问题所有部分。

`experiment.py` 的 `run_one()` 实现流程：

1. baseline 直接使用 `ANSWER`。
2. evidence-aware 先使用 `CHECK`，输出 `sufficient`、`evidence_ids`、简短原因。
3. 若证据不足，直接保存拒答。
4. 若证据充分，把证据判断加入同一份原始上下文，再使用 `ANSWER`。

检查器不一定正确。它可能过度拒答，也可能误把相关信息当成充分证据。因此需要对照实验，而不能靠几个漂亮例子证明有效。

## 5. 应该怎么读结果

打开 `results/pilot/summary.csv` 或 `comparison.png`。

- `coverage` 高：愿意回答很多问题，不表示答案都好。
- `em_all` / `custom_token_f1_all` 高：更多题的答案接近标准答案；拒答也被计入。
- 证据移除时拒答更多：只能说该条件下更保守，暂不能说幻觉已减少多少。
- 证据充分却拒答：损失了正常服务能力，需要人工充分性标签才能准确衡量。

这次 F1 是项目自定义的词级重叠分数。它可能因为日期格式、别名和同义表述而低估正确答案，也不能验证引用是否支持答案。报告必须写清定义，不能与使用其他评分器的排行榜直接比较。

## 6. 你和队友最值得先做的事情

**本轮学校 API 的完整填写步骤、6 道题清单、真实案例和统计命令，见 [人工复查教程](MANUAL_REVIEW_ZH.md)。请填写 `results/hkust-pilot/review.csv`。** 下列为原则概览。

先从 `review.csv` 选 6 道问题，对每道题的三个条件、两种方法都检查，避免只挑成功案例。建议两人先独立读同一批上下文，再讨论分歧。

- `context_sufficient`：仅凭提供的记忆，能否回答完整问题？
- `answer_supported`：实际答案中的事实是否得到上下文支持？
- `citations_support_answer`：模型引用的那些具体记录是否足以支持答案？
- 不确定填 `uncertain`，不要强行给 yes/no。
- 同题同条件两种方法的 `context_sufficient` 应一致，因为原始输入记忆相同。
- 填 `reviewer` 和简短依据。拒答案例无需标注答案支持性。

然后重新执行 `evaluate`，查看 `reviewed_metrics.json` 中各项人工审核指标及样本数。这些指标只代表已审核子集。

## 7. 下一轮实验怎么做

不要先修改检索、模型和提示词再一起比较。每次只改一个因素，使用新目录。

```bash
# 示例：扩大到 100 道试验题，改变 k=10；准备不付费
uv run python -m memorylab prepare --split eval --limit 100 --top-k 10 --out data/processed/k10.json

# 使用新的实验目录；该命令产生 API 用量
uv run python -m memorylab run --manifest data/processed/k10.json --out results/k10
uv run python -m memorylab evaluate --run results/k10
```

正式后续评估需重新规划尚未查看的题目或对话，避免用已看过的 pilot 反复选提示词。上述命令只是运行方式示范，不会自动创建新的盲测集。

里程碑讨论时，你应能解释：我们控制了哪些变量、为什么 baseline 也允许拒答、为什么低覆盖率可能制造假象，以及为什么“缺少 gold evidence ID”不能直接作为无依据回答的真值。
