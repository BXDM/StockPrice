#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""诊断API分页问题"""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import math

EM_HOSTS = [
    "https://push2.eastmoney.com",
    "https://push2his.eastmoney.com",
    "https://push2ex.eastmoney.com",
]

def test_pagination(fs_param, fs_name):
    """测试分页"""
    print(f"\n{'='*60}")
    print(f"测试 {fs_name} ({fs_param})")
    print(f"{'='*60}")
    
    session = requests.Session()
    session.trust_env = False
    retry = Retry(total=3, backoff_factor=0.5, status_forcelist=(429, 500, 502, 503, 504), raise_on_status=False)
    session.mount('https://', HTTPAdapter(max_retries=retry))
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Referer": "https://quote.eastmoney.com/center/gridlist.html"
    })
    
    path = "/api/qt/clist/get"
    params = {
        "pn": "1",
        "pz": "1000",
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fs": fs_param,
        "fields": "f12,f14,f2,f3,f4,f5,f6,f7,f15,f16,f17,f18,f10,f8,f9,f23"
    }
    
    # 获取第一页
    data = None
    for host in EM_HOSTS:
        try:
            response = session.get(host + path, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()
            print(f"使用主机: {host}")
            break
        except Exception as e:
            print(f"主机 {host} 失败: {e}")
            continue
    
    if not data or not data.get('data'):
        print("无法获取数据")
        return
    
    total = int(data['data'].get('total', 0))
    first_page_count = len(data['data'].get('diff', []))
    total_page = math.ceil(total / int(params["pz"])) if total else 1
    
    print(f"总股票数: {total}")
    print(f"每页数量: {params['pz']}")
    print(f"总页数: {total_page}")
    print(f"第1页实际返回: {first_page_count} 只")
    
    # 测试获取所有页
    all_codes = set()
    for stock in data['data'].get('diff', []):
        if stock.get('f12'):
            all_codes.add(stock.get('f12'))
    
    print(f"\n开始获取所有页...")
    for page in range(2, total_page + 1):
        params["pn"] = str(page)
        page_data = None
        for host in EM_HOSTS:
            try:
                response = session.get(host + path, params=params, timeout=15)
                response.raise_for_status()
                page_data = response.json()
                break
            except Exception as e:
                continue
        
        if page_data and page_data.get('data') and page_data['data'].get('diff'):
            page_count = len(page_data['data']['diff'])
            page_codes = {stock.get('f12') for stock in page_data['data']['diff'] if stock.get('f12')}
            all_codes.update(page_codes)
            print(f"  第{page}页: {page_count} 只股票")
        else:
            print(f"  第{page}页: 获取失败")
    
    print(f"\n结果:")
    print(f"  预期总数: {total} 只")
    print(f"  实际获取: {len(all_codes)} 只")
    print(f"  完整率: {len(all_codes)/total*100:.2f}%" if total > 0 else "  N/A")

if __name__ == "__main__":
    fs_list = [
        ("m:1+t:2", "沪主板"),
        ("m:0+t:6", "深主板"),
    ]
    
    for fs_param, fs_name in fs_list:
        test_pagination(fs_param, fs_name)




