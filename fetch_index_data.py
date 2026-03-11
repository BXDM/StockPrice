#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""获取上证指数数据"""

import requests
import pandas as pd
import akshare as ak
from datetime import datetime, timedelta
import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
import time

console = Console()

# 东财接口可选域名
EM_HOSTS = [
    "https://push2.eastmoney.com",
    "https://push2his.eastmoney.com",
    "https://push2ex.eastmoney.com",
]

# 指数代码映射
INDEX_CODES = {
    'sh000001': '上证指数',
    'sz399001': '深证成指',
    'sz399006': '创业板指',
}

def connect_mysql():
    """连接MySQL"""
    try:
        conn = pymysql.connect(**MYSQL_CONFIG)
        return conn
    except Exception as e:
        console.print(f"[red]MySQL连接失败: {e}[/red]")
        return None

def get_index_from_eastmoney(index_code='1.000001'):
    """从东财API获取指数数据"""
    path = "/api/qt/clist/get"
    
    # 东财指数代码格式：1.000001 (上证指数)
    params = {
        "pn": "1",
        "pz": "1",
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fs": f"m:{index_code}",  # 指数格式：m:1.000001
        "fields": "f12,f14,f2,f3,f4,f5,f6,f15,f16,f17,f18"
    }
    
    session = requests.Session()
    session.trust_env = False
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Referer": "https://quote.eastmoney.com/center/gridlist.html"
    })
    
    for host in EM_HOSTS:
        try:
            response = session.get(host + path, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()
            
            if data.get('data') and data['data'].get('diff'):
                stocks = data['data']['diff']
                if stocks:
                    stock = stocks[0]
                    return {
                        'code': stock.get('f12', ''),
                        'name': stock.get('f14', ''),
                        'close': stock.get('f2', 0),
                        'open': stock.get('f17', 0),
                        'high': stock.get('f15', 0),
                        'low': stock.get('f16', 0),
                        'volume': stock.get('f5', 0),
                        'pct_chg': stock.get('f3', 0),
                        'change': stock.get('f4', 0),
                    }
        except Exception as e:
            continue
    
    return None

def get_index_history_from_akshare(index_code='sh000001', start_date=None, end_date=None):
    """使用AkShare获取指数历史数据"""
    try:
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=365)).strftime('%Y%m%d')
        if end_date is None:
            end_date = datetime.now().strftime('%Y%m%d')
        
        # 尝试不同的AkShare函数
        try:
            # 方法1：使用index_zh_a_hist
            df = ak.index_zh_a_hist(symbol=index_code, period="daily", start_date=start_date, end_date=end_date)
        except:
            try:
                # 方法2：使用tool_trade_date_hist_sina
                df = ak.tool_trade_date_hist_sina()
                # 需要进一步处理
                return None
            except:
                return None
        
        if df is None or df.empty:
            return None
        
        # 重命名列（根据实际返回的列名调整）
        column_mapping = {
            '日期': 'trade_date',
            'date': 'trade_date',
            '开盘': 'open',
            'open': 'open',
            '收盘': 'close',
            'close': 'close',
            '最高': 'high',
            'high': 'high',
            '最低': 'low',
            'low': 'low',
            '成交量': 'volume',
            'volume': 'volume',
            '涨跌幅': 'pct_chg',
            'pct_chg': 'pct_chg',
            '涨跌额': 'change',
            'change': 'change'
        }
        
        # 重命名存在的列
        rename_dict = {}
        for old_col, new_col in column_mapping.items():
            if old_col in df.columns:
                rename_dict[old_col] = new_col
        
        if rename_dict:
            df = df.rename(columns=rename_dict)
        
        # 确保必要的列存在
        required_cols = ['trade_date', 'close']
        if not all(col in df.columns for col in required_cols):
            console.print(f"[yellow]缺少必要列，实际列: {df.columns.tolist()}[/yellow]")
            return None
        
        # 添加代码列
        df['code'] = index_code.upper().replace('SH', '').replace('SZ', '')
        
        # 如果没有open/high/low，使用close填充
        if 'open' not in df.columns:
            df['open'] = df['close']
        if 'high' not in df.columns:
            df['high'] = df['close']
        if 'low' not in df.columns:
            df['low'] = df['close']
        if 'volume' not in df.columns:
            df['volume'] = 0
        if 'pct_chg' not in df.columns:
            df['pct_chg'] = 0
        if 'change' not in df.columns:
            df['change'] = 0
        
        return df
    except Exception as e:
        console.print(f"[red]AkShare获取失败: {e}[/red]")
        import traceback
        traceback.print_exc()
        return None

def insert_index_to_mysql(conn, df, index_name='上证指数'):
    """插入指数数据到MySQL"""
    if df.empty:
        return 0
    
    cursor = conn.cursor()
    
    insert_sql = """
    INSERT INTO stock_realtime 
    (trade_date, code, open_price, high_price, low_price, latest_price, volume, 
     change_percent, change_amount, turnover, turnover_rate, update_time, source)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
        open_price = VALUES(open_price),
        high_price = VALUES(high_price),
        low_price = VALUES(low_price),
        latest_price = VALUES(latest_price),
        volume = VALUES(volume),
        change_percent = VALUES(change_percent),
        change_amount = VALUES(change_amount),
        update_time = VALUES(update_time),
        source = VALUES(source)
    """
    
    insert_count = 0
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    for _, row in df.iterrows():
        try:
            # 转换日期格式
            trade_date = pd.to_datetime(row['trade_date']).date()
            
            # 确保涨跌幅在合理范围内（-100% 到 100%）
            pct_chg = float(row.get('pct_chg', 0)) if pd.notna(row.get('pct_chg')) else None
            if pct_chg is not None and (pct_chg < -100 or pct_chg > 100):
                # 如果超出范围，重新计算
                open_price = float(row.get('open', 0)) if pd.notna(row.get('open')) else 0
                close_price = float(row.get('close', 0)) if pd.notna(row.get('close')) else 0
                if open_price > 0:
                    pct_chg = ((close_price - open_price) / open_price) * 100
                else:
                    pct_chg = 0
            
            values = (
                trade_date,
                row['code'],
                float(row.get('open', 0)) if pd.notna(row.get('open')) else None,
                float(row.get('high', 0)) if pd.notna(row.get('high')) else None,
                float(row.get('low', 0)) if pd.notna(row.get('low')) else None,
                float(row.get('close', 0)) if pd.notna(row.get('close')) else None,
                float(row.get('volume', 0)) if pd.notna(row.get('volume')) else None,
                round(pct_chg, 2) if pct_chg is not None else None,
                float(row.get('change', 0)) if pd.notna(row.get('change')) else None,
                None,  # turnover
                None,  # turnover_rate
                now,
                'eastmoney_index'
            )
            
            cursor.execute(insert_sql, values)
            insert_count += 1
        except Exception as e:
            console.print(f"[yellow]插入失败 {row.get('trade_date', 'N/A')}: {e}[/yellow]")
            continue
    
    conn.commit()
    cursor.close()
    return insert_count

def get_index_history_from_eastmoney(index_code='1.000001', days=365):
    """从东财API获取指数历史K线数据"""
    try:
        # 东财K线接口
        path = "/api/qt/stock/kline/get"
        
        # 计算日期范围
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        params = {
            "secid": index_code,  # 1.000001 上证指数
            "ut": "fa5fd1943c7b386f172d6893dbfba10b",
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "klt": "101",  # 日K线
            "fqt": "1",    # 前复权
            "beg": start_date.strftime('%Y%m%d'),
            "end": end_date.strftime('%Y%m%d'),
            "lmt": "10000"  # 最多10000条
        }
        
        session = requests.Session()
        session.trust_env = False
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://quote.eastmoney.com/"
        })
        
        for host in EM_HOSTS:
            try:
                response = session.get(host + path, params=params, timeout=15)
                response.raise_for_status()
                data = response.json()
                
                if data.get('data') and data['data'].get('klines'):
                    klines = data['data']['klines']
                    records = []
                    
                    for line in klines:
                        parts = line.split(',')
                        if len(parts) >= 6:
                            try:
                                # 解析数据
                                trade_date = parts[0]
                                open_price = float(parts[1])
                                close_price = float(parts[2])
                                high_price = float(parts[3])
                                low_price = float(parts[4])
                                volume = float(parts[5]) if len(parts) > 5 and parts[5] else 0
                                
                                # 计算涨跌幅（百分比）
                                if open_price > 0:
                                    pct_chg = ((close_price - open_price) / open_price) * 100
                                else:
                                    pct_chg = 0
                                
                                # 计算涨跌额
                                change = close_price - open_price
                                
                                records.append({
                                    'trade_date': trade_date,
                                    'open': open_price,
                                    'close': close_price,
                                    'high': high_price,
                                    'low': low_price,
                                    'volume': volume,
                                    'pct_chg': round(pct_chg, 2),  # 保留2位小数
                                    'change': round(change, 2),
                                })
                            except (ValueError, IndexError) as e:
                                console.print(f"[yellow]解析数据失败: {line[:50]}... 错误: {e}[/yellow]")
                                continue
                    
                    if records:
                        df = pd.DataFrame(records)
                        df['code'] = 'SH000001'  # 使用标准格式
                        return df
            except Exception as e:
                continue
        
        return None
    except Exception as e:
        console.print(f"[red]东财API获取失败: {e}[/red]")
        return None

def main():
    console.print("[bold cyan]获取上证指数数据[/bold cyan]")
    console.print("=" * 60)
    
    # 先尝试使用东财API
    console.print("\n[cyan]使用东财API获取上证指数历史数据...[/cyan]")
    df = get_index_history_from_eastmoney('1.000001', days=365)
    
    # 如果失败，尝试AkShare
    if df is None or df.empty:
        console.print("[yellow]东财API获取失败，尝试AkShare...[/yellow]")
        end_date = datetime.now().strftime('%Y%m%d')
        start_date = (datetime.now() - timedelta(days=365)).strftime('%Y%m%d')
        df = get_index_history_from_akshare('sh000001', start_date, end_date)
    
    if df is None or df.empty:
        console.print("[red]未能获取到指数数据[/red]")
        return
    
    console.print(f"[green]获取到 {len(df)} 条数据[/green]")
    console.print(f"[cyan]日期范围: {df['trade_date'].min()} ~ {df['trade_date'].max()}[/cyan]")
    
    # 显示样本数据
    console.print("\n[cyan]数据样本:[/cyan]")
    console.print(df.head().to_string())
    
    # 插入数据库
    conn = connect_mysql()
    if not conn:
        return
    
    console.print("\n[cyan]插入数据到MySQL...[/cyan]")
    insert_count = insert_index_to_mysql(conn, df, '上证指数')
    console.print(f"[green]成功插入/更新 {insert_count} 条记录[/green]")
    
    conn.close()
    
    console.print("\n[bold green]完成！[/bold green]")

if __name__ == '__main__':
    main()

