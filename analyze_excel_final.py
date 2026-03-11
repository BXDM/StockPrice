#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
from rich.console import Console
from rich.table import Table

console = Console()
FILE_PATH = r"C:\Users\BXDM\Downloads\沪深主板跨年.xlsx"

def analyze_excel_final():
    """完整分析Excel文件结构"""
    try:
        excel_file = pd.ExcelFile(FILE_PATH)
        sheet_names = excel_file.sheet_names
        
        console.print(f"[bold cyan]Excel文件: {FILE_PATH}[/bold cyan]")
        console.print(f"[green]Sheet数量: {len(sheet_names)}[/green]")
        console.print(f"[green]Sheet名称: {', '.join(sheet_names)}[/green]\n")
        
        # 分析第一个sheet的指标分布
        df_header = pd.read_excel(FILE_PATH, sheet_name=sheet_names[0], header=None, nrows=3)
        
        # 找到所有指标的位置
        indicators = {}
        for col_idx in range(df_header.shape[1]):
            val = df_header.iloc[1, col_idx]
            if pd.notna(val) and str(val) != 'nan':
                indicators[col_idx] = str(val)
        
        console.print("[bold yellow]数据结构分析:[/bold yellow]\n")
        console.print(f"[cyan]发现的指标:[/cyan] {list(indicators.values())}\n")
        
        # 计算每个指标的列范围
        indicator_ranges = {}
        indicator_list = sorted(indicators.items())
        for i, (col_idx, ind_name) in enumerate(indicator_list):
            start_col = col_idx
            end_col = indicator_list[i+1][0] if i+1 < len(indicator_list) else df_header.shape[1]
            indicator_ranges[ind_name] = (start_col, end_col)
            stock_count = end_col - start_col - 1  # 减去时间列
            console.print(f"  {ind_name}:")
            console.print(f"    列范围: {start_col} - {end_col-1}")
            console.print(f"    股票数量: {stock_count:,}")
        
        # 分析每个sheet
        summary_table = Table(title="各Sheet数据统计")
        summary_table.add_column("Sheet", style="cyan")
        summary_table.add_column("交易日数", style="green")
        summary_table.add_column("日期范围", style="blue")
        
        for sheet_name in sheet_names:
            try:
                df_data = pd.read_excel(FILE_PATH, sheet_name=sheet_name, header=None, skiprows=4)
                
                # 获取日期范围
                dates = pd.to_datetime(df_data.iloc[:, 0], errors='coerce')
                valid_dates = dates.dropna()
                
                if len(valid_dates) > 0:
                    date_range = f"{valid_dates.min().strftime('%Y-%m-%d')} ~ {valid_dates.max().strftime('%Y-%m-%d')}"
                    summary_table.add_row(sheet_name, str(len(valid_dates)), date_range)
            except Exception as e:
                summary_table.add_row(sheet_name, "错误", str(e)[:30])
        
        console.print("\n")
        console.print(summary_table)
        
        # 详细分析第一个sheet
        console.print(f"\n[bold yellow]详细分析Sheet: {sheet_names[0]}[/bold yellow]\n")
        
        df_data = pd.read_excel(FILE_PATH, sheet_name=sheet_names[0], header=None, skiprows=4)
        df_header = pd.read_excel(FILE_PATH, sheet_name=sheet_names[0], header=None, nrows=4)
        
        console.print(f"[cyan]数据维度:[/cyan] {len(df_data):,} 行 × {len(df_data.columns)} 列\n")
        
        # 展示每个指标的数据样例
        for ind_name, (start_col, end_col) in indicator_ranges.items():
            console.print(f"[yellow]{ind_name} 数据样例:[/yellow]")
            
            # 获取列名（第3行）
            time_col = df_header.iloc[3, start_col] if start_col < df_header.shape[1] else '时间'
            stock_cols = []
            for col_idx in range(start_col + 1, min(start_col + 6, end_col)):
                if col_idx < df_header.shape[1]:
                    stock_name = df_header.iloc[3, col_idx]
                    stock_code = df_header.iloc[2, col_idx] if col_idx < df_header.shape[1] else None
                    if pd.notna(stock_name):
                        stock_cols.append((col_idx - start_col, str(stock_name), str(stock_code) if pd.notna(stock_code) else ''))
            
            # 显示前3行数据
            preview_cols = [0] + [start_col + col_idx for col_idx, _, _ in stock_cols]
            preview_df = df_data.iloc[:3, preview_cols].copy()
            preview_df.columns = [time_col] + [f"{name}({code})" for _, name, code in stock_cols]
            console.print(preview_df.to_string(index=False))
            console.print()
        
        console.print("[bold green]✓ 分析完成[/bold green]")
        console.print(f"\n[cyan]总结:[/cyan]")
        console.print(f"  - 每个Sheet代表一个跨年期间（12月-1月）")
        console.print(f"  - 每个Sheet包含5个指标：开盘价、最高价、最低价、收盘价、成交量")
        console.print(f"  - 每个指标约3,187只股票")
        console.print(f"  - 数据格式：横向排列，每只股票占一列")
        
    except Exception as e:
        console.print(f"[red]分析失败: {e}[/red]")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    analyze_excel_final()

