import os
import time
import argparse
from datetime import datetime, date

import pandas as pd
import akshare as ak


def detect_code_column(df: pd.DataFrame) -> str:
    candidates = [
        "代码", "code", "Code", "stock_code", "symbol", "ts_code",
    ]
    for c in candidates:
        if c in df.columns:
            return c
    # 尝试首列
    return df.columns[0]


def compute_date_range() -> tuple[str, str]:
    today = date.today()
    current_year = today.year
    start_this_year = date(current_year, 10, 1)
    if today >= start_this_year:
        start = start_this_year
    else:
        # 若当前日期早于当年10月1日，则从上一年10月1日开始
        start = date(current_year - 1, 10, 1)
    return start.strftime("%Y%m%d"), today.strftime("%Y%m%d")


def fetch_hist_for_code(code: str, start_date: str, end_date: str, adjust: str = "") -> pd.DataFrame:
    # AkShare: stock_zh_a_hist(symbol, period, start_date, end_date, adjust)
    # symbol 形如 "000001" 或 "600000" 即可，AkShare 会自动判断交易所
    df = ak.stock_zh_a_hist(
        symbol=code,
        period="daily",
        start_date=start_date,
        end_date=end_date,
        adjust=adjust,
    )
    # 统一列名，并附加代码列
    if not df.empty:
        df.insert(0, "代码", code)
    return df


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", default="lst.csv", help="包含股票代码的CSV文件路径")
    parser.add_argument("--out", default=None, help="输出CSV路径，默认为 hist_YYYYMMDD_YYYYMMDD.csv")
    parser.add_argument("--adjust", default="", choices=["", "qfq", "hfq"], help="复权方式：空/前复权qfq/后复权hfq")
    parser.add_argument("--sleep", type=float, default=0.6, help="每只股票之间的请求间隔秒数")
    args = parser.parse_args()

    if not os.path.exists(args.list):
        raise FileNotFoundError(f"未找到代码列表文件: {args.list}")

    codes_df = pd.read_csv(args.list, dtype=str)
    code_col = detect_code_column(codes_df)
    codes = (
        codes_df[code_col]
        .astype(str)
        .str.strip()
        .str.replace(".SZ", "", regex=False)
        .str.replace(".SH", "", regex=False)
        .str.replace("sz", "", regex=False)
        .str.replace("sh", "", regex=False)
        .str.replace("\n", "", regex=False)
    )
    codes = [c for c in codes if c and c != "nan"]

    start_date, end_date = compute_date_range()
    out_path = args.out or f"hist_{start_date}_{end_date}.csv"

    print(f"读取 {len(codes)} 个股票代码，抓取区间 {start_date} ~ {end_date}，复权: {args.adjust or '不复权'}")

    all_rows: list[pd.DataFrame] = []
    success, fail = 0, 0
    for idx, code in enumerate(codes, start=1):
        try:
            df_code = fetch_hist_for_code(code, start_date, end_date, adjust=args.adjust)
            if not df_code.empty:
                all_rows.append(df_code)
                success += 1
                print(f"[{idx}/{len(codes)}] {code} 获取 {len(df_code)} 行")
            else:
                fail += 1
                print(f"[{idx}/{len(codes)}] {code} 无数据")
        except Exception as e:
            fail += 1
            print(f"[{idx}/{len(codes)}] {code} 失败: {e}")
        time.sleep(args.sleep)

    if not all_rows:
        print("未获取到任何数据，未生成输出文件。")
        return

    df_all = pd.concat(all_rows, ignore_index=True)
    # 规范输出列顺序（若存在）
    preferred_cols = [
        "代码", "日期", "开盘", "收盘", "最高", "最低", "成交量", "成交额", "振幅", "涨跌幅", "涨跌额", "换手率",
    ]
    cols = [c for c in preferred_cols if c in df_all.columns]
    cols += [c for c in df_all.columns if c not in cols]
    df_all = df_all[cols]

    df_all.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"完成：成功 {success}，失败 {fail}，共 {len(df_all)} 行，输出 {out_path}")


if __name__ == "__main__":
    main()


