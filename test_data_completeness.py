#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据完整性测试脚本
用于验证股票数据采集的完整性
"""

import sys
import os
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from get_price import (
    get_all_stocks_once, 
    get_stocks, 
    verify_data_completeness,
    verify_pagination_completeness,
    check_em_api
)
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

def test_api_availability():
    """测试API可用性"""
    print("="*60)
    print("1. API可用性测试")
    print("="*60)
    ok = check_em_api()
    if ok:
        print("✅ API接口可用")
    else:
        print("❌ API接口不可用")
    return ok

def test_data_collection():
    """测试数据采集"""
    print("\n" + "="*60)
    print("2. 数据采集测试")
    print("="*60)
    
    # 测试获取全市场数据
    print("正在获取全市场股票数据...")
    df = get_all_stocks_once()
    
    if df.empty:
        print("❌ 未获取到任何数据")
        return False, df
    
    print(f"✅ 获取到 {len(df)} 只股票数据")
    
    # 验证数据完整性
    is_complete, issues = verify_data_completeness(df, expected_min_count=2500)
    
    print(f"\n数据完整性验证:")
    print(f"  完整性: {'✅ 通过' if is_complete else '⚠️  有警告'}")
    if issues:
        for issue in issues:
            print(f"  {issue}")
    
    return is_complete, df

def test_pagination_completeness():
    """测试分页完整性"""
    print("\n" + "="*60)
    print("3. 分页完整性测试")
    print("="*60)
    
    session = requests.Session()
    session.trust_env = False
    retry = Retry(total=5, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504), raise_on_status=False)
    session.mount('https://', HTTPAdapter(max_retries=retry))
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Referer": "https://quote.eastmoney.com/center/gridlist.html"
    })
    
    path = "/api/qt/clist/get"
    base_params = {
        "pn": "1",
        "pz": "1000",
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fields": "f12,f14,f2,f3,f4,f5,f6,f7,f15,f16,f17,f18,f10,f8,f9,f23"
    }
    
    fs_list = [
        ("m:1+t:2", "沪主板"),
        ("m:0+t:6", "深主板"),
    ]
    
    all_complete = True
    total_expected = 0
    total_actual = 0
    
    for fs_param, fs_name in fs_list:
        print(f"\n测试 {fs_name}:")
        is_complete, actual, expected, missing_pages = verify_pagination_completeness(
            fs_param, session, path, base_params
        )
        total_expected += expected
        total_actual += actual
        
        status = "✅" if is_complete else "❌"
        print(f"  {status} 预期: {expected} 只, 实际: {actual} 只")
        if missing_pages:
            print(f"  ⚠️  缺失页码: {missing_pages}")
            all_complete = False
        if actual < expected:
            print(f"  ⚠️  数据不完整，缺失 {expected - actual} 只股票")
            all_complete = False
    
    print(f"\n总体结果:")
    print(f"  预期总数: {total_expected} 只")
    print(f"  实际总数: {total_actual} 只")
    if total_expected > 0:
        completeness_rate = total_actual / total_expected * 100
        print(f"  完整率: {completeness_rate:.2f}%")
        if completeness_rate >= 99.5:
            print(f"  ✅ 数据采集完整（完整率 >= 99.5%）")
        else:
            print(f"  ⚠️  数据采集不完整（完整率 < 99.5%）")
            all_complete = False
    
    return all_complete

def test_database_integrity(db_path='stock_data.db'):
    """测试数据库完整性"""
    print("\n" + "="*60)
    print("4. 数据库完整性测试")
    print("="*60)
    
    if not os.path.exists(db_path):
        print(f"❌ 数据库文件不存在: {db_path}")
        return False
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 检查表是否存在
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='stock_price'")
    if not cursor.fetchone():
        print("❌ stock_price 表不存在")
        conn.close()
        return False
    
    # 获取最新交易日
    cursor.execute("SELECT MAX(trade_date) FROM stock_price")
    result = cursor.fetchone()
    if not result or not result[0]:
        print("❌ 数据库中无数据")
        conn.close()
        return False
    
    latest_date = result[0]
    print(f"最新交易日: {latest_date}")
    
    # 获取该日期的数据
    query = "SELECT * FROM stock_price WHERE trade_date = ?"
    df = pd.read_sql_query(query, conn, params=(latest_date,))
    conn.close()
    
    if df.empty:
        print(f"❌ {latest_date} 无数据")
        return False
    
    print(f"股票数量: {len(df)}")
    
    # 验证数据完整性
    is_complete, issues = verify_data_completeness(df, expected_min_count=2500)
    
    print(f"完整性: {'✅ 通过' if is_complete else '⚠️  有警告'}")
    if issues:
        for issue in issues:
            print(f"  {issue}")
    
    # 检查历史数据连续性
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT trade_date FROM stock_price ORDER BY trade_date DESC LIMIT 10")
    recent_dates = [row[0] for row in cursor.fetchall()]
    conn.close()
    
    print(f"\n最近10个交易日:")
    for date in recent_dates[:5]:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM stock_price WHERE trade_date = ?", (date,))
        count = cursor.fetchone()[0]
        conn.close()
        print(f"  {date}: {count} 只股票")
    
    return is_complete

def main():
    """主测试流程"""
    print("\n" + "="*60)
    print("股票数据完整性测试")
    print("="*60)
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    results = {}
    
    # 1. API可用性测试
    results['api'] = test_api_availability()
    
    if not results['api']:
        print("\n❌ API不可用，跳过后续测试")
        return
    
    # 2. 数据采集测试
    results['collection'], df = test_data_collection()
    
    # 3. 分页完整性测试
    results['pagination'] = test_pagination_completeness()
    
    # 4. 数据库完整性测试
    results['database'] = test_database_integrity()
    
    # 总结
    print("\n" + "="*60)
    print("测试总结")
    print("="*60)
    print(f"API可用性: {'✅' if results['api'] else '❌'}")
    print(f"数据采集: {'✅' if results['collection'] else '⚠️'}")
    print(f"分页完整性: {'✅' if results['pagination'] else '❌'}")
    print(f"数据库完整性: {'✅' if results['database'] else '⚠️'}")
    
    all_passed = all(results.values())
    if all_passed:
        print("\n✅ 所有测试通过，数据采集完整")
        return 0
    else:
        print("\n⚠️  部分测试未通过，请检查数据采集流程")
        return 1

if __name__ == "__main__":
    sys.exit(main())

