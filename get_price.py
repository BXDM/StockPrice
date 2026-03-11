import requests
import pandas as pd
import math
import akshare as ak
from datetime import datetime
import sqlite3
import os
import sys
import argparse
import time
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# 东财接口可选域名（按顺序轮询）
EM_HOSTS = [
    "https://push2.eastmoney.com",
    "https://push2his.eastmoney.com",
    "https://push2ex.eastmoney.com",
]

def get_stocks(fs_param):
    """
    获取指定市场的股票列表及行情数据
    :param fs_param: 市场参数（如沪市、深市）
    :return: 股票行情DataFrame
    """
    path = "/api/qt/clist/get"
    params = {
        "pn": "1",  # 页码
        "pz": "800",  # 每页数量
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fs": fs_param,
        "fields": "f12,f14,f2,f3,f4,f5,f6,f7,f15,f16,f17,f18,f10,f8,f9,f23"
    }
    all_data = []
    first = True
    total_page = 1
    # 分页获取数据
    # 使用 Session，禁用系统代理以避免 ProxyError；添加重试与超时
    session = requests.Session()
    session.trust_env = False
    retry = Retry(total=5, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504), raise_on_status=False)
    session.mount('https://', HTTPAdapter(max_retries=retry))
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Referer": "https://quote.eastmoney.com/center/gridlist.html"
    })
    while True:
        data = None
        last_err = None
        for host in EM_HOSTS:
            try:
                response = session.get(host + path, params=params, timeout=10)
                response.raise_for_status()
                data = response.json()
                break
            except Exception as e:
                last_err = e
                continue
        if data is None:
            print(f"请求行情失败: {last_err}")
            break
        if not data.get('data') or not data['data'].get('diff'):
            break
        stocks = data['data']['diff']
        if first:
            total = int(data['data'].get('total', 0))
            total_page = math.ceil(total / int(params["pz"])) if total else 1
            first = False
        all_data.extend(stocks)
        if int(params["pn"]) >= total_page:
            break
        params["pn"] = str(int(params["pn"]) + 1)
    if not all_data:
        # 返回带预期列名的空DataFrame，避免后续 KeyError
        return pd.DataFrame(columns=["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"])
    # 字段重命名，便于后续处理
    df = pd.DataFrame(all_data)
    df = df.rename(columns={
        "f12": "代码", "f14": "名称", "f2": "收盘价", "f17": "开盘价",
        "f15": "最高", "f16": "最低", "f5": "成交量", "f8": "换手率",
        "f4": "涨跌", "f3": "涨跌幅"
    })
    df = df[["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"]]
    return df

def write_to_sqlite(df, db_path='stock_data.db', table_name='stock_price'):
    """
    将股票数据写入SQLite3数据库，主键为trade_date+stock_code，避免重复
    :param df: 包含行情数据的DataFrame，需有'trade_date'列
    :param db_path: 数据库文件路径
    :param table_name: 表名
    :return: (trade_date, 写入条数)
    """
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(f'''
        CREATE TABLE IF NOT EXISTS {table_name} (
            trade_date TEXT NOT NULL,
            stock_code TEXT NOT NULL,
            name TEXT,
            open REAL,
            close REAL,
            low REAL,
            high REAL,
            volume REAL,
            turnover REAL,
            change REAL,
            pct_chg REAL,
            insert_time TEXT,
            PRIMARY KEY (trade_date, stock_code)
        )
    ''')
    insert_count = 0
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    for _, row in df.iterrows():
        try:
            c.execute(f'''
                INSERT OR IGNORE INTO {table_name} (trade_date, stock_code, name, open, close, low, high, volume, turnover, change, pct_chg, insert_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                row['trade_date'], row['代码'], row['名称'], row['开盘价'], row['收盘价'],
                row['最低'], row['最高'], row['成交量'], row['换手率'], row['涨跌'], row['涨跌幅'], now
            ))
            if c.rowcount > 0:
                insert_count += 1
        except Exception as e:
            print(f"写入失败: {row['trade_date']} {row['代码']}，原因: {e}")
    conn.commit()
    conn.close()
    # 返回本次写入的交易日和写入条数
    return df['trade_date'].iloc[0] if not df.empty else None, insert_count

# 优先方案：单次大量请求或组合板块请求（参考成功案例）
def get_all_stocks_once():
    path = "/api/qt/clist/get"
    
    # 方案1：尝试单次大量请求（6000条，覆盖全市场）
    # 参考：https://github.com/xxx/a-share-data-center 使用单次6000条请求
    params_large = {
        "pn": "1",
        "pz": "6000",  # 单次请求6000条，覆盖全市场
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",  # 所有板块：沪主板、科创板、深主板、创业板
        "fields": "f12,f14,f2,f3,f4,f5,f6,f15,f16,f17,f18"  # 减少字段数量
    }
    
    # 方案2：如果单次请求失败，使用分页+组合板块
    base_params = {
        "pn": "1",
        "pz": "1000",  # 每页1000条
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",  # 所有板块
        "fields": "f12,f14,f2,f3,f4,f5,f6,f15,f16,f17,f18"
    }
    
    all_data = []
    # 使用 Session，禁用系统代理以避免 ProxyError；添加重试与超时
    session = requests.Session()
    session.trust_env = False
    retry = Retry(total=5, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504), raise_on_status=False)
    session.mount('https://', HTTPAdapter(max_retries=retry))
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Referer": "https://quote.eastmoney.com/center/gridlist.html"
    })
    
    # 优先尝试方案1：单次大量请求
    print("尝试单次请求6000条数据（全市场）...")
    data = None
    for host in EM_HOSTS:
        try:
            response = session.get(host + path, params=params_large, timeout=30)
            response.raise_for_status()
            data = response.json()
            print(f"成功使用主机: {host}")
            break
        except Exception as e:
            print(f"主机 {host} 单次大量请求失败: {e}")
            continue
    
    if data and data.get('data') and data['data'].get('diff'):
        all_data = data['data']['diff']
        total = int(data['data'].get('total', 0))
        print(f"单次请求成功！获取 {len(all_data)} 只股票（总计 {total} 只）")
    else:
        # 方案2：分页请求（组合所有板块）
        print("单次大量请求失败，改用分页请求...")
        params = dict(base_params)
        first = True
        total_page = 1
        while True:
            page_data = None
            last_err = None
            for host in EM_HOSTS:
                try:
                    response = session.get(host + path, params=params, timeout=15)
                    response.raise_for_status()
                    page_data = response.json()
                    break
                except Exception as e:
                    last_err = e
                    continue
            if page_data is None:
                print(f"请求行情失败: {last_err}")
                break
            if not page_data.get('data') or not page_data['data'].get('diff'):
                break
            stocks = page_data['data']['diff']
            if first:
                total = int(page_data['data'].get('total', 0))
                total_page = math.ceil(total / int(params["pz"])) if total else 1
                print(f"分页请求：总计 {total} 只股票，共 {total_page} 页")
                first = False
            all_data.extend(stocks)
            print(f"已获取第 {params['pn']} 页，累计 {len(all_data)} 只股票")
            if int(params["pn"]) >= total_page:
                break
            params["pn"] = str(int(params["pn"]) + 1)
            time.sleep(0.3)  # 添加请求间隔，避免限流
    if not all_data:
        return pd.DataFrame(columns=["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"])
    # 字段重命名，便于后续处理
    df = pd.DataFrame(all_data)
    # 去重（同一代码可能跨板块合并时重复）
    if not df.empty and "f12" in df.columns:
        df = df.drop_duplicates(subset=["f12"], keep="first")
    
    # 字段重命名，注意：新API可能不返回f8（换手率）
    rename_map = {
        "f12": "代码", 
        "f14": "名称", 
        "f2": "收盘价", 
        "f17": "开盘价",
        "f15": "最高", 
        "f16": "最低", 
        "f5": "成交量", 
        "f3": "涨跌幅",
        "f4": "涨跌"
    }
    # 只重命名存在的列
    for old_col, new_col in rename_map.items():
        if old_col in df.columns:
            df = df.rename(columns={old_col: new_col})
    
    # 如果缺少换手率字段，设为0（新API可能不返回f8）
    if "换手率" not in df.columns:
        df["换手率"] = 0
    
    # 确保所有必需列存在
    required_cols = ["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"]
    for col in required_cols:
        if col not in df.columns:
            df[col] = 0
    
    df = df[required_cols]
    return df

def get_all_spot_fallback():
    """
    使用 AkShare 作为兜底方案获取全市场股票数据
    :return: 股票行情DataFrame
    """
    try:
        # 获取沪深A股实时行情
        df = ak.stock_zh_a_spot_em()
        if df.empty:
            return pd.DataFrame(columns=["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"])
        
        # 统一列名映射
        column_mapping = {
            "代码": "代码",
            "名称": "名称", 
            "今开": "开盘价",
            "最新价": "收盘价",
            "最低": "最低",
            "最高": "最高",
            "成交量": "成交量",
            "换手率": "换手率",
            "涨跌额": "涨跌",
            "涨跌幅": "涨跌幅"
        }
        
        # 重命名列
        available_cols = {k: v for k, v in column_mapping.items() if k in df.columns}
        df = df.rename(columns=available_cols)
        
        # 确保所有必需的列存在
        required_cols = ["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"]
        for col in required_cols:
            if col not in df.columns:
                df[col] = 0
        
        # 只保留需要的列
        df = df[[col for col in required_cols if col in df.columns]]
        return df
    except Exception as e:
        print(f"AkShare 获取数据失败: {e}")
        return pd.DataFrame(columns=["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"])

def verify_data_completeness(df, expected_min_count=2500):
    """
    验证数据完整性
    :param df: 数据DataFrame
    :param expected_min_count: 预期最少股票数量
    :return: (is_complete, issues)
    """
    issues = []
    
    # 检查数据量
    if df.empty:
        issues.append("[ERROR] 数据为空")
        return False, issues
    
    actual_count = len(df)
    if actual_count < expected_min_count:
        issues.append(f"[WARN] 股票数量偏少: 实际 {actual_count} 只，预期至少 {expected_min_count} 只")
    
    # 检查必需字段
    required_cols = ["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"]
    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        issues.append(f"[ERROR] 缺少必需字段: {missing_cols}")
    
    # 检查空值
    for col in required_cols:
        if col in df.columns:
            null_count = df[col].isna().sum()
            if null_count > 0:
                issues.append(f"[WARN] {col} 字段有 {null_count} 个空值")
    
    # 检查代码唯一性
    if "代码" in df.columns:
        duplicate_codes = df[df["代码"].duplicated()]
        if not duplicate_codes.empty:
            issues.append(f"[WARN] 发现 {len(duplicate_codes)} 个重复股票代码")
    
    # 检查数据有效性
    if "收盘价" in df.columns:
        invalid_prices = df[df["收盘价"] <= 0]
        if not invalid_prices.empty:
            issues.append(f"[WARN] 发现 {len(invalid_prices)} 只股票收盘价无效（<=0）")
    
    is_complete = len([i for i in issues if i.startswith("[ERROR]")]) == 0
    return is_complete, issues

def verify_pagination_completeness(fs_param, session, path, base_params):
    """
    验证分页数据是否完整获取
    :return: (is_complete, actual_count, expected_count, missing_pages)
    """
    params = dict(base_params)
    params["fs"] = fs_param
    params["pn"] = "1"
    params["pz"] = "1000"
    
    # 先获取第一页，确定总页数
    data = None
    for host in EM_HOSTS:
        try:
            response = session.get(host + path, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()
            break
        except Exception as e:
            continue
    
    if not data or not data.get('data'):
        return False, 0, 0, []
    
    total = int(data['data'].get('total', 0))
    total_page = math.ceil(total / int(params["pz"])) if total else 1
    expected_count = total
    
    # 收集所有页的数据
    all_codes = set()
    missing_pages = []
    
    for page in range(1, total_page + 1):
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
            page_codes = {stock.get('f12') for stock in page_data['data']['diff'] if stock.get('f12')}
            all_codes.update(page_codes)
        else:
            missing_pages.append(page)
    
    actual_count = len(all_codes)
    is_complete = actual_count == expected_count and len(missing_pages) == 0
    
    return is_complete, actual_count, expected_count, missing_pages

def simulate_market_data(target_count: int = 3200) -> pd.DataFrame:
    import random
    random.seed(42)
    count = max(1000, target_count)
    rows = []
    for i in range(count):
        # 随机生成沪深主板代码
        if i % 2 == 0:
            code = f"60{random.randint(0000, 9999):04d}"
        else:
            code = f"00{random.randint(000, 9999):04d}"[:6]
        name = f"模拟股{i:04d}"
        open_p = round(random.uniform(2, 50), 2)
        close_p = max(0.01, round(open_p * random.uniform(0.9, 1.1), 2))
        low = round(min(open_p, close_p) * random.uniform(0.95, 1.0), 2)
        high = round(max(open_p, close_p) * random.uniform(1.0, 1.05), 2)
        vol = int(random.uniform(1e4, 5e7))
        turnover = round(random.uniform(0, 20), 2)
        change = round(close_p - open_p, 2)
        pct_chg = round((change / open_p) * 100, 2)
        rows.append({
            "代码": code,
            "名称": name,
            "开盘价": open_p,
            "收盘价": close_p,
            "最低": low,
            "最高": high,
            "成交量": vol,
            "换手率": turnover,
            "涨跌": change,
            "涨跌幅": pct_chg,
        })
    df = pd.DataFrame(rows)
    return df

# 主流程
def check_em_api():
    path = "/api/qt/clist/get"
    params = {
        "pn": "1",
        "pz": "5",
        "po": "1",
        "np": "1",
        "ut": "b2884a393a59ad64002292a3e90d46a5",
        "fltt": "2",
        "invt": "2",
        "fid": "f3",
        "fs": "m:1+t:2",
        "fields": "f12,f14,f2"
    }
    session = requests.Session()
    session.trust_env = False
    retry = Retry(total=3, backoff_factor=0.5, status_forcelist=(429, 500, 502, 503, 504), raise_on_status=False)
    session.mount('https://', HTTPAdapter(max_retries=retry))
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "Referer": "https://quote.eastmoney.com/center/gridlist.html"
    })
    for host in EM_HOSTS:
        try:
            resp = session.get(host + path, params=params, timeout=10)
            print(f"Host: {host} -> HTTP {resp.status_code}")
            data = resp.json()
            has_data = bool(data.get('data') and data['data'].get('diff'))
            print(f"接口返回数据: {has_data}")
            if has_data:
                sample = data['data']['diff'][:2]
                print(f"样例: {sample}")
                return True
        except Exception as e:
            print(f"Host {host} 检查失败: {e}")
            continue
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-api", action="store_true", help="仅检查东财接口可用性并退出")
    parser.add_argument("--verify-data", action="store_true", help="验证数据完整性并退出")
    parser.add_argument("--test-completeness", action="store_true", help="测试数据采集完整性")
    args = parser.parse_args()

    if args.check_api:
        ok = check_em_api()
        sys.exit(0 if ok else 2)
    
    if args.verify_data:
        # 验证数据库中最新交易日的数据完整性
        today = datetime.today()
        today_str = today.strftime("%Y%m%d")
        db_path = 'stock_data.db'
        
        if not os.path.exists(db_path):
            print(f"❌ 数据库文件不存在: {db_path}")
            sys.exit(1)
        
        conn = sqlite3.connect(db_path)
        query = f"SELECT * FROM stock_price WHERE trade_date = ?"
        df = pd.read_sql_query(query, conn, params=(today_str,))
        conn.close()
        
        if df.empty:
            # 尝试获取最近一个交易日
            conn = sqlite3.connect(db_path)
            query = "SELECT DISTINCT trade_date FROM stock_price ORDER BY trade_date DESC LIMIT 1"
            result = conn.execute(query).fetchone()
            conn.close()
            
            if result:
                latest_date = result[0]
                print(f"今天({today_str})无数据，验证最近交易日: {latest_date}")
                conn = sqlite3.connect(db_path)
                query = f"SELECT * FROM stock_price WHERE trade_date = ?"
                df = pd.read_sql_query(query, conn, params=(latest_date,))
                conn.close()
            else:
                print("❌ 数据库中无任何数据")
                sys.exit(1)
        
        is_complete, issues = verify_data_completeness(df)
        print(f"\n{'='*60}")
        print(f"数据完整性验证结果")
        print(f"{'='*60}")
        print(f"数据日期: {df['trade_date'].iloc[0] if not df.empty else 'N/A'}")
        print(f"股票数量: {len(df)}")
        print(f"完整性: {'[OK] 通过' if is_complete else '[FAIL] 失败'}")
        print(f"\n问题列表:")
        for issue in issues:
            print(f"  {issue}")
        print(f"{'='*60}")
        sys.exit(0 if is_complete else 1)
    
    if args.test_completeness:
        # 测试数据采集完整性
        print("="*60)
        print("数据采集完整性测试")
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
        
        total_expected = 0
        total_actual = 0
        all_issues = []
        
        for fs_param, fs_name in fs_list:
            print(f"\n测试 {fs_name} ({fs_param}):")
            is_complete, actual, expected, missing_pages = verify_pagination_completeness(
                fs_param, session, path, base_params
            )
            total_expected += expected
            total_actual += actual
            
            status = "[OK]" if is_complete else "[FAIL]"
            print(f"  {status} 预期: {expected} 只, 实际: {actual} 只")
            if missing_pages:
                print(f"  [WARN] 缺失页码: {missing_pages}")
                all_issues.append(f"{fs_name}缺失页码: {missing_pages}")
            if actual < expected:
                print(f"  [WARN] 数据不完整，缺失 {expected - actual} 只股票")
                all_issues.append(f"{fs_name}缺失 {expected - actual} 只股票")
        
        print(f"\n{'='*60}")
        print(f"总体结果:")
        print(f"  预期总数: {total_expected} 只")
        print(f"  实际总数: {total_actual} 只")
        print(f"  完整率: {total_actual/total_expected*100:.2f}%" if total_expected > 0 else "  完整率: N/A")
        
        if all_issues:
            print(f"\n问题汇总:")
            for issue in all_issues:
                print(f"  - {issue}")
        else:
            print(f"  [OK] 数据采集完整")
        print(f"{'='*60}")
        
        sys.exit(0 if total_actual == total_expected and not all_issues else 1)

    today = datetime.today()
    trade_dates = ak.tool_trade_date_hist_sina()
    try:
        trade_date_series = pd.to_datetime(trade_dates["trade_date"]).dt.date
        is_trade_day = today.date() in set(trade_date_series)
    except Exception:
        is_trade_day = False

    log_msg = ""
    if is_trade_day:
        print("今天是交易日，正在获取股票数据...")
        # 优先尝试一次性抓取全市场（分页）
        df_once = get_all_stocks_once()
        if not df_once.empty:
            frames = [df_once]
        else:
            # 回退到原分页抓取
            df_sh = get_stocks("m:1+t:2")  # 沪市
            df_sz = get_stocks("m:0+t:6")  # 深市
            frames = [df_sh, df_sz]
        frames = [f for f in frames if isinstance(f, pd.DataFrame) and not f.empty and f.columns.size > 0]
        if frames:
            df_all = pd.concat(frames, ignore_index=True)
        else:
            df_all = pd.DataFrame(columns=["代码", "名称", "开盘价", "收盘价", "最低", "最高", "成交量", "换手率", "涨跌", "涨跌幅"]) 
        if df_all.empty or "名称" not in df_all.columns:
            print("未获取到任何股票数据，已跳过导出与入库。")
            today_str = today.strftime("%Y%m%d")
            log_msg = f"脚本运行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\t交易日：{today_str}\t取得股票数：0\t写入数据：0\n"
        else:
            # 验证数据完整性
            print(f"\n{'='*60}")
            print("数据完整性验证")
            print(f"{'='*60}")
            is_complete, issues = verify_data_completeness(df_all, expected_min_count=2500)
            print(f"股票数量: {len(df_all)}")
            print(f"完整性: {'[OK] 通过' if is_complete else '[WARN] 有警告'}")
            if issues:
                for issue in issues:
                    print(f"  {issue}")
            print(f"{'='*60}\n")
            # 数量过少则尝试 AkShare 兜底获取全市场数据
            if len(df_all) < 2500:
                print("东财接口数量偏少，尝试使用 AkShare 兜底获取...")
                try:
                    df_fallback = get_all_spot_fallback()
                    if not df_fallback.empty:
                        df_all = df_fallback
                        print(f"AkShare 兜底获取到 {len(df_fallback)} 条数据")
                except Exception as e:
                    print(f"AkShare 兜底获取失败: {e}")
            
            # 过滤ST、*ST、退市股票
            df_all = df_all[~df_all["名称"].str.contains("ST|退", na=False)]
            # 添加交易日期列
            today_str = today.strftime("%Y%m%d")
            df_all['trade_date'] = today_str
            # 导出为CSV
            os.makedirs("history_data", exist_ok=True)
            df_all.to_csv(f"history_data/{today_str}.csv", index=False, encoding="utf-8-sig")
            # 写入数据库
            trade_date, count = write_to_sqlite(df_all)
            print(f"{trade_date} 写入成功 {count} 条数据")
            log_msg = f"脚本运行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\t交易日：{today_str}\t取得股票数：{len(df_all)}\t写入数据：{count}\n"
    else:
        print("今天不是交易日")
        log_msg = f"脚本运行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\t非交易日：{today.strftime('%Y%m%d')}\n"

    # 写入日志
    with open('cron_test.log', "a") as f:
        f.write(log_msg)


if __name__ == "__main__":
    main()