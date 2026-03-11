#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MySQL配置示例文件
复制此文件为 mysql_config.py 并填入实际的连接信息
"""

# MySQL连接配置
MYSQL_CONFIG = {
    'host': '193.112.98.90',
    'port': 3306,
    'user': 'your_username',  # 修改为实际用户名
    'password': 'your_password',  # 修改为实际密码
    'database': 'your_database',  # 修改为实际数据库名
    'charset': 'utf8mb4'
}

# 表名（如果MySQL中的表名不同，可以修改）
TABLE_NAME = 'stock_price'


