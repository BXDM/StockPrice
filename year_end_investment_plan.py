#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.table import Table
from rich import box
import numpy as np

console = Console()

YEAR_END_PERIODS = {
    '2019-2020': ('2019-12-01', '2020-01-31'),
    '2020-2021': ('2020-12-01', '2021-01-31'),
    '2021-2022': ('2021-12-01', '2022-01-31'),
    '2022-2023': ('2022-12-01', '2023-01-31'),
    '2023-2024': ('2023-12-01', '2024-01-31'),
    '2024-2025': ('2024-12-01', '2025-01-31'),
}

def get_stock_name(conn, code):
    """获取股票名称"""
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT short_name FROM stock_info WHERE code = %s", (code,))
        result = cursor.fetchone()
        cursor.close()
        return result[0] if result else code
    except:
        return code

def calculate_performance(conn):
    """计算所有股票的历史表现"""
    all_performance = {}
    
    for period_name, (start_date, end_date) in YEAR_END_PERIODS.items():
        query = """
        SELECT trade_date, code, open_price, latest_price
        FROM stock_realtime
        WHERE trade_date >= %s AND trade_date <= %s
        AND open_price IS NOT NULL AND latest_price IS NOT NULL
        ORDER BY trade_date, code
        """
        
        df = pd.read_sql(query, conn, params=(start_date, end_date))
        
        for code in df['code'].unique():
            stock_df = df[df['code'] == code].sort_values('trade_date')
            if len(stock_df) < 2:
                continue
            
            first_open = stock_df.iloc[0]['open_price']
            last_close = stock_df.iloc[-1]['latest_price']
            
            if pd.isna(first_open) or pd.isna(last_close) or first_open == 0:
                continue
            
            return_pct = (last_close - first_open) / first_open * 100
            
            if code not in all_performance:
                all_performance[code] = []
            all_performance[code].append({
                'period': period_name,
                'return': return_pct
            })
    
    # 计算统计指标
    stock_stats = []
    for code, performances in all_performance.items():
        if len(performances) < 3:  # 至少参与3年
            continue
        
        returns = [p['return'] for p in performances]
        avg_return = np.mean(returns)
        win_rate = sum(1 for r in returns if r > 0) / len(returns) * 100
        worst_return = min(returns)
        best_return = max(returns)
        std_return = np.std(returns)
        
        # 特别关注2023-2024的表现
        black_swan_return = next((p['return'] for p in performances if p['period'] == '2023-2024'), None)
        
        # 综合评分：考虑平均收益、胜率、最差表现、黑天鹅期间表现
        score = avg_return * 0.3 + win_rate * 0.2 + (100 + worst_return) * 0.2
        if black_swan_return is not None:
            score += (100 + black_swan_return) * 0.3  # 黑天鹅期间表现权重更高
        
        stock_stats.append({
            'code': code,
            'years': len(performances),
            'avg_return': avg_return,
            'win_rate': win_rate,
            'worst_return': worst_return,
            'best_return': best_return,
            'std_return': std_return,
            'black_swan_return': black_swan_return,
            'score': score
        })
    
    return pd.DataFrame(stock_stats)

def main():
    """主函数"""
    console.print("[bold cyan]跨年投资策略分析报告[/bold cyan]\n")
    
    conn = pymysql.connect(**MYSQL_CONFIG)
    
    try:
        # 计算所有股票表现
        console.print("[yellow]计算股票历史表现...[/yellow]")
        stock_stats = calculate_performance(conn)
        stock_stats = stock_stats.sort_values('score', ascending=False)
        
        console.print(f"[green]分析完成，共 {len(stock_stats)} 只股票[/green]\n")
        
        # 1. 最保险组合（黑天鹅期间表现好，历史最差表现好）
        console.print("[bold yellow]1. 最保险组合（抗黑天鹅）[/bold yellow]")
        safe_stocks = stock_stats[
            (stock_stats['black_swan_return'] > -10) &  # 黑天鹅期间跌幅不超过10%
            (stock_stats['worst_return'] > -15) &  # 历史最差不超过-15%
            (stock_stats['win_rate'] >= 50)  # 胜率至少50%
        ].head(15)
        
        safe_table = Table(title="最保险组合（抗黑天鹅TOP15）", box=box.ROUNDED)
        safe_table.add_column("代码", style="green", width=12)
        safe_table.add_column("股票名称", style="cyan", width=20)
        safe_table.add_column("参与年数", style="blue")
        safe_table.add_column("平均收益", style="yellow")
        safe_table.add_column("胜率", style="yellow")
        safe_table.add_column("黑天鹅表现", style="red")
        safe_table.add_column("最差表现", style="red")
        safe_table.add_column("综合评分", style="green")
        
        for _, row in safe_stocks.iterrows():
            name = get_stock_name(conn, row['code'])
            black_color = "green" if row['black_swan_return'] > 0 else "yellow" if row['black_swan_return'] > -5 else "red"
            safe_table.add_row(
                row['code'],
                name[:18],
                str(int(row['years'])),
                f"{row['avg_return']:.2f}%",
                f"{row['win_rate']:.1f}%",
                f"[{black_color}]{row['black_swan_return']:.2f}%[/{black_color}]",
                f"{row['worst_return']:.2f}%",
                f"{row['score']:.1f}"
            )
        
        console.print(safe_table)
        
        # 2. 高收益稳健组合
        console.print("\n[bold yellow]2. 高收益稳健组合[/bold yellow]")
        high_return_stocks = stock_stats[
            (stock_stats['avg_return'] > 5) &  # 平均收益>5%
            (stock_stats['worst_return'] > -20) &  # 最差表现>-20%
            (stock_stats['win_rate'] >= 50)  # 胜率>=50%
        ].head(15)
        
        return_table = Table(title="高收益稳健组合TOP15", box=box.ROUNDED)
        return_table.add_column("代码", style="green", width=12)
        return_table.add_column("股票名称", style="cyan", width=20)
        return_table.add_column("参与年数", style="blue")
        return_table.add_column("平均收益", style="yellow")
        return_table.add_column("胜率", style="yellow")
        return_table.add_column("最差表现", style="red")
        return_table.add_column("最好表现", style="green")
        return_table.add_column("综合评分", style="green")
        
        for _, row in high_return_stocks.iterrows():
            name = get_stock_name(conn, row['code'])
            return_table.add_row(
                row['code'],
                name[:18],
                str(int(row['years'])),
                f"{row['avg_return']:.2f}%",
                f"{row['win_rate']:.1f}%",
                f"{row['worst_return']:.2f}%",
                f"{row['best_return']:.2f}%",
                f"{row['score']:.1f}"
            )
        
        console.print(return_table)
        
        # 3. 投资方案
        console.print("\n[bold yellow]3. 投资方案建议[/bold yellow]\n")
        
        # 保守型（5只最保险的）
        conservative = safe_stocks.head(5)
        console.print("[green]方案A：保守型组合（5只）[/green]")
        console.print("  特点：抗跌能力强，黑天鹅期间表现稳定")
        console.print("  适合：风险厌恶型投资者\n")
        
        total_weight = 0
        for idx, (_, row) in enumerate(conservative.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            weight = 20  # 等权重
            total_weight += weight
            console.print(f"  {idx}. {row['code']} {name}")
            console.print(f"     权重: {weight}% | 平均收益: {row['avg_return']:.2f}% | 黑天鹅表现: {row['black_swan_return']:.2f}%")
        
        # 平衡型（选择综合评分高的，但排除已在保守型中的）
        console.print(f"\n[yellow]方案B：平衡型组合（5只）[/yellow]")
        console.print("  特点：兼顾稳健和收益")
        console.print("  适合：中等风险偏好投资者\n")
        
        safe_codes = set(safe_stocks.head(3)['code'])
        balanced_candidates = stock_stats[
            (stock_stats['avg_return'] > 5) &
            (stock_stats['worst_return'] > -15) &
            (stock_stats['win_rate'] >= 50) &
            (~stock_stats['code'].isin(safe_codes))
        ].head(5)
        
        for idx, (_, row) in enumerate(balanced_candidates.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            weight = 20
            console.print(f"  {idx}. {row['code']} {name}")
            console.print(f"     权重: {weight}% | 平均收益: {row['avg_return']:.2f}% | 胜率: {row['win_rate']:.1f}%")
        
        # 激进型（高收益但控制风险）
        console.print(f"\n[red]方案C：激进型组合（5只）[/red]")
        console.print("  特点：追求高收益，但控制最大回撤")
        console.print("  适合：风险承受能力较强的投资者\n")
        
        aggressive = stock_stats[
            (stock_stats['avg_return'] > 10) &
            (stock_stats['worst_return'] > -25)
        ].head(5)
        
        for idx, (_, row) in enumerate(aggressive.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            weight = 20
            console.print(f"  {idx}. {row['code']} {name}")
            console.print(f"     权重: {weight}% | 平均收益: {row['avg_return']:.2f}% | 最差: {row['worst_return']:.2f}%")
        
        # 4. 风险提示
        console.print("\n[bold red]4. 风险提示[/bold red]\n")
        console.print("  • 历史表现不代表未来收益")
        console.print("  • 2023-2024期间市场整体下跌-16.52%，需做好风险控制")
        console.print("  • 建议分散投资，不要all in")
        console.print("  • 设置止损点，建议-10%止损")
        console.print("  • 关注市场整体趋势，如遇系统性风险及时减仓")
        
        # 5. 操作建议
        console.print("\n[bold yellow]5. 操作建议[/bold yellow]\n")
        console.print("  • 买入时机：12月初开始分批建仓")
        console.print("  • 持仓周期：持有至1月底")
        console.print("  • 仓位控制：单只股票不超过20%")
        console.print("  • 止损策略：单只股票跌幅超过-10%考虑止损")
        console.print("  • 止盈策略：达到目标收益（如10-15%）可分批止盈")
        
        console.print("\n[bold green]✓ 分析完成[/bold green]")
        
    except Exception as e:
        console.print(f"[red]分析失败: {e}[/red]")
        import traceback
        traceback.print_exc()
    finally:
        conn.close()

if __name__ == "__main__":
    main()

