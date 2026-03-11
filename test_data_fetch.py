#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
强制测试数据采集功能
不检查交易日，直接测试API
"""

import sys
from get_price import get_all_stocks_once, verify_data_completeness

def test_data_fetch():
    """测试数据采集"""
    print("="*60)
    print("数据采集测试（强制模式）")
    print("="*60)
    print("正在尝试获取全市场股票数据...")
    print()
    
    try:
        # 调用优化后的数据采集函数
        df = get_all_stocks_once()
        
        if df.empty:
            print("[FAIL] 未获取到任何数据")
            return False
        
        print(f"[OK] 成功获取数据！")
        print(f"  股票数量: {len(df)} 只")
        print()
        
        # 显示前5条数据样例
        print("数据样例（前5条）:")
        print(df.head().to_string())
        print()
        
        # 验证数据完整性
        print("="*60)
        print("数据完整性验证")
        print("="*60)
        is_complete, issues = verify_data_completeness(df, expected_min_count=2500)
        
        print(f"股票数量: {len(df)} 只")
        print(f"完整性: {'[OK] 通过' if is_complete else '[WARN] 有警告'}")
        
        if issues:
            print("\n问题列表:")
            for issue in issues:
                print(f"  {issue}")
        else:
            print("\n[OK] 未发现问题")
        
        # 检查板块分布
        if "代码" in df.columns:
            print("\n板块分布:")
            sh_count = len(df[df["代码"].str.startswith("6")])
            sz_count = len(df[df["代码"].str.startswith("0")])
            kcb_count = len(df[df["代码"].str.startswith("688")])
            cyb_count = len(df[df["代码"].str.startswith("300")])
            
            print(f"  沪主板 (600xxx): {sh_count - kcb_count} 只")
            print(f"  科创板 (688xxx): {kcb_count} 只")
            print(f"  深主板 (000xxx, 001xxx): {sz_count - cyb_count} 只")
            print(f"  创业板 (300xxx): {cyb_count} 只")
            print(f"  总计: {len(df)} 只")
        
        print("="*60)
        
        # 判断是否成功
        if len(df) >= 2500:
            print("[OK] 数据采集成功！数据量达到预期")
            return True
        else:
            print("[WARN] 数据量偏少，可能未完整获取")
            return False
            
    except Exception as e:
        print(f"[FAIL] 数据采集失败: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_data_fetch()
    sys.exit(0 if success else 1)

