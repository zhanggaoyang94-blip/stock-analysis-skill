---
name: stock-analysis
description: A股股票投资分析技能。输入股票代码（支持多只，逗号分隔），自动抓取基本面、技术面、消息面、资金流向数据，进行四维专业分析，输出专业HTML报告和操盘建议。当用户要求"分析股票"、"投资建议"、"选股"、"持仓分析"、"生成股票报告"、提供股票代码或中文名称时使用本技能。数据源：akshare（Python 3.14，路径 C:\Python314\python.exe）+ neodata skill（实时行情/技术指标）。
agent_created: true
---

# 股票投资分析技能

## 技能概述

对A股股票进行四维（基本面 + 技术面 + 消息面 + 情绪面）深度分析，输出专业HTML报告 + 结构化操盘建议。

**适用场景**：
- 分析单只或多只股票的投资价值
- 持仓股定期复盘
- 选股参考
- 中线/短线操作决策辅助

**输出**：
- `outputs/stock_analysis_{YYYY-MM-DD}.html`（专业暗色主题HTML报告）
- 同时在会话中用 `open_result_view` 呈现

---

## 执行流程总览

```
Step 1  → 解析股票代码（数字/中文/SH.SZ后缀）
Step 2  → 抓取基本面数据（akshare：基本信息 + 日K线 + 财务指标）
Step 3  → 抓取技术指标（neodata：MACD/KDJ/RSI/布林带/均线）
Step 4  → 抓取消息面（akshare：个股新闻）
Step 5  → 抓取资金流向（akshare：板块资金数据）
Step 6  → 整理原始数据为JSON结构
Step 7  → 四维专业分析 + 综合评分
Step 8  → 生成操盘建议
Step 9  → 输出专业HTML报告
```

---

## Step 1：解析股票代码

支持三种输入格式：
- 纯数字：`300450`
- 带后缀：`300450.SZ`、`600519.SH`
- 中文名称：`先导智能`、`贵州茅台`

**解析规则**：
```
数字6位 + 0/3开头 → 加 .SZ 后缀（深交所）
数字6位 + 6开头   → 加 .SH 后缀（上交所）
已有后缀          → 保留
中文名称          → 用 akshare 搜索 stock_info 接口获取代码
```

中文名称搜索示例：
```python
# 用akshare通过名称搜索股票代码
import akshare as ak
df = ak.stock_info_a_code_name()
# df中有 code 和 name 列，模糊匹配中文名称
matched = df[df['name'].str.contains('先导智能')]
code = matched.iloc[0]['code']  # 返回 300450
```

---

## Step 2：基本面数据（akshare）

使用 `C:\Python314\python.exe` 执行，**每个接口间加 `time.sleep(1)` 间隔**：

```python
import akshare as ak
import pandas as pd
import time

code = "300450"  # 不带后缀

# ① 个股基本信息（PE/PB/市值/行业/板块）
info = ak.stock_individual_info_em(symbol=code)
info_dict = {row["item"]: row["value"] for _, row in info.iterrows()}
# 提取：股票名称、总市值、PE(TTM)、PB、市盈率（动）、行业板块等

# ② 日K线（前复权，近年数据）
hist = ak.stock_zh_a_hist(
    symbol=code,
    period="daily",
    adjust="qfq",
    start_date="20230101",
    end_date=datetime.now().strftime("%Y%m%d")
)
hist.to_csv(f"hist_{code}.csv", index=False, encoding="utf-8-sig")
# 保留近60-90个交易日数据用于技术指标计算

# ③ 财务指标（ROE/毛利率/负债率/营收增速/净利润增速）
indicator = ak.stock_financial_analysis_indicator(
    symbol=code,
    start_year=str(datetime.now().year - 2)
)
# 提取最新4个季度数据

# ④ 利润表（近4期）
income = ak.stock_financial_report_sina(stock=code, symbol="利润表")

# ⑤ 资产负债表
balance = ak.stock_financial_report_sina(stock=code, symbol="资产负债表")

time.sleep(1)
```

**基本面核心指标提取**：
```python
# 从 info_dict 提取的关键字段
fields = [
    "股票名称", "总市值", "市盈率(动态)", "市净率",
    "所属行业", "总股本", "流通股本",
    "流通市值", "52周最高", "52周最低"
]

# 从 hist 提取最新价格和涨跌幅
latest_price = hist.iloc[-1]["收盘"]
latest_change = hist.iloc[-1]["涨跌幅"]

# 从 indicator 提取（找最新非空行）
roe = latest_indicator["ROE(%)"]
revenue_yoy = latest_indicator["营业总收入同比(%)"]
profit_yoy = latest_indicator["净利润同比(%)"]
gross_margin = latest_indicator["销售毛利率(%)"]
debt_ratio = latest_indicator["资产负债率(%)"]
```

---

## Step 3：技术指标（neodata skill）

调用 neodata-financial-search skill 获取实时技术指标：

```bash
python3 scripts/query.py --query "300450 MACD KDJ RSI 布林带 MA均线 实时行情"
```

**neodata token 失效处理（401报错）**：
1. 调用 `connect_cloud_service` 重新获取凭证
2. 从返回结果提取 `tempToken`（不是完整JWT）
3. `python3 scripts/query.py --save-token "<tempToken>"`
4. 重试查询

**技术指标手动计算备用方案**（当neodata不可用时）：
```python
import pandas as pd
import numpy as np

df = pd.read_csv(f"hist_{code}.csv")

# 均线
df["MA5"] = df["收盘"].rolling(5).mean()
df["MA10"] = df["收盘"].rolling(10).mean()
df["MA20"] = df["收盘"].rolling(20).mean()
df["MA60"] = df["收盘"].rolling(60).mean()

# RSI(14)
delta = df["收盘"].diff()
gain = delta.clip(lower=0).rolling(14).mean()
loss = (-delta.clip(upper=0)).rolling(14).mean()
rs = gain / loss
df["RSI"] = 100 - (100 / (1 + rs))

# MACD(12,26,9)
ema12 = df["收盘"].ewm(span=12).mean()
ema26 = df["收盘"].ewm(span=26).mean()
df["DIF"] = ema12 - ema26
df["DEA"] = df["DIF"].ewm(span=9).mean()
df["MACD_HIST"] = (df["DIF"] - df["DEA"]) * 2

# KDJ(9,3,3)
low9 = df["最低"].rolling(9).min()
high9 = df["最高"].rolling(9).max()
rsv = (df["收盘"] - low9) / (high9 - low9) * 100
df["K"] = rsv.ewm(alpha=1/3).mean()
df["D"] = df["K"].ewm(alpha=1/3).mean()
df["J"] = 3 * df["K"] - 2 * df["D"]

# 布林带(20)
df["BOLL_MID"] = df["收盘"].rolling(20).mean()
std20 = df["收盘"].rolling(20).std()
df["BOLL_UPPER"] = df["BOLL_MID"] + 2 * std20
df["BOLL_LOWER"] = df["BOLL_MID"] - 2 * std20

# 输出最新值
latest = df.iloc[-1]
print({
    "MACD_DIF": latest["DIF"],
    "MACD_DEA": latest["DEA"],
    "MACD_HIST": latest["MACD_HIST"],
    "KDJ_K": latest["K"],
    "KDJ_D": latest["D"],
    "KDJ_J": latest["J"],
    "RSI": latest["RSI"],
    "MA5": latest["MA5"],
    "MA10": latest["MA10"],
    "MA20": latest["MA20"],
    "MA60": latest["MA60"],
    "BOLL_UPPER": latest["BOLL_UPPER"],
    "BOLL_MID": latest["BOLL_MID"],
    "BOLL_LOWER": latest["BOLL_LOWER"]
})
```

---

## Step 4：消息面数据

```python
# 个股新闻（近20条）
news = ak.stock_news_em(symbol=code)
if not news.empty:
    # 提取标题、时间、内容摘要
    news_list = news.head(20).to_dict(orient="records")

# 行业/板块新闻（辅助判断板块情绪）
sector_news = ak.stock_board_industry_name_em()
# 找到个股所属板块后，抓取板块资金流向
```

**消息评级标准**：
| 评级 | 星级 | 典型事件 |
|------|------|---------|
| 重大利好 | ★★★★★ | 大额订单、政策直接受益、产品重大突破 |
| 利好 | ★★★★ | 业绩超预期、技术领先公告、新产品发布 |
| 中性 | ★★ | 行业新闻、无直接影响的宏观政策 |
| 利空 | ★★★ | 竞争加剧、需求下滑、监管处罚 |

---

## Step 5：资金流向

```python
# 个股资金流向（近5日）
money = ak.stock_individual_fund_flow(stock=code, market="sh")  # 上交所用sh
# 或
money = ak.stock_individual_fund_flow(stock=code, market="sz")  # 深交所用sz

# 板块资金流向
sector = ak.stock_sector_fund_flow_rank(indicator="即时", sector_type="行业资金流向")
# 找出个股所属板块的净流入/出情况
```

---

## Step 6：数据整理为JSON

```json
{
  "stock_code": "300450.SZ",
  "stock_name": "先导智能",
  "analysis_date": "2026-05-11",
  "market": "上交所主板",
  "industry": "电力设备 · 锂电设备",
  "current_price": 56.55,
  "change_pct": 3.29,
  "fundamental": {
    "market_cap_b": 946.77,
    "pe_ttm": 59.03,
    "pb": 5.30,
    "pe_history_pct": 51.5,
    "pb_history_pct": 47.7,
    "roe_ttm": 8.98,
    "net_margin": 10.63,
    "revenue_yoy": 29.1,
    "profit_yoy": 1746.0,
    "gross_margin": null,
    "debt_ratio": 61.64,
    "cash_flow": 12.4,
    "price_52w_high": null,
    "price_52w_low": null
  },
  "technical": {
    "macd_dif": 1.226,
    "macd_dea": 1.366,
    "macd_hist": -0.281,
    "kdj_k": 60.74,
    "kdj_d": 58.33,
    "kdj_j": 65.55,
    "rsi_14": 63.98,
    "ma5": 55.97,
    "ma10": 56.25,
    "ma20": 55.45,
    "ma60": 53.01,
    "boll_upper": 59.69,
    "boll_mid": 55.45,
    "boll_lower": 51.21,
    "ytd_change": 13.15,
    "volume_ratio": 1.16
  },
  "news": [
    {
      "date": "2026-05-10",
      "title": "固态电池整线交付",
      "source": "公司公告",
      "impact": "positive",
      "level": 5
    }
  ],
  "fund_flow": {
    "sector_net_flow_5d": -113,
    "stock_net_flow": "净流出",
    "sentiment": "偏谨慎"
  }
}
```

---

## Step 7：四维专业分析

### 7.1 估值分析框架

**PE判断标准**：
- <20x：低估（价值陷阱除外）
- 20-40x：合理（行业均值附近）
- 40-60x：偏高（需高成长支撑）
- >60x：泡沫区（除非有极强赛道逻辑）

**PB判断标准**：
- <2x：低估
- 2-5x：合理
- 5-10x：偏高（成长股/设备股例外）
- >10x：泡沫

**分析维度**：
1. 绝对估值：PE/PB在行业中的位置
2. 历史分位：5年PE/PB分位数（akshare提供）
3. 相对行业：个股PE vs 行业PE均值
4. 成长性：营收YoY、净利润YoY、PEG
5. 盈利质量：ROE、现金流、负债率

### 7.2 技术分析框架

**MACD信号解读**：
| DIF | DEA | 柱状图 | 信号 |
|-----|-----|--------|------|
| >0 | >0 | 红柱 | 强势多头 |
| >0 | >0 | 绿柱(缩) | 回调尾声，可关注 |
| >0 | <DIF | 绿柱 | 短期偏弱 |
| <0 | <0 | 绿柱 | 弱势 |
| <0 | <0 | 红柱(缩) | 反弹尾声 |

**KDJ信号解读**：
- K>D>50 + J<80：多头格局
- J>100：超买钝化（极强但危险）
- K<D<50 + J<20：空头格局
- J<0：严重超卖

**RSI信号解读**：
- >80：过热，警惕回调
- 70-80：偏热，谨慎
- 40-70：中性偏强
- 30-40：偏弱
- <20：超卖

**均线多头排列**：MA5>MA10>MA20>MA60 为标准多头，每破坏一层减弱一层。

### 7.3 消息面分析框架

对每条新闻评估：
- 方向：利好 / 中性 / 利空
- 星级：1-5星权重
- 持续性：短期一次性 / 中期持续 / 长期根本性改变
- 紧迫性：已发生 / 预期中 / 潜在风险

### 7.4 情绪面分析框架

**情绪温度计**：
| 状态 | RSI | 成交量 | 资金流向 | 机构态度 |
|------|-----|--------|---------|---------|
| 过热 | >80 | 暴增 | 大幅净流入 | 一致看多 |
| 偏热 | 70-80 | 放大 | 持续净流入 | 乐观 |
| 中性 | 40-70 | 正常 | 平稳 | 分歧 |
| 偏冷 | 20-40 | 萎缩 | 持续净流出 | 谨慎 |
| 过冷 | <20 | 地量 | 大幅净流出 | 悲观 |

---

## Step 8：综合评分模型

### 权重分配

| 维度 | 权重 | 评分依据 |
|------|------|---------|
| 基本面 | 30% | 估值合理性 + 盈利能力 + 成长性 |
| 技术面 | 25% | MACD/KDJ/RSI/均线综合信号 |
| 消息面 | 25% | 利好/利空数量与权重 |
| 情绪面 | 20% | 板块情绪 + 资金流向 |

### 各维度打分标准

**基本面（满分100）**：
```
PE历史分位 <30%  → +25~35分（低估）
PE历史分位 30-60% → +15~25分（合理）
PE历史分位 >60%  → +5~15分（偏高）
ROE >15%         → +15分
ROE 8-15%        → +10分
ROE <8%          → +5分
营收YoY >20%     → +15分
营收YoY 5-20%    → +10分
净利润YoY >30%   → +15分
净利润YoY 10-30% → +10分
现金流为正       → +10分
行业壁垒高       → +10分
```

**技术面（满分100）**：
```
MACD零轴上 + 红柱  → +30分
MACD零轴上 + 绿柱缩 → +15分
MACD零轴上 + 绿柱   → +5分
KDJ多头(K>D>50)    → +25分
KDJ超买钝化        → -10分（过度）
RSI 40-70          → +20分
RSI <30            → +10分
RSI >80            → -15分
均线多头(MA5>MA10>MA20) → +25分
```

**消息面（满分100）**：
```
★★★★★重大利好 × 数量 → 每条+20分
★★★★利好 × 数量       → 每条+12分
★★★中性                 → 每条+5分
★★利空                   → 每条-15分
★★★重大利空              → 每条-25分
```

**情绪面（满分100）**：
```
板块资金净流入     → +30分
板块资金净流出     → -20分
主题热度高        → +25分
机构覆盖充分      → +15分
外资持续买入      → +20分
散户追涨意愿强    → -10分（过热前兆）
```

### 综合评分区间

| 综合分数 | 操作建议 | 含义 |
|---------|---------|------|
| 80-100 | 积极买入 / 重仓 | 四维共振强烈看多 |
| 65-79 | 买入 / 轻仓至半仓 | 多维度支撑 |
| 50-64 | 观望 / 轻仓关注 | 分歧，谨慎 |
| 35-49 | 减仓 / 观望 | 偏空 |
| <35 | 止损 / 卖出 | 强烈看空 |

---

## Step 9：操盘建议

```
【操盘建议】

操作方向：买入 / 持有 / 卖出 / 观望
建议仓位：轻仓(5-10%) / 半仓(30-50%) / 重仓(60%+)
目标价位：XX元（上涨空间 XX%）
止损价位：XX元（下跌风险 XX%）
持有周期：短线(1-4周) / 中线(1-3月) / 长线(6月+)

【核心逻辑】（3句话，每句不超过20字）
  1. ...
  2. ...
  3. ...

【风险提示】（3个主要风险点）
  ⚠ 风险一：[名称] — 描述
  ⚠ 风险二：[名称] — 描述
  ⚠ 风险三：[名称] — 描述
```

---

## 专业HTML报告模板

生成暗色主题HTML报告（参考 `xiandian_professional_analysis.html`），结构如下：

```html
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<style>
/* 暗色主题样式 */
body { background: #0f1117; color: #e0e3ed; font-family: system-ui; }
.wrap { max-width: 760px; margin: 0 auto; padding: 24px 16px; }
.card { border-radius: 12px; border: 1px solid #1e2230; background: #161a27; margin-bottom: 16px; }
.metric-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.metric { background: #1e2230; border-radius: 8px; padding: 12px 14px; }
.metric-val { font-size: 18px; font-weight: 600; color: #fff; }
.metric-val.red { color: #ef4444 }
.metric-val.green { color: #22c55e }
.metric-val.amber { color: #f59e0b }
.analysis-block { background: #1e2230; border-radius: 8px; padding: 14px 16px; border-left: 3px solid; }
.analysis-block.positive { border-left-color: #22c55e }
.analysis-block.negative { border-left-color: #ef4444 }
.analysis-block.neutral { border-left-color: #f59e0b }
.dim-bar-fill { height: 100%; border-radius: 3px; transition: width .6s ease; }
</style>
</head>
<body>
<div class="wrap">

<!-- 1. 报告头部 -->
<div class="card" style="background: linear-gradient(135deg,#1a1f35,#161a27)">
  <p style="font-size:11px;color:#7b809a;text-transform:uppercase">A股个股深度分析报告</p>
  <h1 style="font-size:22px;color:#fff">[股票名称] ([代码])</h1>
  <p style="font-size:12px;color:#7b809a">四维综合分析 | 估值 · 技术 · 消息 · 情绪 | 数据截至 [日期]</p>
  <div style="display:flex;gap:20px;margin-top:12px">
    <span>[市场] · [行业]</span>
    <span>[核心看点]</span>
    <span>当日涨跌幅</span>
  </div>
</div>

<!-- 2. 综合评分Banner -->
<div class="card" style="background: linear-gradient(135deg,#1e2a1a,#1a1f35)">
  <div style="display:flex;align-items:center;gap:16px">
    <div style="width:72px;height:72px;border-radius:50%;border:3px solid #22c55e;display:flex;flex-direction:column;align-items:center;justify-content:center">
      <div style="font-size:26px;font-weight:700;color:#22c55e">[分数]</div>
      <div style="font-size:9px;color:#7b809a">综合评分</div>
    </div>
    <div>
      <h3>[投资评级描述]</h3>
      <p style="font-size:12px;color:#94a3b8">[一句话核心结论]</p>
      <div style="display:flex;gap:8px;margin-top:8px">
        <span style="padding:3px 10px;background:#1a3a2a;color:#86efac;border-radius:4px;font-size:11px">[标签1]</span>
        <span style="padding:3px 10px;background:#2a2a1a;color:#fcd34d;border-radius:4px;font-size:11px">[标签2]</span>
      </div>
    </div>
  </div>
</div>

<!-- 3. 估值分析 -->
<div class="card">
  <div style="display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid #1e2230">
    <div style="width:32px;height:32px;background:#1d4ed8;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600">基</div>
    <div><div style="font-size:14px;color:#e0e3ed">估值分析</div><div style="font-size:11px;color:#7b809a">PE · PB · 历史分位 · 行业对比</div></div>
  </div>
  <div style="padding:18px">
    <!-- 4个核心估值指标 -->
    <div class="metric-grid">
      <div class="metric">
        <div style="font-size:10px;color:#7b809a;text-transform:uppercase">PE(TTM)</div>
        <div class="metric-val amber">[PE值]</div>
        <div style="font-size:10px;color:#7b809a">[说明]</div>
      </div>
      <div class="metric">
        <div style="font-size:10px;color:#7b809a;text-transform:uppercase">PB</div>
        <div class="metric-val amber">[PB值]</div>
        <div style="font-size:10px;color:#7b809a">[说明]</div>
      </div>
      <div class="metric">
        <div style="font-size:10px;color:#7b809a;text-transform:uppercase">PE历史分位</div>
        <div class="metric-val">[分位值]</div>
        <div style="font-size:10px;color:#7b809a">[说明]</div>
      </div>
      <div class="metric">
        <div style="font-size:10px;color:#7b809a;text-transform:uppercase">PB历史分位</div>
        <div class="metric-val">[分位值]</div>
        <div style="font-size:10px;color:#7b809a">[说明]</div>
      </div>
    </div>
    <!-- 估值分析结论 -->
    <div class="analysis-block neutral" style="margin-top:16px">
      <h4>估值分析结论</h4>
      <p>[详细分析文字]</p>
      <div style="margin-top:10px;padding-top:10px;border-top:1px solid #2d3452">
        <strong style="color:#e0e3ed">结论：</strong>[一句话结论]
      </div>
    </div>
  </div>
</div>

<!-- 4. 技术分析 -->
<div class="card">
  <div style="display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid #1e2230">
    <div style="width:32px;height:32px;background:#dc2626;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600">技</div>
    <div><div style="font-size:14px;color:#e0e3ed">技术分析</div><div style="font-size:11px;color:#7b809a">MACD · KDJ · RSI · 均线系统 · 量价</div></div>
  </div>
  <div style="padding:18px">
    <!-- MACD/KDJ/RSI 三个指标卡片 -->
    <div class="metric-grid">
      <div class="metric">
        <div style="font-size:10px;color:#7b809a">MACD DIF</div>
        <div class="metric-val amber">[值]</div>
        <div style="font-size:10px;color:#7b809a">[信号]</div>
      </div>
      <div class="metric">
        <div style="font-size:10px;color:#7b809a">MACD DEA</div>
        <div class="metric-val amber">[值]</div>
        <div style="font-size:10px;color:#7b809a">[对比DIF]</div>
      </div>
      <div class="metric">
        <div style="font-size:10px;color:#7b809a">MACD柱</div>
        <div class="metric-val red">[值]</div>
        <div style="font-size:10px;color:#7b809a">[颜色]</div>
      </div>
    </div>
    <div class="metric-grid" style="margin-top:10px">
      <div class="metric">
        <div style="font-size:10px;color:#7b809a">KDJ K</div>
        <div class="metric-val green">[值]</div>
        <div style="font-size:10px;color:#7b809a">[信号]</div>
      </div>
      <div class="metric">
        <div style="font-size:10px;color:#7b809a">KDJ D</div>
        <div class="metric-val green">[值]</div>
        <div style="font-size:10px;color:#7b809a">[趋势]</div>
      </div>
      <div class="metric">
        <div style="font-size:10px;color:#7b809a">KDJ J</div>
        <div class="metric-val amber">[值]</div>
        <div style="font-size:10px;color:#7b809a">[排列]</div>
      </div>
    </div>
    <!-- 技术分析结论 -->
    <div class="analysis-block neutral" style="margin-top:16px">
      <h4>技术分析结论</h4>
      <p><strong>MACD：</strong>[分析]</p>
      <p style="margin-top:8px"><strong>KDJ：</strong>[分析]</p>
      <p style="margin-top:8px"><strong>RSI：</strong>[分析]</p>
      <div style="margin-top:10px;padding-top:10px;border-top:1px solid #2d3452">
        <strong style="color:#e0e3ed">结论：</strong>[技术面综合结论 + 关键支撑/压力位]
      </div>
    </div>
  </div>
</div>

<!-- 5. 消息面分析 -->
<div class="card">
  <div style="display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid #1e2230">
    <div style="width:32px;height:32px;background:#6d28d9;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600">消</div>
    <div><div style="font-size:14px;color:#e0e3ed">消息面分析</div><div style="font-size:11px;color:#7b809a">新闻 · 公告 · 行业动态</div></div>
  </div>
  <div style="padding:18px">
    <!-- 新闻列表 -->
    <div style="display:flex;gap:10px;margin-bottom:12px">
      <div style="width:8px;height:8px;border-radius:50%;background:#22c55e;margin-top:4px;flex-shrink:0"></div>
      <div>
        <h5 style="font-size:12px;font-weight:600;color:#e0e3ed">[新闻标题] (★★★★★)</h5>
        <p style="font-size:11px;color:#94a3b8;margin-top:3px">[内容摘要]</p>
      </div>
    </div>
    <!-- 消息面结论 -->
    <div class="analysis-block positive" style="margin-top:16px">
      <h4>消息面分析结论</h4>
      <p>[利好面分析]</p>
      <p style="margin-top:8px">[利空面分析]</p>
      <div style="margin-top:10px;padding-top:10px;border-top:1px solid #2d3452">
        <strong style="color:#e0e3ed">结论：</strong>[消息面综合评价]
      </div>
    </div>
  </div>
</div>

<!-- 6. 情绪面分析 -->
<div class="card">
  <div style="display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid #1e2230">
    <div style="width:32px;height:32px;background:#0f766e;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600">情</div>
    <div><div style="font-size:14px;color:#e0e3ed">情绪面分析</div><div style="font-size:11px;color:#7b809a">市场情绪 · 机构态度 · 板块资金</div></div>
  </div>
  <div style="padding:18px">
    <!-- 情绪温度计 -->
    <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px">
      <div class="metric" style="flex:1;min-width:150px">
        <div style="font-size:10px;color:#7b809a">主题热度</div>
        <div class="metric-val green">[状态]</div>
        <div style="font-size:10px;color:#7b809a">[说明]</div>
      </div>
      <div class="metric" style="flex:1;min-width:150px">
        <div style="font-size:10px;color:#7b809a">板块情绪</div>
        <div class="metric-val amber">[状态]</div>
        <div style="font-size:10px;color:#7b809a">[说明]</div>
      </div>
    </div>
    <!-- 情绪面结论 -->
    <div class="analysis-block neutral">
      <h4>情绪面分析结论</h4>
      <p>[情绪特征分析]</p>
      <div style="margin-top:10px;padding-top:10px;border-top:1px solid #2d3452">
        <strong style="color:#e0e3ed">结论：</strong>[情绪面评价]
      </div>
    </div>
  </div>
</div>

<!-- 7. 综合评分 -->
<div class="card">
  <div style="display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid #1e2230">
    <div style="width:32px;height:32px;background:#374151;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600">综</div>
    <div><div style="font-size:14px;color:#e0e3ed">综合评分 & 维度权重</div><div style="font-size:11px;color:#7b809a">0-100 分客观量化</div></div>
  </div>
  <div style="padding:18px">
    <!-- 四维柱状图 -->
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px">
      <div style="font-size:12px;color:#94a3b8;min-width:70px">基本面</div>
      <div style="flex:1;height:6px;background:#1e2230;border-radius:3px"><div style="height:100%;border-radius:3px;background:#22c55e;width:72%"></div></div>
      <div style="font-size:12px;font-weight:600;min-width:36px;color:#22c55e">[分数]</div>
    </div>
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px">
      <div style="font-size:12px;color:#94a3b8;min-width:70px">技术面</div>
      <div style="flex:1;height:6px;background:#1e2230;border-radius:3px"><div style="height:100%;border-radius:3px;background:#fcd34d;width:60%"></div></div>
      <div style="font-size:12px;font-weight:600;min-width:36px;color:#fcd34d">[分数]</div>
    </div>
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px">
      <div style="font-size:12px;color:#94a3b8;min-width:70px">消息面</div>
      <div style="flex:1;height:6px;background:#1e2230;border-radius:3px"><div style="height:100%;border-radius:3px;background:#86efac;width:68%"></div></div>
      <div style="font-size:12px;font-weight:600;min-width:36px;color:#86efac">[分数]</div>
    </div>
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px">
      <div style="font-size:12px;color:#94a3b8;min-width:70px">情绪面</div>
      <div style="flex:1;height:6px;background:#1e2230;border-radius:3px"><div style="height:100%;border-radius:3px;background:#fcd34d;width:52%"></div></div>
      <div style="font-size:12px;font-weight:600;min-width:36px;color:#fcd34d">[分数]</div>
    </div>
    <!-- 权重说明 + 综合分 -->
    <div style="display:flex;align-items:center;gap:8px;margin-top:16px;padding:12px;background:#1e2230;border-radius:8px;flex-wrap:wrap">
      <div style="font-size:12px;color:#7b809a">权重：基本面30% | 技术面25% | 消息面25% | 情绪面20%</div>
      <div style="margin-left:auto;font-size:14px;font-weight:700;color:#22c55e">综合得分：<span style="font-size:20px">[总分]</span> / 100</div>
    </div>
  </div>
</div>

<!-- 8. 风险提示 + 操盘建议 -->
<div class="card">
  <div style="display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid #1e2230">
    <div style="width:36px;height:36px;background:#991b1b;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#fff;font-size:18px">!</div>
    <div><div style="font-size:14px;color:#e0e3ed">风险提示 & 操盘建议</div><div style="font-size:11px;color:#7b809a">投资前请务必评估以下风险因素</div></div>
  </div>
  <div style="padding:18px">
    <!-- 三大风险 -->
    <div style="background:#1e2230;border-radius:8px;padding:16px;border-left:3px solid #ef4444;margin-bottom:14px">
      <h4 style="font-size:13px;font-weight:600;color:#fca5a5">⚠ 风险一：[名称]（[高/中/低]）</h4>
      <p style="font-size:11px;color:#94a3b8;line-height:1.5">[描述]</p>
    </div>
    <div style="background:#1e2230;border-radius:8px;padding:16px;border-left:3px solid #ef4444;margin-bottom:14px">
      <h4 style="font-size:13px;font-weight:600;color:#fca5a5">⚠ 风险二：[名称]（[高/中/低]）</h4>
      <p style="font-size:11px;color:#94a3b8;line-height:1.5">[描述]</p>
    </div>
    <div style="background:#1e2230;border-radius:8px;padding:16px;border-left:3px solid #ef4444">
      <h4 style="font-size:13px;font-weight:600;color:#fca5a5">⚠ 风险三：[名称]（[高/中/低]）</h4>
      <p style="font-size:11px;color:#94a3b8;line-height:1.5">[描述]</p>
    </div>
    <!-- 操作建议 -->
    <div style="background:#1e2230;border-radius:8px;padding:16px;border-left:3px solid #f59e0b;margin-top:16px">
      <h4 style="font-size:12px;font-weight:600;color:#fcd34d;margin-bottom:12px">操盘建议</h4>
      <p style="font-size:12px;color:#94a3b8"><strong style="color:#e0e3ed">短线：</strong>[建议]</p>
      <p style="font-size:12px;color:#94a3b8;margin-top:8px"><strong style="color:#e0e3ed">中线：</strong>[建议]</p>
      <p style="font-size:12px;color:#94a3b8;margin-top:8px"><strong style="color:#e0e3ed">长线：</strong>[建议]</p>
    </div>
  </div>
</div>

<!-- 页脚 -->
<div style="text-align:center;font-size:11px;color:#4b5563;padding:20px 0">
  本报告仅供参考，不构成投资建议。股市有风险，入市需谨慎。<br>
  数据来源：东方财富、同花顺、财联社 &nbsp;|&nbsp; <span style="color:#7f1d1d">分析日期：[日期]</span>
</div>

</div>
</body>
</html>
```

---

## 常见问题处理

### akshare RemoteDisconnected（东方财富限流）
- **触发条件**：同一接口重复调用，或短时间内调用过于频繁
- **解决**：每个接口间加 `time.sleep(1-3)`；多只股票时用 `try/except` 捕获后跳过
- **备用方案**：换用新浪财经接口作为替代

### neodata 401 Unauthorized
- **原因**：JWT token 过期
- **解决**：
  1. 调用 `connect_cloud_service` 重新获取凭证
  2. 从返回结果提取 `tempToken`（**不是完整JWT**，直接是token字符串）
  3. 终端执行：`python3 scripts/query.py --save-token "<tempToken>"`
  4. 重试查询

### 接口返回空数据
- **表现**：akshare 接口返回空 DataFrame
- **处理**：加 `if df.empty: continue` 跳过，不阻断整体分析
- **原则**：用 `try/except` 包裹每个接口调用，保证部分失败不崩溃

### Windows Python 路径
- **Python 路径**：`C:\Python314\python.exe`（勿用 `python` 或 `python3`）
- **Git Bash 环境**：写为 `/c/Python314/python.exe`
- **输出文件路径**：Windows下使用正斜杠 `/` 或反斜杠 `\\`

### 中文名称搜索
- **方法**：用 `ak.stock_info_a_code_name()` 获取全市场股票列表
- **匹配**：用 `.str.contains()` 做模糊匹配，返回第一个匹配结果

### 数据缺失处理
- **财务数据缺失**：标记为 `null`，分析时跳过该项
- **技术指标缺失**：使用手动计算方案（见 Step 3 备用代码）
- **新闻数据缺失**：标记 "暂无重大新闻"，消息面给中性评分

---

## 输出规范

1. **HTML报告**：保存至 `outputs/stock_analysis_{YYYY-MM-DD}.html`，UTF-8编码
2. **同时呈现**：调用 `open_result_view(target_file="...")` 在会话中展示
3. **报告命名**：多只股票分析时，每个股票单独生成一份HTML
4. **编码**：所有文件使用 UTF-8 编码（含中文）
