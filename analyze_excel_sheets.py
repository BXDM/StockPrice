#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
from rich.console import Console
from rich.table import Table

console = Console()
FILE_PATH = r"C:\Users\BXDM\Downloads\沪深主板跨年.xlsx"

def analyze_all_sheets():
    """分析所有sheet"""
    try:
        excel_file = pd.ExcelFile(FILE_PATH)
        sheet_names = excel_file.sheet_names
        
        console.print(f"[bold cyan]Excel文件: {FILE_PATH}[/bold cyan]")
        console.print(f"[green]Sheet数量: {len(sheet_names)}[/green]")
        console.print(f"[green]Sheet名称: {', '.join(sheet_names)}[/green]\n")
        
        for sheet_name in sheet_names:
            console.print(f"[bold yellow]{'='*70}[/bold yellow]")
            console.print(f"[bold yellow]Sheet: {sheet_name}[/bold yellow]")
            console.print(f"[bold yellow]{'='*70}[/bold yellow]\n")
            
            # 读取前10行分析结构
            df_raw = pd.read_excel(FILE_PATH, sheet_name=sheet_name, header=None, nrows=10)
            
            console.print(f"[cyan]数据维度:[/cyan] {df_raw.shape[0]} 行 × {df_raw.shape[1]} 列\n")
            
            # 分析前几行
            console.print("[cyan]前5行结构:[/cyan]")
            for i in range(min(5, df_raw.shape[0])):
                first_cols = [str(x)[:20] if pd.notna(x) else 'NaN' for x in df_raw.iloc[i, :10].values]
                console.print(f"  第{i}行: {', '.join(first_cols)}...")
            
            # 检查第1行有哪些不同的指标
            if df_raw.shape[0] > 1:
                indicators = set()
                for col_idx in range(min(100, df_raw.shape[1])):
                    val = df_raw.iloc[1, col_idx]
                    if pd.notna(val) and isinstance(val, str) and val not in ['', 'NaN']:
                        indicators.add(val)
                if indicators:
                    console.print(f"\n[cyan]发现的指标类型:[/cyan] {', '.join(sorted(indicators))}")
            
            # 检查第2行的股票代码模式
            if df_raw.shape[0] > 2:
                stock_codes = []
                for col_idx in range(min(200, df_raw.shape[1])):
                    val = df_raw.iloc[2, col_idx]
                    if pd.notna(val) and isinstance(val, str) and ('.SH' in val or '.SZ' in val):
                        stock_codes.append(val)
                if stock_codes:
                    console.print(f"[cyan]股票代码示例 (前10个):[/cyan] {', '.join(stock_codes[:10])}")
                    console.print(f"[cyan]股票代码总数:[/cyan] {len(stock_codes)}")
            
            # 分析列结构：可能是多个指标横向排列
            console.print(f"\n[cyan]列结构分析:[/cyan]")
            
            # 检查第1行（指标行）的变化点
            if df_raw.shape[0] > 1:
                indicators_found = []
                last_indicator = None
                indicator_ranges = {}
                
                for col_idx in range(min(500, df_raw.shape[1])):
                    val = df_raw.iloc[1, col_idx]
                    if pd.notna(val) and isinstance(val, str):
                        if val != last_indicator:
                            if last_indicator is not None:
                                indicator_ranges[last_indicator] = indicator_ranges.get(last_indicator, []) + [col_idx]
                            last_indicator = val
                            if val not in indicators_found:
                                indicators_found.append(val)
                
                console.print(f"  发现的指标顺序: {', '.join(indicators_found[:10])}")
                
                # 估算每个指标的列数
                if len(indicators_found) > 0:
                    estimated_cols_per_indicator = df_raw.shape[1] // len(indicators_found)
                    console.print(f"  估算每指标列数: ~{estimated_cols_per_indicator:,}")
                    console.print(f"  估算股票数量: ~{estimated_cols_per_indicator - 1:,} (减去时间列)")
            
            # 读取完整数据（跳过前4行）
            console.print(f"\n[yellow]读取完整数据...[/yellow]")
            try:
                df_data = pd.read_excel(FILE_PATH, sheet_name=sheet_name, header=None, skiprows=4)
                
                # 获取列名（第3行）
                df_header = pd.read_excel(FILE_PATH, sheet_name=sheet_name, header=None, nrows=4)
                
                console.print(f"  数据行数: {len(df_data):,}")
                console.print(f"  数据列数: {len(df_data.columns)}")
                
                # 检查日期范围
                if len(df_data) > 0:
                    first_col = df_data.iloc[:, 0]
                    dates = pd.to_datetime(first_col, errors='coerce')
                    valid_dates = dates.dropna()
                    if len(valid_dates) > 0:
                        console.print(f"  日期范围: {valid_dates.min()} ~ {valid_dates.max()}")
                        console.print(f"  交易日数: {len(valid_dates)}")
                
            except Exception as e:
                console.print(f"  [red]读取完整数据失败: {e}[/red]")
            
            console.print()
        
    except Exception as e:
        console.print(f"[red]分析失败: {e}[/red]")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    analyze_all_sheets()

