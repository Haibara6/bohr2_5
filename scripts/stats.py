#!/usr/bin/env python3
"""统一格式的统计检验工具(含前提校验与效应量)。

用法示例:
  python stats.py ttest --input data.csv --group species --value petal_length
  python stats.py anova --input data.csv --group species --value petal_length
  python stats.py kruskal --input data.csv --group species --value petal_length
  python stats.py mannwhitney --input data.csv --group sex --value height
  python stats.py chi2 --input data.csv --x var1 --y var2
  python stats.py correlation --input data.csv --x colA --y colB
  python stats.py regression --input data.csv --y target --x f1,f2,f3
  python stats.py pca --input data.csv --n-components 2

通用参数: --input 文件(CSV/TSV/Excel/SQLite)  --table(SQLite 表名)
          --group 分组列  --value 数值列  --x/--y 列名  --out 输出目录(默认 stdout)

每个检验输出 JSON: test, variables, assumptions, statistic, p_value, effect_size,
interpretation, uncertainty。退出码: 0 成功, 非 0 失败。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

try:
    import numpy as np
    import pandas as pd
    import scipy.stats as st
except ModuleNotFoundError as e:
    sys.stderr.write(f"缺少依赖: {e}. 请先安装 numpy/pandas/scipy 并记录版本。\n")
    sys.exit(2)


def load_frame(path: str, table: str | None = None) -> pd.DataFrame:
    lower = path.lower()
    if lower.endswith((".db", ".sqlite", ".sqlite3")):
        import sqlite3
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()]
            if table is None:
                table = tables[0]
            return pd.read_sql_query(f'SELECT * FROM "{table}"', con)
        finally:
            con.close()
    if lower.endswith((".xlsx", ".xls")):
        return pd.read_excel(path)
    for enc in ("utf-8-sig", "utf-8", "gbk", "latin-1"):
        try:
            return pd.read_csv(path, sep=None, engine="python", encoding=enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise ValueError(f"无法读取: {path}")


def _num(s: pd.Series) -> pd.Series:
    if not pd.api.types.is_numeric_dtype(s):
        s = pd.to_numeric(s, errors="coerce")
    return s.dropna()


def _assumption_note(df: pd.DataFrame, group: str, value: str) -> dict:
    notes: dict = {"normality": {"method": "shapiro", "per_group_p": []},
                   "homogeneity": {"method": "levene", "p": None}}
    for _, g in df.groupby(group):
        x = _num(g[value])
        if len(x) >= 3:
            notes["normality"]["per_group_p"].append(round(float(st.shapiro(x).pvalue), 4))
        else:
            notes["normality"]["per_group_p"].append(None)
    groups = [ _num(g[value]) for _, g in df.groupby(group) ]
    groups = [g for g in groups if len(g) >= 2]
    if len(groups) >= 2:
        try:
            notes["homogeneity"]["p"] = round(float(st.levene(*groups, center="median").pvalue), 4)
        except Exception:
            notes["homogeneity"]["p"] = None
    return notes


def _cohens_d(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    na, nb = len(a), len(b)
    sp = np.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    return float((a.mean() - b.mean()) / sp) if sp > 0 else float("nan")


def _eta_sq(stat, df_between, df_within) -> float:
    return float(stat * df_between / (stat * df_between + df_within))


def run_two_group(df, group, value, method):
    cats = sorted(df[group].dropna().unique().tolist())
    if len(cats) != 2:
        raise ValueError(f"{method} 需要恰好两个分组, 实际: {cats}")
    a = _num(df[df[group] == cats[0]][value])
    b = _num(df[df[group] == cats[1]][value])
    assumptions = _assumption_note(df, group, value)
    if method == "ttest":
        r = st.ttest_ind(a, b, equal_var=True)
        out = {"test": "independent_ttest", "statistic": float(r.statistic),
               "p_value": float(r.pvalue), "effect_size": {"name": "cohens_d", "value": _cohens_d(a, b)}}
    elif method == "welch":
        r = st.ttest_ind(a, b, equal_var=False)
        out = {"test": "welch_ttest", "statistic": float(r.statistic),
               "p_value": float(r.pvalue), "effect_size": {"name": "cohens_d", "value": _cohens_d(a, b)}}
    else:  # mannwhitney
        r = st.mannwhitneyu(a, b, alternative="two-sided")
        out = {"test": "mannwhitney_u", "statistic": float(r.statistic),
               "p_value": float(r.pvalue), "effect_size": {"name": "rank_biserial",
               "value": float(1 - 2 * r.statistic / (len(a) * len(b)))}}
    out.update({"variables": {"group": group, "value": value}, "groups": cats,
                "n_per_group": [int(len(a)), int(len(b))], "assumptions": assumptions})
    return out


def run_anova_like(df, group, value, method):
    cats = sorted(df[group].dropna().unique().tolist())
    if len(cats) < 3:
        raise ValueError(f"{method} 需要至少三个分组, 实际 {len(cats)}: {cats}")
    groups = [_num(df[df[group] == c][value]) for c in cats]
    assumptions = _assumption_note(df, group, value)
    if method == "anova":
        r = st.f_oneway(*groups)
        n = sum(len(g) for g in groups)
        out = {"test": "one_way_anova", "statistic": float(r.statistic),
               "p_value": float(r.pvalue),
               "effect_size": {"name": "eta_squared", "value": _eta_sq(r.statistic, len(cats) - 1, n - len(cats))}}
    else:
        r = st.kruskal(*groups)
        out = {"test": "kruskal_wallis", "statistic": float(r.statistic),
               "p_value": float(r.pvalue), "effect_size": {"name": "eta_squared_rank",
               "value": float((r.statistic - (len(cats) - 1)) / (sum(len(g) for g in groups) - 1))}}
    out.update({"variables": {"group": group, "value": value}, "groups": cats,
                "n_per_group": [int(len(g)) for g in groups], "assumptions": assumptions})
    return out


def run_chi2(df, x, y):
    tbl = pd.crosstab(df[x], df[y])
    chi2, p, dof, expected = st.chi2_contingency(tbl)
    exp_min = float(expected.min())
    out = {"test": "chi_square", "statistic": float(chi2),
           "p_value": float(p), "degrees_of_freedom": int(dof),
           "effect_size": {"name": "cramers_v",
                           "value": float(np.sqrt(chi2 / (tbl.values.sum() * (min(tbl.shape) - 1))))},
           "assumptions": {"expected_frequency_min": exp_min, "ok_if_expected_ge_5": exp_min >= 5},
           "variables": {"x": x, "y": y}, "table": tbl.to_dict()}
    return out


def _stat_of(res, idx=0):
    """兼容 scipy 新旧版本的结果对象(具名属性或元组)。"""
    if hasattr(res, "statistic"):
        return getattr(res, "statistic")
    if isinstance(res, (tuple, list)):
        return res[idx]
    return None


def _pval_of(res, idx=1):
    if hasattr(res, "pvalue"):
        return getattr(res, "pvalue")
    if isinstance(res, (tuple, list)):
        return res[idx]
    return None


def run_correlation(df, x, y):
    a, b = _num(df[x]), _num(df[y])
    m = pd.DataFrame({x: a, y: b}).dropna()
    a, b = m[x], m[y]
    r = st.pearsonr(a, b)
    rho = st.spearmanr(a, b)
    out = {"test": "correlation", "n": int(len(a)),
           "pearson": {"r": float(_stat_of(r)), "p_value": float(_pval_of(r))},
           "spearman": {"rho": float(_stat_of(rho)), "p_value": float(_pval_of(rho))},
           "assumptions": {"linear_and_normal_advised_for_pearson": True},
           "variables": {"x": x, "y": y}}
    return out


def run_regression(df, y, x_cols):
    cols = [c for c in (x_cols or []) if c in df.columns]
    if not cols:
        cols = [c for c in df.columns if c != y and pd.api.types.is_numeric_dtype(df[c])]
    m = df[[y] + cols].apply(pd.to_numeric, errors="coerce").dropna()
    X, yy = m[cols].values, m[y].values
    n, k = X.shape
    Xc = np.column_stack([np.ones(n), X])
    beta, *_ = np.linalg.lstsq(Xc, yy, rcond=None)
    resid = yy - Xc @ beta
    sse = float((resid ** 2).sum())
    sst = float(((yy - yy.mean()) ** 2).sum())
    r2 = 1 - sse / sst if sst > 0 else float("nan")
    adj_r2 = 1 - (1 - r2) * (n - 1) / (n - k - 1) if n > k + 1 else float("nan")
    sh = st.shapiro(resid) if len(resid) >= 3 else None
    vif = {}
    try:
        import statsmodels.api as sm
        from statsmodels.stats.outliers_influence import variance_inflation_factor as vif_fn
        Xsm = sm.add_constant(pd.DataFrame(X, columns=cols))
        vif = {c: round(float(vif_fn(Xsm.values, i + 1)), 2) for i, c in enumerate(cols)}
    except Exception:
        vif = {"note": "statsmodels 不可用, 未计算 VIF"}
    out = {"test": "multiple_linear_regression", "n": n, "features": cols,
           "r_squared": r2, "adj_r_squared": adj_r2,
           "coefficients": {c: float(beta[i + 1]) for i, c in enumerate(cols)},
           "intercept": float(beta[0]),
           "assumptions": {"residual_shapiro_p": (round(float(sh.pvalue), 4) if sh else None),
                           "vif": vif},
           "variables": {"target": y, "features": cols}}
    return out


def run_pca(df, n_components):
    cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    X = df[cols].apply(pd.to_numeric, errors="coerce").dropna()
    Xs = (X - X.mean()) / X.std(ddof=0)
    try:
        from sklearn.decomposition import PCA
        pca = PCA(n_components=min(n_components, len(cols)))
        scores = pca.fit_transform(Xs.values)
        out = {"test": "pca", "n_samples": len(Xs), "features": cols,
               "explained_variance_ratio": [float(v) for v in pca.explained_variance_ratio_],
               "cumulative_variance": [float(v) for v in np.cumsum(pca.explained_variance_ratio_)],
               "loadings": {c: [float(v) for v in pca.components_[:, i].tolist()] for i, c in enumerate(cols)},
               "scores_shape": list(scores.shape)}
    except ModuleNotFoundError:
        cov = np.cov(Xs.values, rowvar=False)
        ev, evec = np.linalg.eigh(cov)
        idx = np.argsort(ev)[::-1][:n_components]
        out = {"test": "pca", "n_samples": len(Xs), "features": cols,
               "explained_variance_ratio": [float(ev[i] / ev.sum()) for i in idx],
               "loadings": "numpy_eigh (scikit-learn 不可用)", "scores_shape": None}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("method", choices=["ttest", "welch", "mannwhitney", "anova",
                                       "kruskal", "chi2", "correlation", "regression", "pca"])
    ap.add_argument("--input", required=True)
    ap.add_argument("--table", default=None)
    ap.add_argument("--group")
    ap.add_argument("--value")
    ap.add_argument("--x")
    ap.add_argument("--y")
    ap.add_argument("--n-components", type=int, default=2)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    df = load_frame(args.input, args.table)

    if args.method in ("ttest", "welch", "mannwhitney"):
        out = run_two_group(df, args.group, args.value, args.method)
    elif args.method in ("anova", "kruskal"):
        out = run_anova_like(df, args.group, args.value, args.method)
    elif args.method == "chi2":
        out = run_chi2(df, args.x, args.y)
    elif args.method == "correlation":
        out = run_correlation(df, args.x, args.y)
    elif args.method == "regression":
        out = run_regression(df, args.y, [c.strip() for c in (args.x or "").split(",") if c.strip()])
    else:
        out = run_pca(df, args.n_components)

    out["uncertainty"] = "前提未满足或样本量不足时结论效力下降; 见 assumptions。"
    text = json.dumps(out, ensure_ascii=False, indent=2, default=str)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        fname = f"{args.method}.json"
        with open(os.path.join(args.out, fname), "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(json.dumps({"status": "ok", "out": os.path.join(args.out, fname)}, ensure_ascii=False))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
