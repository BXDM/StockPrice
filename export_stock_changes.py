#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import pandas as pd
import pymysql
from mysql_config import MYSQL_CONFIG
from rich.console import Console
from rich.table import Table
from rich import box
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

def export_stock_changes(codes, start_date, end_date, output_file='stock_changes.csv'):
    """导出股票涨跌幅数据"""
    conn = connect_mysql()
    if not conn:
        return False
    
    # 去重股票代码
    codes = list(set(codes))
    codes_str = "','".join(codes)
    
    try:
        # 查询指定日期范围内的数据
        query = f"""
        SELECT 
            trade_date,
            code,
            open_price,
            latest_price AS close_price,
            high_price,
            low_price,
            volume,
            change_percent AS pct_chg,
            change_amount AS `change`
        FROM stock_realtime
        WHERE code IN ('{codes_str}')
        AND trade_date >= %s AND trade_date <= %s
        ORDER BY code, trade_date
        """
        
        console.print(f"[cyan]查询日期范围: {start_date} ~ {end_date}[/cyan]")
        console.print(f"[cyan]股票数量: {len(codes)} 只[/cyan]\n")
        
        df = pd.read_sql(query, conn, params=(start_date, end_date))
        
        if df.empty:
            console.print("[red]未找到数据[/red]")
            return False
        
        # 获取股票名称
        stock_names = {}
        for code in codes:
            stock_names[code] = get_stock_name(conn, code)
        
        df['name'] = df['code'].map(stock_names)
        
        # 计算每日涨跌幅（相对于前一日收盘价），并整理为横向格式
        result_data = []
        
        for code in codes:
            stock_df = df[df['code'] == code].sort_values('trade_date').copy()
            if stock_df.empty:
                continue
            
            # 初始化数据行
            row_data = {'代码': code}
            
            # 计算每个日期的涨跌幅
            for idx, (_, row) in enumerate(stock_df.iterrows()):
                trade_date = str(row['trade_date'])
                open_price = row['open_price']
                close_price = row['close_price']
                pct_chg = row['pct_chg']  # 数据库中的涨跌幅
                
                # 如果是第一天，计算相对于开盘价的涨跌幅
                if idx == 0:
                    if pd.notna(open_price) and pd.notna(close_price) and open_price > 0:
                        day_return = (close_price - open_price) / open_price * 100
                    else:
                        day_return = pct_chg if pd.notna(pct_chg) else None
                else:
                    # 相对于前一日收盘价的涨跌幅
                    prev_row = stock_df.iloc[idx - 1]
                    prev_close = prev_row['close_price']
                    if pd.notna(prev_close) and pd.notna(close_price) and prev_close > 0:
                        day_return = (close_price - prev_close) / prev_close * 100
                    else:
                        day_return = pct_chg if pd.notna(pct_chg) else None
                
                # 根据日期设置列名
                if '2024-12-31' in trade_date or '2024-12-31' == trade_date:
                    row_data['12/31'] = day_return if day_return is not None else pct_chg
                elif '2025-01-02' in trade_date or '2025-01-02' == trade_date:
                    row_data['1/2'] = day_return if day_return is not None else pct_chg
                elif '2025-01-03' in trade_date or '2025-01-03' == trade_date:
                    row_data['1/3'] = day_return if day_return is not None else pct_chg
            
            result_data.append(row_data)
        
        result_df = pd.DataFrame(result_data)
        
        # 确保列顺序：代码、12/31、1/2、1/3
        columns_order = ['代码']
        for col in ['12/31', '1/2', '1/3']:
            if col not in result_df.columns:
                result_df[col] = None
            columns_order.append(col)
        
        result_df = result_df[columns_order]
        
        # 显示结果表格
        console.print("[bold yellow]查询结果:[/bold yellow]\n")
        
        table = Table(title="股票涨跌幅汇总", box=box.ROUNDED)
        table.add_column("代码", style="cyan", width=10)
        table.add_column("12/31", style="yellow", justify="right")
        table.add_column("1/2", style="yellow", justify="right")
        table.add_column("1/3", style="yellow", justify="right")
        
        for _, row in result_df.iterrows():
            code = row['代码']
            pct_1231 = row['12/31']
            pct_12 = row['1/2']
            pct_13 = row['1/3']
            
            def format_pct(pct):
                if pd.notna(pct):
                    pct_color = "green" if pct > 0 else "red" if pct < 0 else "white"
                    return f"[{pct_color}]{pct:.2f}%[/{pct_color}]"
                return "N/A"
            
            table.add_row(
                code,
                format_pct(pct_1231),
                format_pct(pct_12),
                format_pct(pct_13)
            )
        
        console.print(table)
        console.print()
        
        # 格式化涨跌幅为百分比（保留2位小数）
        for col in ['12/31', '1/2', '1/3']:
            if col in result_df.columns:
                result_df[col] = result_df[col].apply(lambda x: round(x, 2) if pd.notna(x) else None)
        
        # 导出到CSV
        result_df.to_csv(output_file, index=False, encoding='utf-8-sig', float_format='%.2f')
        print(f"[OK] 数据已导出到: {output_file}")
        print(f"共 {len(result_df)} 条记录")
        
        # 导出到Excel（如果安装了openpyxl）
        try:
            excel_file = output_file.replace('.csv', '.xlsx')
            from openpyxl import load_workbook
            from openpyxl.styles import Font
            
            # 先导出
            result_df.to_excel(excel_file, index=False, engine='openpyxl')
            
            # 打开工作簿，设置格式
            wb = load_workbook(excel_file)
            ws = wb.active
            
            # 设置涨跌幅列为数字格式（保留2位小数）
            for col_idx in range(2, 5):  # 12/31, 1/2, 1/3 列
                for row_idx in range(2, ws.max_row + 1):
                    cell = ws.cell(row=row_idx, column=col_idx)
                    if cell.value is not None:
                        cell.number_format = '0.00'
            
            wb.save(excel_file)
            print(f"[OK] 数据已导出到: {excel_file}")
        except ImportError:
            print("[提示] 安装 openpyxl 可导出Excel格式 (pip install openpyxl)")
        except Exception as e:
            print(f"[警告] Excel导出失败: {e}")
        
        return True
        
    except Exception as e:
        print(f"[错误] 查询失败: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()

def main():
    """主函数"""
    # 股票代码列表
    codes = [
        '000592',
        '002050',
        '605377',
        '600580',
        '605117',
        '002911',
        '000977',
        '600900',
        '601398',
        '002460',
        '600548',
        '000429',
        '000333',
        '002596'
    ]
    
    # 日期范围：2024-12-31 到 2025-01-03
    start_date = '2024-12-31'
    end_date = '2025-01-03'
    
    console.print("[bold cyan]股票涨跌幅数据导出[/bold cyan]\n")
    
    success = export_stock_changes(codes, start_date, end_date, 'stock_changes_20241231_20250103.csv')
    
    return 0 if success else 1

if __name__ == "__main__":
    import sys
    sys.exit(main())

