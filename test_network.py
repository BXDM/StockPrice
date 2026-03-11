#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试网络连接和代理设置
"""

import requests
import os

def test_network():
    """测试网络连接"""
    print("="*60)
    print("网络连接测试")
    print("="*60)
    
    # 检查代理设置
    print("\n1. 检查代理设置:")
    http_proxy = os.environ.get('HTTP_PROXY') or os.environ.get('http_proxy')
    https_proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    print(f"  HTTP_PROXY: {http_proxy or '未设置'}")
    print(f"  HTTPS_PROXY: {https_proxy or '未设置'}")
    
    # 测试1：不使用代理
    print("\n2. 测试不使用代理（trust_env=False）:")
    session1 = requests.Session()
    session1.trust_env = False
    try:
        response = session1.get("https://push2.eastmoney.com/api/qt/clist/get", 
                                params={"pn": "1", "pz": "5", "fs": "m:0+t:6"},
                                timeout=10)
        print(f"  [OK] 状态码: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            if data.get('data') and data['data'].get('diff'):
                print(f"  [OK] 成功获取数据，返回 {len(data['data']['diff'])} 条")
                return True
    except Exception as e:
        print(f"  [FAIL] 连接失败: {e}")
    
    # 测试2：使用系统代理
    print("\n3. 测试使用系统代理（trust_env=True）:")
    session2 = requests.Session()
    session2.trust_env = True
    try:
        response = session2.get("https://push2.eastmoney.com/api/qt/clist/get", 
                                params={"pn": "1", "pz": "5", "fs": "m:0+t:6"},
                                timeout=10)
        print(f"  [OK] 状态码: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            if data.get('data') and data['data'].get('diff'):
                print(f"  [OK] 成功获取数据，返回 {len(data['data']['diff'])} 条")
                return True
    except Exception as e:
        print(f"  [FAIL] 连接失败: {e}")
    
    # 测试3：直接访问
    print("\n4. 测试直接访问（简单请求）:")
    try:
        response = requests.get("https://www.baidu.com", timeout=5)
        print(f"  [OK] 可以访问外网，状态码: {response.status_code}")
    except Exception as e:
        print(f"  [FAIL] 无法访问外网: {e}")
        print("  建议：检查网络连接或代理设置")
    
    return False

if __name__ == "__main__":
    success = test_network()
    if not success:
        print("\n" + "="*60)
        print("建议:")
        print("  1. 检查网络连接是否正常")
        print("  2. 如果使用代理，尝试设置环境变量:")
        print("     set HTTPS_PROXY=http://proxy:port")
        print("  3. 或者修改代码中的 trust_env 设置")
        print("="*60)




