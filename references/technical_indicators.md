# 技术指标手动计算参考文档

> 本文档是 neodata skill 不可用时的备用方案。
> neodata 返回 401 时，优先用 `connect_cloud_service` 重新获取 token。
> 仅当 token 重试仍失败时，才使用本方案手动计算。

---

## Python 环境

- Python 路径：`C:\Python314\python.exe`
- Git Bash 环境：`/c/Python314/python.exe`
- 依赖库：`pandas`, `numpy`（akshare 已自带）

---

## 完整技术指标计算脚本

```python
import pandas as pd
import numpy as np
from datetime import datetime

# ── 读取K线数据 ──────────────────────────────────────────
df = pd.read_csv("hist_300450.csv")
df = df.tail(90).copy()  # 取近90个交易日
close = df["收盘"]

# ── 均线系统 ────────────────────────────────────────────
df["MA5"]  = close.rolling(5).mean()
df["MA10"] = close.rolling(10).mean()
df["MA20"] = close.rolling(20).mean()
df["MA60"] = close.rolling(60).mean()

# ── RSI(14) ────────────────────────────────────────────
delta = close.diff()
gain = delta.clip(lower=0).rolling(14).mean()
loss = (-delta.clip(upper=0)).rolling(14).mean()
rs = gain / loss
df["RSI"] = 100 - (100 / (1 + rs))

# ── MACD(12, 26, 9) ───────────────────────────────────
ema12 = close.ewm(span=12, adjust=False).mean()
ema26 = close.ewm(span=26, adjust=False).mean()
df["DIF"]     = ema12 - ema26
df["DEA"]     = df["DIF"].ewm(span=9, adjust=False).mean()
df["MACD_HIST"] = (df["DIF"] - df["DEA"]) * 2

# ── KDJ(9, 3, 3) ──────────────────────────────────────
low9  = df["最低"].rolling(9).min()
high9 = df["最高"].rolling(9).max()
rsv = (close - low9) / (high9 - low9) * 100
df["K"] = rsv.ewm(alpha=1/3, adjust=False).mean()
df["D"] = df["K"].ewm(alpha=1/3, adjust=False).mean()
df["J"] = 3 * df["K"] - 2 * df["D"]

# ── 布林带(20, 2σ) ────────────────────────────────────
df["BOLL_MID"]   = close.rolling(20).mean()
df["BOLL_STD"]   = close.rolling(20).std()
df["BOLL_UPPER"] = df["BOLL_MID"] + 2 * df["BOLL_STD"]
df["BOLL_LOWER"] = df["BOLL_MID"] - 2 * df["BOLL_STD"]

# ── 提取最新值 ────────────────────────────────────────
latest = df.iloc[-1]
print("=== 技术指标最新值 ===")
print(f"DIF       : {latest['DIF']:.3f}")
print(f"DEA       : {latest['DEA']:.3f}")
print(f"MACD柱    : {latest['MACD_HIST']:.3f}")
print(f"KDJ K     : {latest['K']:.2f}")
print(f"KDJ D     : {latest['D']:.2f}")
print(f"KDJ J     : {latest['J']:.2f}")
print(f"RSI(14)   : {latest['RSI']:.2f}")
print(f"MA5       : {latest['MA5']:.3f}")
print(f"MA10      : {latest['MA10']:.3f}")
print(f"MA20      : {latest['MA20']:.3f}")
print(f"MA60      : {latest['MA60']:.3f}")
print(f"BOLL上轨  : {latest['BOLL_UPPER']:.3f}")
print(f"BOLL中轨  : {latest['BOLL_MID']:.3f}")
print(f"BOLL下轨  : {latest['BOLL_LOWER']:.3f}")

# ── YTD涨跌幅 ─────────────────────────────────────────
ytd_start = df.iloc[0]["收盘"]
ytd_end   = df.iloc[-1]["收盘"]
ytd_change = ((ytd_end / ytd_start) - 1) * 100
print(f"\nYTD涨跌幅  : {ytd_change:.2f}%")
```

---

## 信号判断速查表

| 指标 | 看多信号 | 看空信号 |
|------|---------|---------|
| MACD DIF | >0（零轴上） | <0（零轴下） |
| MACD 柱 | 红柱（正值）| 绿柱（负值）|
| MACD 交叉 | DIF上穿DEA（金叉）| DIF下穿DEA（死叉）|
| KDJ K线 | >D线且 >50 | <D线且 <50 |
| KDJ J线 | >80 超买预警 | <20 超卖预警 |
| RSI | 40-70 强势 | >70 超买 / <30 超卖 |
| MA均线 | MA5>MA10>MA20 多头 | MA5<MA10<MA20 空头 |
| 布林带 | 价格触下轨反弹 | 价格触上轨回落 |
| 成交量 | 放量突破 | 缩量下跌 |
