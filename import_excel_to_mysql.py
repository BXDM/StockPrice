#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn, TimeRemainingColumn
from datetime import datetime
import sys

console = Console()
FILE_PATH = r"C:\Users\BXDM\Downloads\沪深主板跨年.xlsx"

# 指标列范围映射
INDICATOR_RANGES = {
    'open_price': (0, 3188),      # 开盘价
    'high_price': (3188, 6376),   # 最高价
    'low_price': (6376, 9564),    # 最低价
    'latest_price': (9564, 12752), # 收盘价
    'volume': (12752, 15939)       # 成交量
}

def connect_mysql():
    """连接MySQL"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        console.print(f"[green]✓[/green] MySQL连接成功")
        return conn
    except Exception as e:
        console.print(f"[red]✗[/red] MySQL连接失败: {e}")
        return None

def read_sheet_data(sheet_name):
    """读取Sheet数据"""
    try:
        # 读取表头（前4行）
        df_header = pd.read_excel(FILE_PATH, sheet_name=sheet_name, header=None, nrows=4)
        
        # 读取数据（跳过前4行）
        df_data = pd.read_excel(FILE_PATH, sheet_name=sheet_name, header=None, skiprows=4)
        
        # 获取股票代码映射（第2行是股票代码，第3行是股票名称）
        stock_mapping = {}
        for col_idx in range(1, INDICATOR_RANGES['open_price'][1]):
            if col_idx < df_header.shape[1]:
                code = df_header.iloc[2, col_idx]
                name = df_header.iloc[3, col_idx]
                if pd.notna(code) and isinstance(code, str) and ('.SH' in code or '.SZ' in code):
                    # 转换为标准格式（去掉.SH/.SZ后缀，只保留6位代码）
                    code_clean = code.replace('.SH', '').replace('.SZ', '')
                    stock_mapping[col_idx] = {
                        'code': code_clean,
                        'name': str(name) if pd.notna(name) else None
                    }
        
        return df_data, stock_mapping, df_header
    except Exception as e:
        console.print(f"[red]读取Sheet {sheet_name} 失败: {e}[/red]")
        return None, None, None

def convert_to_long_format(df_data, stock_mapping, df_header):
    """将宽格式转换为长格式"""
    records = []
    
    # 建立股票列表（按列索引排序）
    stock_list = sorted([(col_idx, info) for col_idx, info in stock_mapping.items()])
    
    # 处理每一行（每个交易日）
    for row_idx in range(len(df_data)):
        # 获取日期（所有指标共享第0列的时间）
        trade_date = df_data.iloc[row_idx, 0]
        if pd.isna(trade_date):
            continue
        
        trade_date_str = pd.to_datetime(trade_date).strftime('%Y-%m-%d')
        
        # 处理每个指标
        for indicator, (start_col, end_col) in INDICATOR_RANGES.items():
            # 每个指标组的股票列从start_col+1开始，股票顺序与开盘价组相同
            # stock_list是按开盘价组的列索引排序的股票列表
            
            stock_count = len(stock_list)
            for stock_idx, (_, stock_info) in enumerate(stock_list):
                # 计算该指标组中对应的列索引
                col_idx = start_col + 1 + stock_idx
                
                if col_idx >= end_col or col_idx >= df_data.shape[1]:
                    break
                
                value = df_data.iloc[row_idx, col_idx]
                
                if pd.notna(value):
                    records.append({
                        'trade_date': trade_date_str,
                        'code': stock_info['code'],
                        'name': stock_info['name'],
                        indicator: float(value)
                    })
    
    return records

def merge_records(records_list):
    """合并同一股票同一日期的多条记录"""
    merged = {}
    for record in records_list:
        key = (record['trade_date'], record['code'])
        if key not in merged:
            merged[key] = {
                'trade_date': record['trade_date'],
                'code': record['code'],
                'name': record.get('name'),
                'open_price': None,
                'high_price': None,
                'low_price': None,
                'latest_price': None,
                'volume': None
            }
        
        # 更新指标值
        for indicator in ['open_price', 'high_price', 'low_price', 'latest_price', 'volume']:
            if indicator in record:
                merged[key][indicator] = record[indicator]
    
    return list(merged.values())

def insert_to_mysql(conn, records, progress, task_id, batch_size=1000):
    """批量插入MySQL"""
    if not records:
        return 0
    
    cursor = conn.cursor()
    
    insert_sql = """
    INSERT INTO stock_realtime 
    (trade_date, code, open_price, high_price, low_price, latest_price, volume, 
     change_percent, change_amount, turnover, turnover_rate, update_time, source)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
        open_price = VALUES(open_price),
        high_price = VALUES(high_price),
        low_price = VALUES(low_price),
        latest_price = VALUES(latest_price),
        volume = VALUES(volume),
        update_time = VALUES(update_time),
        source = VALUES(source)
    """
    
    insert_count = 0
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    for i in range(0, len(records), batch_size):
        batch = records[i:i+batch_size]
        values = []
        
        for record in batch:
            # 计算涨跌幅（如果有收盘价和前一日数据）
            change_percent = None
            change_amount = None
            
            values.append((
                record['trade_date'],
                record['code'],
                record.get('open_price'),
                record.get('high_price'),
                record.get('low_price'),
                record.get('latest_price'),
                record.get('volume'),
                change_percent,
                change_amount,
                None,  # turnover
                None,  # turnover_rate
                now,
                'excel_import'
            ))
        
        try:
            cursor.executemany(insert_sql, values)
            insert_count += cursor.rowcount
            conn.commit()
            
            progress.update(task_id, advance=len(batch), 
                          description=f"已插入 {insert_count:,} 条")
        except Exception as e:
            conn.rollback()
            console.print(f"[red]批量插入失败: {e}[/red]")
    
    cursor.close()
    return insert_count

def process_sheet(sheet_name, conn, progress, task_id):
    """处理单个Sheet"""
    console.print(f"\n[yellow]处理Sheet: {sheet_name}[/yellow]")
    
    # 读取数据
    df_data, stock_mapping, df_header = read_sheet_data(sheet_name)
    if df_data is None:
        return 0
    
    console.print(f"  股票数量: {len(stock_mapping):,}")
    console.print(f"  交易日数: {len(df_data):,}")
    
    # 转换为长格式
    console.print("  转换为长格式...")
    records_list = convert_to_long_format(df_data, stock_mapping, df_header)
    
    # 合并记录
    console.print("  合并记录...")
    merged_records = merge_records(records_list)
    console.print(f"  合并后记录数: {len(merged_records):,}")
    
    # 插入MySQL
    console.print("  插入MySQL...")
    insert_count = insert_to_mysql(conn, merged_records, progress, task_id)
    
    return insert_count

def main():
    """主函数"""
    console.print("[bold cyan]Excel数据导入MySQL[/bold cyan]\n")
    
    # 连接MySQL
    conn = connect_mysql()
    if not conn:
        return 1
    
    try:
        # 获取所有Sheet
        excel_file = pd.ExcelFile(FILE_PATH)
        sheet_names = excel_file.sheet_names
        
        console.print(f"发现 {len(sheet_names)} 个Sheet: {', '.join(sheet_names)}\n")
        
        total_records = 0
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            console=console
        ) as progress:
            # 先统计总记录数
            total_estimated = 0
            for sheet_name in sheet_names:
                df_data, stock_mapping, _ = read_sheet_data(sheet_name)
                if df_data is not None and stock_mapping:
                    total_estimated += len(df_data) * len(stock_mapping)
            
            task_id = progress.add_task("[cyan]导入数据...", total=total_estimated)
            
            # 处理每个Sheet
            for sheet_name in sheet_names:
                count = process_sheet(sheet_name, conn, progress, task_id)
                total_records += count
        
        console.print(f"\n[bold green]✓ 导入完成！[/bold green]")
        console.print(f"总共插入: [green]{total_records:,}[/green] 条记录")
        
        return 0
        
    except Exception as e:
        console.print(f"[red]导入失败: {e}[/red]")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        conn.close()
        console.print("\n[dim]MySQL连接已关闭[/dim]")

if __name__ == "__main__":
    sys.exit(main())

