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

# 跨年期间定义
YEAR_END_PERIODS = {
    '2019-2020': ('2019-12-01', '2020-01-31'),
    '2020-2021': ('2020-12-01', '2021-01-31'),
    '2021-2022': ('2021-12-01', '2022-01-31'),
    '2022-2023': ('2022-12-01', '2023-01-31'),
    '2023-2024': ('2023-12-01', '2024-01-31'),
    '2024-2025': ('2024-12-01', '2025-01-31'),
}

def connect_mysql():
    """连接MySQL"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        return conn
    except Exception as e:
        console.print(f"[red]MySQL连接失败: {e}[/red]")
        return None

def get_period_data(conn, period_name, start_date, end_date):
    """获取指定期间的数据"""
    query = """
    SELECT trade_date, code, open_price, high_price, low_price, latest_price, volume
    FROM stock_realtime
    WHERE trade_date >= %s AND trade_date <= %s
    AND open_price IS NOT NULL 
    AND latest_price IS NOT NULL
    ORDER BY trade_date, code
    """
    
    df = pd.read_sql(query, conn, params=(start_date, end_date))
    return df

def calculate_stock_performance(df):
    """计算每只股票的表现指标"""
    if df.empty:
        return pd.DataFrame()
    
    results = []
    
    for code in df['code'].unique():
        stock_df = df[df['code'] == code].copy()
        stock_df = stock_df.sort_values('trade_date')
        
        if len(stock_df) < 2:
            continue
        
        # 首日开盘价和最后一日收盘价
        first_open = stock_df.iloc[0]['open_price']
        last_close = stock_df.iloc[-1]['latest_price']
        
        if pd.isna(first_open) or pd.isna(last_close) or first_open == 0:
            continue
        
        # 总收益率
        total_return = (last_close - first_open) / first_open * 100
        
        # 期间最高价和最低价
        max_price = stock_df['high_price'].max()
        min_price = stock_df['low_price'].min()
        
        # 最大涨幅（从开盘到最高）
        max_gain = (max_price - first_open) / first_open * 100 if pd.notna(max_price) else None
        
        # 最大回撤（从最高到最低）
        max_drawdown = None
        if pd.notna(max_price) and pd.notna(min_price):
            max_drawdown = (min_price - max_price) / max_price * 100
        
        # 波动率（价格标准差）
        price_std = stock_df['latest_price'].std() / stock_df['latest_price'].mean() * 100 if len(stock_df) > 1 else None
        
        # 平均成交量
        avg_volume = stock_df['volume'].mean() if 'volume' in stock_df.columns else None
        
        results.append({
            'code': code,
            'first_open': first_open,
            'last_close': last_close,
            'total_return': total_return,
            'max_gain': max_gain,
            'max_drawdown': max_drawdown,
            'volatility': price_std,
            'avg_volume': avg_volume,
            'trading_days': len(stock_df)
        })
    
    return pd.DataFrame(results)

def analyze_all_periods(conn):
    """分析所有跨年期间"""
    all_results = {}
    
    for period_name, (start_date, end_date) in YEAR_END_PERIODS.items():
        console.print(f"[yellow]分析期间: {period_name}[/yellow]")
        
        df = get_period_data(conn, period_name, start_date, end_date)
        if df.empty:
            console.print(f"  [red]无数据[/red]")
            continue
        
        performance = calculate_stock_performance(df)
        all_results[period_name] = performance
        
        console.print(f"  [green]✓[/green] 分析 {len(performance)} 只股票")
    
    return all_results

def find_best_stocks(all_results):
    """找出历年表现最好的股票"""
    # 合并所有期间的数据
    combined = []
    for period_name, df in all_results.items():
        if not df.empty:
            df_period = df.copy()
            df_period['period'] = period_name
            combined.append(df_period)
    
    if not combined:
        return pd.DataFrame()
    
    all_stocks = pd.concat(combined, ignore_index=True)
    
    # 计算每只股票的历史表现
    stock_stats = []
    
    for code in all_stocks['code'].unique():
        stock_data = all_stocks[all_stocks['code'] == code]
        
        # 参与的年数
        years_count = len(stock_data)
        
        # 平均收益率
        avg_return = stock_data['total_return'].mean()
        
        # 胜率（正收益的年数比例）
        win_rate = (stock_data['total_return'] > 0).sum() / years_count * 100 if years_count > 0 else 0
        
        # 平均最大回撤（取绝对值，越小越好）
        avg_drawdown = stock_data['max_drawdown'].abs().mean() if stock_data['max_drawdown'].notna().any() else None
        
        # 平均波动率
        avg_volatility = stock_data['volatility'].mean() if stock_data['volatility'].notna().any() else None
        
        # 最差表现
        worst_return = stock_data['total_return'].min()
        
        # 最好表现
        best_return = stock_data['total_return'].max()
        
        # 稳定性评分（收益率高、回撤小、胜率高）
        stability_score = None
        if pd.notna(avg_return) and pd.notna(avg_drawdown):
            # 综合考虑收益率、回撤和胜率
            stability_score = avg_return * 0.4 + (100 - avg_drawdown) * 0.3 + win_rate * 0.3
        
        stock_stats.append({
            'code': code,
            'years': years_count,
            'avg_return': avg_return,
            'win_rate': win_rate,
            'avg_drawdown': avg_drawdown,
            'worst_return': worst_return,
            'best_return': best_return,
            'stability_score': stability_score,
            'avg_volatility': avg_volatility
        })
    
    return pd.DataFrame(stock_stats)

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

def main():
    """主函数"""
    console.print("[bold cyan]跨年期间股票表现分析[/bold cyan]\n")
    
    conn = connect_mysql()
    if not conn:
        return 1
    
    try:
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
        
        # 过滤：至少参与3年的股票
        qualified_stocks = best_stocks[best_stocks['years'] >= 3].copy()
        qualified_stocks = qualified_stocks.sort_values('stability_score', ascending=False, na_position='last')
        
        console.print(f"\n[green]符合条件的股票: {len(qualified_stocks)} 只（至少参与3年）[/green]\n")
        
        # 1. 最保险的股票（下跌最少，胜率高）
        console.print("[bold yellow]1. 最保险股票（下跌最少，胜率高）[/bold yellow]")
        safe_stocks = qualified_stocks[
            (qualified_stocks['worst_return'] > -10) &  # 最差表现不超过-10%
            (qualified_stocks['win_rate'] >= 60)  # 胜率至少60%
        ].sort_values(['worst_return', 'win_rate'], ascending=[False, False]).head(20)
        
        safe_table = Table(title="最保险股票TOP20", box=box.ROUNDED)
        safe_table.add_column("排名", style="cyan")
        safe_table.add_column("代码", style="green")
        safe_table.add_column("参与年数", style="blue")
        safe_table.add_column("平均收益", style="yellow")
        safe_table.add_column("胜率", style="yellow")
        safe_table.add_column("最差表现", style="red")
        safe_table.add_column("平均回撤", style="red")
        safe_table.add_column("稳定性评分", style="green")
        
        for idx, (_, row) in enumerate(safe_stocks.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            safe_table.add_row(
                str(idx),
                f"{row['code']} ({name})",
                str(int(row['years'])),
                f"{row['avg_return']:.2f}%" if pd.notna(row['avg_return']) else "N/A",
                f"{row['win_rate']:.1f}%" if pd.notna(row['win_rate']) else "N/A",
                f"{row['worst_return']:.2f}%" if pd.notna(row['worst_return']) else "N/A",
                f"{row['avg_drawdown']:.2f}%" if pd.notna(row['avg_drawdown']) else "N/A",
                f"{row['stability_score']:.1f}" if pd.notna(row['stability_score']) else "N/A"
            )
        
        console.print(safe_table)
        
        # 2. 收益最高的股票
        console.print("\n[bold yellow]2. 收益最高股票（平均收益率高）[/bold yellow]")
        high_return_stocks = qualified_stocks[
            qualified_stocks['avg_return'] > 0
        ].sort_values('avg_return', ascending=False).head(20)
        
        return_table = Table(title="收益最高股票TOP20", box=box.ROUNDED)
        return_table.add_column("排名", style="cyan")
        return_table.add_column("代码", style="green")
        return_table.add_column("参与年数", style="blue")
        return_table.add_column("平均收益", style="yellow")
        return_table.add_column("胜率", style="yellow")
        return_table.add_column("最差表现", style="red")
        return_table.add_column("最好表现", style="green")
        return_table.add_column("稳定性评分", style="green")
        
        for idx, (_, row) in enumerate(high_return_stocks.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            return_table.add_row(
                str(idx),
                f"{row['code']} ({name})",
                str(int(row['years'])),
                f"{row['avg_return']:.2f}%" if pd.notna(row['avg_return']) else "N/A",
                f"{row['win_rate']:.1f}%" if pd.notna(row['win_rate']) else "N/A",
                f"{row['worst_return']:.2f}%" if pd.notna(row['worst_return']) else "N/A",
                f"{row['best_return']:.2f}%" if pd.notna(row['best_return']) else "N/A",
                f"{row['stability_score']:.1f}" if pd.notna(row['stability_score']) else "N/A"
            )
        
        console.print(return_table)
        
        # 3. 综合最佳（稳定性评分最高）
        console.print("\n[bold yellow]3. 综合最佳股票（稳定性评分最高）[/bold yellow]")
        best_stocks = qualified_stocks.sort_values('stability_score', ascending=False, na_position='last').head(20)
        
        best_table = Table(title="综合最佳股票TOP20", box=box.ROUNDED)
        best_table.add_column("排名", style="cyan")
        best_table.add_column("代码", style="green")
        best_table.add_column("参与年数", style="blue")
        best_table.add_column("平均收益", style="yellow")
        best_table.add_column("胜率", style="yellow")
        best_table.add_column("最差表现", style="red")
        best_table.add_column("平均回撤", style="red")
        best_table.add_column("稳定性评分", style="green")
        
        for idx, (_, row) in enumerate(best_stocks.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            best_table.add_row(
                str(idx),
                f"{row['code']} ({name})",
                str(int(row['years'])),
                f"{row['avg_return']:.2f}%" if pd.notna(row['avg_return']) else "N/A",
                f"{row['win_rate']:.1f}%" if pd.notna(row['win_rate']) else "N/A",
                f"{row['worst_return']:.2f}%" if pd.notna(row['worst_return']) else "N/A",
                f"{row['avg_drawdown']:.2f}%" if pd.notna(row['avg_drawdown']) else "N/A",
                f"{row['stability_score']:.1f}" if pd.notna(row['stability_score']) else "N/A"
            )
        
        console.print(best_table)
        
        # 4. 整体趋势分析
        console.print("\n[bold yellow]4. 整体市场趋势分析[/bold yellow]")
        
        market_trend = []
        for period_name, df in all_results.items():
            if not df.empty:
                avg_return = df['total_return'].mean()
                positive_ratio = (df['total_return'] > 0).sum() / len(df) * 100
                median_return = df['total_return'].median()
                
                market_trend.append({
                    'period': period_name,
                    'avg_return': avg_return,
                    'median_return': median_return,
                    'positive_ratio': positive_ratio,
                    'stock_count': len(df)
                })
        
        trend_df = pd.DataFrame(market_trend)
        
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
        
        # 5. 投资建议
        console.print("\n[bold yellow]5. 投资建议[/bold yellow]\n")
        
        # 计算整体平均表现
        overall_avg = trend_df['avg_return'].mean()
        overall_positive = trend_df['positive_ratio'].mean()
        
        console.print(f"[cyan]历史平均表现:[/cyan]")
        console.print(f"  平均收益率: {overall_avg:.2f}%")
        console.print(f"  平均上涨比例: {overall_positive:.1f}%")
        
        # 推荐组合
        console.print(f"\n[cyan]推荐投资组合:[/cyan]")
        
        # 保守型（最保险的5只）
        conservative = safe_stocks.head(5)
        console.print(f"\n[green]保守型组合（5只）:[/green]")
        for idx, (_, row) in enumerate(conservative.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            console.print(f"  {idx}. {row['code']} {name} - 平均收益{row['avg_return']:.2f}%, 胜率{row['win_rate']:.1f}%")
        
        # 平衡型（综合最佳的5只）
        balanced = best_stocks.head(5)
        console.print(f"\n[yellow]平衡型组合（5只）:[/yellow]")
        for idx, (_, row) in enumerate(balanced.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            console.print(f"  {idx}. {row['code']} {name} - 平均收益{row['avg_return']:.2f}%, 稳定性{row['stability_score']:.1f}")
        
        # 激进型（收益最高的5只，但要求最差表现不要太差）
        aggressive = high_return_stocks[high_return_stocks['worst_return'] > -20].head(5)
        console.print(f"\n[red]激进型组合（5只）:[/red]")
        for idx, (_, row) in enumerate(aggressive.iterrows(), 1):
            name = get_stock_name(conn, row['code'])
            console.print(f"  {idx}. {row['code']} {name} - 平均收益{row['avg_return']:.2f}%, 最差{row['worst_return']:.2f}%")
        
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

