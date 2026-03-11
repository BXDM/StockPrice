#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MySQL stock_info 到 SQLite 数据同步脚本
将股票基本信息同步到本地SQLite
"""

import sqlite3
import pandas as pd
import sys
import os
from datetime import datetime
import pymysql
from mysql_config import MYSQL_CONFIG

# SQLite配置
SQLITE_DB_PATH = 'stock_data.db'
SQLITE_TABLE = 'stock_info'

def connect_mysql():
    """连接MySQL数据库"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        print(f"[OK] MySQL连接成功: {MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}")
        return conn
    except Exception as e:
        print(f"[FAIL] MySQL连接失败: {e}")
        return None

def get_mysql_data(conn):
    """从MySQL stock_info表获取数据"""
    try:
        query = "SELECT * FROM stock_info ORDER BY code"
        
        print("正在从MySQL读取stock_info数据...")
        df = pd.read_sql(query, conn)
        
        print(f"[OK] MySQL数据获取成功: {len(df)} 条记录")
        print(f"\n字段列表: {list(df.columns)}")
        
        return df
        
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
        
        # 检查表是否存在
        cursor = conn.cursor()
        cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{SQLITE_TABLE}'")
        if not cursor.fetchone():
            conn.close()
            return pd.DataFrame()
        
        query = f"SELECT * FROM {SQLITE_TABLE} ORDER BY code"
        df = pd.read_sql_query(query, conn)
        conn.close()
        print(f"[OK] SQLite数据获取成功: {len(df)} 条记录")
        return df
    except Exception as e:
        print(f"[FAIL] SQLite数据获取失败: {e}")
        import traceback
        traceback.print_exc()
        return None

def create_sqlite_table(conn, mysql_df):
    """根据MySQL表结构创建SQLite表"""
    cursor = conn.cursor()
    
    # 获取MySQL字段类型，转换为SQLite类型
    type_mapping = {
        'int': 'INTEGER',
        'bigint': 'INTEGER',
        'varchar': 'TEXT',
        'text': 'TEXT',
        'char': 'TEXT',
        'decimal': 'REAL',
        'float': 'REAL',
        'double': 'REAL',
        'date': 'TEXT',
        'datetime': 'TEXT',
        'timestamp': 'TEXT',
        'bool': 'INTEGER',
        'boolean': 'INTEGER'
    }
    
    # 构建CREATE TABLE语句
    columns = []
    for col in mysql_df.columns:
        # 尝试推断类型
        col_type = 'TEXT'  # 默认类型
        
        # 根据数据推断类型
        sample_data = mysql_df[col].dropna()
        if len(sample_data) > 0:
            sample = sample_data.iloc[0]
            if isinstance(sample, (int, pd.Int64Dtype)):
                col_type = 'INTEGER'
            elif isinstance(sample, (float, pd.Float64Dtype)):
                col_type = 'REAL'
            elif isinstance(sample, (bool, pd.BooleanDtype)):
                col_type = 'INTEGER'
            else:
                col_type = 'TEXT'
        
        # 如果是code字段，可能是主键
        if col.lower() == 'code' or col.lower() == 'stock_code':
            columns.append(f"{col} {col_type} PRIMARY KEY")
        else:
            columns.append(f"{col} {col_type}")
    
    create_sql = f"""
    CREATE TABLE IF NOT EXISTS {SQLITE_TABLE} (
        {', '.join(columns)}
    )
    """
    
    try:
        cursor.execute(create_sql)
        conn.commit()
        print(f"[OK] SQLite表 {SQLITE_TABLE} 创建成功")
        return True
    except Exception as e:
        print(f"[WARN] 创建表失败（可能已存在）: {e}")
        return False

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
    
    # 确定主键字段
    key_col = None
    for col in ['code', 'stock_code', 'id']:
        if col in mysql_df.columns:
            key_col = col
            break
    
    if not key_col:
        print("[FAIL] 无法确定主键字段")
        return None
    
    if sqlite_df.empty:
        print(f"[INFO] SQLite数据库为空，所有MySQL数据都是新增的")
        return mysql_df
    
    # 创建唯一标识
    mysql_df['_key'] = mysql_df[key_col].astype(str)
    sqlite_df['_key'] = sqlite_df[key_col].astype(str)
    
    # 找出MySQL中存在但SQLite中不存在的记录
    sqlite_keys = set(sqlite_df['_key'])
    new_records = mysql_df[~mysql_df['_key'].isin(sqlite_keys)].copy()
    
    # 移除临时列
    new_records = new_records.drop(columns=['_key'])
    
    print(f"\nMySQL总记录数: {len(mysql_df):,}")
    print(f"SQLite总记录数: {len(sqlite_df):,}")
    print(f"新增记录数: {len(new_records):,}")
    
    if len(new_records) > 0:
        print(f"\n新增数据样例（前5条）:")
        print(new_records.head().to_string())
    else:
        print("\n[INFO] 没有新增数据，两个数据库已同步")
    
    return new_records

def sync_to_sqlite(new_records, mysql_df):
    """将新增数据同步到SQLite"""
    if new_records is None or new_records.empty:
        print("\n[INFO] 没有需要同步的数据")
        return 0
    
    print("\n" + "="*60)
    print("开始同步数据到SQLite")
    print("="*60)
    
    try:
        conn = sqlite3.connect(SQLITE_DB_PATH)
        
        # 创建表（如果不存在）
        create_sqlite_table(conn, mysql_df)
        
        cursor = conn.cursor()
        
        # 获取所有字段名
        columns = list(new_records.columns)
        placeholders = ', '.join(['?' for _ in columns])
        column_names = ', '.join(columns)
        
        # 准备插入数据
        insert_sql = f'''
            INSERT OR REPLACE INTO {SQLITE_TABLE} ({column_names})
            VALUES ({placeholders})
        '''
        
        insert_count = 0
        error_count = 0
        total = len(new_records)
        
        # 批量插入
        print(f"开始插入 {total:,} 条记录...")
        for idx, (_, row) in enumerate(new_records.iterrows(), 1):
            try:
                values = []
                for col in columns:
                    val = row[col]
                    if pd.isna(val):
                        values.append(None)
                    elif isinstance(val, (int, pd.Int64Dtype)):
                        values.append(int(val))
                    elif isinstance(val, (float, pd.Float64Dtype)):
                        values.append(float(val))
                    elif isinstance(val, (bool, pd.BooleanDtype)):
                        values.append(1 if val else 0)
                    else:
                        values.append(str(val))
                
                cursor.execute(insert_sql, values)
                insert_count += 1
                
                # 每1000条提交一次
                if idx % 1000 == 0:
                    conn.commit()
                    print(f"  已处理: {idx:,}/{total:,} ({idx*100//total}%)")
            except Exception as e:
                error_count += 1
                if error_count <= 5:  # 只显示前5个错误
                    key_val = row.get('code', row.get('stock_code', 'unknown'))
                    print(f"[WARN] 插入失败: {key_val}, 原因: {e}")
        
        conn.commit()
        conn.close()
        
        print(f"\n[OK] 同步完成！")
        print(f"  成功插入: {insert_count:,} 条")
        if error_count > 0:
            print(f"  失败: {error_count} 条")
        
        return insert_count
        
    except Exception as e:
        print(f"\n[FAIL] 同步失败: {e}")
        import traceback
        traceback.print_exc()
        return 0

def main():
    """主函数"""
    print("="*60)
    print("MySQL stock_info 到 SQLite 数据同步工具")
    print("="*60)
    
    # 连接MySQL
    mysql_conn = connect_mysql()
    if not mysql_conn:
        return 1
    
    try:
        # 获取MySQL数据
        mysql_df = get_mysql_data(mysql_conn)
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
        print(f"\n是否将 {len(new_records):,} 条新增记录同步到SQLite? (y/n): ", end='')
        confirm = input().strip().lower()
        
        if confirm != 'y':
            print("已取消同步")
            return 0
        
        # 同步数据
        sync_count = sync_to_sqlite(new_records, mysql_df)
        
        if sync_count > 0:
            print("\n" + "="*60)
            print("同步完成！")
            print("="*60)
            print(f"成功同步 {sync_count:,} 条记录到 {SQLITE_DB_PATH}")
        
        return 0
        
    finally:
        mysql_conn.close()
        print("\n[OK] MySQL连接已关闭")

if __name__ == "__main__":
    sys.exit(main())

