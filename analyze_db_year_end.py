#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.table import Table
from rich import box
import numpy as np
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

def get_year_end_periods(conn):
    """从数据库获取所有跨年期间"""
    query = """
    SELECT DISTINCT 
        CASE 
            WHEN MONTH(trade_date) = 12 THEN CONCAT(YEAR(trade_date), '-', YEAR(trade_date) + 1)
            WHEN MONTH(trade_date) <= 1 THEN CONCAT(YEAR(trade_date) - 1, '-', YEAR(trade_date))
            ELSE NULL
        END as period,
        MIN(trade_date) as start_date,
        MAX(trade_date) as end_date
    FROM stock_realtime
    WHERE (MONTH(trade_date) = 12 OR MONTH(trade_date) <= 1)
    AND YEAR(trade_date) >= 2019
    GROUP BY period
    HAVING period IS NOT NULL
    ORDER BY start_date
    """
    
    df = pd.read_sql(query, conn)
    periods = {}
    for _, row in df.iterrows():
        periods[row['period']] = (str(row['start_date']), str(row['end_date']))
    
    return periods

def calculate_stock_performance(conn, start_date, end_date):
    """计算指定期间每只股票的表现"""
    query = """
    SELECT trade_date, code, open_price, high_price, low_price, latest_price, volume
    FROM stock_realtime
    WHERE trade_date >= %s AND trade_date <= %s
    AND open_price IS NOT NULL AND latest_price IS NOT NULL
    ORDER BY trade_date, code
    """
    
    df = pd.read_sql(query, conn, params=(start_date, end_date))
    
    if df.empty:
        return pd.DataFrame()
    
    results = []
    for code in df['code'].unique():
        stock_df = df[df['code'] == code].sort_values('trade_date')
        if len(stock_df) < 2:
            continue
        
        first_open = stock_df.iloc[0]['open_price']
        last_close = stock_df.iloc[-1]['latest_price']
        
        if pd.isna(first_open) or pd.isna(last_close) or first_open == 0:
            continue
        
        # 总收益率
        total_return = (last_close - first_open) / first_open * 100
        
        # 期间最高最低
        max_price = stock_df['high_price'].max()
        min_price = stock_df['low_price'].min()
        
        # 最大涨幅
        max_gain = (max_price - first_open) / first_open * 100 if pd.notna(max_price) else None
        
        # 最大回撤
        max_drawdown = None
        if pd.notna(max_price) and pd.notna(min_price) and max_price > 0:
            max_drawdown = (min_price - max_price) / max_price * 100
        
        # 波动率
        price_std = stock_df['latest_price'].std() / stock_df['latest_price'].mean() * 100 if len(stock_df) > 1 else None
        
        results.append({
            'code': code,
            'first_open': first_open,
            'last_close': last_close,
            'total_return': total_return,
            'max_gain': max_gain,
            'max_drawdown': max_drawdown,
            'volatility': price_std,
            'trading_days': len(stock_df)
        })
    
    return pd.DataFrame(results)

def analyze_all_periods(conn):
    """分析所有跨年期间"""
    periods = get_year_end_periods(conn)
    
    console.print(f"[cyan]发现 {len(periods)} 个跨年期间[/cyan]\n")
    
    all_results = {}
    for period_name, (start_date, end_date) in periods.items():
        console.print(f"[yellow]分析期间: {period_name} ({start_date} ~ {end_date})[/yellow]")
        
        performance = calculate_stock_performance(conn, start_date, end_date)
        all_results[period_name] = performance
        
        if not performance.empty:
            avg_return = performance['total_return'].mean()
            positive_ratio = (performance['total_return'] > 0).sum() / len(performance) * 100
            console.print(f"  [green]✓[/green] {len(performance)} 只股票 | 平均收益: {avg_return:.2f}% | 上涨比例: {positive_ratio:.1f}%")
        else:
            console.print(f"  [red]✗ 无数据[/red]")
    
    return all_results

def find_best_stocks(all_results):
    """找出历年表现最好的股票"""
    combined = []
    for period_name, df in all_results.items():
        if not df.empty:
            df_period = df.copy()
            df_period['period'] = period_name
            combined.append(df_period)
    
    if not combined:
        return pd.DataFrame()
    
    all_stocks = pd.concat(combined, ignore_index=True)
    
    stock_stats = []
    for code in all_stocks['code'].unique():
        stock_data = all_stocks[all_stocks['code'] == code]
        years_count = len(stock_data)
        
        if years_count < 3:  # 至少参与3年
            continue
        
        avg_return = stock_data['total_return'].mean()
        win_rate = (stock_data['total_return'] > 0).sum() / years_count * 100
        worst_return = stock_data['total_return'].min()
        best_return = stock_data['total_return'].max()
        avg_drawdown = stock_data['max_drawdown'].abs().mean() if stock_data['max_drawdown'].notna().any() else None
        
        # 特别关注2023-2024的表现
        black_swan_data = stock_data[stock_data['period'] == '2023-2024']
        black_swan_return = black_swan_data['total_return'].iloc[0] if len(black_swan_data) > 0 else None
        
        # 综合评分（考虑黑天鹅期间表现）
        score = avg_return * 0.3 + win_rate * 0.2 + (100 + worst_return) * 0.2
        if black_swan_return is not None:
            score += (100 + black_swan_return) * 0.3
        
        stock_stats.append({
            'code': code,
            'years': years_count,
            'avg_return': avg_return,
            'win_rate': win_rate,
            'worst_return': worst_return,
            'best_return': best_return,
            'avg_drawdown': avg_drawdown,
            'black_swan_return': black_swan_return,
            'score': score
        })
    
    return pd.DataFrame(stock_stats)

def main():
    """主函数"""
    console.print("[bold cyan]基于数据库的跨年期间股票表现分析[/bold cyan]\n")
    
    conn = connect_mysql()
    if not conn:
        return 1
    
    try:
        # 检查数据范围
        cursor = conn.cursor()
        cursor.execute("SELECT MIN(trade_date), MAX(trade_date), COUNT(DISTINCT trade_date), COUNT(DISTINCT code) FROM stock_realtime")
        min_date, max_date, trade_days, stock_count = cursor.fetchone()
        cursor.close()
        
        console.print(f"[cyan]数据库统计:[/cyan]")
        console.print(f"  日期范围: {min_date} ~ {max_date}")
        console.print(f"  交易日数: {trade_days:,}")
        console.print(f"  股票数量: {stock_count:,}\n")
        
        # 分析所有期间
        all_results = analyze_all_periods(conn)
        
        if not all_results:
            console.print("[red]没有数据可分析[/red]")
            return 1
        
        # 找出最佳股票
        console.print("\n[yellow]计算历史表现...[/yellow]")
        best_stocks = find_best_stocks(all_results)
        
        if best_stocks.empty:
            console.print("[red]无法计算股票表现[/red]")
            return 1
        
        best_stocks = best_stocks.sort_values('score', ascending=False)
        console.print(f"[green]符合条件的股票: {len(best_stocks)} 只（至少参与3年）[/green]\n")
        
        # 1. 最保险组合（抗黑天鹅）
        console.print("[bold yellow]1. 最保险组合（抗黑天鹅）[/bold yellow]")
        safe_stocks = best_stocks[
            (best_stocks['black_swan_return'] > -10) &
            (best_stocks['worst_return'] > -15) &
            (best_stocks['win_rate'] >= 50)
        ].head(20)
        
        safe_table = Table(title="最保险组合TOP20", box=box.ROUNDED)
        safe_table.add_column("排名", style="cyan")
        safe_table.add_column("代码", style="green", width=10)
        safe_table.add_column("股票名称", style="cyan", width=18)
        safe_table.add_column("参与年数", style="blue")
        safe_table.add_column("平均收益", style="yellow")
        safe_table.add_column("胜率", style="yellow")
        safe_table.add_column("黑天鹅表现", style="red")
        safe_table.add_column("最差表现", style="red")
        safe_table.add_column("综合评分", style="green")
        
        for idx, (_, row) in enumerate(safe_stocks.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            black_color = "green" if row['black_swan_return'] > 0 else "yellow" if row['black_swan_return'] > -5 else "red"
            safe_table.add_row(
                str(idx),
                row['code'],
                name[:16],
                str(int(row['years'])),
                f"{row['avg_return']:.2f}%",
                f"{row['win_rate']:.1f}%",
                f"[{black_color}]{row['black_swan_return']:.2f}%[/{black_color}]" if pd.notna(row['black_swan_return']) else "N/A",
                f"{row['worst_return']:.2f}%",
                f"{row['score']:.1f}"
            )
        
        console.print(safe_table)
        
        # 2. 高收益稳健组合
        console.print("\n[bold yellow]2. 高收益稳健组合[/bold yellow]")
        high_return_stocks = best_stocks[
            (best_stocks['avg_return'] > 5) &
            (best_stocks['worst_return'] > -20) &
            (best_stocks['win_rate'] >= 50)
        ].head(20)
        
        return_table = Table(title="高收益稳健组合TOP20", box=box.ROUNDED)
        return_table.add_column("排名", style="cyan")
        return_table.add_column("代码", style="green", width=10)
        return_table.add_column("股票名称", style="cyan", width=18)
        return_table.add_column("参与年数", style="blue")
        return_table.add_column("平均收益", style="yellow")
        return_table.add_column("胜率", style="yellow")
        return_table.add_column("最差表现", style="red")
        return_table.add_column("最好表现", style="green")
        return_table.add_column("综合评分", style="green")
        
        for idx, (_, row) in enumerate(high_return_stocks.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            return_table.add_row(
                str(idx),
                row['code'],
                name[:16],
                str(int(row['years'])),
                f"{row['avg_return']:.2f}%",
                f"{row['win_rate']:.1f}%",
                f"{row['worst_return']:.2f}%",
                f"{row['best_return']:.2f}%",
                f"{row['score']:.1f}"
            )
        
        console.print(return_table)
        
        # 3. 整体趋势
        console.print("\n[bold yellow]3. 各期间市场表现[/bold yellow]")
        
        market_trend = []
        for period_name, df in all_results.items():
            if not df.empty:
                avg_return = df['total_return'].mean()
                median_return = df['total_return'].median()
                positive_ratio = (df['total_return'] > 0).sum() / len(df) * 100
                
                market_trend.append({
                    'period': period_name,
                    'avg_return': avg_return,
                    'median_return': median_return,
                    'positive_ratio': positive_ratio,
                    'stock_count': len(df)
                })
        
        trend_df = pd.DataFrame(market_trend).sort_values('period')
        
        trend_table = Table(title="各期间市场表现", box=box.ROUNDED)
        trend_table.add_column("期间", style="cyan")
        trend_table.add_column("股票数", style="blue")
        trend_table.add_column("平均收益", style="yellow")
        trend_table.add_column("中位数收益", style="yellow")
        trend_table.add_column("上涨比例", style="green")
        
        for _, row in trend_df.iterrows():
            avg_color = "green" if row['avg_return'] > 0 else "red"
            trend_table.add_row(
                row['period'],
                str(int(row['stock_count'])),
                f"[{avg_color}]{row['avg_return']:.2f}%[/{avg_color}]",
                f"{row['median_return']:.2f}%",
                f"{row['positive_ratio']:.1f}%"
            )
        
        console.print(trend_table)
        
        # 4. 投资方案
        console.print("\n[bold yellow]4. 推荐投资方案[/bold yellow]\n")
        
        # 保守型
        conservative = safe_stocks.head(5)
        console.print("[green]方案A：保守型组合（5只）[/green]")
        console.print("  特点：抗跌能力强，黑天鹅期间表现稳定\n")
        
        for idx, (_, row) in enumerate(conservative.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            console.print(f"  {idx}. {row['code']} {name}")
            console.print(f"     平均收益: {row['avg_return']:.2f}% | 胜率: {row['win_rate']:.1f}% | 黑天鹅: {row['black_swan_return']:.2f}% | 最差: {row['worst_return']:.2f}%")
        
        # 平衡型
        safe_codes = set(conservative['code'])
        balanced = best_stocks[
            (best_stocks['avg_return'] > 5) &
            (best_stocks['worst_return'] > -15) &
            (~best_stocks['code'].isin(safe_codes))
        ].head(5)
        
        console.print(f"\n[yellow]方案B：平衡型组合（5只）[/yellow]")
        console.print("  特点：兼顾稳健和收益\n")
        
        for idx, (_, row) in enumerate(balanced.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            console.print(f"  {idx}. {row['code']} {name}")
            console.print(f"     平均收益: {row['avg_return']:.2f}% | 胜率: {row['win_rate']:.1f}% | 最差: {row['worst_return']:.2f}%")
        
        # 激进型
        aggressive = best_stocks[
            (best_stocks['avg_return'] > 10) &
            (best_stocks['worst_return'] > -25)
        ].head(5)
        
        console.print(f"\n[red]方案C：激进型组合（5只）[/red]")
        console.print("  特点：追求高收益，但控制最大回撤\n")
        
        for idx, (_, row) in enumerate(aggressive.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            console.print(f"  {idx}. {row['code']} {name}")
            console.print(f"     平均收益: {row['avg_return']:.2f}% | 胜率: {row['win_rate']:.1f}% | 最差: {row['worst_return']:.2f}%")
        
        # 5. 关键发现
        console.print("\n[bold yellow]5. 关键发现[/bold yellow]\n")
        
        overall_avg = trend_df['avg_return'].mean()
        overall_positive = trend_df['positive_ratio'].mean()
        
        console.print(f"[cyan]历史平均表现:[/cyan]")
        console.print(f"  平均收益率: {overall_avg:.2f}%")
        console.print(f"  平均上涨比例: {overall_positive:.1f}%")
        
        # 找出最差的期间
        worst_period = trend_df.loc[trend_df['avg_return'].idxmin()]
        console.print(f"\n[red]最差期间: {worst_period['period']}[/red]")
        console.print(f"  平均收益: {worst_period['avg_return']:.2f}%")
        console.print(f"  上涨比例: {worst_period['positive_ratio']:.1f}%")
        
        # 找出最好的期间
        best_period = trend_df.loc[trend_df['avg_return'].idxmax()]
        console.print(f"\n[green]最好期间: {best_period['period']}[/green]")
        console.print(f"  平均收益: {best_period['avg_return']:.2f}%")
        console.print(f"  上涨比例: {best_period['positive_ratio']:.1f}%")
        
        # 6. 操作建议
        console.print("\n[bold yellow]6. 操作建议[/bold yellow]\n")
        console.print("  • 买入时机：12月初开始分批建仓")
        console.print("  • 持仓周期：持有至1月底")
        console.print("  • 仓位控制：单只股票不超过20%")
        console.print("  • 止损策略：单只股票跌幅超过-10%考虑止损")
        console.print("  • 止盈策略：达到目标收益（如10-15%）可分批止盈")
        console.print("  • 风险提示：历史表现不代表未来收益，需做好风险控制")
        
        console.print("\n[bold green]✓ 分析完成[/bold green]")
        
        return 0
        
    except Exception as e:
        console.print(f"[red]分析失败: {e}[/red]")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        conn.close()

if __name__ == "__main__":
    import sys
    sys.exit(main())

