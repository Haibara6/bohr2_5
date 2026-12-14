# 统计方法选择与前提校验（详细）

本文是 SKILL.md 阶段 3 的展开。原则：先看「变量类型 + 组数/配对 + 分布」，再选方法；选完先校验前提，前提不满足就换非参数方法或退回描述统计。任何检验都记录：统计量、自由度、p 值、效应量、置信区间、前提校验结果、解释与不确定性。

## 变量与数据形态判定

- 连续变量：数值型、可比较大小与差值（如长度、浓度、强度）。
- 分类变量：有限类别（如物种、处理组）；二分类或多分类。
- 计数/频数：非负整数计数。
- 配对/独立：同一对象前后测、或按对匹配 → 配对；否则独立。
- 分布检查：每组样本量 n<50 用 Shapiro-Wilk，n≥50 结合 Q-Q 图与偏度峰度判断；Levene 检验方差齐性（对非正态用 Brown-Forsythe）。

## 检验选择表（含前提与效应量）

| 目标 | 条件 | 首选 | 前提不满足时 | 效应量 |
|---|---|---|---|---|
| 单样本均值 vs 常数 | 连续，近似正态 | 单样本 t 检验 | Wilcoxon signed-rank | Cohen d / r |
| 两独立组均值差 | 连续，正态+等方差 | 独立样本 t 检验 | Welch t（仅异方差）→ Mann-Whitney U（非正态） | Cohen d |
| 两配对组差 | 连续，差值近似正态 | 配对 t 检验 | Wilcoxon signed-rank | Cohen d |
| ≥3 独立组均值差 | 连续，正态+等方差 | 单因素 ANOVA | Welch ANOVA（异方差）→ Kruskal-Wallis（非正态） | η² |
| ≥3 组事后两两比较 | ANOVA 显著后 | Tukey HSD | Dunn + Holm（非参数后） | 组间差值 + CI |
| 两分类变量关联 | 频数表，期望频数≥5 占多数 | 卡方检验 | Fisher 精确检验（小样本/低期望） | Cramér V / OR |
| 两连续变量相关 | 线性+双变量正态 | Pearson r | Spearman ρ（单调/非正态） | r / ρ |
| 多连续相关矩阵 | 多连续变量 | Pearson 相关矩阵（热图） | Spearman 矩阵 | r，标注多重检验 |
| 连续因变量预测 | 线性、残差正态、同方差、无强共线 | 多重线性回归 | 稳健回归 / 变量变换 | R²、回归系数+CI |
| 二分类因变量预测 | 类别相对平衡 | 逻辑回归 | 正则化逻辑回归 | OR、AUC |
| 多类别预测 | 类别相对平衡 | kNN / LDA | 交叉验证选模型 | 准确率、混淆矩阵 |
| 降维 | 多连续变量，先标准化 | PCA | 保留可解释主成分 | 各主成分解释方差比 |

## 前提校验的具体做法

1. **正态性**：每组的 Shapiro-Wilk（scipy.stats.shapiro）；n 大时辅以 Q-Q 图。显著偏离 → 非参数。
2. **方差齐性**：Levene（scipy.stats.levene，center='median' 更稳健）；不齐 → Welch 校正或非参数。
3. **独立性**：检查数据是否有配对/重复测量/嵌套结构；说明来源，不硬做独立假设。
4. **样本量**：组内 n<3 不做推断检验，退回描述统计（中位数、IQR、样本量）并说明理由。
5. **多重比较**：≥3 组的成对比较必须校正；优先 Holm（功效与假阳性平衡），事后两两用 Tukey HSD；报告校正方法与校正后 p。
6. **回归前提**：残差 Q-Q 图（正态）、残差 vs 拟合值散点（同方差）、VIF<5（无共线）、Durbin-Watson（自相关，时间序列才需）。

## 结果报告字段（每个检验统一输出）

```json
{
  "test": "one_way_anova",
  "variables": {"group": "species", "value": "petal_length"},
  "assumptions": {"normality": {"method": "shapiro", "per_group_p": [0.9, 0.8, 0.85]}, "homogeneity": {"method": "levene", "p": 0.42}},
  "statistic": 1180.16,
  "degrees_of_freedom": [2, 147],
  "p_value": 1.62e-100,
  "effect_size": {"name": "eta_squared", "value": 0.941},
  "posthoc": {"method": "tukey_hsd", "pairs": [{"a": "setosa", "b": "versicolor", "diff": -2.79, "p_adj": 0.001}]},
  "interpretation": "三组在 petal_length 上存在显著差异（ANOVA, p<0.001, η²=0.94）",
  "uncertainty": "样本量每组 50，正态性满足；结论限于该样本与变量"
}
```

## 常见易错点

- 用 t 检验直接比较 ≥3 组且不做校正 → 假阳性膨胀。
- 对非正态小样本用 t 检验 → 用 Mann-Whitney/Kruskal-Wallis。
- 相关矩阵不标注多重检验、不区分 Pearson/Spearman。
- PCA 不做标准化 → 量纲大的变量主导主成分。
- 回归不看残差诊断就下结论。
- 把 p 值当效应量、只报 p 不报效应量与置信区间。
