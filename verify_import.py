#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.table import Table

console = Console()

def verify_import():
    """验证导入的数据"""
    conn = pymysql.connect(**MYSQL_CONFIG)
    cursor = conn.cursor()
    
    # 统计导入的记录数
    cursor.execute("SELECT COUNT(*) FROM stock_realtime WHERE source = 'excel_import'")
    total_count = cursor.fetchone()[0]
    
    # 日期范围
    cursor.execute("SELECT MIN(trade_date), MAX(trade_date) FROM stock_realtime WHERE source = 'excel_import'")
    min_date, max_date = cursor.fetchone()
    
    # 按日期统计
    cursor.execute("""
        SELECT trade_date, COUNT(DISTINCT code) as stock_count, COUNT(*) as record_count
        FROM stock_realtime 
        WHERE source = 'excel_import'
        GROUP BY trade_date 
        ORDER BY trade_date
    """)
    date_stats = cursor.fetchall()
    
    # 按Sheet年份统计
    cursor.execute("""
        SELECT 
            CASE 
                WHEN trade_date >= '2019-12-01' AND trade_date < '2020-02-01' THEN '2019-2020'
                WHEN trade_date >= '2020-12-01' AND trade_date < '2021-02-01' THEN '2020-2021'
                WHEN trade_date >= '2021-12-01' AND trade_date < '2022-02-01' THEN '2021-2022'
                WHEN trade_date >= '2022-12-01' AND trade_date < '2023-02-01' THEN '2022-2023'
                WHEN trade_date >= '2023-12-01' AND trade_date < '2024-02-01' THEN '2023-2024'
                WHEN trade_date >= '2024-12-01' AND trade_date < '2025-02-01' THEN '2024-2025'
                ELSE '其他'
            END as period,
            COUNT(DISTINCT code) as stock_count,
            COUNT(*) as record_count
        FROM stock_realtime
        WHERE source = 'excel_import'
        GROUP BY period
        ORDER BY period
    """)
    period_stats = cursor.fetchall()
    
    # 数据完整性检查
    cursor.execute("""
        SELECT 
            COUNT(*) as total,
            SUM(CASE WHEN open_price IS NOT NULL THEN 1 ELSE 0 END) as has_open,
            SUM(CASE WHEN high_price IS NOT NULL THEN 1 ELSE 0 END) as has_high,
            SUM(CASE WHEN low_price IS NOT NULL THEN 1 ELSE 0 END) as has_low,
            SUM(CASE WHEN latest_price IS NOT NULL THEN 1 ELSE 0 END) as has_close,
            SUM(CASE WHEN volume IS NOT NULL THEN 1 ELSE 0 END) as has_volume
        FROM stock_realtime
        WHERE source = 'excel_import'
    """)
    completeness = cursor.fetchone()
    
    console.print("[bold cyan]Excel导入数据验证[/bold cyan]\n")
    
    # 总体统计
    table = Table(title="总体统计")
    table.add_column("项目", style="cyan")
    table.add_column("数值", style="green")
    
    table.add_row("总记录数", f"{total_count:,}")
    table.add_row("日期范围", f"{min_date} ~ {max_date}")
    table.add_row("交易日数", str(len(date_stats)))
    
    console.print(table)
    
    # 按期间统计
    console.print("\n[cyan]按期间统计:[/cyan]")
    period_table = Table()
    period_table.add_column("期间", style="cyan")
    period_table.add_column("股票数", style="green")
    period_table.add_column("记录数", style="yellow")
    
    for period, stock_count, record_count in period_stats:
        period_table.add_row(period, f"{stock_count:,}", f"{record_count:,}")
    
    console.print(period_table)
    
    # 数据完整性
    console.print("\n[cyan]数据完整性:[/cyan]")
    comp_table = Table()
    comp_table.add_column("指标", style="cyan")
    comp_table.add_column("有数据", style="green")
    comp_table.add_column("完整率", style="yellow")
    
    total = completeness[0]
    comp_table.add_row("开盘价", f"{completeness[1]:,}", f"{completeness[1]/total*100:.1f}%")
    comp_table.add_row("最高价", f"{completeness[2]:,}", f"{completeness[2]/total*100:.1f}%")
    comp_table.add_row("最低价", f"{completeness[3]:,}", f"{completeness[3]/total*100:.1f}%")
    comp_table.add_row("收盘价", f"{completeness[4]:,}", f"{completeness[4]/total*100:.1f}%")
    comp_table.add_row("成交量", f"{completeness[5]:,}", f"{completeness[5]/total*100:.1f}%")
    
    console.print(comp_table)
    
    # 样例数据
    console.print("\n[cyan]样例数据（最新5条）:[/cyan]")
    cursor.execute("""
        SELECT trade_date, code, open_price, high_price, low_price, latest_price, volume
        FROM stock_realtime
        WHERE source = 'excel_import'
        ORDER BY trade_date DESC, code
        LIMIT 5
    """)
    sample_table = Table()
    sample_table.add_column("日期", style="cyan")
    sample_table.add_column("代码", style="green")
    sample_table.add_column("开盘", style="yellow")
    sample_table.add_column("最高", style="yellow")
    sample_table.add_column("最低", style="yellow")
    sample_table.add_column("收盘", style="yellow")
    sample_table.add_column("成交量", style="blue")
    
    for row in cursor.fetchall():
        sample_table.add_row(
            str(row[0]),
            str(row[1]),
            f"{row[2]:.2f}" if row[2] else "N/A",
            f"{row[3]:.2f}" if row[3] else "N/A",
            f"{row[4]:.2f}" if row[4] else "N/A",
            f"{row[5]:.2f}" if row[5] else "N/A",
            f"{row[6]:,.0f}" if row[6] else "N/A"
        )
    
    console.print(sample_table)
    
    cursor.close()
    conn.close()
    
    console.print("\n[bold green]✓ 验证完成[/bold green]")

if __name__ == "__main__":
    verify_import()

