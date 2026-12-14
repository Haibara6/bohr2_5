# result.json 输出契约

`result.json` 是每个案例的最终结构化结果，写到 `/app/output/result.json`。两条硬性要求：

1. 必须包含 `case_id`（取自 `/input/case.json`）。
2. 必须包含任务 `output_contract` 声明的**全部字段**（在 case.json / task.md / resources.yaml 中查找；字段名以任务为准，不得改名或省略）。

任务未声明 output_contract 时，使用下面的标准信封。任务声明了时，标准信封字段与任务字段合并（任务字段优先；标准字段补充证据与状态）。

## 标准信封（建议字段）

```json
{
  "case_id": "从 case.json 读取，缺失则用 task 文件名/输入标识",
  "status": "complete | partial | failed",
  "input": {
    "case_id": "…",
    "task_file": "/input/task.md",
    "files": ["/input/data.csv", "/input/data.db"],
    "data_dictionary": "data_dictionary.json"
  },
  "cleaning": {
    "rules": [{"step": "drop_exact_duplicates", "before": 1030, "after": 1028, "affected": 2, "note": "…"}],
    "missing": {"column": "…", "count": 3, "action": "reported_only"},
    "outliers": {"method": "iqr_1.5", "flagged": 12, "dropped": 0, "note": "…"}
  },
  "results": {
    "descriptive": {"<column>": {"mean": 0, "std": 0, "median": 0, "min": 0, "max": 0, "n": 0, "missing": 0}},
    "statistical_tests": [ {"test": "…", "statistic": 0, "p_value": 0, "effect_size": {}, "assumptions": {}} ],
    "queries": [ {"sql": "SELECT …", "result_preview": "…", "row_count": 0, "status": "ok|failed"} ]
  },
  "figures": [ {"path": "figures/boxplot.png", "type": "box", "title": "…", "source": "results.statistical_tests[0]"} ],
  "report": {"path": "report.md", "rendered": "report.pdf"},
  "evidence": {
    "sources": [ {"file": "/input/data.csv", "used_as": "raw_data"} ],
    "code": ["analysis.py"],
    "cleaning_log": "cleaning_log.json",
    "logs": ["run.log"],
    "checksums": {"data.csv": "sha256:…"}
  },
  "anomalies": [ {"kind": "missing|outlier|failed_query|unexplained|manual_confirm", "detail": "…", "location": "…"} ],
  "uncertainty": [ {"item": "…", "reason": "…", "impact": "…"} ],
  "changes": [ {"when": "…", "what": "…", "why": "…"} ],
  "quality_checks": [ {"check": "report numbers match results", "status": "pass"} ]
}
```

## 字段语义

- `status`：`complete` 全部完成；`partial` 完成部分（在 `limits` 或 `uncertainty` 写清缺什么）；`failed` 无法完成（写真实错误）。
- `results.descriptive`：数值列统一给 mean/std/median/min/max/n/missing；分类列给类别频数。
- `results.statistical_tests`：每个检验按 `references/method-selection.md` 的字段输出。
- `results.queries`：SQLite 查询记录原始 SQL、行数、预览与状态；失败查询也要保留并标 `failed`。
- `evidence`：原始快照、规则表、代码、日志、校验和，使他人可复算。
- `anomalies`：缺失、异常、失败查询、无法解释、人工确认，逐条写，不静默。
- `uncertainty`：每个不确定点写对象、原因、影响范围。
- `changes`：口径/规则的变更记录（版本化）。
- `quality_checks`：自检结果，逐项 pass/fail。

## 与其他产物的一致性

- `report.md` 正文数字必须来自 `results.*`，同源可回算；报告里不得出现无法在 result.json 定位的数字。
- `figures` 的 `source` 指向它依据的统计结果，保证图与数一致。
- 可编辑 Office/幻灯片/图表产物，另存 PDF/PNG 预览并在 `report.rendered` 或 `figures` 中登记。
- 部分结果（partial）必须在 `uncertainty` 或 `limits` 中写清边界。

## 校验（写完后自检）

1. `json.loads` 能解析，无语法错误。
2. 顶层含 `case_id`；`case_id` 非空且与输入一致。
3. 任务 output_contract 的每个字段都存在且非空（除非任务允许缺省）。
4. `figures` 中每个 `path` 都真实存在于 `/app/output`。
5. 所有 `anomalies`/`uncertainty` 都有 `detail`，不写空占位。
