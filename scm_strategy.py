#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SCM交易策略系统 - 最新5周版本
功能：
1. 计算最新5周的股票表现数据
2. 实现SCM评分策略
3. 生成Excel报表
4. 多线程优化处理
"""

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import sys
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import traceback
from typing import Dict, List, Tuple, Optional
from openpyxl.styles import PatternFill
from openpyxl.formatting.rule import ColorScaleRule

# 配置日志系统
def setup_logging():
    """设置日志系统"""
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    # 清空现有日志文件
    log_file = log_dir / 'scm_strategy.log'
    if log_file.exists():
        log_file.unlink()
    
    formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s'
    )
    
    # 文件处理器 - 固定文件名
    file_handler = logging.FileHandler(
        log_file,
        encoding='utf-8'
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.DEBUG)
    
    # 控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(logging.INFO)
    
    # 配置根日志器
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger

# 初始化日志
logger = setup_logging()

# 数据库路径
STOCK_DB_PATH = '/home/bxdm/PycharmProjects/PythonProject/stock_data.db'
PERFORMANCE_DB_PATH = '/home/bxdm/PycharmProjects/SCM_Quant/performance.db'

# 自动检测CPU核心数
def get_optimal_threads():
    """获取最优线程数"""
    try:
        cpu_count = os.cpu_count()
        
        # 根据CPU核心数计算最优线程数
        if cpu_count >= 16:
            optimal_threads = min(cpu_count - 2, 12)  # 留2个核心给系统
        elif cpu_count >= 8:
            optimal_threads = min(cpu_count - 1, 8)
        elif cpu_count >= 4:
            optimal_threads = min(cpu_count, 6)
        else:
            optimal_threads = min(cpu_count, 4)
        
        logger.info(f"检测到CPU核心数: {cpu_count}, 设置最优线程数: {optimal_threads}")
        return optimal_threads
        
    except Exception as e:
        logger.warning(f"CPU检测失败: {e}, 使用默认4线程")
        return 4

# 尝试导入weekly_report模块的函数
def try_import_weekly_report():
    """尝试导入weekly_report模块的函数"""
    try:
        weekly_report_path = "/home/bxdm/PycharmProjects/Notebook/Python 量化投资"
        if weekly_report_path not in sys.path:
            sys.path.append(weekly_report_path)
        
        import weekly_report
        
        if hasattr(weekly_report, 'calculate_week_performance') and hasattr(weekly_report, 'get_all_stocks'):
            logger.info("✓ 成功导入weekly_report模块的函数")
            return weekly_report.calculate_week_performance, weekly_report.get_all_stocks
        else:
            logger.warning("weekly_report模块缺少必要函数")
            return None, None
            
    except ImportError as e:
        logger.warning(f"无法导入weekly_report模块: {e}")
        return None, None
    except Exception as e:
        logger.error(f"导入weekly_report时发生错误: {e}")
        return None, None

# 尝试导入函数
calculate_week_performance, get_all_stocks = try_import_weekly_report()

# 如果导入失败，使用内置实现
if calculate_week_performance is None:
    logger.info("使用内置函数实现")
    
    def calculate_week_performance(group):
        """计算单只股票一周的表现指标（内置实现）"""
        df = group.copy()
        if df.empty:
            return None

        # 统一转换为数值类型，处理无效值
        numeric_cols = ['open', 'close', 'high', 'low', 'volume', 'turnover', 'change', 'pct_chg']
        for col in numeric_cols:
            df[col] = pd.to_numeric(df[col], errors='coerce')

        # 检查是否有NaN或无效值
        if df[numeric_cols].isna().any().any() or (df[['open', 'close', 'high', 'low']] <= 0).any().any() or (
                df['volume'] < 0).any() or (df['turnover'] < 0).any():
            # 调试信息：记录数据验证失败的原因
            logger.debug(f"数据验证失败: stock_code={df.iloc[0]['stock_code'] if not df.empty else 'unknown'}")
            return None

        # 基本数据
        first_day = df.iloc[0]
        last_day = df.iloc[-1]

        # 周开盘价和周收盘价
        week_open = first_day['open']
        week_close = last_day['close']

        # 周最高价和最低价
        week_high = df['high'].max()
        week_low = df['low'].min()

        # 周涨跌幅
        week_change = week_close - week_open
        week_change_pct = (week_change / week_open * 100) if week_open > 0 else 0

        # 周成交量和成交额
        week_volume = df['volume'].sum()
        week_turnover = df['turnover'].sum()

        # 交易天数
        trading_days = len(df)

        # 日均成交量
        avg_daily_volume = week_volume / trading_days if trading_days > 0 else 0

        # 振幅
        amplitude = ((week_high - week_low) / week_open * 100) if week_open > 0 else 0

        # 计算上涨和下跌天数
        up_days = len(df[df['pct_chg'] > 0])
        down_days = len(df[df['pct_chg'] < 0])

        return {
            'stock_code': first_day['stock_code'],
            'name': first_day['name'],
            'week_open': week_open,
            'week_close': week_close,
            'week_high': week_high,
            'week_low': week_low,
            'week_change': week_change,
            'week_change_pct': week_change_pct,
            'week_volume': week_volume,
            'week_turnover': week_turnover,
            'avg_daily_volume': avg_daily_volume,
            'amplitude': amplitude,
            'trading_days': trading_days,
            'up_days': up_days,
            'down_days': down_days
        }

if get_all_stocks is None:
    def get_all_stocks():
        """获取数据库中所有股票列表（内置实现）"""
        conn = sqlite3.connect(STOCK_DB_PATH)
        query = "SELECT DISTINCT stock_code, name FROM stock_price ORDER BY stock_code"
        df = pd.read_sql_query(query, conn)
        conn.close()
        return df


# SCM计算器
class SCMCalculator:
    """SCM计算器"""
    
    def calculate_scm_score(self, week_change_pct):
        """计算SCM评分"""
        if week_change_pct > 0:
            if week_change_pct <= 5:
                return week_change_pct * 0.5
            elif week_change_pct <= 10:
                return 2.5 + (week_change_pct - 5) * 0.8
            elif week_change_pct <= 20:
                return 6.5 + (week_change_pct - 10) * 1.0
            else:
                return 16.5 + (week_change_pct - 20) * 1.2
        elif week_change_pct < 0:
            if week_change_pct >= -5:
                return week_change_pct * 0.5
            elif week_change_pct >= -10:
                return -2.5 + (week_change_pct + 5) * 0.8
            elif week_change_pct >= -20:
                return -6.5 + (week_change_pct + 10) * 1.0
            else:
                return -16.5 + (week_change_pct + 20) * 1.2
        else:
            return 0.0
    
    def get_scm_rating(self, score):
        """获取SCM评级"""
        if score >= 20:
            return 'A+'
        elif score >= 15:
            return 'A'
        elif score >= 10:
            return 'A-'
        elif score >= 5:
            return 'B+'
        elif score >= 0:
            return 'B'
        elif score >= -5:
            return 'B-'
        elif score >= -10:
            return 'C+'
        elif score >= -15:
            return 'C'
        elif score >= -20:
            return 'C-'
        else:
            return 'D'

# 性能监控类
class PerformanceMonitor:
    """性能监控类"""
    
    def __init__(self):
        self.start_time = None
        self.step_times = {}
        self.step_counts = {}
        self.lock = threading.Lock()
    
    def start_timing(self, step_name: str):
        """开始计时"""
        with self.lock:
            self.step_times[step_name] = time.time()
            if step_name not in self.step_counts:
                self.step_counts[step_name] = 0
    
    def end_timing(self, step_name: str, count: int = 1):
        """结束计时并记录"""
        with self.lock:
            if step_name in self.step_times:
                elapsed = time.time() - self.step_times[step_name]
                self.step_counts[step_name] += count
                logger.info(f"{step_name} 耗时: {elapsed:.2f}秒, 处理数量: {count}")
                return elapsed
        return 0
    
    def get_summary(self):
        """获取性能摘要"""
        summary = {}
        for step, count in self.step_counts.items():
            if step in self.step_times:
                elapsed = time.time() - self.step_times[step]
                summary[step] = {
                    'count': count,
                    'elapsed': elapsed,
                    'avg_per_item': elapsed / count if count > 0 else 0
                }
        return summary

class SCMStrategy:
    """SCM交易策略类 - 最新5周版本"""
    
    def __init__(self):
        self.stock_db_path = STOCK_DB_PATH
        self.performance_db_path = PERFORMANCE_DB_PATH
        self.max_workers = get_optimal_threads()
        self.performance_monitor = PerformanceMonitor()
        self.lock = threading.Lock()
        self.calculator = SCMCalculator()
        
        logger.info(f"SCM策略系统初始化完成，最优线程数: {self.max_workers}")
    
    def get_all_weeks_from_2025(self) -> List[Dict]:
        """获取从2025年1月1日到今天的所有周数"""
        self.performance_monitor.start_timing("get_all_weeks_from_2025")
        
        # 获取当前日期
        today = datetime.now()
        
        # 设置起始日期为2025年1月1日
        start_date = datetime(2025, 1, 1)
        
        # 找到2025年1月1日所在周的周一
        days_since_monday = start_date.weekday()
        first_monday = start_date - timedelta(days=days_since_monday)
        
        # 找到当前日期所在周的周一
        days_since_monday = today.weekday()
        latest_monday = today - timedelta(days=days_since_monday)
        
        week_ranges = []
        week_number = 1
        
        # 从第一个周一开始，到当前周结束
        current_monday = first_monday
        while current_monday <= latest_monday:
            week_friday = current_monday + timedelta(days=4)
            
            week_ranges.append({
                'week_start': current_monday.strftime('%Y%m%d'),
                'week_end': week_friday.strftime('%Y%m%d'),
                'week_number': week_number,
                'week_label': f'WK{str(week_number).zfill(2)}'
            })
            
            current_monday += timedelta(weeks=1)
            week_number += 1
        
        elapsed = self.performance_monitor.end_timing("get_all_weeks_from_2025", len(week_ranges))
        logger.info(f"获取了从2025年1月1日到今天的所有 {len(week_ranges)} 周的数据范围")
        
        for week in week_ranges:
            logger.info(f"{week['week_label']}: {week['week_start']} 至 {week['week_end']}")
        
        return week_ranges
    
    def get_stock_data_for_week(self, week_start: str, week_end: str) -> pd.DataFrame:
        """获取指定周的所有股票数据"""
        conn = sqlite3.connect(self.stock_db_path)
        query = """
                SELECT trade_date, stock_code, name, open, close, high, low, volume, turnover, change, pct_chg
                FROM stock_price
                WHERE trade_date >= ? AND trade_date <= ?
                ORDER BY stock_code, trade_date ASC
                """
        df = pd.read_sql_query(query, conn, params=(week_start, week_end))
        conn.close()
        return df
    
    def create_performance_database(self):
        """创建performance数据库和表结构"""
        self.performance_monitor.start_timing("create_database")
        
        conn = sqlite3.connect(self.performance_db_path)
        cursor = conn.cursor()
        
        # 创建performance表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_code TEXT NOT NULL,
                stock_name TEXT NOT NULL,
                week_number INTEGER NOT NULL,
                week_start TEXT NOT NULL,
                week_end TEXT NOT NULL,
                week_open REAL,
                week_close REAL,
                week_high REAL,
                week_low REAL,
                week_change REAL,
                week_change_pct REAL,
                week_volume REAL,
                week_turnover REAL,
                avg_daily_volume REAL,
                amplitude REAL,
                trading_days INTEGER,
                up_days INTEGER DEFAULT 0,
                down_days INTEGER DEFAULT 0,
                scm_score REAL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(stock_code, week_number)
            )
        ''')
        
        # 创建SCM评分表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scm_ratings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_code TEXT NOT NULL,
                stock_name TEXT NOT NULL,
                current_score REAL DEFAULT 0,
                total_weeks INTEGER DEFAULT 0,
                up_weeks INTEGER DEFAULT 0,
                down_weeks INTEGER DEFAULT 0,
                up_days INTEGER DEFAULT 0,
                down_days INTEGER DEFAULT 0,
                cumulative_return REAL DEFAULT 0,
                latest_price REAL,
                latest_rating TEXT DEFAULT 'C',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(stock_code)
            )
        ''')
        
        
        conn.commit()
        conn.close()
        
        self.performance_monitor.end_timing("create_database")
        logger.info("✓ Performance数据库创建成功")
    
    def process_stock_group(self, args: Tuple) -> Tuple[int, int]:
        """处理单个股票组（多线程用）"""
        stock_code, group, week_num, week_start, week_end = args
        
        try:
            # 计算周绩效
            performance = calculate_week_performance(group)
            
            if performance:
                # 计算SCM评分
                scm_score = self.calculator.calculate_scm_score(performance['week_change_pct'])
                
                # 保存到performance表
                self.save_performance_data(stock_code, week_num, week_start, week_end, 
                                        performance, scm_score)
                
                # 更新SCM评分
                # 兼容性处理：检查是否有up_days和down_days字段
                up_days = performance.get('up_days', 0)
                down_days = performance.get('down_days', 0)
                
                self.update_scm_rating(stock_code, performance['name'], 
                                     scm_score, performance['week_change_pct'], 
                                     performance['week_close'], up_days, down_days)
                
                return 1, 0  # 成功处理1个，失败0个
            else:
                return 0, 1  # 成功0个，失败1个
                
        except Exception as e:
            logger.error(f"处理股票 {stock_code} 时出错: {e}")
            logger.debug(f"错误详情: {traceback.format_exc()}")
            return 0, 1
    
    def check_existing_data(self, week_ranges):
        """检查已有数据，返回需要处理的周"""
        conn = sqlite3.connect(self.performance_db_path)
        cursor = conn.cursor()
        
        existing_weeks = set()
        cursor.execute("SELECT DISTINCT week_number FROM performance")
        for row in cursor.fetchall():
            existing_weeks.add(row[0])
        
        conn.close()
        
        # 检查哪些周需要处理
        weeks_to_process = []
        for week_info in week_ranges:
            week_num = week_info['week_number']
            if week_num not in existing_weeks:
                weeks_to_process.append(week_info)
                logger.info(f"{week_info['week_label']} 需要处理（新数据）")
            else:
                logger.info(f"{week_info['week_label']} 已存在，跳过处理")
        
        return weeks_to_process

    def process_all_weeks_data(self):
        """处理从2025年1月1日到今天的所有周数数据（带缓存逻辑）"""
        logger.info("=== 开始处理从2025年1月1日到今天的所有周数SCM交易策略数据 ===")
        
        # 创建performance数据库
        self.create_performance_database()
        
        # 获取从2025年1月1日到今天的所有周数
        week_ranges = self.get_all_weeks_from_2025()
        
        # 检查已有数据
        weeks_to_process = self.check_existing_data(week_ranges)
        
        if not weeks_to_process:
            logger.info("✓ 所有数据已存在，无需重新计算")
            return 0, 0
        
        # 获取所有股票列表
        self.performance_monitor.start_timing("get_all_stocks")
        all_stocks = get_all_stocks()
        self.performance_monitor.end_timing("get_all_stocks", len(all_stocks))
        logger.info(f"数据库中共有 {len(all_stocks)} 只股票")
        
        # 初始化SCM评分表
        self.initialize_scm_ratings(all_stocks)
        
        total_processed = 0
        total_failed = 0
        
        # 只处理需要处理的周数据
        for week_info in weeks_to_process:
            week_num = week_info['week_number']
            week_start = week_info['week_start']
            week_end = week_info['week_end']
            week_label = week_info['week_label']
            
            logger.info(f"开始处理 {week_label} 数据 ({week_start} 至 {week_end})")
            self.performance_monitor.start_timing(f"week_{week_num}")
            
            # 获取本周数据
            week_data = self.get_stock_data_for_week(week_start, week_end)
            
            if week_data.empty:
                logger.warning(f"{week_label} 无数据")
                self.performance_monitor.end_timing(f"week_{week_num}", 0)
                continue
            
            # 按股票分组
            grouped = week_data.groupby('stock_code')
            stock_groups = [(stock_code, group, week_num, week_start, week_end) 
                          for stock_code, group in grouped]
            
            logger.info(f"{week_label} 共有 {len(stock_groups)} 只股票的数据")
            
            # 多线程处理
            processed_count = 0
            failed_count = 0
            
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                # 提交所有任务
                future_to_stock = {
                    executor.submit(self.process_stock_group, args): args[0] 
                    for args in stock_groups
                }
                
                # 收集结果
                for future in as_completed(future_to_stock):
                    stock_code = future_to_stock[future]
                    try:
                        success, failed = future.result()
                        processed_count += success
                        failed_count += failed
                    except Exception as e:
                        logger.error(f"处理股票 {stock_code} 时发生异常: {e}")
                        failed_count += 1
            
            elapsed = self.performance_monitor.end_timing(f"week_{week_num}", processed_count)
            logger.info(f"{week_label} 处理完成: 成功 {processed_count} 只, 失败 {failed_count} 只, "
                       f"耗时 {elapsed:.2f}秒")
            
            total_processed += processed_count
            total_failed += failed_count
        
        logger.info(f"✓ 数据处理完成: 总计成功 {total_processed} 只, 失败 {total_failed} 只")
        return total_processed, total_failed
    
    def initialize_scm_ratings(self, all_stocks: pd.DataFrame):
        """初始化SCM评分表"""
        self.performance_monitor.start_timing("initialize_scm_ratings")
        
        conn = sqlite3.connect(self.performance_db_path)
        cursor = conn.cursor()
        
        for _, stock in all_stocks.iterrows():
            cursor.execute('''
                INSERT OR IGNORE INTO scm_ratings 
                (stock_code, stock_name, current_score, total_weeks, up_weeks, down_weeks, 
                 up_days, down_days, cumulative_return, latest_price, latest_rating)
                VALUES (?, ?, 0, 0, 0, 0, 0, 0, 0, 0, 'C')
            ''', (stock['stock_code'], stock['name']))
        
        conn.commit()
        conn.close()
        
        self.performance_monitor.end_timing("initialize_scm_ratings", len(all_stocks))
        logger.info(f"初始化了 {len(all_stocks)} 只股票的SCM评分")
    
    def save_performance_data(self, stock_code: str, week_num: int, week_start: str, 
                            week_end: str, performance: Dict, scm_score: float):
        """保存绩效数据到数据库"""
        conn = sqlite3.connect(self.performance_db_path)
        cursor = conn.cursor()
        
        # 获取上涨和下跌天数
        up_days = performance.get('up_days', 0)
        down_days = performance.get('down_days', 0)
        
        # 调试信息：记录上涨下跌天数
        if stock_code == '000039':  # 只记录一只股票的调试信息
            logger.debug(f"股票 {stock_code} 上涨天数: {up_days}, 下跌天数: {down_days}")
        
        cursor.execute('''
            INSERT OR REPLACE INTO performance 
            (stock_code, stock_name, week_number, week_start, week_end, week_open, week_close,
             week_high, week_low, week_change, week_change_pct, week_volume, week_turnover,
             avg_daily_volume, amplitude, trading_days, up_days, down_days, scm_score)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            stock_code, performance['name'], week_num, week_start, week_end,
            performance['week_open'], performance['week_close'], performance['week_high'],
            performance['week_low'], performance['week_change'], performance['week_change_pct'],
            performance['week_volume'], performance['week_turnover'], performance['avg_daily_volume'],
            performance['amplitude'], performance['trading_days'], up_days, down_days, scm_score
        ))
        
        conn.commit()
        conn.close()
    
    def update_scm_rating(self, stock_code: str, stock_name: str, scm_score: float, 
                         week_change_pct: float, latest_price: float, up_days: int = 0, down_days: int = 0):
        """更新SCM评分"""
        conn = sqlite3.connect(self.performance_db_path)
        cursor = conn.cursor()
        
        # 获取当前评分
        cursor.execute('SELECT current_score, total_weeks, up_weeks, down_weeks, up_days, down_days, cumulative_return FROM scm_ratings WHERE stock_code = ?', (stock_code,))
        result = cursor.fetchone()
        
        if result:
            current_score, total_weeks, up_weeks, down_weeks, db_up_days, db_down_days, cumulative_return = result
            
            # 更新评分
            new_score = current_score + scm_score
            new_total_weeks = total_weeks + 1
            new_up_weeks = up_weeks + (1 if week_change_pct > 0 else 0)
            new_down_weeks = down_weeks + (1 if week_change_pct < 0 else 0)
            new_up_days = db_up_days + up_days
            new_down_days = db_down_days + down_days
            new_cumulative_return = cumulative_return + week_change_pct
            
            # 获取新评级
            new_rating = self.calculator.get_scm_rating(new_score)
            
            # 更新数据库
            cursor.execute('''
                UPDATE scm_ratings 
                SET current_score = ?, total_weeks = ?, up_weeks = ?, down_weeks = ?,
                    up_days = ?, down_days = ?, cumulative_return = ?, latest_price = ?, 
                    latest_rating = ?, updated_at = CURRENT_TIMESTAMP
                WHERE stock_code = ?
            ''', (new_score, new_total_weeks, new_up_weeks, new_down_weeks, 
                  new_up_days, new_down_days, new_cumulative_return, latest_price, new_rating, stock_code))
        
        conn.commit()
        conn.close()
    
    def beautify_excel_file(self, excel_filename: str, df_horizontal: pd.DataFrame):
        """美化Excel文件 - 为WK列添加色阶"""
        try:
            from openpyxl import load_workbook
            from openpyxl.formatting.rule import ColorScaleRule
            
            # 加载工作簿
            wb = load_workbook(excel_filename)
            ws = wb['SCM最新5周报表']
            
            # 找到WK列和对应的数值列
            wk_columns = []
            wk_value_columns = []
            
            for col_idx, col_name in enumerate(df_horizontal.columns, 1):
                if col_name.startswith('WK') and not col_name.endswith('_value'):
                    wk_columns.append((col_idx, col_name))
                elif col_name.endswith('_value'):
                    wk_value_columns.append((col_idx, col_name))
            
            if not wk_columns:
                logger.warning("未找到WK列，跳过色阶美化")
                return
            
            # 为每个WK列添加色阶（使用对应的数值列）
            for wk_col_idx, wk_col_name in wk_columns:
                wk_col_letter = ws.cell(row=1, column=wk_col_idx).column_letter
                
                # 找到对应的数值列
                value_col_name = f"{wk_col_name}_value"
                value_col_idx = None
                for v_col_idx, v_col_name in wk_value_columns:
                    if v_col_name == value_col_name:
                        value_col_idx = v_col_idx
                        break
                
                if value_col_idx is None:
                    logger.warning(f"未找到 {value_col_name} 列，跳过 {wk_col_name} 的色阶")
                    continue
                
                value_col_letter = ws.cell(row=1, column=value_col_idx).column_letter
                
                # 创建色阶规则：绿色表示上涨，红色表示下跌
                # 使用数值列作为参考
                color_scale_rule = ColorScaleRule(
                    start_type='min', start_color='FF0000',  # 红色（最大跌幅）
                    mid_type='num', mid_value=0, mid_color='FFFFFF',  # 白色（0%）
                    end_type='max', end_color='00FF00'  # 绿色（最大涨幅）
                )
                
                # 应用色阶到WK列（从第2行开始，跳过标题行）
                range_str = f'{wk_col_letter}2:{wk_col_letter}{len(df_horizontal) + 1}'
                ws.conditional_formatting.add(range_str, color_scale_rule)
                
                # 隐藏数值列
                ws.column_dimensions[value_col_letter].hidden = True
                
                logger.debug(f"为列 {wk_col_letter} 添加色阶: {range_str} (基于 {value_col_letter})")
            
            # 保存美化后的文件
            wb.save(excel_filename)
            logger.info(f"✓ Excel文件美化完成，为 {len(wk_columns)} 个WK列添加了色阶")
            
        except Exception as e:
            logger.warning(f"Excel美化失败: {e}")
            logger.debug(f"错误详情: {traceback.format_exc()}")
    
    def beautify_ods_file(self, ods_filename: str, df_horizontal: pd.DataFrame):
        """美化ODS文件 - 为WK列添加色阶"""
        try:
            # ODS格式暂时不支持复杂的条件格式，先记录日志
            logger.info("ODS格式暂不支持色阶美化，但数据已正确生成")
            
            # 可以在这里添加其他ODS美化功能，如字体、边框等
            # 由于ODS格式的限制，色阶功能可能需要使用LibreOffice手动设置
            
        except Exception as e:
            logger.warning(f"ODS美化失败: {e}")
            logger.debug(f"错误详情: {traceback.format_exc()}")
    
    def generate_excel_report(self) -> str:
        """生成Excel报表（包含多个sheet）"""
        logger.info("=== 生成Excel报表 ===")
        self.performance_monitor.start_timing("generate_excel_report")
        
        conn = sqlite3.connect(self.performance_db_path)
        
        # 创建LibreOffice ODS文件
        current_date = datetime.now().strftime('%Y%m%d')
        ods_filename = f'SCM_Horizontal_Report_{current_date}.ods'
        
        try:
            # 创建Excel writer
            with pd.ExcelWriter(ods_filename, engine='odf') as writer:
                
                # Sheet 1: 2025年度每周报表
                self._generate_weekly_report_sheet(conn, writer, '2025年度每周报表')
                
                
                # Sheet 3: 最近5周报表
                self._generate_recent_5weeks_sheet(conn, writer, '最近5周报表')
            
            elapsed = self.performance_monitor.end_timing("generate_excel_report")
            logger.info(f"✓ LibreOffice ODS报表已生成: {ods_filename}, 耗时: {elapsed:.2f}秒")
            return ods_filename
            
        except Exception as e:
            logger.error(f"生成ODS报告时出错: {e}")
            # 生成CSV报告作为备选
            csv_filename = f'SCM_Report_{current_date}.csv'
            # 生成简化的CSV报告
            self._generate_csv_report(conn, csv_filename)
            logger.info(f"✓ CSV报告已生成: {csv_filename}")
            return csv_filename
        finally:
            conn.close()
    
    def _generate_weekly_report_sheet(self, conn, writer, sheet_name):
        """生成2025年度每周报表sheet"""
        logger.info(f"生成 {sheet_name} sheet")
        
        # 获取SCM评分数据，过滤掉ST股票
        query = '''
            SELECT stock_code, stock_name, current_score, total_weeks, up_weeks, down_weeks,
                   up_days, down_days, cumulative_return, latest_price, latest_rating
            FROM scm_ratings
            WHERE total_weeks > 0 
            AND stock_name NOT LIKE '%ST%'
            AND stock_name NOT LIKE '%*ST%'
            AND stock_name NOT LIKE '%st%'
            ORDER BY current_score DESC
        '''
        df_ratings = pd.read_sql_query(query, conn)
        
        # 获取从2025年1月1日到今天的所有周数信息
        week_ranges = self.get_all_weeks_from_2025()
        
        # 创建横向数据框
        horizontal_data = []
        
        for _, stock in df_ratings.iterrows():
            stock_code = stock['stock_code']
            stock_name = stock['stock_name']
            
            # 获取该股票的所有周数据
            week_query = '''
                SELECT week_number, week_change_pct, scm_score
                FROM performance
                WHERE stock_code = ?
                ORDER BY week_number
            '''
            week_data = pd.read_sql_query(week_query, conn, params=(stock_code,))
            
            # 创建行数据
            row_data = {
                '股票代码': stock_code,
                '股票名称': stock_name,
                '上涨周数': stock['up_weeks'],
                '下跌周数': stock['down_weeks'],
                '上涨天数': stock['up_days'],
                '下跌天数': stock['down_days'],
                '累积涨幅': f"{stock['cumulative_return']:.2f}%",
                '累积涨跌': stock['cumulative_return'],
                '最新评分': f"{stock['current_score']:.2f}",
                '最新评级': stock['latest_rating'],
                '最新单价': stock['latest_price']
            }
            
            # 添加每周数据
            for week_info in week_ranges:
                week_num = week_info['week_number']
                week_key = week_info['week_label']
                
                # 查找该周的数据
                week_row = week_data[week_data['week_number'] == week_num]
                if not week_row.empty:
                    row_data[week_key] = f"{week_row.iloc[0]['week_change_pct']:.2f}%"
                else:
                    row_data[week_key] = "N/A"
            
            horizontal_data.append(row_data)
        
        # 创建DataFrame并写入sheet
        df_horizontal = pd.DataFrame(horizontal_data)
        df_horizontal.to_excel(writer, sheet_name=sheet_name, index=False)
    
    
    def _generate_recent_5weeks_sheet(self, conn, writer, sheet_name):
        """生成最近5周报表sheet"""
        logger.info(f"生成 {sheet_name} sheet")
        
        # 获取最近5周数据
        week_ranges = self.get_all_weeks_from_2025()
        recent_5_weeks = week_ranges[-5:]  # 取最后5周
        
        # 获取所有股票列表
        query = '''
            SELECT DISTINCT stock_code, stock_name
            FROM scm_ratings
            WHERE total_weeks > 0 
            AND stock_name NOT LIKE '%ST%'
            AND stock_name NOT LIKE '%*ST%'
            AND stock_name NOT LIKE '%st%'
            ORDER BY stock_code
        '''
        df_stocks = pd.read_sql_query(query, conn)
        
        # 创建最近5周数据
        recent_data = []
        
        for _, stock in df_stocks.iterrows():
            stock_code = stock['stock_code']
            stock_name = stock['stock_name']
            
            # 获取该股票最近5周的详细数据
            week_query = '''
                SELECT week_number, week_change_pct, scm_score, up_days, down_days, trading_days
                FROM performance
                WHERE stock_code = ? AND week_number >= ?
                ORDER BY week_number
            '''
            week_data = pd.read_sql_query(week_query, conn, params=(stock_code, recent_5_weeks[0]['week_number']))
            
            if week_data.empty:
                continue
            
            # 计算最近5周的KPI
            recent_up_weeks = len(week_data[week_data['week_change_pct'] > 0])
            recent_down_weeks = len(week_data[week_data['week_change_pct'] < 0])
            recent_up_days = week_data['up_days'].sum()
            recent_down_days = week_data['down_days'].sum()
            recent_total_days = week_data['trading_days'].sum()
            
            # 计算最近5周累积涨幅
            recent_cumulative_return = 0
            for _, week_row in week_data.iterrows():
                recent_cumulative_return += week_row['week_change_pct']
            
            # 计算最近5周平均评分
            recent_avg_score = week_data['scm_score'].mean()
            
            # 创建行数据
            row_data = {
                '股票代码': stock_code,
                '股票名称': stock_name,
                '上涨周数': recent_up_weeks,
                '下跌周数': recent_down_weeks,
                '上涨天数': recent_up_days,
                '下跌天数': recent_down_days,
                '总交易天数': recent_total_days,
                '累积涨幅': f"{recent_cumulative_return:.2f}%",
                '平均评分': f"{recent_avg_score:.2f}"
            }
            
            # 添加最近5周数据
            for week_info in recent_5_weeks:
                week_num = week_info['week_number']
                week_key = week_info['week_label']
                
                # 查找该周的数据
                week_row = week_data[week_data['week_number'] == week_num]
                if not week_row.empty:
                    row_data[week_key] = f"{week_row.iloc[0]['week_change_pct']:.2f}%"
                else:
                    row_data[week_key] = "N/A"
            
            recent_data.append(row_data)
        
        df_recent = pd.DataFrame(recent_data)
        # 按平均评分排序
        df_recent = df_recent.sort_values('平均评分', ascending=False)
        df_recent.to_excel(writer, sheet_name=sheet_name, index=False)
    
    def _generate_csv_report(self, conn, csv_filename):
        """生成简化的CSV报告"""
        query = '''
            SELECT stock_code, stock_name, current_score, total_weeks, up_weeks, down_weeks,
                   up_days, down_days, cumulative_return, latest_price, latest_rating
            FROM scm_ratings
            WHERE total_weeks > 0 
            AND stock_name NOT LIKE '%ST%'
            AND stock_name NOT LIKE '%*ST%'
            AND stock_name NOT LIKE '%st%'
            ORDER BY current_score DESC
        '''
        df_ratings = pd.read_sql_query(query, conn)
        df_ratings.to_csv(csv_filename, index=False, encoding='utf-8-sig')
    
    def run_strategy(self):
        """运行SCM策略"""
        logger.info("=== SCM交易策略系统启动 ===")
        logger.info("处理范围: 从2025年1月1日到今天的所有周数数据")
        logger.info(f"最优线程数: {self.max_workers}")
        
        try:
            # 处理从2025年1月1日到今天的所有周数数据
            processed, failed = self.process_all_weeks_data()
            
            # 生成Excel报表
            report_file = self.generate_excel_report()
            
            # 输出性能摘要
            summary = self.performance_monitor.get_summary()
            logger.info("=== 性能摘要 ===")
            for step, stats in summary.items():
                logger.info(f"{step}: 处理数量 {stats['count']}, "
                           f"总耗时 {stats['elapsed']:.2f}秒, "
                           f"平均每项 {stats['avg_per_item']:.3f}秒")
            
            logger.info("=== SCM交易策略系统运行完成 ===")
            logger.info(f"处理结果: 成功 {processed} 只, 失败 {failed} 只")
            logger.info(f"Excel报表文件: {report_file}")
            
            return processed, failed, report_file
            
        except Exception as e:
            logger.error(f"运行SCM策略时发生错误: {e}")
            logger.debug(f"错误详情: {traceback.format_exc()}")
            raise


if __name__ == "__main__":
    print("="*60)
    print("SCM交易策略系统 - 最新5周版本")
    print("="*60)
    
    # 创建策略实例
    strategy = SCMStrategy()
    
    # 运行策略
    try:
        processed, failed, report_file = strategy.run_strategy()
        
        print(f"\n处理完成!")
        print(f"处理结果: 成功 {processed} 只股票, 失败 {failed} 只股票")
        print(f"报告文件: {report_file}")
        
    except Exception as e:
        print(f"处理失败: {e}")
        logger.error(f"处理失败: {e}")