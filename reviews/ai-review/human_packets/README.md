# 历史盲审模板

当前使用 [确认版](aligned/reviewer_A_confirmed.xlsx)。下文为原始空白表的设计说明。

A、B 各自只看自己的两张表，先填 `reviewer_*_contexts.csv`，后填 `reviewer_*_answers.csv`。输出的方法名被隐藏；不要先打开上级目录的 AI 标签或映射，以减少提示影响。表里可见参考答案，但参考答案与上下文可能不一致。

标签使用 `yes`、`no`、`uncertain`：

- `context_sufficient`：实际记忆是否足以回答完整问题；不只看有无 gold evidence ID。
- `answer_supported`：全部事实作为对所问人物/事件/时间的回答，是否有依据。陈述真实但答错事件，要在 notes 区分。
- `citations_support_answer`：被引用的那些记录是否支持答案；合法 ID 不等于足够证据。
- `answers_requested_question`：是否回答了所问内容，而不只是讲到相关话题。

拒答行的三个答案标签留空。日期仅能确定大致范围时，不要把范围强行当成精确日期；计划出售不等于已经出售；不同时间提到的车不一定是不同的车。必要时标 uncertain 并写明缺口。

填写真实 reviewer 姓名和可核查依据，保留 A/B 原始表后再讨论和裁决。不得用 AI 的 reviewer 名称冒充组员。最终人工统计应单独导入并明确人工版本，不覆盖或伪造初始记录。
