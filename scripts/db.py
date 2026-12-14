#!/usr/bin/env python3
"""SQLite 只读探查与安全查询。

用法:
  python db.py --db DATA.db                        # 列全部表与行数
  python db.py --db DATA.db --table NAME           # 列 NAME 的字段、类型、主键、行数与抽样
  python db.py --db DATA.db --query "SELECT ..."   # 只读执行并打印前 50 行

只读连接(file:...?mode=ro), 不修改数据库。退出码: 0 成功, 非 0 失败并打印错误。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys


def connect_ro(path: str) -> sqlite3.Connection:
    try:
        return sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as e:
        sys.stderr.write(f"数据库连接失败: {path}: {e}\n")
        sys.exit(1)


def list_tables(con) -> list[str]:
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()]


def describe_table(con, table: str) -> dict:
    cols = con.execute(f'PRAGMA table_info("{table}")').fetchall()
    row_count = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    sample = con.execute(f'SELECT * FROM "{table}" LIMIT 5').fetchall()
    return {
        "table": table,
        "row_count": int(row_count),
        "columns": [{"cid": c[0], "name": c[1], "type": c[2], "notnull": c[3],
                     "pk": c[5]} for c in cols],
        "sample_rows": [list(r) for r in sample],
    }


def run_query(con, sql: str) -> dict:
    cur = con.execute(sql)
    rows = cur.fetchmany(50)
    return {"sql": sql, "columns": [d[0] for d in cur.description or []],
            "preview_rows": [list(r) for r in rows], "preview_truncated": len(rows) == 50}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--table")
    ap.add_argument("--query")
    args = ap.parse_args()

    con = connect_ro(args.db)
    try:
        if args.query:
            result = run_query(con, args.query)
        elif args.table:
            tables = list_tables(con)
            if args.table not in tables:
                sys.stderr.write(f"表不存在: {args.table}. 可用表: {tables}\n")
                return 1
            result = describe_table(con, args.table)
        else:
            result = {"database": args.db,
                      "tables": [{"name": t,
                                  "row_count": int(con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])}
                                 for t in list_tables(con)]}
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0
    except sqlite3.Error as e:
        sys.stderr.write(f"查询失败: {e}\n")
        return 1
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
