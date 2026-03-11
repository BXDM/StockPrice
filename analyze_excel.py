#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分析Excel文件数据结构"""

import pandas as pd
from rich.console import Console
from rich.table import Table
from rich import box

console = Console()
FILE_PATH = r"C:\Users\BXDM\Downloads\沪深主板跨年.xlsx"

def analyze_excel():
    """分析Excel文件"""
    try:
        # 读取所有sheet
        excel_file = pd.ExcelFile(FILE_PATH)
        sheet_names = excel_file.sheet_names
        
        console.print(f"[bold cyan]Excel文件: {FILE_PATH}[/bold cyan]")
        console.print(f"[green]Sheet数量: {len(sheet_names)}[/green]")
        console.print(f"[green]Sheet名称: {', '.join(sheet_names)}[/green]\n")
        
        for sheet_name in sheet_names:
            console.print(f"[bold yellow]{'='*60}[/bold yellow]")
            console.print(f"[bold yellow]Sheet: {sheet_name}[/bold yellow]")
            console.print(f"[bold yellow]{'='*60}[/bold yellow]\n")
            
            # 读取数据
            df = pd.read_excel(FILE_PATH, sheet_name=sheet_name)
            
            # 基本信息
            console.print(f"[cyan]数据维度:[/cyan] {df.shape[0]} 行 × {df.shape[1]} 列")
            console.print(f"[cyan]列名:[/cyan] {list(df.columns)}\n")
            
            # 数据类型
            table = Table(title=f"字段信息 - {sheet_name}", box=box.ROUNDED)
            table.add_column("字段名", style="cyan")
            table.add_column("数据类型", style="green")
            table.add_column("非空数量", style="yellow")
            table.add_column("空值数量", style="red")
            table.add_column("示例值", style="blue", max_width=30)
            
            for col in df.columns:
                dtype = str(df[col].dtype)
                non_null = df[col].notna().sum()
                null_count = df[col].isna().sum()
                sample = str(df[col].dropna().iloc[0]) if non_null > 0 else "N/A"
                if len(sample) > 30:
                    sample = sample[:27] + "..."
                table.add_row(col, dtype, str(non_null), str(null_count), sample)
            
            console.print(table)
            console.print()
            
            # 数据预览
            console.print(f"[cyan]前5行数据:[/cyan]")
            console.print(df.head().to_string())
            console.print()
            
            # 统计信息（如果是数值列）
            numeric_cols = df.select_dtypes(include=['number']).columns
            if len(numeric_cols) > 0:
                console.print(f"[cyan]数值列统计信息:[/cyan]")
                console.print(df[numeric_cols].describe().to_string())
                console.print()
            
            # 检查是否有日期列
            date_cols = []
            for col in df.columns:
                if df[col].dtype == 'datetime64[ns]' or 'date' in col.lower() or '日期' in col or 'time' in col.lower():
                    date_cols.append(col)
            
            if date_cols:
                console.print(f"[cyan]日期列信息:[/cyan]")
                for col in date_cols:
                    if df[col].dtype == 'datetime64[ns]':
                        console.print(f"  {col}: {df[col].min()} ~ {df[col].max()}")
                    else:
                        console.print(f"  {col}: 可能包含日期数据")
                console.print()
            
            # 检查重复值
            if df.shape[0] > 0:
                duplicates = df.duplicated().sum()
                console.print(f"[cyan]重复行数:[/cyan] {duplicates}")
                
                # 如果有主键列（如代码、ID等）
                key_cols = [col for col in df.columns if any(keyword in col.lower() for keyword in ['code', 'id', '代码', '编号'])]
                if key_cols:
                    for col in key_cols:
                        unique_count = df[col].nunique()
                        total_count = df[col].notna().sum()
                        console.print(f"[cyan]{col} 唯一值数量:[/cyan] {unique_count} / {total_count}")
                console.print()
        
    except FileNotFoundError:
        console.print(f"[red]文件不存在: {FILE_PATH}[/red]")
    except Exception as e:
        console.print(f"[red]读取文件失败: {e}[/red]")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    analyze_excel()

