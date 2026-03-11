#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查stock_realtime表"""

import pymysql
from mysql_config import MYSQL_CONFIG
import pandas as pd

conn = pymysql.connect(**MYSQL_CONFIG)
cursor = conn.cursor()

print("="*60)
print("stock_realtime 表结构")
print("="*60)

# 获取表结构
cursor.execute("DESCRIBE stock_realtime")
columns = cursor.fetchall()

col_names = []
for col in columns:
    col_name = col[0]
    col_type = col[1]
    null = col[2]
    key = col[3]
    default = col[4]
    extra = col[5]
    print(f"{col_name:25s} {str(col_type):20s} {null:5s} {key:5s}")
    col_names.append(col_name)

print("\n" + "="*60)
print("数据统计")
print("="*60)

# 数据量
cursor.execute("SELECT COUNT(*) FROM stock_realtime")
count = cursor.fetchone()[0]
print(f"总记录数: {count} 条")

# 日期范围
if 'date' in col_names:
    cursor.execute("SELECT MIN(date), MAX(date) FROM stock_realtime")
    date_range = cursor.fetchone()
    print(f"日期范围: {date_range[0]} ~ {date_range[1]}")
elif 'trade_date' in col_names:
    cursor.execute("SELECT MIN(trade_date), MAX(trade_date) FROM stock_realtime")
    date_range = cursor.fetchone()
    print(f"日期范围: {date_range[0]} ~ {date_range[1]}")

# 按日期统计
if 'date' in col_names:
    cursor.execute("SELECT date, COUNT(*) as cnt FROM stock_realtime GROUP BY date ORDER BY date DESC LIMIT 10")
    print("\n最近10个交易日:")
    for row in cursor.fetchall():
        print(f"  {row[0]}: {row[1]} 条")
elif 'trade_date' in col_names:
    cursor.execute("SELECT trade_date, COUNT(*) as cnt FROM stock_realtime GROUP BY trade_date ORDER BY trade_date DESC LIMIT 10")
    print("\n最近10个交易日:")
    for row in cursor.fetchall():
        print(f"  {row[0]}: {row[1]} 条")

print("\n" + "="*60)
print("样例数据（前3条）")
print("="*60)

cursor.execute("SELECT * FROM stock_realtime LIMIT 3")
rows = cursor.fetchall()

for i, row in enumerate(rows, 1):
    print(f"\n记录 {i}:")
    for col_name, value in zip(col_names, row):
        print(f"  {col_name}: {value}")

cursor.close()
conn.close()

