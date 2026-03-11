#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""详细检查000001代码对应的数据"""

import pymysql
from mysql_config import MYSQL_CONFIG
import pandas as pd
from rich.console import Console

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
    conn = connect_mysql()
    if not conn:
        return
    
    # 检查stock_info表中000001的名称
    query_info = "SELECT code, short_name FROM stock_info WHERE code = '000001'"
    df_info = pd.read_sql(query_info, conn)
    
    if not df_info.empty:
        console.print(f"[cyan]stock_info表中的信息:[/cyan]")
        console.print(df_info)
    else:
        console.print("[yellow]stock_info表中未找到000001[/yellow]")
    
    # 检查stock_realtime表中的数据样本
    query_realtime = """
    SELECT 
        trade_date,
        code,
        open_price,
        high_price,
        low_price,
        latest_price,
        volume,
        change_percent
    FROM stock_realtime
    WHERE code = '000001'
    ORDER BY trade_date DESC
    LIMIT 5
    """
    df_realtime = pd.read_sql(query_realtime, conn)
    
    console.print(f"\n[cyan]stock_realtime表中的数据样本:[/cyan]")
    console.print(df_realtime)
    
    # 检查是否有其他指数代码
    query_index = """
    SELECT DISTINCT code 
    FROM stock_realtime 
    WHERE code LIKE '00000%' OR code LIKE '399%'
    ORDER BY code
    LIMIT 20
    """
    df_codes = pd.read_sql(query_index, conn)
    console.print(f"\n[cyan]可能的指数代码:[/cyan]")
    console.print(df_codes)
    
    conn.close()

if __name__ == '__main__':
    main()


