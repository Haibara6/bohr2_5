# 分析报告模板（组会可用）

> 使用说明：本模板是结构骨架。所有 `{...}` 占位由计算脚本结果回填，禁止手写硬编码数字；每个数字都要能在 `result.json` 的 `results`/`cleaning` 中找到来源。示意数值仅为示例。

# {案例标题}

**case_id**: `{case_id}`　**状态**: `{status}`　**日期**: `{date}`

## 1. 数据与字段

- 数据来源与文件：`{files}`
- 数据字典摘要：

| 列名 | 类型 | 单位/语义 | 缺失数 | 样本数 |
|---|---|---|---|---|
| {col} | {dtype} | {unit} | {missing} | {n} |

## 2. 清洗与异常

- 规则与行数变化：`{cleaning.rules}`
- 缺失处理：`{cleaning.missing}`
- 异常值：`{cleaning.outliers}`

## 3. 统计结果

- 描述统计：`{results.descriptive}`
- 检验结果：

| 检验 | 统计量 | p 值 | 效应量 | 前提 |
|---|---|---|---|---|
| {test} | {statistic} | {p} | {effect} | {assumptions} |

- 方法选择与前提依据：`{从 references/method-selection.md 引用对应行}`

## 4. 图表

- `{figure.path}`：`{figure.title}`（依据 `{figure.source}`）

## 5. 结论

- `{结论，只由 results 支持}`
- 不确定性：`{uncertainty}`
- 异常与未解释项：`{anomalies}`

## 6. 复现说明

- 代码：`{evidence.code}`
- 日志与校验：`{evidence.logs}`, `{evidence.checksums}`
- 口径变更：`{changes}`
