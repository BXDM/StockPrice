#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
from rich.console import Console
from rich.table import Table

console = Console()
FILE_PATH = r"C:\Users\BXDM\Downloads\沪深主板跨年.xlsx"

def analyze_excel():
    """详细分析Excel文件结构"""
    try:
        # 读取前几行来理解结构
        df_raw = pd.read_excel(FILE_PATH, header=None, nrows=100)
        
        console.print(f"[bold cyan]Excel文件: {FILE_PATH}[/bold cyan]")
        console.print(f"[green]总列数: {df_raw.shape[1]:,}[/green]")
        console.print(f"[green]总行数: {df_raw.shape[0]} (前100行)[/green]\n")
        
        # 分析前几行的结构
        console.print("[bold yellow]文件结构分析:[/bold yellow]\n")
        
        # 第0行：标题
        console.print(f"[cyan]第0行 (标题):[/cyan] {df_raw.iloc[0, 0]}")
        
        # 第1行：指标名称
        indicator = df_raw.iloc[1, 0]
        console.print(f"[cyan]第1行 (指标):[/cyan] {indicator}")
        
        # 第2行：数据源和股票代码
        console.print(f"\n[cyan]第2行 (数据源和股票代码):[/cyan]")
        stock_codes = []
        for col_idx in range(1, min(21, df_raw.shape[1])):  # 只看前20列
            val = df_raw.iloc[2, col_idx]
            if pd.notna(val) and isinstance(val, str) and ('.SH' in val or '.SZ' in val):
                stock_codes.append(val)
        console.print(f"  前20列中的股票代码: {', '.join(stock_codes[:10])}...")
        console.print(f"  发现股票代码数量: {len(stock_codes)} (仅前20列)")
        
        # 第3行：列名（时间和股票名称）
        console.print(f"\n[cyan]第3行 (列名):[/cyan]")
        console.print(f"  第0列: {df_raw.iloc[3, 0]}")
        console.print(f"  第1-10列: {', '.join([str(x) for x in df_raw.iloc[3, 1:11].values if pd.notna(x)])}")
        
        # 第4行开始：实际数据
        console.print(f"\n[cyan]数据行 (第4行开始):[/cyan]")
        console.print(f"  第4行第0列 (日期): {df_raw.iloc[4, 0]}")
        console.print(f"  第4行第1-10列 (价格): {', '.join([str(x) for x in df_raw.iloc[4, 1:11].values if pd.notna(x)])}")
        
        # 统计股票数量
        total_stocks = 0
        for col_idx in range(1, df_raw.shape[1]):
            val = df_raw.iloc[2, col_idx]
            if pd.notna(val) and isinstance(val, str) and ('.SH' in val or '.SZ' in val):
                total_stocks += 1
        
        console.print(f"\n[bold green]统计信息:[/bold green]")
        console.print(f"  指标类型: {indicator}")
        console.print(f"  股票数量: {total_stocks:,}")
        console.print(f"  数据列数: {df_raw.shape[1] - 1} (除去时间列)")
        
        # 读取完整数据（跳过前4行作为表头）
        console.print(f"\n[yellow]读取完整数据...[/yellow]")
        df_data = pd.read_excel(FILE_PATH, header=None, skiprows=4)
        
        # 设置列名（处理重复）
        col_names = []
        seen = {}
        for col in range(df_data.shape[1]):
            if col < df_raw.shape[1]:
                name = str(df_raw.iloc[3, col]) if pd.notna(df_raw.iloc[3, col]) else f'Unnamed_{col}'
            else:
                name = f'Unnamed_{col}'
            
            # 处理重复列名
            if name in seen:
                seen[name] += 1
                name = f"{name}_{seen[name]}"
            else:
                seen[name] = 0
            
            col_names.append(name)
        
        df_data.columns = col_names
        
        # 重命名第一列为日期
        first_col = df_data.columns[0]
        if '时间' in first_col or 'trade_date' not in df_data.columns:
            df_data.rename(columns={first_col: 'trade_date'}, inplace=True)
        
        console.print(f"  数据行数: {len(df_data):,}")
        console.print(f"  数据列数: {len(df_data.columns)}")
        
        # 日期范围
        if 'trade_date' in df_data.columns:
            dates = pd.to_datetime(df_data['trade_date'], errors='coerce')
            valid_dates = dates.dropna()
            if len(valid_dates) > 0:
                console.print(f"  日期范围: {valid_dates.min()} ~ {valid_dates.max()}")
                console.print(f"  交易日数: {len(valid_dates)}")
        
        # 显示前几行数据
        console.print(f"\n[cyan]数据预览 (前5行，前10列):[/cyan]")
        preview_cols = ['trade_date'] + [col for col in df_data.columns[1:11] if col != 'trade_date']
        console.print(df_data[preview_cols].head().to_string())
        
        # 统计每列的非空值数量
        console.print(f"\n[cyan]数据完整性 (前20列):[/cyan]")
        table = Table(title="数据完整性统计")
        table.add_column("列名", style="cyan")
        table.add_column("非空值", style="green")
        table.add_column("空值", style="red")
        table.add_column("完整率", style="yellow")
        
        for col in df_data.columns[:20]:
            non_null = df_data[col].notna().sum()
            null_count = df_data[col].isna().sum()
            total = len(df_data)
            complete_rate = f"{non_null/total*100:.1f}%" if total > 0 else "0%"
            table.add_row(str(col), str(non_null), str(null_count), complete_rate)
        
        console.print(table)
        
        console.print(f"\n[bold green]✓ 分析完成[/bold green]")
        
    except Exception as e:
        console.print(f"[red]分析失败: {e}[/red]")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    analyze_excel()

