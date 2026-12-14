---
name: scientific-data-analysis
description: 多步骤科研数据分析工作流。当任务要求对表格数据（CSV/Excel/TSV）或 SQLite 数据库执行数据导入、字段对齐、清洗（缺失/异常/重复）、统计检验、可视化、报告生成，并交付可复核的 result.json 与证据时使用。覆盖缺失值、异常值、重复记录、统计假设、图表选择、代码运行、数据库字段等检查点。不用于纯文字问答、文献翻译、写作润色等无需实际读取并运行数据代码的任务。
---

# 多步骤科研数据分析工作流

本 Skill 把「导入 → 清洗 → 分析 → 可视化 → 报告 → 交付」串成一条可复核的流水线。核心目标不是给出一个结论，而是让每一步的输入、规则、结果与证据都可回算、可定位。

## 何时使用 / 何时不使用

**使用**：任务要求读取科研表格或数据库，完成清洗、统计、绘图、查询，并交付结构化结果与报告。
**不使用**：只需要文字回答、翻译、润色、写综述等不涉及真实数据运行的任务。

## 核心原则（每步都遵守）

1. **先读事实，再定方法**：先读 `/input/case.json`、`/input/task.md` 与数据文件本体，不凭文件名或领域标签猜测内容。
2. **禁止静默改动**：每一次删行、填补、转换、改名都必须记录「规则 + 受影响行/列 + 前后行数」。
3. **结果与证据同源**：报告正文中的每个数字、每张图都来自计算结果，能回算，不手写硬编码数值。
4. **不确定就显式标注**：区分实测、计算、文献、估计、假设；缺失、异常、无法解释、查询失败单独列出，不掩盖。
5. **省请求、可恢复**：把「数据字典→清洗→统计→绘图」尽量合并到尽量少的代码执行里，一次跑完一条链；每阶段落盘，失败从断点继续而非从头重跑。

## 输入输出约定

- 输入事实依据：`/input/case.json`（案例标识、材料路径、可能的 output_contract）、`/input/task.md`（任务要求）、`environment/resources.yaml`（提供资源与预装工具）、`/input/` 下的数据文件（CSV/Excel/TSV/SQLite/PDF 等）。PDF 解析以实际 PDF 为准，不使用预提取的答案层。
- 工作目录：`/app/work`（中间产物）。
- 交付目录：`/app/output`（最终结果与可编辑产物）。必须写 `result.json`，包含 `case_id` 与任务 output_contract 的全部字段；可编辑的 Office/幻灯片/图表产物应同时渲染 PDF/PNG 预览。
- 预算：64 次模型请求、900 秒、每次响应 16384 token。**尽早保存诚实的部分交付物，逐步改进**，不要等到最后一次性输出。

## 执行流程（按序；每步先执行，再记录）

### 阶段 0：读输入与契约，建检查清单
1. 读 `case.json` 提取 `case_id`、材料路径、`output_contract`（若有）。同时读 `task.md`、`environment/resources.yaml`，并列出 `/input/` 全部文件，确认每个数据文件的实际格式与内容。
2. **定位 output_contract**：在 `case.json` / `task.md` / `resources.yaml` 及 `/input/`、`environment/` 下的任何文件中查找任务声明的输出字段（可能叫 output_contract / 输出契约 / 交付字段 / required_outputs）。字段名以任务为准，**逐字保留（含大小写）**，不得改名、省略或拼错。
3. 若任务提供了数据字典/字段语义/单位约束，先读它，再与实际数据核对（发现不一致要记录，不静默覆盖）。
4. 建「契约清单」：把任务要求的每个字段、检查点、产物写成清单，完成后逐项勾销。同时写清「口径映射」：每个任务目标 → 读哪张表/哪几列 → 用什么计算口径（如分组、聚合、检验、筛选条件）→ 产出哪个文件/字段，避免「不知道算到哪一列」。若任务未给 output_contract，用本 Skill 的标准 result.json 信封（见 `references/output-contract.md`）。

### 阶段 1：数据导入与字段对齐
1. 逐文件识别格式：CSV 分隔符、编码（先试 utf-8，失败再试 gbk/latin-1 并记录）、表头行、Sheet（Excel）。
2. SQLite：先列全部表，再用 `PRAGMA table_info(<table>)` 读列名、类型、主键；确认目标表与字段后再查询。
3. 为每张表建**数据字典**：列名、类型、单位/语义（来自数据字典或 task）、缺失数、唯一值数、示例值、数值列的 min/max/mean/std。
4. 输出**字段映射**：原始列名 → 规范列名，标注类型混淆、单位/量纲差异、跨表主键对不齐。

### 阶段 2：清洗与异常处理
0. **保存原始快照**：在清洗前把原始数据副本与校验和落到 `/app/work`，保证任何步骤都可回溯到原始值。
按优先级建立规则，并记录每一步对行数与分布的影响：
1. **重复记录**：识别完全重复行，去重并记录删除行数（保留规则写清）。
2. **缺失值**：统计每列缺失数与占比。默认只报告；只有当任务明确要求时才填补或删除，并写明方法（如中位数/均值/前值）与理由。
3. **异常值**：默认用 IQR（1.5×IQR）或 z 分数（|z|>3）**标记**而非删除；是否剔除以任务要求为准，剔除必须记录阈值与受影响行。
4. **类型转换**：数字列含字符串、单位不一致等，先定位再转换，写清转换规则。
5. 每步输出「清洗日志」：规则、受影响行/列、before/after 行数、分布变化。

### 阶段 3：统计分析 / 数据库查询（方法选择 + 前提校验）
0. **以任务为准**：若 task.md 明确指定了方法/字段/口径，遵循任务；下表是任务未指定时的默认。只做任务要求的分析，不做无关的额外分析（除非任务要求探索性分析）。
1. 按「数据形态 × 分析目标」选方法（见下表和 `references/method-selection.md`）。
2. 校验前提：正态性（Shapiro-Wilk）、方差齐性（Levene）、独立性、样本量；记录校验结果。
3. 多重比较用 Bonferroni/Holm/Tukey HSD 校正，记录校正方法。
4. 每个检验报告：统计量、自由度、p 值、效应量、置信区间、前提结果、解释与不确定性。
5. 前提不满足时换非参数方法或明确说明「无法做推断检验，改描述统计」。
6. 若任务要求数据库查询：先用 `db.py` 或 `PRAGMA table_info` 确认表与字段，再执行只读 SQL；记录原始 SQL、行数、预览与状态，失败查询也要保留并标 `failed`。

> 每完成一个阶段就落盘中间产物（数据字典、清洗日志、统计 JSON、图、报告草稿）到 `/app/work`，再进入下一阶段；中途失败也不丢失已完成部分。

### 阶段 4：可视化（图表选型）
1. 按「数据形态 × 结论意图」选图型（见下表）。
2. 一致性要求：坐标轴带单位、聚合层级与底层数据一致、误差表示注明 SD/SE/CI、不截断坐标轴制造视觉误导、图与报告数字同源。
3. 每个案例至少产出任务要求的关键图，保存 PNG/PDF 与可编辑源（如 .py 或矢量图）。

### 阶段 5：报告与 result.json 装配
1. 生成 `report.md`（模板见 `assets/report-template.md`），正文数字、表格、图全部由计算结果回填，同源可回算。
2. 可编辑产物（如 .docx/.pptx）同时渲染 PDF/PNG 预览。
3. 写 `result.json`：`case_id` + 任务 output_contract 的全部字段 + 本 Skill 标准信封（status/sources/uncertainty/changes/quality_checks）。字段名冲突时以任务为准，标准信封字段并入 `evidence` 或改名，不覆盖任务字段。

### 阶段 6：自检
1. result.json 是合法 JSON，含 `case_id` 与契约清单全部字段。
2. 报告中的每个数字都能在结果中找到对应来源。
3. 任务要求的每个产物文件都存在。
4. 所有异常、缺失、失败已写入 anomalies/uncertainty。
5. status 诚实标注：complete（全部完成）/ partial（完成部分，写明限制）/ failed（写明失败原因）。

## 统计方法选择（速查；详见 references/method-selection.md）

| 分析目标 | 数据结构 | 方法 | 前提校验 | 多重比较 |
|---|---|---|---|---|
| 两组差异 | 连续、独立、正态+等方差 | 独立样本 t 检验 | Shapiro + Levene | — |
| 两组差异 | 连续、非正态 | Mann-Whitney U | — | — |
| 两组配对 | 连续、配对 | 配对 t / Wilcoxon signed-rank | 正态性 | — |
| ≥3 组差异 | 连续、正态+等方差 | 单因素 ANOVA | Shapiro + Levene | Tukey HSD / Holm |
| ≥3 组差异 | 非正态/异方差 | Kruskal-Wallis | — | Dunn + Holm |
| 分类关联 | 两个分类变量 | 卡方 / Fisher 精确 | 期望频数≥5 | — |
| 相关 | 两连续变量 | Pearson（线性+正态）/ Spearman（秩） | 线性+正态 | 说明多重检验 |
| 预测连续 | 回归 | 多重线性回归 | 线性、残差正态、同方差、VIF<5 | — |
| 预测类别 | 分类 | 逻辑回归 / kNN / LDA | 类别平衡、交叉验证 | — |
| 降维 | 多连续变量 | PCA（先标准化） | 相关性（Bartlett/KMO） | — |

## 图表选择（速查）

| 数据形态 | 意图 | 图型 | 一致性要求 |
|---|---|---|---|
| 单连续变量 | 分布 | 直方图 / 密度 | 标注 bin 宽或带宽 |
| 分类 × 连续 | 组间比较 | 箱线图(+抖动散点) / violin | 显示中位数/四分位与样本量 |
| 两连续变量 | 关系 | 散点图(+趋势线) | 轴带单位 |
| 多连续变量 | 相关结构 | 相关矩阵热图 | 标注 r 与 p、色标 |
| 多连续变量 | 降维结构 | PCA 前两主成分散点 | 标注解释方差比 |
| 分类 × 分类 | 频数 | 分组/堆叠柱状图 | 标注频数与总数 |
| 时间/顺序 | 趋势 | 折线图 | 连续轴、误差带注明含义 |

## 异常处理（速查；详见 references/failure-handling.md）

| 情况 | 处置 |
|---|---|
| 空表 / 0 行 | 报告「无数据」，status=failed/partial，禁止除零 |
| 列缺失 / 列名不一致 | 报错定位 + 字段映射，不静默改名 |
| 类型不符（数字列含字符串） | 定位并记录，转换或排除，写清规则 |
| 常量列（方差 0） | 跳过相关检验，记录「无法检验」 |
| 编码错误 | 依次尝试 utf-8 → gbk → latin-1，记录所用编码 |
| 数据库连接失败 / 权限不足 | 报告真实错误，重连一次后仍失败则 status=partial |
| 样本量不足（组内 n<3） | 不做推断检验，改描述统计并说明 |
| 结果与任务不一致 | 写入 uncertainty，标记人工确认项 |

## 诚实与边界

- 区分「实测 / 计算 / 文献 / 估计 / 假设」，不编造数据或运行结果。
- 不伪造软件状态、benchmark 分数或运行日志；只写真实发生的事。
- 部分结果必须写清其限制，不把局部当整体。

## 脚本使用（可复用工具，可选加速器）

脚本是确定性参考实现，用于减少手写代码的出错率；Agent 可直接运行，也可按其规则自行实现。所有脚本接受显式输入/输出路径，失败返回非零退出码并打印原因。

- **路径**：脚本在本 SKILL.md 同目录的 `scripts/` 下（评估环境为 `/skills/weekly-skill/scripts/`）。先确认该路径存在；或将其复制到 `/app/work` 再运行，避免相对路径歧义。
- `python <skill_dir>/scripts/describe.py --input <file|db> [--table NAME] [--out DIR]`：自动识别 CSV 编码/分隔符或读取 SQLite 表，产出数据字典（data_dictionary.json/.md）+ 缺失/重复/异常报告。
- `python <skill_dir>/scripts/stats.py <method> ...`：统一格式的统计检验（含前提校验与效应量），输出 JSON；支持 ttest/mannwhitney/anova/kruskal/chi2/correlation/regression。
- `python <skill_dir>/scripts/db.py --db <file> [--table NAME] [--query SQL]`：SQLite 安全探查（列清单、行数、抽样）与只读查询。

运行前确认 pandas/numpy/scipy/matplotlib 可用；缺失时报 `ModuleNotFoundError`，按 `environment/resources.yaml` 或 `pip install` 补齐并记录版本。

## 最小示例（示意，非正式案例结果）

输入 `case.json` 假设含 `{"case_id":"demo-01"}`；`/input/iris.csv` 有 4 个连续特征列 + 1 个分类列。任务要求：比较三个物种在 4 个特征上的差异并出图。

```
python <skill_dir>/scripts/describe.py --input /input/iris.csv --out /app/work/demo-01
python <skill_dir>/scripts/stats.py anova --input /input/iris.csv --group species --value petal_length --out /app/work/demo-01/anova.json
# 按 SKILL 规则绘图 → /app/output/demo-01/boxplot_petal_length.png
# 按 assets/report-template.md 生成报告，回填 anova.json 的数字
# 装配 result.json（含 case_id=demo-01、status、results、figures、evidence、uncertainty）
```

示例输出 `result.json`（示意）：

```json
{
  "case_id": "demo-01",
  "status": "complete",
  "results": {"anova_petal_length": {"statistic": 1180.2, "p": 1.6e-100, "method": "one-way ANOVA"}},
  "figures": [{"path": "boxplot_petal_length.png", "type": "box"}],
  "evidence": {"data_dictionary": "data_dictionary.json", "code": "analysis.py", "cleaning_log": "cleaning_log.json"},
  "uncertainty": [],
  "changes": []
}
```

> 上述数值仅为示意，标记为示例；正式案例以 `/input/` 实际数据为准，不得复用此数值。

## 自检清单（交付前逐项确认）

- [ ] 已读 case.json / task.md / resources.yaml / 实际数据文件
- [ ] 数据字典与字段映射已产出
- [ ] 清洗规则 + 前后行数 + 异常已记录
- [ ] 统计方法选择与前提校验已记录
- [ ] 图表与底层数据一致、轴带单位
- [ ] result.json 合法、含 case_id 与全部契约字段
- [ ] 报告数字与结果同源、可回算
- [ ] 异常/缺失/失败已写入，status 诚实
