#!/bin/bash

# 切换到你的项目目录
 cd /home/bxdm/PycharmProjects/PythonProject

# 激活虚拟环境（假设虚拟环境在项目下的 .venv 目录）
source .venv/bin/activate

# 运行你的 Python 脚本
python get_price.py

# 可选：退出虚拟环境
deactivate
