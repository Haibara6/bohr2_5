#!/usr/bin/env python3
"""数据字典与质量报告生成器。

用法:
  python describe.py --input DATA.csv [--table NAME] [--out DIR]
  python describe.py --input DATA.db  --table NAME [--out DIR]

行为:
  - CSV/TSV/Excel: 自动探测编码(utf-8/gbk/latin-1)与分隔符, 读取为 DataFrame。
  - SQLite: 列全部表; --table 指定目标表后读取。
  - 输出 data_dictionary.json / data_dictionary.md / quality_report.json 到 --out。

退出码: 0 成功; 非 0 失败(打印原因, 不吞异常)。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

try:
    import pandas as pd
    import numpy as np
except ModuleNotFoundError as e:  # pragma: no cover
    sys.stderr.write(f"缺少依赖: {e}. 请先安装 pandas/numpy 并记录版本。\n")
    sys.exit(2)


def _read_csv_like(path: str) -> pd.DataFrame:
    """按编码候选读取并用 csv.Sniffer 探测分隔符(失败回退逗号)。"""
    from io import StringIO

    for enc in ("utf-8-sig", "utf-8", "gbk", "latin-1"):
        try:
            with open(path, "r", encoding=enc, newline="") as fh:
                text = fh.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;|")
            sep = dialect.delimiter
        except csv.Error:
            sep = ","
        df = pd.read_csv(StringIO(text), sep=sep)
        df.attrs["_encoding"] = enc
        df.attrs["_delimiter"] = repr(sep)
        return df
    raise ValueError(f"无法以 utf-8/gbk/latin-1 解码: {path}")


def _read_input(path: str, table: str | None) -> tuple[pd.DataFrame, dict]:
    meta: dict = {"path": path, "kind": None, "tables": []}
    lower = path.lower()
    if lower.endswith((".db", ".sqlite", ".sqlite3")):
        import sqlite3

        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()]
            meta["kind"] = "sqlite"
            meta["tables"] = tables
            if not tables:
                raise ValueError(f"数据库无用户表: {path}")
            if table is None:
                table = tables[0]
                meta["chosen_table"] = {"auto": True, "table": table}
            if table not in tables:
                raise ValueError(f"表不存在: {table}. 可用表: {tables}")
            df = pd.read_sql_query(f'SELECT * FROM "{table}"', con)
            meta["table"] = table
            meta["row_count"] = int(len(df))
        finally:
            con.close()
    elif lower.endswith((".xlsx", ".xls")):
        df = pd.read_excel(path)
        meta["kind"] = "excel"
    else:
        df = _read_csv_like(path)
        meta["kind"] = "csv"
        meta["encoding"] = df.attrs.get("_encoding")
        meta["delimiter"] = df.attrs.get("_delimiter")
    meta["row_count"] = int(len(df))
    meta["column_count"] = int(len(df.columns))
    return df, meta


def _col_stats(s: "pd.Series") -> dict:
    info: dict = {"dtype": str(s.dtype), "missing": int(s.isna().sum()),
                  "unique": int(s.nunique(dropna=True)), "samples": []}
    info["samples"] = [str(v) for v in s.dropna().head(5).tolist()]
    if pd.api.types.is_numeric_dtype(s):
        info.update({
            "min": float(s.min()) if not s.isna().all() else None,
            "max": float(s.max()) if not s.isna().all() else None,
            "mean": float(s.mean()) if not s.isna().all() else None,
            "std": float(s.std()) if not s.isna().all() else None,
            "median": float(s.median()) if not s.isna().all() else None,
        })
    return info


def _outlier_flags(df: pd.DataFrame) -> list[dict]:
    flags: list[dict] = []
    for col in df.columns:
        s = df[col]
        if not pd.api.types.is_numeric_dtype(s) or s.nunique(dropna=True) <= 2:
            continue
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        n = int(((s < lo) | (s > hi)).sum())
        if n:
            flags.append({"column": str(col), "method": "iqr_1.5",
                          "lower": float(lo), "upper": float(hi), "flagged": n})
    return flags


def main() -> int:
    ap = argparse.ArgumentParser(description="数据字典与质量报告")
    ap.add_argument("--input", required=True)
    ap.add_argument("--table", default=None)
    ap.add_argument("--out", default=".")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    df, meta = _read_input(args.input, args.table)

    columns = {str(c): _col_stats(df[c]) for c in df.columns}
    duplicates = int(df.duplicated().sum())
    outliers = _outlier_flags(df)

    dictionary = {
        "meta": meta,
        "columns": columns,
        "duplicates": duplicates,
        "outliers": outliers,
    }

    # JSON
    with open(os.path.join(args.out, "data_dictionary.json"), "w", encoding="utf-8") as fh:
        json.dump(dictionary, fh, ensure_ascii=False, indent=2)

    # Markdown
    lines = [f"# 数据字典: {os.path.basename(args.input)}", "",
             f"- 行数: {meta.get('row_count')}　列数: {meta.get('column_count')}",
             f"- 类型: {meta.get('kind')}　编码: {meta.get('encoding', '-')}　分隔符: {meta.get('delimiter', '-')}",
             f"- 重复行: {duplicates}", "",
             "| 列名 | 类型 | 缺失 | 唯一值 | min | max | mean | std | 示例 |", "|---|---|---|---|---|---|---|---|---|"]
    for c, info in columns.items():
        lines.append(
            f"| {c} | {info['dtype']} | {info['missing']} | {info['unique']} | "
            f"{info.get('min', '-')} | {info.get('max', '-')} | {info.get('mean', '-')} | "
            f"{info.get('std', '-')} | {';'.join(info['samples'][:3])} |")
    with open(os.path.join(args.out, "data_dictionary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    # 质量报告
    quality = {
        "row_count": meta.get("row_count"),
        "column_count": meta.get("column_count"),
        "duplicates": duplicates,
        "missing_total": int(df.isna().sum().sum()),
        "outliers": outliers,
    }
    with open(os.path.join(args.out, "quality_report.json"), "w", encoding="utf-8") as fh:
        json.dump(quality, fh, ensure_ascii=False, indent=2)

    print(json.dumps({"status": "ok", "out": args.out, "meta": meta,
                      "duplicates": duplicates, "outliers": len(outliers)},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
