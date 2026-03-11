#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查指定股票在MySQL和SQLite中的数据"""

import sqlite3
import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.table import Table
import pandas as pd

console = Console()
STOCK_NAME = "卧龙电驱"

def get_stock_code_from_mysql():
    """从MySQL获取股票代码"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        cursor = conn.cursor()
        cursor.execute("SELECT code FROM stock_info WHERE short_name LIKE %s OR company_name LIKE %s", 
                     (f'%{STOCK_NAME}%', f'%{STOCK_NAME}%'))
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        return result[0] if result else None
    except Exception as e:
        console.print(f"[red]查询MySQL股票代码失败: {e}[/red]")
        return None

def get_stock_code_from_sqlite():
    """从SQLite获取股票代码"""
    try:
        conn = sqlite3.connect('stock_data.db')
        cursor = conn.cursor()
        cursor.execute("SELECT code FROM stock_info WHERE short_name LIKE ? OR company_name LIKE ?", 
                     (f'%{STOCK_NAME}%', f'%{STOCK_NAME}%'))
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else None
    except Exception as e:
        console.print(f"[red]查询SQLite股票代码失败: {e}[/red]")
        return None

def check_mysql_realtime(code):
    """检查MySQL stock_realtime表中的数据"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        query = """
        SELECT COUNT(*) as total,
               MIN(trade_date) as min_date,
               MAX(trade_date) as max_date
        FROM stock_realtime
        WHERE code = %s
        """
        df = pd.read_sql(query, conn, params=(code,))
        conn.close()
        return df.iloc[0].to_dict()
    except Exception as e:
        console.print(f"[red]查询MySQL stock_realtime失败: {e}[/red]")
        return None

def check_sqlite_price(code):
    """检查SQLite stock_price表中的数据"""
    try:
        conn = sqlite3.connect('stock_data.db')
        query = """
        SELECT COUNT(*) as total,
               MIN(trade_date) as min_date,
               MAX(trade_date) as max_date
        FROM stock_price
        WHERE stock_code = ?
        """
        df = pd.read_sql_query(query, conn, params=(code,))
        conn.close()
        if not df.empty:
            return df.iloc[0].to_dict()
        return None
    except Exception as e:
        console.print(f"[red]查询SQLite stock_price失败: {e}[/red]")
        return None

def get_sample_data_mysql(code, limit=5):
    """获取MySQL样例数据"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        query = """
        SELECT trade_date, code, latest_price, change_percent, volume, turnover
        FROM stock_realtime
        WHERE code = %s
        ORDER BY trade_date DESC
        LIMIT %s
        """
        df = pd.read_sql(query, conn, params=(code, limit))
        conn.close()
        return df
    except Exception as e:
        console.print(f"[red]获取MySQL样例数据失败: {e}[/red]")
        return pd.DataFrame()

def get_sample_data_sqlite(code, limit=5):
    """获取SQLite样例数据"""
    try:
        conn = sqlite3.connect('stock_data.db')
        query = """
        SELECT trade_date, stock_code, close, pct_chg, volume, turnover
        FROM stock_price
        WHERE stock_code = ?
        ORDER BY trade_date DESC
        LIMIT ?
        """
        df = pd.read_sql_query(query, conn, params=(code, limit))
        conn.close()
        return df
    except Exception as e:
        console.print(f"[red]获取SQLite样例数据失败: {e}[/red]")
        return pd.DataFrame()

def main():
    console.print(f"[bold cyan]检查股票: {STOCK_NAME}[/bold cyan]\n")
    
    # 获取股票代码
    console.print("[yellow]正在查询股票代码...[/yellow]")
    mysql_code = get_stock_code_from_mysql()
    sqlite_code = get_stock_code_from_sqlite()
    
    if mysql_code:
        console.print(f"[green]✓[/green] MySQL中找到股票代码: [bold]{mysql_code}[/bold]")
    else:
        console.print(f"[red]✗[/red] MySQL中未找到股票代码")
    
    if sqlite_code:
        console.print(f"[green]✓[/green] SQLite中找到股票代码: [bold]{sqlite_code}[/bold]")
    else:
        console.print(f"[red]✗[/red] SQLite中未找到股票代码")
    
    if not mysql_code and not sqlite_code:
        console.print("\n[red]未找到该股票，请检查股票名称是否正确[/red]")
        return
    
    code = mysql_code or sqlite_code
    console.print(f"\n使用股票代码: [bold]{code}[/bold]\n")
    
    # 检查stock_info表
    console.print("[yellow]检查 stock_info 表...[/yellow]")
    table = Table(title="stock_info 表对比")
    table.add_column("数据源", style="cyan")
    table.add_column("状态", style="magenta")
    
    if mysql_code:
        table.add_row("MySQL", "✓ 存在")
    else:
        table.add_row("MySQL", "✗ 不存在")
    
    if sqlite_code:
        table.add_row("SQLite", "✓ 存在")
    else:
        table.add_row("SQLite", "✗ 不存在")
    
    console.print(table)
    
    # 检查stock_realtime/stock_price表
    console.print("\n[yellow]检查 stock_realtime/stock_price 表...[/yellow]")
    
    mysql_data = check_mysql_realtime(code)
    sqlite_data = check_sqlite_price(code)
    
    table = Table(title="交易数据对比")
    table.add_column("数据源", style="cyan")
    table.add_column("总记录数", style="green")
    table.add_column("最早日期", style="blue")
    table.add_column("最新日期", style="blue")
    
    if mysql_data:
        table.add_row(
            "MySQL (stock_realtime)",
            f"{mysql_data['total']:,}",
            str(mysql_data['min_date']) if mysql_data['min_date'] else "N/A",
            str(mysql_data['max_date']) if mysql_data['max_date'] else "N/A"
        )
    else:
        table.add_row("MySQL (stock_realtime)", "✗ 查询失败", "-", "-")
    
    if sqlite_data:
        table.add_row(
            "SQLite (stock_price)",
            f"{sqlite_data['total']:,}",
            str(sqlite_data['min_date']) if sqlite_data['min_date'] else "N/A",
            str(sqlite_data['max_date']) if sqlite_data['max_date'] else "N/A"
        )
    else:
        table.add_row("SQLite (stock_price)", "✗ 查询失败", "-", "-")
    
    console.print(table)
    
    # 显示样例数据
    if mysql_data and mysql_data['total'] > 0:
        console.print("\n[yellow]MySQL 最新5条数据:[/yellow]")
        mysql_samples = get_sample_data_mysql(code, 5)
        if not mysql_samples.empty:
            console.print(mysql_samples.to_string(index=False))
    
    if sqlite_data and sqlite_data['total'] > 0:
        console.print("\n[yellow]SQLite 最新5条数据:[/yellow]")
        sqlite_samples = get_sample_data_sqlite(code, 5)
        if not sqlite_samples.empty:
            console.print(sqlite_samples.to_string(index=False))
    
    # 对比总结
    console.print("\n[bold]对比总结:[/bold]")
    if mysql_code and sqlite_code:
        console.print("[green]✓ stock_info 表: 两地都存在[/green]")
    elif mysql_code:
        console.print("[yellow]⚠ stock_info 表: 仅MySQL存在[/yellow]")
    elif sqlite_code:
        console.print("[yellow]⚠ stock_info 表: 仅SQLite存在[/yellow]")
    
    if mysql_data and sqlite_data:
        mysql_count = mysql_data['total']
        sqlite_count = sqlite_data['total']
        if mysql_count == sqlite_count:
            console.print(f"[green]✓ 交易数据: 两地数据量一致 ({mysql_count:,} 条)[/green]")
        else:
            diff = mysql_count - sqlite_count
            console.print(f"[yellow]⚠ 交易数据: 数据量不一致 (MySQL: {mysql_count:,}, SQLite: {sqlite_count:,}, 差异: {diff:,})[/yellow]")
    elif mysql_data:
        console.print(f"[yellow]⚠ 交易数据: 仅MySQL存在 ({mysql_data['total']:,} 条)[/yellow]")
    elif sqlite_data:
        console.print(f"[yellow]⚠ 交易数据: 仅SQLite存在 ({sqlite_data['total']:,} 条)[/yellow]")
    else:
        console.print("[red]✗ 交易数据: 两地都不存在[/red]")

if __name__ == "__main__":
    main()

