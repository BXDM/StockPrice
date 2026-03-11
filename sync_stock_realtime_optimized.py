#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3
import pandas as pd
import sys
import os
from datetime import datetime, timedelta
import pymysql
from mysql_config import MYSQL_CONFIG
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn, TimeRemainingColumn
from rich.console import Console

# SQLite配置
SQLITE_DB_PATH = 'stock_data.db'
SQLITE_TABLE = 'stock_price'

# 配置参数
CHUNK_SIZE = 50000  # 每块处理5万条
MAX_WORKERS = 4  # 线程数
BATCH_SIZE = 1000  # 批量插入大小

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

def get_date_ranges(conn):
    """获取日期范围，用于分块"""
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT MIN(trade_date), MAX(trade_date) FROM stock_realtime")
        min_date, max_date = cursor.fetchone()
        cursor.close()
        
        # 按日期范围分块（每30天一块）
        from datetime import timedelta
        date_ranges = []
        current = min_date
        while current <= max_date:
            end_date = min(current + timedelta(days=30), max_date)
            date_ranges.append((current, end_date))
            current = end_date + timedelta(days=1)
        
        return date_ranges
    except Exception as e:
        print(f"[FAIL] 获取日期范围失败: {e}")
        return None

def get_mysql_chunk(conn, start_date, end_date, offset=0, limit=CHUNK_SIZE):
    """从MySQL获取一个数据块"""
    try:
        # 使用%%转义%符号，避免Python字符串格式化问题
        query = """
        SELECT 
            trade_date,
            code AS stock_code,
            NULL AS name,
            open_price AS open,
            latest_price AS close,
            low_price AS low,
            high_price AS high,
            volume AS volume,
            turnover AS turnover,
            change_amount AS `change`,
            change_percent AS pct_chg,
            update_time AS insert_time
        FROM stock_realtime
        WHERE trade_date >= %s AND trade_date <= %s
        ORDER BY trade_date, code
        LIMIT %s OFFSET %s
        """
        
        df = pd.read_sql(query, conn, params=(start_date, end_date, limit, offset))
        
        if df.empty:
            return df
        
        # 确保字段顺序
        sqlite_fields = ['trade_date', 'stock_code', 'name', 'open', 'close', 'low', 'high', 
                        'volume', 'turnover', 'change', 'pct_chg', 'insert_time']
        
        for field in sqlite_fields:
            if field not in df.columns:
                df[field] = None
        
        # 转换trade_date格式：从date转为YYYYMMDD字符串
        if 'trade_date' in df.columns and not df['trade_date'].empty:
            df['trade_date'] = pd.to_datetime(df['trade_date'], errors='coerce').dt.strftime('%Y%m%d')
            df['trade_date'] = df['trade_date'].fillna('')
        
        # 转换insert_time格式
        if 'insert_time' in df.columns and not df['insert_time'].empty:
            df['insert_time'] = pd.to_datetime(df['insert_time'], errors='coerce').dt.strftime('%Y-%m-%d %H:%M:%S')
            df['insert_time'] = df['insert_time'].fillna('')
        
        df = df[sqlite_fields]
        return df
        
    except Exception as e:
        return pd.DataFrame()

def get_sqlite_keys():
    """获取SQLite中已有的键（用于去重）"""
    if not os.path.exists(SQLITE_DB_PATH):
        return set()
    
    try:
        conn = sqlite3.connect(SQLITE_DB_PATH)
        cursor = conn.cursor()
        cursor.execute(f"SELECT trade_date || '_' || stock_code FROM {SQLITE_TABLE}")
        keys = {row[0] for row in cursor.fetchall()}
        conn.close()
        return keys
    except:
        return set()

def filter_new_records(df, existing_keys):
    """过滤出新增记录"""
    if df.empty:
        return df
    
    df['_key'] = df['trade_date'].astype(str) + '_' + df['stock_code'].astype(str)
    new_df = df[~df['_key'].isin(existing_keys)].copy()
    new_df = new_df.drop(columns=['_key'])
    return new_df

def insert_batch(cursor, records):
    """批量插入数据"""
    if records.empty:
        return 0
    
    insert_sql = f'''
        INSERT OR IGNORE INTO {SQLITE_TABLE} 
        (trade_date, stock_code, name, open, close, low, high, volume, turnover, change, pct_chg, insert_time)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    '''
    
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    insert_count = 0
    
    for _, row in records.iterrows():
        try:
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
            pass  # 静默忽略错误
    
    return insert_count

def process_chunk(args):
    """处理一个数据块"""
    start_date, end_date, offset, existing_keys, progress, task_id = args
    
    # 每个线程创建自己的MySQL连接
    conn = connect_mysql(silent=True)
    if not conn:
        progress.update(task_id, advance=1)
        return 0, 0
    
    try:
        # 获取数据块
        df = get_mysql_chunk(conn, start_date, end_date, offset, CHUNK_SIZE)
        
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
                
                insert_count = insert_batch(cursor, new_df)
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
    console.print("[bold cyan]MySQL stock_realtime → SQLite stock_price 数据同步[/bold cyan]")
    console.print(f"配置: 块大小={CHUNK_SIZE:,}, 线程数={MAX_WORKERS}")
    
    # 连接MySQL
    mysql_conn = connect_mysql()
    if not mysql_conn:
        return 1
    
    try:
        # 获取总数据量
        cursor = mysql_conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM stock_realtime")
        total_count = cursor.fetchone()[0]
        cursor.close()
        console.print(f"MySQL总数据量: [green]{total_count:,}[/green] 条")
        
        # 获取SQLite已有数据
        with console.status("[bold yellow]正在获取SQLite已有数据..."):
            existing_keys = get_sqlite_keys()
        console.print(f"SQLite已有数据: [blue]{len(existing_keys):,}[/blue] 条")
        
        # 获取日期范围
        with console.status("[bold yellow]正在获取日期范围..."):
            date_ranges = get_date_ranges(mysql_conn)
        if not date_ranges:
            return 1
        
        console.print(f"日期范围: {date_ranges[0][0]} ~ {date_ranges[-1][1]}")
        
        # 准备任务列表（不传递conn，每个线程自己创建）
        tasks = []
        for start_date, end_date in date_ranges:
            cursor = mysql_conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM stock_realtime WHERE trade_date >= %s AND trade_date <= %s", 
                         (start_date, end_date))
            date_count = cursor.fetchone()[0]
            cursor.close()
            
            num_chunks = (date_count + CHUNK_SIZE - 1) // CHUNK_SIZE
            for i in range(num_chunks):
                offset = i * CHUNK_SIZE
                tasks.append((start_date, end_date, offset, existing_keys, None, None))
        
        total_chunks = len(tasks)
        console.print(f"共 [yellow]{total_chunks}[/yellow] 个数据块需要处理\n")
        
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
            task_id = progress.add_task("[cyan]处理数据块...", total=total_chunks)
            
            # 准备任务列表（不传递conn，每个线程自己创建）
            tasks = []
            for start_date, end_date in date_ranges:
                cursor = mysql_conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM stock_realtime WHERE trade_date >= %s AND trade_date <= %s", 
                             (start_date, end_date))
                date_count = cursor.fetchone()[0]
                cursor.close()
                
                num_chunks = (date_count + CHUNK_SIZE - 1) // CHUNK_SIZE
                for i in range(num_chunks):
                    offset = i * CHUNK_SIZE
                    tasks.append((start_date, end_date, offset, existing_keys, progress, task_id))
            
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

