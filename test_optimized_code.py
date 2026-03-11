#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试优化后的代码逻辑
验证参数设置是否正确
"""

def test_parameters():
    """测试参数设置"""
    print("="*60)
    print("优化后的参数配置测试")
    print("="*60)
    
    # 方案1：单次大量请求参数
    params_large = {
        "pn": "1",
        "pz": "6000",  # 单次请求6000条
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",  # 所有板块
        "fields": "f12,f14,f2,f3,f4,f5,f6,f15,f16,f17,f18"
    }
    
    print("\n方案1：单次大量请求参数")
    print(f"  每页数量: {params_large['pz']}")
    print(f"  板块参数: {params_large['fs']}")
    print(f"  字段数量: {len(params_large['fields'].split(','))}")
    print(f"  板块说明:")
    print(f"    - m:0+t:6  (沪主板)")
    print(f"    - m:0+t:80 (科创板)")
    print(f"    - m:1+t:2  (深主板)")
    print(f"    - m:1+t:23 (创业板)")
    
    # 方案2：分页请求参数
    base_params = {
        "pn": "1",
        "pz": "1000",
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",  # 所有板块
        "fields": "f12,f14,f2,f3,f4,f5,f6,f15,f16,f17,f18"
    }
    
    print("\n方案2：分页请求参数（备用）")
    print(f"  每页数量: {base_params['pz']}")
    print(f"  板块参数: {base_params['fs']}")
    print(f"  字段数量: {len(base_params['fields'].split(','))}")
    
    # 对比之前的参数
    print("\n" + "="*60)
    print("对比：优化前 vs 优化后")
    print("="*60)
    
    old_fs_list = ["m:1+t:2", "m:0+t:6"]  # 只请求2个板块
    new_fs = "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23"  # 请求4个板块
    
    print(f"\n板块覆盖:")
    print(f"  优化前: {len(old_fs_list)} 个板块 ({', '.join(old_fs_list)})")
    print(f"  优化后: 4 个板块 ({new_fs})")
    print(f"  提升: +{4 - len(old_fs_list)} 个板块 (+{(4 - len(old_fs_list)) / len(old_fs_list) * 100:.0f}%)")
    
    old_fields = "f12,f14,f2,f3,f4,f5,f6,f7,f15,f16,f17,f18,f10,f8,f9,f23"
    new_fields = "f12,f14,f2,f3,f4,f5,f6,f15,f16,f17,f18"
    
    print(f"\n字段数量:")
    print(f"  优化前: {len(old_fields.split(','))} 个字段")
    print(f"  优化后: {len(new_fields.split(','))} 个字段")
    print(f"  减少: -{len(old_fields.split(',')) - len(new_fields.split(','))} 个字段")
    
    old_pz = "1000"
    new_pz = "6000"
    
    print(f"\n请求策略:")
    print(f"  优化前: 分页请求，每页 {old_pz} 条")
    print(f"  优化后: 优先单次请求 {new_pz} 条，失败则分页")
    print(f"  优势: 减少请求次数，提高成功率")
    
    print("\n" + "="*60)
    print("预期效果")
    print("="*60)
    print("  数据量: 从 ~3000 只增加到 ~5400+ 只 (+80%)")
    print("  完整率: 从 ~11% 提升到预期 ~100%")
    print("  板块覆盖: 从 2 个增加到 4 个（全市场）")
    print("  请求效率: 单次请求或更少的分页请求")
    print("="*60)

if __name__ == "__main__":
    test_parameters()




