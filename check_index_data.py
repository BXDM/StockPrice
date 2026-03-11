#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查上证指数数据"""

import pymysql
from mysql_config import MYSQL_CONFIG
import pandas as pd
from rich.console import Console
from rich.table import Table

console = Console()

def connect_mysql():
    """连接MySQL"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        return conn
    except Exception as e:
        console.print(f"[red]MySQL连接失败: {e}[/red]")
        return None

def check_index_data(conn, index_code='000001'):
    """检查指数数据是否存在"""
    try:
        query = """
        SELECT 
            trade_date,
            code,
            open_price,
            high_price,
            low_price,
            latest_price,
            volume,
            change_percent,
            change_amount
        FROM stock_realtime
        WHERE code = %s
        ORDER BY trade_date DESC
        LIMIT 10
        """
        df = pd.read_sql(query, conn, params=(index_code,))
        return df
    except Exception as e:
        console.print(f"[red]查询失败: {e}[/red]")
        return pd.DataFrame()

def main():
    console.print("[bold cyan]检查上证指数数据[/bold cyan]")
    console.print("=" * 60)
    
    conn = connect_mysql()
    if not conn:
        return
    
    # 检查 SH000001（上证指数）
    console.print(f"\n[cyan]检查代码: SH000001 (上证指数)[/cyan]")
    df = check_index_data(conn, 'SH000001')
    
    if df.empty:
        # 也检查 000001（可能是平安银行）
        console.print(f"\n[yellow]SH000001未找到，检查000001...[/yellow]")
        df = check_index_data(conn, '000001')
    
    if df.empty:
        console.print("[yellow]未找到上证指数数据[/yellow]")
        console.print("[green]需要创建指数数据获取脚本[/green]")
    else:
        console.print(f"[green]找到 {len(df)} 条记录（最近10条）[/green]")
        table = Table(title="上证指数数据（最近10条）")
        table.add_column("交易日期", style="cyan")
        table.add_column("代码", style="magenta")
        table.add_column("开盘", style="green")
        table.add_column("最高", style="green")
        table.add_column("最低", style="red")
        table.add_column("收盘", style="green")
        table.add_column("涨跌幅", style="yellow")
        table.add_column("成交量", style="blue")
        
        for _, row in df.iterrows():
            table.add_row(
                str(row['trade_date']),
                str(row['code']),
                f"{row['open_price']:.2f}" if pd.notna(row['open_price']) else "N/A",
                f"{row['high_price']:.2f}" if pd.notna(row['high_price']) else "N/A",
                f"{row['low_price']:.2f}" if pd.notna(row['low_price']) else "N/A",
                f"{row['latest_price']:.2f}" if pd.notna(row['latest_price']) else "N/A",
                f"{row['change_percent']:.2f}%" if pd.notna(row['change_percent']) else "N/A",
                f"{row['volume']:,.0f}" if pd.notna(row['volume']) else "N/A"
            )
        console.print(table)
        
        # 检查日期范围
        query_range = """
        SELECT 
            MIN(trade_date) as min_date,
            MAX(trade_date) as max_date,
            COUNT(*) as total_count
        FROM stock_realtime
        WHERE code = '000001'
        """
        range_df = pd.read_sql(query_range, conn)
        if not range_df.empty:
            row = range_df.iloc[0]
            console.print(f"\n[cyan]数据范围: {row['min_date']} ~ {row['max_date']}[/cyan]")
            console.print(f"[cyan]总记录数: {row['total_count']} 条[/cyan]")
    
    conn.close()

if __name__ == '__main__':
    main()

