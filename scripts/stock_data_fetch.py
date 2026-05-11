#!/usr/bin/env python3
"""
stock_data_fetch.py — A股股票四维数据抓取脚本
用法：python stock_data_fetch.py 300450,600519
输出：stock_data_{date}.json

数据范围：基本信息 + 日K线 + 财务指标 + 新闻 + 资金流向
"""

import sys
import json
import time
import argparse
from datetime import datetime

PYTHON_CMD = "C:\\Python314\\python.exe"


def fetch_single_stock(code: str) -> dict:
    """抓取单只股票的四维数据（基本面+技术+消息+资金）"""
    import akshare as ak
    import pandas as pd

    # 标准化代码（去掉.SZ/.SH后缀，保留纯数字）
    clean_code = code.replace(".SZ", "").replace(".SH", "")
    suffix = ".SZ" if clean_code.startswith(("0", "3")) else ".SH"

    result = {
        "code": code,
        "clean_code": clean_code,
        "suffix": suffix,
        "name": "",
        "success": False,
        "data": {},
        "errors": []
    }

    # ── ① 基本信息 ──────────────────────────────────────────
    try:
        info = ak.stock_individual_info_em(symbol=clean_code)
        info_dict = {row["item"]: row["value"] for _, row in info.iterrows()}
        result["name"] = info_dict.get("股票名称", clean_code)
        result["data"]["info"] = info_dict
        result["data"]["industry"] = info_dict.get("行业", "")
        result["data"]["market"] = info_dict.get("市场", "")
    except Exception as e:
        result["errors"].append(f"info: {e}")

    time.sleep(1)

    # ── ② 日K线（前复权）── 技术指标基础数据 ─────────────────
    try:
        today = datetime.now().strftime("%Y%m%d")
        hist = ak.stock_zh_a_hist(
            symbol=clean_code,
            period="daily",
            adjust="qfq",
            start_date="20230101",
            end_date=today
        )
        if not hist.empty:
            # 保留近90个交易日
            hist_save = hist.tail(90).copy()
            hist_save.to_csv(f"hist_{clean_code}.csv", index=False, encoding="utf-8-sig")
            result["data"]["hist_rows"] = len(hist_save)
            # 提取最新价格
            latest = hist_save.iloc[-1]
            result["data"]["current_price"] = float(latest["收盘"])
            result["data"]["change_pct"] = float(latest["涨跌幅"])
            result["data"]["volume"] = float(latest["成交量"])
            result["data"]["turnover"] = float(latest["成交额"])
            # 成交量比（今日vs5日均量）
            vol_ma5 = hist_save["成交量"].tail(5).mean()
            result["data"]["volume_ratio"] = round(
                float(latest["成交量"]) / vol_ma5, 2
            ) if vol_ma5 > 0 else 1.0
    except Exception as e:
        result["errors"].append(f"hist: {e}")

    time.sleep(1)

    # ── ③ 财务指标（ROE/毛利率/营收增速/净利润增速等）──────────
    try:
        indicator = ak.stock_financial_analysis_indicator(
            symbol=clean_code,
            start_year=str(datetime.now().year - 2)
        )
        if not indicator.empty:
            # 取最新4行（近4个季度），找到第一个非空行
            fin_data = {}
            for _, row in indicator.head(4).iterrows():
                for col in ["ROE(%)", "销售毛利率(%)", "资产负债率(%)",
                            "营业总收入同比(%)", "净利润同比(%)",
                            "销售净利率(%)", "扣非净利润同比(%)"]:
                    if col in row and pd.notna(row[col]) and fin_data.get(col) is None:
                        fin_data[col] = float(row[col])
            result["data"]["financial"] = fin_data
    except Exception as e:
        result["errors"].append(f"indicator: {e}")

    time.sleep(1)

    # ── ④ 个股新闻 ──────────────────────────────────────────
    try:
        news = ak.stock_news_em(symbol=clean_code)
        if not news.empty:
            news_list = []
            for _, row in news.head(20).iterrows():
                news_list.append({
                    "date": str(row.get("发布时间", "")),
                    "title": str(row.get("新闻标题", "")),
                    "source": str(row.get("信息来源", ""))
                })
            result["data"]["news"] = news_list
    except Exception as e:
        result["errors"].append(f"news: {e}")

    time.sleep(1)

    # ── ⑤ 资金流向（个股）────────────────────────────────────
    try:
        market_arg = "sz" if suffix == ".SZ" else "sh"
        money = ak.stock_individual_fund_flow(stock=clean_code, market=market_arg)
        if not money.empty:
            # 取近5日汇总
            money_cols = money.columns.tolist()
            # 字段名因版本而异，尝试兼容
            result["data"]["fund_flow"] = money.tail(5).to_dict(orient="records")
    except Exception as e:
        result["errors"].append(f"fund_flow: {e}")

    # ── 标记成功 ─────────────────────────────────────────────
    result["success"] = len(result["errors"]) < 4  # 错误少于4项视为成功

    return result


def compute_technical_from_hist(code: str) -> dict:
    """从K线CSV手动计算MACD/KDJ/RSI/布林带（neodata不可用时的备用）"""
    import pandas as pd
    import numpy as np

    csv_path = f"hist_{code}.csv"
    try:
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        return {}

    if len(df) < 30:
        return {}

    close = df["收盘"]

    # 均线
    ma5 = close.rolling(5).mean().iloc[-1]
    ma10 = close.rolling(10).mean().iloc[-1]
    ma20 = close.rolling(20).mean().iloc[-1]
    ma60 = close.rolling(60).mean().iloc[-1]

    # RSI(14)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss
    rsi = (100 - 100 / (1 + rs)).iloc[-1]

    # MACD(12,26,9)
    ema12 = close.ewm(span=12).mean()
    ema26 = close.ewm(span=26).mean()
    dif = ema12 - ema26
    dea = dif.ewm(span=9).mean()
    macd_hist = (dif - dea) * 2

    # KDJ(9,3,3)
    low9 = df["最低"].rolling(9).min()
    high9 = df["最高"].rolling(9).max()
    rsv = (close - low9) / (high9 - low9) * 100
    k = rsv.ewm(alpha=1/3).mean()
    d = k.ewm(alpha=1/3).mean()
    j = 3 * k - 2 * d

    # 布林带(20)
    boll_mid = close.rolling(20).mean().iloc[-1]
    std20 = close.rolling(20).std().iloc[-1]
    boll_upper = boll_mid + 2 * std20
    boll_lower = boll_mid - 2 * std20

    # YTD涨跌幅
    ytd_change = ((close.iloc[-1] / close.iloc[0]) - 1) * 100 if len(df) > 60 else 0

    return {
        "ma5": round(float(ma5), 3),
        "ma10": round(float(ma10), 3),
        "ma20": round(float(ma20), 3),
        "ma60": round(float(ma60), 3),
        "rsi_14": round(float(rsi), 2),
        "macd_dif": round(float(dif.iloc[-1]), 3),
        "macd_dea": round(float(dea.iloc[-1]), 3),
        "macd_hist": round(float(macd_hist.iloc[-1]), 3),
        "kdj_k": round(float(k.iloc[-1]), 2),
        "kdj_d": round(float(d.iloc[-1]), 2),
        "kdj_j": round(float(j.iloc[-1]), 2),
        "boll_upper": round(float(boll_upper), 3),
        "boll_mid": round(float(boll_mid), 3),
        "boll_lower": round(float(boll_lower), 3),
        "ytd_change": round(float(ytd_change), 2)
    }


def parse_codes(raw: str) -> list:
    """解析股票代码列表，支持数字/中文/带后缀"""
    import akshare as ak

    codes = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue

        # 已有后缀，直接使用
        if "." in part and part[-3:] in (".SZ", ".SH"):
            codes.append(part)
            continue

        # 纯数字6位 → 加后缀
        if part.isdigit() and len(part) == 6:
            suffix = ".SZ" if part.startswith(("0", "3")) else ".SH"
            codes.append(part + suffix)
            continue

        # 中文名称 → 搜索获取代码
        try:
            df = ak.stock_info_a_code_name()
            matched = df[df["name"].str.contains(part, na=False)]
            if not matched.empty:
                found_code = matched.iloc[0]["code"]
                suffix = ".SZ" if found_code.startswith(("0", "3")) else ".SH"
                codes.append(found_code + suffix)
        except Exception:
            pass

    return codes


def main():
    parser = argparse.ArgumentParser(description="A股股票四维数据抓取")
    parser.add_argument("codes", help="股票代码，多只用逗号分隔，如 300450,600519 或 先导智能,贵州茅台")
    parser.add_argument("--output", "-o", help="输出JSON文件路径")
    parser.add_argument("--compute-tech", action="store_true", help="从K线手动计算技术指标（neodata不可用时）")
    args = parser.parse_args()

    codes = parse_codes(args.codes)
    print(f"[INFO] 解析得到 {len(codes)} 只股票：{codes}")

    results = []
    for i, code in enumerate(codes):
        print(f"[{i+1}/{len(codes)}] 抓取 {code} ...")
        data = fetch_single_stock(code)
        results.append(data)

        # 手动计算技术指标（备用）
        if args.compute_tech:
            clean = code.replace(".SZ", "").replace(".SH", "")
            tech = compute_technical_from_hist(clean)
            data["data"]["technical_manual"] = tech

        if i < len(codes) - 1:
            time.sleep(2)

    output = {
        "fetch_time": datetime.now().isoformat(),
        "stocks": results
    }

    out_path = args.output or f"stock_data_{datetime.now().strftime('%Y%m%d')}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2, default=str)

    print(f"\n[OK] 数据已保存至：{out_path}")
    success_count = sum(1 for r in results if r["success"])
    print(f"[OK] 成功：{success_count}/{len(codes)}")

    # 打印错误摘要
    for r in results:
        if r["errors"]:
            print(f"[WARN] {r['code']} 错误：{r['errors']}")


if __name__ == "__main__":
    main()
