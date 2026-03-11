#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MySQL到SQLite数据同步脚本
检查MySQL和本地SQLite的数据差异，将MySQL中新增的数据同步到本地
"""

import sqlite3
import pandas as pd
import sys
import os
from datetime import datetime
import getpass

try:
    import pymysql
except ImportError:
    print("需要安装 pymysql: pip install pymysql")
    sys.exit(1)

# MySQL连接配置（优先从配置文件读取，否则需要用户输入）
MYSQL_CONFIG = {
    'host': '193.112.98.90',
    'port': 3306,
    'user': None,  # 需要输入或从配置文件读取
    'password': None,  # 需要输入或从配置文件读取
    'database': None,  # 需要输入或从配置文件读取
    'charset': 'utf8mb4'
}

# 尝试从配置文件加载
try:
    from mysql_config import MYSQL_CONFIG as CONFIG_FROM_FILE, TABLE_NAME as TABLE_FROM_FILE
    MYSQL_CONFIG.update({k: v for k, v in CONFIG_FROM_FILE.items() if v and v != f'your_{k}'})
    if 'TABLE_NAME' in locals():
        SQLITE_TABLE = TABLE_FROM_FILE
    print("[INFO] 已从 mysql_config.py 加载配置")
except ImportError:
    pass
except Exception as e:
    print(f"[WARN] 加载配置文件失败: {e}")

# SQLite配置
SQLITE_DB_PATH = 'stock_data.db'
SQLITE_TABLE = 'stock_price'

def get_mysql_config():
    """获取MySQL连接配置"""
    print("="*60)
    print("MySQL连接配置")
    print("="*60)
    
    # 只提示未配置的项
    if MYSQL_CONFIG['user'] is None:
        user = input("请输入MySQL用户名: ").strip()
        if not user:
            print("用户名不能为空")
            return None
        MYSQL_CONFIG['user'] = user
    else:
        print(f"MySQL用户名: {MYSQL_CONFIG['user']}")
    
    if MYSQL_CONFIG['password'] is None:
        password = getpass.getpass("请输入MySQL密码: ")
        if not password:
            print("密码不能为空")
            return None
        MYSQL_CONFIG['password'] = password
    else:
        print("MySQL密码: 已配置")
    
    if MYSQL_CONFIG['database'] is None:
        database = input("请输入数据库名: ").strip()
        if not database:
            print("数据库名不能为空")
            return None
        MYSQL_CONFIG['database'] = database
    else:
        print(f"数据库名: {MYSQL_CONFIG['database']}")
    
    return MYSQL_CONFIG

def connect_mysql():
    """连接MySQL数据库"""
    try:
        import pymysql
        conn = pymysql.connect(**MYSQL_CONFIG)
        print(f"[OK] MySQL连接成功: {MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}")
        return conn
    except Exception as e:
        print(f"[FAIL] MySQL连接失败: {e}")
        return None

def get_mysql_data(conn):
    """从MySQL获取数据"""
    try:
        query = f"""
        SELECT trade_date, stock_code, name, open, close, low, high, 
               volume, turnover, change, pct_chg, insert_time
        FROM {SQLITE_TABLE}
        ORDER BY trade_date, stock_code
        """
        df = pd.read_sql(query, conn)
        print(f"[OK] MySQL数据获取成功: {len(df)} 条记录")
        return df
    except Exception as e:
        print(f"[FAIL] MySQL数据获取失败: {e}")
        # 尝试查看表结构
        try:
            cursor = conn.cursor()
            cursor.execute(f"SHOW TABLES LIKE '{SQLITE_TABLE}'")
            if cursor.fetchone():
                cursor.execute(f"DESCRIBE {SQLITE_TABLE}")
                print("\nMySQL表结构:")
                for row in cursor.fetchall():
                    print(f"  {row}")
            else:
                print(f"\n[WARN] MySQL中不存在表 {SQLITE_TABLE}")
                print("可用的表:")
                cursor.execute("SHOW TABLES")
                for row in cursor.fetchall():
                    print(f"  {row[0]}")
            cursor.close()
        except:
            pass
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
    print("MySQL到SQLite数据同步工具")
    print("="*60)
    
    # 获取MySQL配置
    config = get_mysql_config()
    if not config:
        return 1
    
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

