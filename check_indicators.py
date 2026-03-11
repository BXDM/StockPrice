#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
from rich.console import Console

console = Console()
FILE_PATH = r"C:\Users\BXDM\Downloads\沪深主板跨年.xlsx"

def check_indicators():
    """检查指标分布"""
    sheet_name = '2019-2020'
    
    # 读取前3行
    df = pd.read_excel(FILE_PATH, sheet_name=sheet_name, header=None, nrows=3)
    
    console.print(f"[bold cyan]分析Sheet: {sheet_name}[/bold cyan]\n")
    console.print(f"总列数: {df.shape[1]:,}\n")
    
    # 检查第1行（指标行）的所有非空值
    console.print("[yellow]检查第1行（指标行）的非空值...[/yellow]")
    indicators = {}
    for col_idx in range(df.shape[1]):
        val = df.iloc[1, col_idx]
        if pd.notna(val) and str(val) != 'nan':
            val_str = str(val)
            if val_str not in indicators:
                indicators[val_str] = []
            indicators[val_str].append(col_idx)
    
    console.print(f"\n发现的指标: {list(indicators.keys())}")
    for ind_name, positions in indicators.items():
        console.print(f"  {ind_name}: 出现在列 {positions[:10]}... (共{len(positions)}处)")
    
    # 检查是否有规律的分组
    if len(indicators) == 1:
        console.print("\n[yellow]只有一个指标，检查是否按列范围分组...[/yellow]")
        # 假设每3188列一个指标（15939/5 ≈ 3188）
        chunk_size = df.shape[1] // 5
        console.print(f"如果5个指标，每个约 {chunk_size} 列")
        
        # 检查不同列范围的第1行
        for i in range(5):
            start_col = i * chunk_size
            end_col = min((i+1) * chunk_size, df.shape[1])
            val = df.iloc[1, start_col] if start_col < df.shape[1] else None
            console.print(f"  列{start_col}-{end_col}: {val}")
    
    # 检查第2行（股票代码行）的分布
    console.print("\n[yellow]检查第2行（股票代码行）的分布...[/yellow]")
    stock_code_positions = []
    for col_idx in range(min(5000, df.shape[1])):
        val = df.iloc[2, col_idx]
        if pd.notna(val) and isinstance(val, str) and ('.SH' in val or '.SZ' in val):
            stock_code_positions.append((col_idx, val))
    
    console.print(f"前5000列中发现 {len(stock_code_positions)} 个股票代码")
    console.print(f"前10个: {stock_code_positions[:10]}")
    
    # 检查股票代码的间隔
    if len(stock_code_positions) > 1:
        intervals = []
        for i in range(1, min(20, len(stock_code_positions))):
            interval = stock_code_positions[i][0] - stock_code_positions[i-1][0]
            intervals.append(interval)
        console.print(f"股票代码间隔: {intervals}")
        
        # 检查是否有重复的股票代码组
        if len(stock_code_positions) > 100:
            first_group = [code for _, code in stock_code_positions[:100]]
            # 检查后面是否有重复
            for check_start in [3000, 6000, 9000, 12000]:
                if check_start < len(stock_code_positions):
                    check_group = [code for _, code in stock_code_positions[check_start:check_start+10]]
                    if check_group[:5] == first_group[:5]:
                        console.print(f"\n[green]发现重复模式！列{check_start}开始的股票代码与开头相同[/green]")
                        console.print(f"  开头: {first_group[:5]}")
                        console.print(f"  列{check_start}: {check_group[:5]}")

if __name__ == "__main__":
    check_indicators()

