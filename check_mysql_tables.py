#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查MySQL表结构"""

import pymysql
from mysql_config import MYSQL_CONFIG

conn = pymysql.connect(**MYSQL_CONFIG)
cursor = conn.cursor()

# 检查可能的表
tables = ['stock_data', 'stock_realtime', 'stock_price', 'stock_history']
for table in tables:
    try:
        cursor.execute(f"SHOW TABLES LIKE '{table}'")
        if cursor.fetchone():
            print(f"\n{'='*60}")
            print(f"表: {table}")
            print(f"{'='*60}")
            cursor.execute(f"DESCRIBE {table}")
            print("字段列表:")
            for row in cursor.fetchall():
                print(f"  {row[0]:20s} {row[1]:20s} {row[2]:5s} {row[3]:5s} {row[4]:10s} {row[5]:10s}")
            
            # 检查数据量
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            print(f"\n数据量: {count} 条")
            
            # 检查最新数据
            cursor.execute(f"SELECT * FROM {table} LIMIT 1")
            row = cursor.fetchone()
            if row:
                print("\n样例数据:")
                cursor.execute(f"DESCRIBE {table}")
                columns = [col[0] for col in cursor.fetchall()]
                for col, val in zip(columns, row):
                    print(f"  {col}: {val}")
    except Exception as e:
        print(f"检查表 {table} 失败: {e}")

cursor.close()
conn.close()

