#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证上证指数数据"""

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

def main():
    console.print("[bold cyan]验证上证指数数据[/bold cyan]")
    console.print("=" * 60)
    
    conn = connect_mysql()
    if not conn:
        return
    
    # 检查多个可能的代码
    codes_to_check = ['SH000001', 'sh000001', '000001', '1.000001']
    
    found_data = False
    
    for code in codes_to_check:
        console.print(f"\n[cyan]检查代码: {code}[/cyan]")
        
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
        LIMIT 5
        """
        
        try:
            df = pd.read_sql(query, conn, params=(code,))
            
            if not df.empty:
                found_data = True
                console.print(f"[green]找到 {len(df)} 条记录（显示最近5条）[/green]")
                
                # 检查总记录数
                count_query = "SELECT COUNT(*) as cnt FROM stock_realtime WHERE code = %s"
                count_df = pd.read_sql(count_query, conn, params=(code,))
                total_count = count_df.iloc[0]['cnt'] if not count_df.empty else 0
                
                # 检查日期范围
                range_query = """
                SELECT 
                    MIN(trade_date) as min_date,
                    MAX(trade_date) as max_date
                FROM stock_realtime
                WHERE code = %s
                """
                range_df = pd.read_sql(range_query, conn, params=(code,))
                
                table = Table(title=f"代码 {code} 的数据（最近5条）")
                table.add_column("交易日期", style="cyan")
                table.add_column("代码", style="magenta")
                table.add_column("开盘", style="green", justify="right")
                table.add_column("最高", style="green", justify="right")
                table.add_column("最低", style="red", justify="right")
                table.add_column("收盘", style="green", justify="right")
                table.add_column("涨跌幅", style="yellow", justify="right")
                table.add_column("成交量", style="blue", justify="right")
                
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
                
                if not range_df.empty:
                    row = range_df.iloc[0]
                    console.print(f"[cyan]总记录数: {total_count} 条[/cyan]")
                    console.print(f"[cyan]日期范围: {row['min_date']} ~ {row['max_date']}[/cyan]")
                
                # 判断是否是真正的指数数据（价格应该在合理范围内）
                if pd.notna(df['latest_price'].iloc[0]):
                    price = df['latest_price'].iloc[0]
                    if 2000 < price < 5000:
                        console.print(f"[green][OK] 这是上证指数数据（价格范围正常：{price:.2f}）[/green]")
                    else:
                        console.print(f"[yellow][WARN] 价格异常（{price:.2f}），可能是股票而非指数[/yellow]")
                
                break  # 找到数据就退出
            else:
                console.print(f"[yellow]未找到数据[/yellow]")
        except Exception as e:
            console.print(f"[red]查询失败: {e}[/red]")
    
    if not found_data:
        console.print("\n[red]未找到上证指数数据！[/red]")
        console.print("[yellow]建议运行: python fetch_index_data.py[/yellow]")
    else:
        console.print("\n[bold green][OK] 上证指数数据存在[/bold green]")
    
    conn.close()

if __name__ == '__main__':
    main()

