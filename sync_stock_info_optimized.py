#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3
import pandas as pd
import sys
import os
from datetime import datetime
import pymysql
from mysql_config import MYSQL_CONFIG
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn, TimeRemainingColumn
from rich.console import Console

# SQLite配置
SQLITE_DB_PATH = 'stock_data.db'
SQLITE_TABLE = 'stock_info'

# 配置参数
CHUNK_SIZE = 1000  # 每块处理1000条
MAX_WORKERS = 4  # 线程数

# 线程锁
db_lock = threading.Lock()
console = Console()

def connect_mysql(silent=False):
    """连接MySQL数据库"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        if not silent:
            console.print(f"[green]✓[/green] MySQL连接成功: {MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}")
        return conn
    except Exception as e:
        if not silent:
            console.print(f"[red]✗[/red] MySQL连接失败: {e}")
        return None

def get_mysql_chunk(conn, offset=0, limit=CHUNK_SIZE):
    """从MySQL获取一个数据块"""
    try:
        query = f"SELECT * FROM stock_info ORDER BY code LIMIT {limit} OFFSET {offset}"
        df = pd.read_sql(query, conn)
        return df
    except Exception as e:
        print(f"[ERROR] 获取数据块失败 (offset={offset}): {e}")
        return pd.DataFrame()

def get_sqlite_keys():
    """获取SQLite中已有的键（用于去重）"""
    if not os.path.exists(SQLITE_DB_PATH):
        return set()
    
    try:
        conn = sqlite3.connect(SQLITE_DB_PATH)
        cursor = conn.cursor()
        
        # 检查表是否存在
        cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{SQLITE_TABLE}'")
        if not cursor.fetchone():
            conn.close()
            return set()
        
        cursor.execute(f"SELECT code FROM {SQLITE_TABLE}")
        keys = {row[0] for row in cursor.fetchall()}
        conn.close()
        return keys
    except:
        return set()

def create_sqlite_table(conn, columns_info):
    """创建SQLite表"""
    cursor = conn.cursor()
    
    # 构建CREATE TABLE语句
    columns = []
    for col_name, col_type in columns_info.items():
        if col_name.lower() == 'code':
            columns.append(f"{col_name} {col_type} PRIMARY KEY")
        else:
            columns.append(f"{col_name} {col_type}")
    
    create_sql = f"""
    CREATE TABLE IF NOT EXISTS {SQLITE_TABLE} (
        {', '.join(columns)}
    )
    """
    
    try:
        cursor.execute(create_sql)
        conn.commit()
        return True
    except:
        return False

def filter_new_records(df, existing_keys):
    """过滤出新增记录"""
    if df.empty:
        return df
    
    key_col = 'code' if 'code' in df.columns else 'stock_code'
    if key_col not in df.columns:
        return df
    
    new_df = df[~df[key_col].isin(existing_keys)].copy()
    return new_df

def insert_batch(cursor, records, columns_info):
    """批量插入数据"""
    if records.empty:
        return 0
    
    columns = list(records.columns)
    placeholders = ', '.join(['?' for _ in columns])
    column_names = ', '.join(columns)
    
    insert_sql = f'''
        INSERT OR REPLACE INTO {SQLITE_TABLE} ({column_names})
        VALUES ({placeholders})
    '''
    
    insert_count = 0
    
    for _, row in records.iterrows():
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
        except Exception as e:
            pass  # 静默忽略错误
    
    return insert_count

def process_chunk(args):
    """处理一个数据块"""
    offset, existing_keys, columns_info, progress, task_id = args
    
    # 每个线程创建自己的MySQL连接
    conn = connect_mysql(silent=True)
    if not conn:
        progress.update(task_id, advance=1)
        return 0, 0
    
    try:
        # 获取数据块
        df = get_mysql_chunk(conn, offset, CHUNK_SIZE)
        
        if df.empty:
            progress.update(task_id, advance=1)
            return 0, 0
        
        # 过滤新增记录
        new_df = filter_new_records(df, existing_keys)
        
        insert_count = 0
        if not new_df.empty:
            # 插入SQLite（需要加锁）
            with db_lock:
                sqlite_conn = sqlite3.connect(SQLITE_DB_PATH)
                cursor = sqlite_conn.cursor()
                
                # 确保表存在
                create_sqlite_table(sqlite_conn, columns_info)
                
                insert_count = insert_batch(cursor, new_df, columns_info)
                sqlite_conn.commit()
                sqlite_conn.close()
        
        progress.update(task_id, advance=1, description=f"已处理 {len(df)} 条，新增 {insert_count} 条")
        return len(df), insert_count
        
    except Exception as e:
        progress.update(task_id, advance=1)
        return 0, 0
    finally:
        if conn:
            conn.close()

def main():
    """主函数"""
    console.print("[bold cyan]MySQL stock_info → SQLite 数据同步[/bold cyan]")
    console.print(f"配置: 块大小={CHUNK_SIZE:,}, 线程数={MAX_WORKERS}")
    
    # 连接MySQL
    mysql_conn = connect_mysql()
    if not mysql_conn:
        return 1
    
    try:
        # 获取总数据量
        cursor = mysql_conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM stock_info")
        total_count = cursor.fetchone()[0]
        cursor.close()
        console.print(f"MySQL总数据量: [green]{total_count:,}[/green] 条")
        
        # 获取表结构信息
        cursor = mysql_conn.cursor()
        cursor.execute("DESCRIBE stock_info")
        columns_info = {}
        for col in cursor.fetchall():
            col_name = col[0]
            col_type = col[1]
            if 'int' in col_type.lower():
                columns_info[col_name] = 'INTEGER'
            elif 'decimal' in col_type.lower() or 'float' in col_type.lower() or 'double' in col_type.lower():
                columns_info[col_name] = 'REAL'
            else:
                columns_info[col_name] = 'TEXT'
        cursor.close()
        
        console.print(f"字段数: [blue]{len(columns_info)}[/blue]")
        
        # 获取SQLite已有数据
        with console.status("[bold yellow]正在获取SQLite已有数据..."):
            existing_keys = get_sqlite_keys()
        console.print(f"SQLite已有数据: [blue]{len(existing_keys):,}[/blue] 条")
        
        # 计算需要的块数
        num_chunks = (total_count + CHUNK_SIZE - 1) // CHUNK_SIZE
        console.print(f"分为 [yellow]{num_chunks}[/yellow] 个数据块\n")
        
        # 多线程处理
        total_processed = 0
        total_inserted = 0
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            console=console
        ) as progress:
            task_id = progress.add_task("[cyan]处理数据块...", total=num_chunks)
            
            # 准备任务列表（不传递conn，每个线程自己创建）
            tasks = []
            for i in range(num_chunks):
                offset = i * CHUNK_SIZE
                tasks.append((offset, existing_keys, columns_info, progress, task_id))
            
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                futures = {executor.submit(process_chunk, task): task for task in tasks}
                
                for future in as_completed(futures):
                    try:
                        processed, inserted = future.result()
                        total_processed += processed
                        total_inserted += inserted
                    except Exception as e:
                        console.print(f"[red]任务执行失败: {e}[/red]")
        
        console.print("\n[bold green]✓ 同步完成！[/bold green]")
        console.print(f"处理记录数: [green]{total_processed:,}[/green]")
        console.print(f"新增记录数: [green]{total_inserted:,}[/green]")
        console.print(f"同步到: [blue]{SQLITE_DB_PATH}[/blue]")
        
        return 0
        
    finally:
        mysql_conn.close()
        console.print("\n[dim]MySQL连接已关闭[/dim]")

if __name__ == "__main__":
    sys.exit(main())

