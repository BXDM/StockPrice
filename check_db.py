#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查数据库"""

import sqlite3

conn = sqlite3.connect('stock_data.db')
cursor = conn.cursor()

# 检查表结构
print("表结构:")
cursor.execute('PRAGMA table_info(stock_price)')
for row in cursor.fetchall():
    print(f"  {row}")

# 检查交易日数量
cursor.execute('SELECT COUNT(DISTINCT trade_date) FROM stock_price')
print(f"\n交易日数量: {cursor.fetchone()[0]}")

# 检查最近5个交易日
cursor.execute('SELECT trade_date, COUNT(*) FROM stock_price GROUP BY trade_date ORDER BY trade_date DESC LIMIT 5')
print("\n最近5个交易日:")
for row in cursor.fetchall():
    print(f"  {row[0]}: {row[1]} 只股票")

# 检查字段
cursor.execute('SELECT * FROM stock_price LIMIT 1')
columns = [description[0] for description in cursor.description]
print(f"\n字段列表: {columns}")

conn.close()




