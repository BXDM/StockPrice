#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.table import Table
from rich import box

console = Console()

def analyze_black_swan_period():
    """分析2023-2024黑天鹅期间的表现"""
    conn = pymysql.connect(**MYSQL_CONFIG)
    
    # 获取2023-2024期间的数据
    query = """
    SELECT trade_date, code, open_price, high_price, low_price, latest_price, volume
    FROM stock_realtime
    WHERE trade_date >= '2023-12-01' AND trade_date <= '2024-01-31'
    AND open_price IS NOT NULL AND latest_price IS NOT NULL
    ORDER BY trade_date, code
    """
    
    df = pd.read_sql(query, conn)
    
    # 计算每只股票的表现
    results = []
    for code in df['code'].unique():
        stock_df = df[df['code'] == code].sort_values('trade_date')
        if len(stock_df) < 2:
            continue
        
        first_open = stock_df.iloc[0]['open_price']
        last_close = stock_df.iloc[-1]['latest_price']
        
        if pd.isna(first_open) or pd.isna(last_close) or first_open == 0:
            continue
        
        total_return = (last_close - first_open) / first_open * 100
        max_price = stock_df['high_price'].max()
        min_price = stock_df['low_price'].min()
        max_drawdown = (min_price - max_price) / max_price * 100 if pd.notna(max_price) and pd.notna(min_price) else None
        
        results.append({
            'code': code,
            'return': total_return,
            'max_drawdown': max_drawdown
        })
    
    result_df = pd.DataFrame(results)
    
    # 找出抗跌的股票（收益为正或跌幅小于5%）
    resistant = result_df[result_df['return'] > -5].sort_values('return', ascending=False).head(30)
    
    console.print("[bold yellow]2023-2024期间抗跌股票TOP30[/bold yellow]\n")
    
    table = Table(box=box.ROUNDED)
    table.add_column("排名", style="cyan")
    table.add_column("代码", style="green")
    table.add_column("收益率", style="yellow")
    table.add_column("最大回撤", style="red")
    
    for idx, (_, row) in enumerate(resistant.iterrows(), 1):
        cursor = conn.cursor()
        cursor.execute("SELECT short_name FROM stock_info WHERE code = %s", (row['code'],))
        name_result = cursor.fetchone()
        name = name_result[0] if name_result else row['code']
        cursor.close()
        
        return_color = "green" if row['return'] > 0 else "yellow"
        table.add_row(
            str(idx),
            f"{row['code']} ({name})",
            f"[{return_color}]{row['return']:.2f}%[/{return_color}]",
            f"{row['max_drawdown']:.2f}%" if pd.notna(row['max_drawdown']) else "N/A"
        )
    
    console.print(table)
    
    conn.close()

if __name__ == "__main__":
    analyze_black_swan_period()

