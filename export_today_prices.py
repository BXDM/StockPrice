#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出指定股票代码今日收盘价"""

import pandas as pd
import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.table import Table
from datetime import datetime

console = Console()

def connect_mysql():
    """连接MySQL"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        return conn
    except Exception as e:
        console.print(f"[red]MySQL连接失败: {e}[/red]")
        return None

def export_today_prices(codes, output_file_csv, output_file_xlsx):
    """导出今日收盘价"""
    # 去重并排序
    codes = sorted(list(set(codes)))
    
    console.print(f"[cyan]股票数量: {len(codes)} 只[/cyan]")
    console.print(f"[cyan]股票代码: {', '.join(codes)}[/cyan]")
    
    conn = connect_mysql()
    if not conn:
        return False
    
    try:
        # 先获取最新交易日
        query_latest_date = """
        SELECT MAX(trade_date) as latest_date
        FROM stock_realtime
        WHERE code IN ({})
        """.format(','.join(['%s'] * len(codes)))
        
        date_df = pd.read_sql(query_latest_date, conn, params=codes)
        latest_date = date_df.iloc[0]['latest_date'] if not date_df.empty else None
        
        if not latest_date:
            console.print("[red]未找到数据[/red]")
            return False
        
        console.print(f"[green]最新交易日: {latest_date}[/green]")
        
        # 查询今日收盘价
        query = """
        SELECT 
            code,
            trade_date,
            latest_price AS close_price,
            open_price,
            high_price,
            low_price,
            change_percent AS pct_chg,
            change_amount AS `change`,
            volume
        FROM stock_realtime
        WHERE code IN ({})
        AND trade_date = %s
        ORDER BY code
        """.format(','.join(['%s'] * len(codes)))
        
        params = codes + [latest_date]
        df = pd.read_sql(query, conn, params=params)
        
        if df.empty:
            console.print(f"[red]未找到 {latest_date} 的数据[/red]")
            return False
        
        # 显示结果
        table = Table(title=f"股票收盘价数据（{latest_date}）")
        table.add_column("代码", style="cyan")
        table.add_column("交易日期", style="magenta")
        table.add_column("收盘价", style="green", justify="right")
        table.add_column("开盘价", style="green", justify="right")
        table.add_column("最高价", style="green", justify="right")
        table.add_column("最低价", style="red", justify="right")
        table.add_column("涨跌幅", style="yellow", justify="right")
        table.add_column("涨跌额", style="yellow", justify="right")
        table.add_column("成交量", style="blue", justify="right")
        
        for _, row in df.iterrows():
            table.add_row(
                str(row['code']),
                str(row['trade_date']),
                f"{row['close_price']:.2f}" if pd.notna(row['close_price']) else "N/A",
                f"{row['open_price']:.2f}" if pd.notna(row['open_price']) else "N/A",
                f"{row['high_price']:.2f}" if pd.notna(row['high_price']) else "N/A",
                f"{row['low_price']:.2f}" if pd.notna(row['low_price']) else "N/A",
                f"{row['pct_chg']:.2f}%" if pd.notna(row['pct_chg']) else "N/A",
                f"{row['change']:.2f}" if pd.notna(row['change']) else "N/A",
                f"{row['volume']:,.0f}" if pd.notna(row['volume']) else "N/A"
            )
        
        console.print("\n")
        console.print(table)
        
        # 检查是否有缺失的股票
        found_codes = set(df['code'].astype(str).tolist())
        missing_codes = set(codes) - found_codes
        if missing_codes:
            console.print(f"\n[yellow]以下股票未找到数据: {', '.join(sorted(missing_codes))}[/yellow]")
        
        # 准备导出数据（只保留收盘价相关字段）
        export_df = df[['code', 'trade_date', 'close_price', 'pct_chg', 'change', 'volume']].copy()
        export_df.columns = ['代码', '交易日期', '收盘价', '涨跌幅', '涨跌额', '成交量']
        
        # 格式化数据
        export_df['收盘价'] = export_df['收盘价'].apply(lambda x: round(x, 2) if pd.notna(x) else None)
        export_df['涨跌幅'] = export_df['涨跌幅'].apply(lambda x: round(x, 2) if pd.notna(x) else None)
        export_df['涨跌额'] = export_df['涨跌额'].apply(lambda x: round(x, 2) if pd.notna(x) else None)
        
        # 导出CSV
        export_df.to_csv(output_file_csv, index=False, encoding='utf-8-sig', float_format='%.2f')
        console.print(f"\n[green][OK] 数据已导出到: {output_file_csv}[/green]")
        console.print(f"共 {len(export_df)} 条记录")
        
        # 导出Excel
        try:
            export_df.to_excel(output_file_xlsx, index=False, engine='openpyxl')
            console.print(f"[green][OK] 数据已导出到: {output_file_xlsx}[/green]")
        except ImportError:
            console.print("[yellow][提示] 安装 openpyxl 可导出Excel格式 (pip install openpyxl)[/yellow]")
        except Exception as e:
            console.print(f"[yellow][警告] Excel导出失败: {e}[/yellow]")
        
        return True
        
    except Exception as e:
        console.print(f"[red]查询失败: {e}[/red]")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()

def main():
    # 股票代码列表（去重）
    codes = [
        '002911', '605117', '000333', '000977', '002460', '002050',
        '600580', '605377', '600548', '000592', '600900', '000429',
        '601398', '002596'
    ]
    
    # 生成输出文件名（使用当前日期）
    today = datetime.now().strftime('%Y%m%d')
    output_file_csv = f'stock_prices_{today}.csv'
    output_file_xlsx = f'stock_prices_{today}.xlsx'
    
    console.print("[bold cyan]导出股票今日收盘价数据[/bold cyan]")
    console.print("=" * 60)
    
    export_today_prices(codes, output_file_csv, output_file_xlsx)

if __name__ == '__main__':
    main()

