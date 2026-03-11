#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MySQL到SQLite数据同步脚本（支持不同表结构）
检查MySQL和本地SQLite的数据差异，将MySQL中新增的数据同步到本地
"""

import sqlite3
import pandas as pd
import sys
import os
from datetime import datetime
import getpass
import pymysql

# MySQL配置
try:
    from mysql_config import MYSQL_CONFIG, TABLE_NAME as MYSQL_TABLE
except ImportError:
    print("请先创建 mysql_config.py 配置文件")
    sys.exit(1)

# SQLite配置
SQLITE_DB_PATH = 'stock_data.db'
SQLITE_TABLE = 'stock_price'

def connect_mysql():
    """连接MySQL数据库"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        print(f"[OK] MySQL连接成功: {MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}")
        return conn
    except Exception as e:
        print(f"[FAIL] MySQL连接失败: {e}")
        return None

def check_mysql_table_structure(conn):
    """检查MySQL表结构"""
    try:
        cursor = conn.cursor()
        cursor.execute(f"DESCRIBE {MYSQL_TABLE}")
        columns = cursor.fetchall()
        cursor.close()
        
        print(f"\nMySQL表 {MYSQL_TABLE} 结构:")
        col_names = []
        for col in columns:
            col_name = col[0]
            col_type = col[1]
            print(f"  {col_name:20s} {col_type}")
            col_names.append(col_name)
        
        return col_names
    except Exception as e:
        print(f"[FAIL] 检查表结构失败: {e}")
        return None

def get_mysql_data(conn, mysql_columns):
    """从MySQL获取数据，根据表结构动态构建查询"""
    try:
        # 构建字段映射（MySQL字段 -> SQLite字段）
        field_mapping = {}
        
        # 检查MySQL表有哪些字段
        if 'date' in mysql_columns:
            field_mapping['trade_date'] = 'date'
        elif 'trade_date' in mysql_columns:
            field_mapping['trade_date'] = 'trade_date'
        
        if 'stock_code' in mysql_columns:
            field_mapping['stock_code'] = 'stock_code'
        elif 'code' in mysql_columns:
            field_mapping['stock_code'] = 'code'
        
        if 'stock_name' in mysql_columns:
            field_mapping['name'] = 'stock_name'
        elif 'name' in mysql_columns:
            field_mapping['name'] = 'name'
        
        # 价格字段映射
        if 'price' in mysql_columns:
            field_mapping['close'] = 'price'
        if 'open' in mysql_columns:
            field_mapping['open'] = 'open'
        if 'high' in mysql_columns:
            field_mapping['high'] = 'high'
        if 'low' in mysql_columns:
            field_mapping['low'] = 'low'
        
        # 成交量字段
        if 'volume' in mysql_columns:
            field_mapping['volume'] = 'volume'
        
        # 涨跌幅字段
        if 'change_percent' in mysql_columns:
            field_mapping['pct_chg'] = 'change_percent'
        elif 'pct_chg' in mysql_columns:
            field_mapping['pct_chg'] = 'pct_chg'
        
        # 构建SELECT语句
        select_fields = []
        for sqlite_field, mysql_field in field_mapping.items():
            select_fields.append(f"{mysql_field} AS {sqlite_field}")
        
        # 添加其他可能需要的字段
        if 'created_at' in mysql_columns:
            select_fields.append("created_at AS insert_time")
        elif 'insert_time' in mysql_columns:
            select_fields.append("insert_time")
        
        if not select_fields:
            print("[FAIL] 无法找到匹配的字段")
            return None
        
        query = f"""
        SELECT {', '.join(select_fields)}
        FROM {MYSQL_TABLE}
        ORDER BY {field_mapping.get('trade_date', 'date')}, {field_mapping.get('stock_code', 'stock_code')}
        """
        
        print(f"\n执行查询:")
        print(query)
        
        df = pd.read_sql(query, conn)
        
        # 确保所有必需字段存在
        required_fields = ['trade_date', 'stock_code']
        for field in required_fields:
            if field not in df.columns:
                print(f"[FAIL] 缺少必需字段: {field}")
                return None
        
        # 填充缺失字段为None
        sqlite_fields = ['trade_date', 'stock_code', 'name', 'open', 'close', 'low', 'high', 
                        'volume', 'turnover', 'change', 'pct_chg', 'insert_time']
        for field in sqlite_fields:
            if field not in df.columns:
                df[field] = None
        
        # 转换日期格式
        if 'trade_date' in df.columns:
            df['trade_date'] = pd.to_datetime(df['trade_date']).dt.strftime('%Y%m%d')
        
        print(f"[OK] MySQL数据获取成功: {len(df)} 条记录")
        return df[sqlite_fields]
        
    except Exception as e:
        print(f"[FAIL] MySQL数据获取失败: {e}")
        import traceback
        traceback.print_exc()
        return None

def get_sqlite_data():
    """从SQLite获取数据"""
    if not os.path.exists(SQLITE_DB_PATH):
        print(f"[WARN] SQLite数据库文件不存在: {SQLITE_DB_PATH}")
        return pd.DataFrame()
    
    try:
        conn = sqlite3.connect(SQLITE_DB_PATH)
        query = f"""
        SELECT trade_date, stock_code, name, open, close, low, high, 
               volume, turnover, change, pct_chg, insert_time
        FROM {SQLITE_TABLE}
        ORDER BY trade_date, stock_code
        """
        df = pd.read_sql_query(query, conn)
        conn.close()
        print(f"[OK] SQLite数据获取成功: {len(df)} 条记录")
        return df
    except Exception as e:
        print(f"[FAIL] SQLite数据获取失败: {e}")
        return None

def compare_data(mysql_df, sqlite_df):
    """比较两个数据库的数据差异"""
    print("\n" + "="*60)
    print("数据差异分析")
    print("="*60)
    
    if mysql_df is None or mysql_df.empty:
        print("[FAIL] MySQL数据为空，无法比较")
        return None
    
    if sqlite_df is None:
        print("[FAIL] SQLite数据获取失败")
        return None
    
    if sqlite_df.empty:
        print("[INFO] SQLite数据库为空，所有MySQL数据都是新增的")
        return mysql_df
    
    # 创建唯一标识（trade_date + stock_code）
    mysql_df['_key'] = mysql_df['trade_date'].astype(str) + '_' + mysql_df['stock_code'].astype(str)
    sqlite_df['_key'] = sqlite_df['trade_date'].astype(str) + '_' + sqlite_df['stock_code'].astype(str)
    
    # 找出MySQL中存在但SQLite中不存在的记录
    sqlite_keys = set(sqlite_df['_key'])
    new_records = mysql_df[~mysql_df['_key'].isin(sqlite_keys)].copy()
    
    # 移除临时列
    new_records = new_records.drop(columns=['_key'])
    
    print(f"\nMySQL总记录数: {len(mysql_df)}")
    print(f"SQLite总记录数: {len(sqlite_df)}")
    print(f"新增记录数: {len(new_records)}")
    
    if len(new_records) > 0:
        # 按交易日统计
        date_counts = new_records.groupby('trade_date').size()
        print(f"\n新增数据按交易日分布:")
        for date, count in date_counts.items():
            print(f"  {date}: {count} 条")
        
        # 显示最早的交易日
        earliest_date = new_records['trade_date'].min()
        latest_date = new_records['trade_date'].max()
        print(f"\n新增数据日期范围: {earliest_date} ~ {latest_date}")
    else:
        print("\n[INFO] 没有新增数据，两个数据库已同步")
    
    return new_records

def sync_to_sqlite(new_records):
    """将新增数据同步到SQLite"""
    if new_records is None or new_records.empty:
        print("\n[INFO] 没有需要同步的数据")
        return 0
    
    print("\n" + "="*60)
    print("开始同步数据到SQLite")
    print("="*60)
    
    try:
        conn = sqlite3.connect(SQLITE_DB_PATH)
        cursor = conn.cursor()
        
        # 确保表存在
        cursor.execute(f'''
            CREATE TABLE IF NOT EXISTS {SQLITE_TABLE} (
                trade_date TEXT NOT NULL,
                stock_code TEXT NOT NULL,
                name TEXT,
                open REAL,
                close REAL,
                low REAL,
                high REAL,
                volume REAL,
                turnover REAL,
                change REAL,
                pct_chg REAL,
                insert_time TEXT,
                PRIMARY KEY (trade_date, stock_code)
            )
        ''')
        
        # 准备插入数据
        insert_sql = f'''
            INSERT OR IGNORE INTO {SQLITE_TABLE} 
            (trade_date, stock_code, name, open, close, low, high, volume, turnover, change, pct_chg, insert_time)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        '''
        
        insert_count = 0
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # 批量插入
        for _, row in new_records.iterrows():
            try:
                # 如果insert_time为空，使用当前时间
                insert_time = row.get('insert_time', now) if pd.notna(row.get('insert_time')) else now
                
                cursor.execute(insert_sql, (
                    str(row['trade_date']),
                    str(row['stock_code']),
                    str(row['name']) if pd.notna(row['name']) else None,
                    float(row['open']) if pd.notna(row['open']) else None,
                    float(row['close']) if pd.notna(row['close']) else None,
                    float(row['low']) if pd.notna(row['low']) else None,
                    float(row['high']) if pd.notna(row['high']) else None,
                    float(row['volume']) if pd.notna(row['volume']) else None,
                    float(row['turnover']) if pd.notna(row['turnover']) else None,
                    float(row['change']) if pd.notna(row['change']) else None,
                    float(row['pct_chg']) if pd.notna(row['pct_chg']) else None,
                    insert_time
                ))
                if cursor.rowcount > 0:
                    insert_count += 1
            except Exception as e:
                print(f"[WARN] 插入失败: {row['trade_date']} {row['stock_code']}, 原因: {e}")
        
        conn.commit()
        conn.close()
        
        print(f"\n[OK] 同步完成！成功插入 {insert_count} 条记录")
        return insert_count
        
    except Exception as e:
        print(f"\n[FAIL] 同步失败: {e}")
        import traceback
        traceback.print_exc()
        return 0

def main():
    """主函数"""
    print("="*60)
    print("MySQL到SQLite数据同步工具（支持不同表结构）")
    print("="*60)
    
    # 连接MySQL
    mysql_conn = connect_mysql()
    if not mysql_conn:
        return 1
    
    try:
        # 检查MySQL表结构
        mysql_columns = check_mysql_table_structure(mysql_conn)
        if not mysql_columns:
            return 1
        
        # 获取MySQL数据
        mysql_df = get_mysql_data(mysql_conn, mysql_columns)
        if mysql_df is None:
            return 1
        
        # 获取SQLite数据
        sqlite_df = get_sqlite_data()
        if sqlite_df is None:
            return 1
        
        # 比较数据差异
        new_records = compare_data(mysql_df, sqlite_df)
        
        if new_records is None:
            return 1
        
        if new_records.empty:
            print("\n[INFO] 数据已同步，无需操作")
            return 0
        
        # 确认是否同步
        print(f"\n是否将 {len(new_records)} 条新增记录同步到SQLite? (y/n): ", end='')
        confirm = input().strip().lower()
        
        if confirm != 'y':
            print("已取消同步")
            return 0
        
        # 同步数据
        sync_count = sync_to_sqlite(new_records)
        
        if sync_count > 0:
            print("\n" + "="*60)
            print("同步完成！")
            print("="*60)
            print(f"成功同步 {sync_count} 条记录到 {SQLITE_DB_PATH}")
        
        return 0
        
    finally:
        mysql_conn.close()
        print("\n[OK] MySQL连接已关闭")

if __name__ == "__main__":
    sys.exit(main())

