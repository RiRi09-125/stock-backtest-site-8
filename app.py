import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import plotly.express as px
from datetime import date

st.set_page_config(page_title="台股策略回測小站", page_icon="📈", layout="wide")
st.title("📈 台股策略回測小站")
st.caption("繁體中文版｜策略比較原型｜歷史回測不代表未來績效")

COMMISSION_RATE = 0.001425

# 初始化 Session State 儲存歷史回測紀錄與目前檢視的組合索引
if "backtest_history" not in st.session_state:
    st.session_state["backtest_history"] = []
if "active_history_idx" not in st.session_state:
    st.session_state["active_history_idx"] = None
if "resolved_stock_names" not in st.session_state:
    st.session_state["resolved_stock_names"] = {}

# 大幅擴充內建常見台股名稱字典作為即時可靠備援（含長榮、宏達電、福懋科及各產業龍頭）
STATIC_TW_NAMES = {
    # ETF
    "0050.TW": "元大台灣50", "0056.TW": "元大高股息", "00878.TW": "國泰永續高股息",
    "00919.TW": "群益台灣精選高息", "00929.TW": "復華台灣科技優息", "006208.TW": "富邦台50",
    "00713.TW": "元大台灣高息低波", "00940.TW": "元大台灣價值高息", "00881.TW": "國泰台灣5G+",
    # 半導體與科技
    "2330.TW": "台積電", "2454.TW": "聯發科", "2317.TW": "鴻海", "2308.TW": "台達電",
    "2303.TW": "聯電", "3711.TW": "日月光投控", "3008.TW": "大立光", "2382.TW": "廣達",
    "3231.TW": "緯創", "6669.TW": "緯穎", "2357.TW": "華碩", "2353.TW": "宏碁",
    "2498.TW": "宏達電", "8131.TW": "福懋科", "2379.TW": "瑞昱", "3034.TW": "聯詠",
    "2327.TW": "國巨", "2344.TW": "華邦電", "2408.TW": "南亞科", "2377.TW": "微星",
    "2376.TW": "技嘉", "2356.TW": "英業達", "4938.TW": "和碩", "2324.TW": "仁寶",
    "2395.TW": "研華", "3037.TW": "欣興", "3045.TW": "台灣大", "4904.TW": "遠傳",
    "2412.TW": "中華電",
    # 金融保險
    "2881.TW": "富邦金", "2882.TW": "國泰金", "2891.TW": "中信金", "2886.TW": "兆豐金",
    "2884.TW": "玉山金", "2892.TW": "第一金", "5880.TW": "合庫金", "2880.TW": "華南金",
    "2885.TW": "元大金", "2883.TW": "凱基金", "2890.TW": "永豐金", "2887.TW": "台新金",
    "2801.TW": "彰銀", "5876.TW": "上海商銀", "2812.TW": "台中銀",
    # 航運與運輸
    "2603.TW": "長榮", "2609.TW": "陽明", "2615.TW": "萬海", "2618.TW": "長榮航",
    "2610.TW": "華航", "2633.TW": "台灣高鐵",
    # 民生食品與零售
    "1216.TW": "統一", "2912.TW": "統一超", "1210.TW": "大成", "1215.TW": "卜蜂",
    "1227.TW": "佳格", "1229.TW": "聯華", "1231.TW": "聯華食", "9910.TW": "豐泰",
    "9904.TW": "寶成", "9914.TW": "美利達", "9921.TW": "巨大",
    # 傳產與原物料
    "1301.TW": "台塑", "1303.TW": "南亞", "1326.TW": "台化", "6505.TW": "台塑化",
    "2002.TW": "中鋼", "1101.TW": "台泥", "1102.TW": "亞泥", "1402.TW": "遠東新",
    "1434.TW": "福懋", "1605.TW": "華新", "2207.TW": "和泰車", "2105.TW": "正新",
}

# 普通懶人版：類別候選池（無預設代表股，按下回測時依選定期間累積報酬率自動挑出收益最佳者）
CATEGORY_POOLS = {
    "大盤市值型": ["0050", "006208"],
    "高股息／收益型": ["0056", "00878", "00713", "00919"],
    "半導體與科技股": ["2330", "2454", "2308", "2382", "3008", "2303", "2498", "8131"],
    "金融保險股": ["2891", "2882", "2881", "2886", "2884", "2892"],
    "航運與運輸股": ["2603", "2609", "2615", "2618", "2610"],
    "民生與食品股": ["1216", "2912", "1210", "1215", "1227"],
    "傳產與原物料股": ["1301", "1303", "2002", "1101", "1434"],
}

# 超級懶人版：依風險屬性設定權重模板與候選池，按下回測時自動挑出「各池在該期間收益最佳」的股票
RISK_CONFIGS = {
    "保守型": {
        "desc": "偏重防禦與大盤／金融／民生：大盤市值型 (50%, 核心 ±5%) ＋ 金融保險股 (30%) ＋ 民生與食品股 (20%)，各類別自動挑選期間收益最佳標的。",
        "slots": [
            {"category": "大盤市值型", "weight": 50.0, "core": True},
            {"category": "金融保險股", "weight": 30.0, "core": False},
            {"category": "民生與食品股", "weight": 20.0, "core": False},
        ],
    },
    "穩健型": {
        "desc": "核心衛星平衡配置：大盤市值型 (60%, 核心 ±5%) ＋ 金融保險股 (20%) ＋ 半導體與科技股 (20%)，各類別自動挑選期間收益最佳標的。",
        "slots": [
            {"category": "大盤市值型", "weight": 60.0, "core": True},
            {"category": "金融保險股", "weight": 20.0, "core": False},
            {"category": "半導體與科技股", "weight": 20.0, "core": False},
        ],
    },
    "積極型": {
        "desc": "提高成長與輪動動能曝險：半導體與科技股 (40%, 核心 ±5%) ＋ 航運與運輸股 (30%) ＋ 大盤市值型 (30%)，各類別自動挑選期間收益最佳標的。",
        "slots": [
            {"category": "半導體與科技股", "weight": 40.0, "core": True},
            {"category": "航運與運輸股", "weight": 30.0, "core": False},
            {"category": "大盤市值型", "weight": 30.0, "core": False},
        ],
    },
}

@st.cache_data(ttl=86400, show_spinner=False)
def lookup_stock_name(ticker):
    """查詢股票名稱：優先從內建台股中文名稱字典取得，其次嘗試 yfinance，若為上櫃則試 .TWO。"""
    if ticker in STATIC_TW_NAMES:
        return STATIC_TW_NAMES[ticker]
    base_code = ticker.replace(".TW", "").replace(".TWO", "")
    for suffix in (".TW", ".TWO"):
        cand = f"{base_code}{suffix}"
        if cand in STATIC_TW_NAMES:
            return STATIC_TW_NAMES[cand]
    for cand in (ticker, f"{base_code}.TWO"):
        try:
            t = yf.Ticker(cand)
            info = t.info
            if isinstance(info, dict):
                for key in ("shortName", "longName", "displayName"):
                    val = info.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        except Exception:
            pass
    return ""

@st.cache_data(ttl=3600, show_spinner=False)
def download_data(start_iso, end_iso, tickers):
    tickers = list(tickers)
    return yf.download(tickers, start=(pd.Timestamp(start_iso)-pd.Timedelta(days=10)).date().isoformat(),
        end=(pd.Timestamp(end_iso)+pd.Timedelta(days=1)).date().isoformat(), auto_adjust=False,
        actions=True, progress=False, group_by="ticker", threads=True)

def get_ticker_frame(raw, ticker):
    if isinstance(raw.columns, pd.MultiIndex):
        if ticker in raw.columns.get_level_values(0): return raw[ticker].copy()
        if ticker in raw.columns.get_level_values(1): return raw.xs(ticker, axis=1, level=1).copy()
    raise ValueError(f"下載結果未包含代號 {ticker} 或欄位格式不完整")

def select_best_from_category(category_name, start_dt, end_dt, exclude_codes=None):
    """下載該類別候選池歷史行情，依選定期間累積報酬率挑出收益最佳的標的。"""
    exclude_codes = set(exclude_codes or [])
    pool = [c for c in CATEGORY_PRESOLS[category_name] if c not in exclude_codes] if False else [c for c in CATEGORY_POOLS[category_name] if c not in exclude_codes]
    if not pool:
        pool = list(CATEGORY_POOLS[category_name])
    tickers = [f"{c}.TW" for c in pool]
    raw = download_data(start_dt.isoformat(), end_dt.isoformat(), tuple(tickers))
    best_code = None
    best_ret = -np.inf
    ranking_notes = []
    for c in pool:
        tk = f"{c}.TW"
        try:
            frame = get_ticker_frame(raw, tk)
            frame.index = pd.to_datetime(frame.index)
            if frame.index.tz is not None:
                frame.index = frame.index.tz_localize(None)
            frame = frame.loc[(frame.index.date >= start_dt) & (frame.index.date <= end_dt)].sort_index()
            closes = pd.to_numeric(frame["Close"], errors="coerce").dropna()
            if len(closes) >= 2 and float(closes.iloc[0]) > 0:
                ret = float(closes.iloc[-1]) / float(closes.iloc[0]) - 1.0
                ranking_notes.append((c, ret))
                if ret > best_ret:
                    best_ret = ret
                    best_code = c
        except Exception:
            continue
    if best_code is None:
        best_code = pool[0]
    ranking_notes.sort(key=lambda x: x[1], reverse=True)
    return best_code, best_ret, ranking_notes

def buy_qty(cash, price, name, budget=None):
    budget = cash if budget is None else min(cash, budget)
    qty = max(0, int(budget / (price * (1 + COMMISSION_RATE))))
    return qty

def run_benchmark_0050(opens_0050, closes_0050, capital):
    """計算 100% 0050 單一標的買進持有基準線"""
    first_open = float(opens_0050.iloc[0])
    cash = float(capital)
    qty = buy_qty(cash, first_open, "0050.TW", cash)
    fee = qty * first_open * COMMISSION_RATE
    cash -= qty * first_open + fee
    
    trades = [{
        "日期": opens_0050.index[0].date().isoformat(),
        "策略": "100% 0050 基準大盤",
        "動作": "買進（100% 單一標的）",
        "股票": "0050 ｜ 元大台灣50",
        "股數": qty,
        "成交價": first_open,
        "手續費": fee,
        "證交稅": 0.0,
        "交易說明": "全數資金買進 0050 持有至期末"
    }]
    
    assets = [cash + qty * float(c) for c in closes_0050]
    asset_series = pd.Series(assets, index=closes_0050.index, name="100% 0050 基準大盤")
    shares = {"0050.TW": qty}
    return asset_series, shares, cash, fee, pd.DataFrame(trades)

def run_backtest(opens, closes, capital, strategy, target_weights, is_core_dict, sell_tax_dict):
    names = list(closes.columns)
    first_open = opens.iloc[0]
    cash = float(capital)
    shares = {n: 0 for n in names}
    cost_basis = {n: 0.0 for n in names}
    total_fees = 0.0
    trades = []
    
    for n in names:
        qty = buy_qty(cash, float(first_open[n]), n, float(capital)*target_weights[n])
        if qty:
            price = float(first_open[n]); fee = qty*price*COMMISSION_RATE
            cash -= qty*price + fee; total_fees += fee
            shares[n] += qty; cost_basis[n] = price
            trades.append({"日期": opens.index[0].date().isoformat(), "策略": strategy, "動作": "買進（初始配置）", "股票": n, "股數": qty, "成交價": price, "手續費": fee, "證交稅": 0.0, "交易說明": f"依目標權重({target_weights[n]:.0%})買進"})
    
    assets, pending_rebalance, armed = [], False, True
    for i, dt in enumerate(closes.index):
        if i > 0:
            open_row = opens.iloc[i]
            if strategy in ("A1-Q", "A1-H", "A2") and pending_rebalance:
                prices = {n: float(open_row[n]) for n in names}
                portfolio_value = cash + sum(shares[n]*prices[n] for n in names)
                targets = {n: portfolio_value*target_weights[n] for n in names}
                for n in names:
                    excess = shares[n]*prices[n] - targets[n]
                    if excess > 0:
                        qty = min(shares[n], int(excess/prices[n]))
                        if qty:
                            value=qty*prices[n]; fee=value*COMMISSION_RATE; tax=value*sell_tax_dict[n]
                            cash += value-fee-tax; shares[n]-=qty; total_fees += fee
                            trades.append({"日期":dt.date().isoformat(),"策略":strategy,"動作":"賣出（再平衡）","股票":n,"股數":qty,"成交價":prices[n],"手續費":fee,"證交稅":tax,"交易說明":"調整至目標配置"})
                portfolio_value = cash + sum(shares[n]*prices[n] for n in names)
                targets = {n: portfolio_value*target_weights[n] for n in names}
                for n in names:
                    need = targets[n]-shares[n]*prices[n]
                    qty = buy_qty(cash, prices[n], n, need)
                    if qty:
                        value=qty*prices[n]; fee=value*COMMISSION_RATE
                        cash-=value+fee; shares[n]+=qty
                        old_qty=shares[n]-qty
                        cost_basis[n]=(cost_basis[n]*old_qty+prices[n]*qty)/(old_qty+qty) if old_qty+qty else prices[n]
                        total_fees+=fee
                        trades.append({"日期":dt.date().isoformat(),"策略":strategy,"動作":"買進（再平衡）","股票":n,"股數":qty,"成交價":prices[n],"手續費":fee,"證交稅":0.0,"交易說明":"調整至目標配置"})
                pending_rebalance=False
            elif strategy in ("B1", "B2") and pending_rebalance:
                n=names[0]; price=float(open_row[n]); qty=min(shares[n], int(shares[n]*0.10))
                if qty:
                    value=qty*price; fee=value*COMMISSION_RATE; tax=value*sell_tax_dict[n]
                    realized_net=value-fee-tax-qty*cost_basis[n]
                    cash += value-fee-tax; shares[n]-=qty; total_fees+=fee
                    trades.append({"日期":dt.date().isoformat(),"策略":strategy,"動作":"賣出（獲利觸發）","股票":n,"股數":qty,"成交價":price,"手續費":fee,"證交稅":tax,"交易說明":f"已實現淨損益 NT$ {realized_net:,.0f}"})
                    profit=max(0.0, realized_net)
                    if strategy == "B1":
                        allocation = target_weights
                    else:
                        allocation = {names[0]: 0.0, names[1]: 0.5, names[2]: 0.5}
                    for target_name, weight in allocation.items():
                        if weight <= 0 or profit <= 0: continue
                        p=float(open_row[target_name]); q=buy_qty(cash,p,target_name,profit*weight)
                        if q:
                            val=q*p; f=val*COMMISSION_RATE; old=shares[target_name]
                            cash-=val+f; shares[target_name]+=q
                            cost_basis[target_name]=(cost_basis[target_name]*old+p*q)/(old+q) if old+q else p
                            total_fees+=f
                            trades.append({"日期":dt.date().isoformat(),"策略":strategy,"動作":"買進（獲利再投入）","股票":target_name,"股數":q,"成交價":p,"手續費":f,"證交稅":0.0,"交易說明":f"以已實現淨獲利再投入；配置比例 {weight:.0%}"})
                pending_rebalance=False

        close_row=closes.iloc[i]
        if strategy in ("A1-Q","A1-H") and i < len(closes)-1:
            period=(dt.year, dt.quarter) if strategy=="A1-Q" else (dt.year, 1 if dt.month<=6 else 2)
            next_period=None
            if i+1<len(closes):
                nd=closes.index[i+1]
                next_period=(nd.year,nd.quarter) if strategy=="A1-Q" else (nd.year,1 if nd.month<=6 else 2)
            if next_period != period: pending_rebalance=True
        elif strategy=="A2" and i < len(closes)-1:
            vals={n:shares[n]*float(close_row[n]) for n in names}; denom=sum(vals.values())
            if denom > 0:
                for n in names:
                    if is_core_dict[n]:
                        curr_w = vals[n] / denom
                        tgt_w = target_weights[n]
                        if curr_w < (tgt_w - 0.05) or curr_w > (tgt_w + 0.05):
                            pending_rebalance = True
                            break
        elif strategy in ("B1","B2") and i < len(closes)-1:
            n=names[0]
            threshold=cost_basis[n]*1.10 if shares[n]>0 else np.inf
            if float(close_row[n]) < threshold: armed=True
            elif armed and shares[n]>0 and float(close_row[n]) >= threshold:
                pending_rebalance=True; armed=False
        value=cash+sum(shares[n]*float(close_row[n]) for n in names)
        assets.append(value)
    asset_series=pd.Series(assets,index=closes.index,name=strategy)
    return asset_series, shares, cash, total_fees, pd.DataFrame(trades)

def metrics(assets, capital):
    daily=assets.pct_change().fillna(0)
    cum=assets.iloc[-1]/capital-1
    days=max((assets.index[-1]-assets.index[0]).days,1)
    cagr=(assets.iloc[-1]/capital)**(365/days)-1 if assets.iloc[-1]>0 else np.nan
    std=daily.std(ddof=1)
    sharpe=daily.mean()/std*np.sqrt(252) if pd.notna(std) and std>0 else np.nan
    dd=(assets/assets.cummax()-1).min()
    return {"期末資產":assets.iloc[-1],"累積報酬率":cum,"年化報酬率":cagr,"夏普比率":sharpe,"最大回撤":dd}

# ==========================================
# 側邊欄：三模式切換 + 歷史回測組合切換選單
# ==========================================
with st.sidebar:
    st.header("回測設定")
    mode = st.radio(
        "選擇配置模式",
        ["自訂模式（輸入代號）", "普通懶人（選類別・自動挑最佳）", "超級懶人（風險型・自動挑最佳）"],
        index=0
    )
    start = st.date_input("開始日期", value=date(2018, 1, 1))
    end = st.date_input("結束日期", value=date.today())
    capital = st.number_input("初始資金（新臺幣）", min_value=10000, value=1_000_000, step=10000)
    st.markdown("---")
    st.markdown("**股票與配置設定**")

    mode_tag = ""
    selected_categories = []
    stock1 = stock2 = stock3 = None

    if mode == "自訂模式（輸入代號）":
        col_s1, col_w1 = st.columns([2, 1])
        with col_s1:
            stock1 = st.text_input("標的一代號", value="0050", max_chars=6, key="s1").strip().upper()
        with col_w1:
            weight1 = st.number_input("權重 (%)", min_value=0.0, max_value=100.0, value=70.0, step=5.0, key="w1")
        is_core1 = st.checkbox("設為基準核心股（±5%觸發再平衡）", value=True, key="c1")

        st.markdown("---")
        col_s2, col_w2 = st.columns([2, 1])
        with col_s2:
            stock2 = st.text_input("標的二代號", value="2891", max_chars=6, key="s2").strip().upper()
        with col_w2:
            weight2 = st.number_input("權重 (%)", min_value=0.0, max_value=100.0, value=15.0, step=5.0, key="w2")
        is_core2 = st.checkbox("設為基準核心股（±5%觸發再平衡）", value=False, key="c2")

        st.markdown("---")
        col_s3, col_w3 = st.columns([2, 1])
        with col_s3:
            stock3 = st.text_input("標的三代號", value="1216", max_chars=6, key="s3").strip().upper()
        with col_w3:
            weight3 = st.number_input("權重 (%)", min_value=0.0, max_value=100.0, value=15.0, step=5.0, key="w3")
        is_core3 = st.checkbox("設為基準核心股（±5%觸發再平衡）", value=False, key="c3")

    elif mode == "普通懶人（選類別・自動挑最佳）":
        st.caption("只選類別與權重，無預設代表股！按下開始回測後，系統會自動偵測各類別在該期間收益最佳的股票。")
        cat_keys = list(CATEGORY_POOLS.keys())

        cat1 = st.selectbox("標的一類別", cat_keys, index=0, key="cat1")
        weight1 = st.number_input("標的一權重 (%)", min_value=0.0, max_value=100.0, value=50.0, step=5.0, key="lw1")
        is_core1 = st.checkbox("設為基準核心股（±5%觸發再平衡）", value=True, key="lc1")

        st.markdown("---")
        cat2 = st.selectbox("標的二類別", cat_keys, index=2, key="cat2")
        weight2 = st.number_input("標的二權重 (%)", min_value=0.0, max_value=100.0, value=30.0, step=5.0, key="lw2")
        is_core2 = st.checkbox("設為基準核心股（±5%觸發再平衡）", value=False, key="lc2")

        st.markdown("---")
        cat3 = st.selectbox("標的三類別", cat_keys, index=3, key="cat3")
        weight3 = st.number_input("標的三權重 (%)", min_value=0.0, max_value=100.0, value=20.0, step=5.0, key="lw3")
        is_core3 = st.checkbox("設為基準核心股（±5%觸發再平衡）", value=False, key="lc3")
        selected_categories = [cat1, cat2, cat3]
        mode_tag = "類別自動優選"

    else:
        st.caption("選擇風險屬性後，按下開始回測，系統會從對應類別候選池自動挑出期間收益最佳的股票！")
        risk_choice = st.radio("選擇投資屬性", list(RISK_CONFIGS.keys()), index=1)
        rc = RISK_CONFIGS[risk_choice]
        st.info(rc["desc"])
        selected_categories = [s["category"] for s in rc["slots"]]
        weight1, weight2, weight3 = rc["slots"][0]["weight"], rc["slots"][1]["weight"], rc["slots"][2]["weight"]
        is_core1, is_core2, is_core3 = rc["slots"][0]["core"], rc["slots"][1]["core"], rc["slots"][2]["core"]
        mode_tag = f"{risk_choice}自動優選"

    st.caption("手續費採單邊 0.1425%，未設定券商折扣。賣出稅率 ETF 0.1%、個股 0.3%。")

    st.markdown("---")
    st.markdown("### 📂 已儲存的回測組合")
    history_list = st.session_state["backtest_history"]
    if not history_list:
        st.caption("尚未執行過回測，執行後將自動記錄於此。")
    else:
        for idx, item in enumerate(history_list):
            btn_label = item["label"]
            is_current = (st.session_state["active_history_idx"] == idx)
            if st.button(
                btn_label,
                key=f"hist_btn_{idx}",
                type="primary" if is_current else "secondary",
                use_container_width=True
            ):
                st.session_state["active_history_idx"] = idx
                st.rerun()

        if st.button("🗑️ 清除所有歷史組合紀錄", use_container_width=True):
            st.session_state["backtest_history"] = []
            st.session_state["active_history_idx"] = None
            st.rerun()

# 驗證左側輸入基本條件
total_w = weight1 + weight2 + weight3
input_valid = True

if abs(total_w - 100.0) > 0.01:
    st.sidebar.error(f"目前權重總和為 {total_w:.1f}%，請調整至合計 100%。")
    input_valid = False
elif mode == "自訂模式（輸入代號）":
    stocks_input = [stock1, stock2, stock3]
    if not all(s.isdigit() for s in stocks_input):
        st.sidebar.error("所有股票代號請輸入數字，例如 0050、2330、2891。")
        input_valid = False
    elif len(set(stocks_input)) < 3:
        st.sidebar.error("三支股票代號不能重複。")
        input_valid = False
if start >= end:
    st.error("開始日期必須早於結束日期。")
    input_valid = False

with st.expander("策略規則與假設", expanded=False):
    st.markdown("""
    - **100% 0050 基準大盤（對照組）**：期初 100% 資金全數買進並持有 0050（元大台灣50），作為整體策略表現的基準線。
    - **買進持有**：期初依自訂百分比買進，期間不主動再平衡。
    - **A1-Q**：每季最後一個共同交易日收盤後產生訊號，下一交易日開盤再平衡至自訂目標比例。
    - **A1-H**：每半年最後一個共同交易日收盤後產生訊號，下一交易日開盤再平衡至自訂目標比例。
    - **A2（動態核心偏離再平衡）**：針對設為**「基準核心股」**的標的，當其市值占總市值比例**偏離自訂目標權重達 ±5%** 時，於下一交易日開盤再平衡至自訂目標比例。（若無設定核心股，則跳過觸發）。
    - **B1**：標的一收盤價達移動平均持股成本的 110% 時，下一交易日開盤賣出當時持股的 10%（無條件捨去）；若本次已實現淨獲利為正，獲利依自訂目標比例投入三檔股票，賣出本金留作現金。
    - **B2**：觸發與賣出規則同 B1；正的已實現淨獲利平均投入另外兩支自選股，賣出本金留作現金。

    B1／B2 在收盤價回落至成本的 110% 以下後，才重新開放下一次觸發。所有交易以整股計算，訊號在收盤後判定、下一交易日開盤執行。
    *註：普通懶人與超級懶人模式採用歷史區間累積報酬率篩選候選池最佳標的（事後績效回測示範，存在前視偏誤 Look-ahead Bias，僅供研究教學比較，不代表未來收益）。*
    """)

st.markdown("### 執行策略比較")
st.caption("可在左側切換「自訂模式」、「普通懶人（選類別・自動挑最佳）」或「超級懶人（風險型・自動挑最佳）」；按下回測後自動保存為組合紀錄並顯示完整股票名稱。")

all_strategy_options = ["100% 0050 基準大盤", "買進持有", "A1-Q", "A1-H", "A2", "B1", "B2"]
chosen = st.multiselect("選擇要比較的策略", all_strategy_options, default=all_strategy_options)

if st.button("🔎 載入歷史資料並執行回測（新增組合紀錄）", type="primary", use_container_width=True, disabled=not input_valid):
    if not chosen:
        st.warning("請至少選擇一種策略。")
    else:
        try:
            selection_logs = []
            if mode in ("普通懶人（選類別・自動挑最佳）", "超級懶人（風險型・自動挑最佳）"):
                with st.spinner("正在掃描各類別候選池，自動偵測選定期間收益最佳的股票…"):
                    picked_codes = []
                    for i, cat in enumerate(selected_categories):
                        best_c, best_r, ranking = select_best_from_category(cat, start, end, exclude_codes=picked_codes)
                        picked_codes.append(best_c)
                        best_name = lookup_stock_name(f"{best_c}.TW") or best_c
                        top3_str = "、".join([f"{code} ({lookup_stock_name(f'{code}.TW') or code}: {r:.1%})" for code, r in ranking[:3]])
                        selection_logs.append(f"標的{i+1}【{cat}】→ 選出 **{best_c} {best_name}**（期間累積報酬 {best_r:.1%}）｜候選前3：{top3_str}")
                    stock1, stock2, stock3 = picked_codes[0], picked_codes[1], picked_codes[2]

            user_tickers = [f"{stock1}.TW", f"{stock2}.TW", f"{stock3}.TW"]
            all_tickers_to_download = list(set(user_tickers + ["0050.TW"]))

            with st.spinner("正在查詢股票名稱與下載行情…"):
                resolved = dict(st.session_state["resolved_stock_names"])
                for ticker in all_tickers_to_download:
                    stock_name = lookup_stock_name(ticker)
                    if stock_name:
                        resolved[ticker] = stock_name
                st.session_state["resolved_stock_names"] = resolved

            name1 = resolved.get(f"{stock1}.TW", "")
            name2 = resolved.get(f"{stock2}.TW", "")
            name3 = resolved.get(f"{stock3}.TW", "")
            name_0050 = resolved.get("0050.TW", "元大台灣50")

            short1 = name1 if name1 else stock1
            short2 = name2 if name2 else stock2
            short3 = name3 if name3 else stock3

            label1 = f"{stock1} ｜ {name1}" if name1 else stock1
            label2 = f"{stock2} ｜ {name2}" if name2 else stock2
            label3 = f"{stock3} ｜ {name3}" if name3 else stock3

            display_stocks = {
                label1: f"{stock1}.TW",
                label2: f"{stock2}.TW",
                label3: f"{stock3}.TW",
            }
            names_list = list(display_stocks.keys())
            target_weights = {
                names_list[0]: weight1 / 100.0,
                names_list[1]: weight2 / 100.0,
                names_list[2]: weight3 / 100.0,
            }
            is_core_dict = {
                names_list[0]: is_core1,
                names_list[1]: is_core2,
                names_list[2]: is_core3,
            }
            sell_tax_dict = {
                names_list[0]: 0.001 if stock1.startswith("00") else 0.003,
                names_list[1]: 0.001 if stock2.startswith("00") else 0.003,
                names_list[2]: 0.001 if stock3.startswith("00") else 0.003,
            }

            raw = download_data(start.isoformat(), end.isoformat(), tuple(all_tickers_to_download))
            if raw is None or raw.empty:
                st.error("沒有取得行情資料，請確認日期範圍或稍後重試。")
                st.stop()

            opens, closes = {}, {}
            check = []
            errors = []
            for name, ticker in display_stocks.items():
                try:
                    frame = get_ticker_frame(raw, ticker)
                    frame.index = pd.to_datetime(frame.index)
                    if frame.index.tz is not None: frame.index = frame.index.tz_localize(None)
                    frame = frame.loc[(frame.index.date >= start) & (frame.index.date <= end)].sort_index()
                    if frame.empty: raise ValueError("選定期間沒有交易資料")
                    o = pd.to_numeric(frame["Open"], errors="coerce")
                    c = pd.to_numeric(frame["Close"], errors="coerce")
                    opens[name] = o
                    closes[name] = c
                    check.append({"股票名稱與代號": name, "資料起日": frame.index.min().date().isoformat(), "資料迄日": frame.index.max().date().isoformat(), "交易日數": len(frame), "缺漏開盤價": int(o.isna().sum()), "缺漏收盤價": int(c.isna().sum()), "狀態": "通過初步檢查" if o.notna().all() and c.notna().all() else "有缺漏"})
                except Exception as exc:
                    errors.append(f"{name}：{exc}")
                    check.append({"股票名稱與代號": name, "狀態": f"失敗：{exc}"})

            if errors:
                st.subheader("資料檢查結果")
                st.dataframe(pd.DataFrame(check), use_container_width=True, hide_index=True)
                st.error("資料檢查未通過：" + "；".join(errors))
                st.stop()

            frame_0050 = get_ticker_frame(raw, "0050.TW")
            frame_0050.index = pd.to_datetime(frame_0050.index)
            if frame_0050.index.tz is not None: frame_0050.index = frame_0050.index.tz_localize(None)
            frame_0050 = frame_0050.loc[(frame_0050.index.date >= start) & (frame_0050.index.date <= end)].sort_index()
            o_0050 = pd.to_numeric(frame_0050["Open"], errors="coerce")
            c_0050 = pd.to_numeric(frame_0050["Close"], errors="coerce")

            open_df = pd.concat(opens, axis=1, join="inner").sort_index()
            close_df = pd.concat(closes, axis=1, join="inner").sort_index()
            common_idx = close_df.index.intersection(c_0050.index)
            open_df = open_df.loc[common_idx]
            close_df = close_df.loc[common_idx]
            o_0050 = o_0050.loc[common_idx]
            c_0050 = c_0050.loc[common_idx]

            valid = open_df.notna().all(axis=1) & close_df.notna().all(axis=1) & (open_df > 0).all(axis=1) & (close_df > 0).all(axis=1) & o_0050.notna() & c_0050.notna()
            open_df = open_df.loc[valid]
            close_df = close_df.loc[valid]
            o_0050 = o_0050.loc[valid]
            c_0050 = c_0050.loc[valid]

            if len(close_df) < 2:
                st.error("三檔股票沒有足夠的共同有效交易日。")
                st.stop()

            table_info = []
            for i, (code, name) in enumerate([(stock1, name1), (stock2, name2), (stock3, name3)]):
                nl = names_list[i]
                core_str = "基準核心股 (±5%)" if is_core_dict[nl] else "一般標的"
                lower_b = max(0.0, target_weights[nl] - 0.05) if is_core_dict[nl] else "-"
                upper_b = min(1.0, target_weights[nl] + 0.05) if is_core_dict[nl] else "-"
                trig_str = f"{lower_b:.1%} ~ {upper_b:.1%}" if is_core_dict[nl] else "無偏離限制"
                table_info.append({
                    "股票代號": code,
                    "股票名稱": name if name else "（未知/查無名稱）",
                    "自訂目標權重": f"{target_weights[nl]:.1%}",
                    "標的類型": core_str,
                    "A2 策略觸發區間": trig_str
                })

            mapping = {"買進持有": "買進持有", "A1-Q": "A1-Q", "A1-H": "A1-H", "A2": "A2", "B1": "B1", "B2": "B2"}
            results = {}
            summaries = []
            all_trades = []
            holdings = []

            if "100% 0050 基準大盤" in chosen:
                s_bm, sh_bm, cash_bm, fees_bm, trades_bm = run_benchmark_0050(o_0050, c_0050, float(capital))
                results["100% 0050 基準大盤"] = s_bm
                m_bm = metrics(s_bm, float(capital))
                summaries.append({"策略": "100% 0050 基準大盤", **m_bm, "期末現金": cash_bm, "累計手續費": fees_bm, "交易次數": len(trades_bm)})
                all_trades.extend(trades_bm.to_dict("records"))
                holdings.append({"策略": "100% 0050 基準大盤", "股票": f"0050 ｜ {name_0050}", "期末股數": sh_bm["0050.TW"], "期末收盤價": float(c_0050.iloc[-1]), "期末市值": sh_bm["0050.TW"] * float(c_0050.iloc[-1])})

            for strategy in chosen:
                if strategy == "100% 0050 基準大盤": continue
                s, sh, cash, fees, trades = run_backtest(open_df, close_df, float(capital), mapping[strategy], target_weights, is_core_dict, sell_tax_dict)
                results[strategy] = s
                m = metrics(s, float(capital))
                summaries.append({"策略": strategy, **m, "期末現金": cash, "累計手續費": fees, "交易次數": len(trades)})
                all_trades.extend(trades.to_dict("records"))
                holdings.extend([{"策略": strategy, "股票": n, "期末股數": q, "期末收盤價": float(close_df[n].iloc[-1]), "期末市值": q * float(close_df[n].iloc[-1])} for n, q in sh.items()])

            combo_num = len(st.session_state["backtest_history"]) + 1
            prefix = f"組合{combo_num}"
            if mode_tag:
                combo_label = f"{prefix}｜{mode_tag} ({short1}、{short2}、{short3})"
            else:
                combo_label = f"{prefix} ({short1}、{short2}、{short3})"
            
            curve_df = pd.DataFrame({"日期": close_df.index})
            for k, s in results.items():
                curve_df[k] = s.values

            ret_df = pd.DataFrame({k: s / float(capital) - 1 for k, s in results.items()}).reset_index(names="日期")

            record_bundle = {
                "label": combo_label,
                "mode": mode,
                "selection_logs": selection_logs,
                "stock_names_summary": f"{label1} ({weight1:.0f}%)、{label2} ({weight2:.0f}%)、{label3} ({weight3:.0f}%)",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "capital": float(capital),
                "trading_days": len(close_df),
                "check_df": pd.DataFrame(check),
                "table_info_df": pd.DataFrame(table_info),
                "summaries_df": pd.DataFrame(summaries),
                "curve_df": curve_df,
                "ret_df": ret_df,
                "strategy_keys": list(results.keys()),
                "holdings_df": pd.DataFrame(holdings),
                "all_trades": all_trades,
            }

            st.session_state["backtest_history"].append(record_bundle)
            st.session_state["active_history_idx"] = len(st.session_state["backtest_history"]) - 1
            st.rerun()

        except Exception as exc:
            st.error(f"執行時發生錯誤：{exc}")
            st.info("請確認網路連線與日期範圍，或稍後重試。")

# ==========================================
# 主畫面結果顯示區：根據 active_history_idx 渲染對應組合
# ==========================================
active_idx = st.session_state.get("active_history_idx")
history_list = st.session_state.get("backtest_history", [])

if active_idx is not None and 0 <= active_idx < len(history_list):
    data = history_list[active_idx]
    st.markdown("---")
    st.header(f"📊 目前檢視：{data['label']}")
    st.success(f"📌 本次配置股票：**{data['stock_names_summary']}**")
    if data.get("selection_logs"):
        with st.expander("🏆 系統自動挑選依據（期間收益最高）", expanded=True):
            for line in data["selection_logs"]:
                st.markdown(f"- {line}")
    st.caption(f"模式：{data['mode']} ｜ 回測區間：{data['start']} 至 {data['end']} ｜ 初始資金：NT$ {data['capital']:,.0f} ｜ 共同有效交易日：{data['trading_days']} 天")

    st.subheader("資料檢查結果")
    st.dataframe(data["check_df"], use_container_width=True, hide_index=True)

    st.subheader("本次回測股票配置明細")
    st.dataframe(data["table_info_df"], use_container_width=True, hide_index=True)

    st.subheader("績效比較")
    display = data["summaries_df"].copy()
    for col in ["期末資產", "期末現金", "累計手續費"]:
        display[col] = display[col].map(lambda x: f"NT$ {x:,.0f}")
    for col in ["累積報酬率", "年化報酬率", "最大回撤"]:
        display[col] = display[col].map(lambda x: f"{x:.2%}" if pd.notna(x) else "無法計算")
    display["夏普比率"] = display["夏普比率"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "無法計算")
    st.dataframe(display, use_container_width=True, hide_index=True)

    fig = px.line(data["curve_df"], x="日期", y=data["strategy_keys"], title=f"{data['label']} - 各策略每日資產變化（新臺幣）")
    st.plotly_chart(fig, use_container_width=True)

    fig2 = px.line(data["ret_df"], x="日期", y=data["strategy_keys"], title=f"{data['label']} - 各策略累積報酬率比較")
    fig2.update_yaxes(tickformat=".0%")
    st.plotly_chart(fig2, use_container_width=True)

    st.subheader("期末持股摘要")
    hold_df = data["holdings_df"].copy()
    hold_df["期末市值"] = hold_df["期末市值"].map(lambda x: f"NT$ {x:,.0f}")
    hold_df["期末收盤價"] = hold_df["期末收盤價"].map(lambda x: f"{x:.2f}")
    st.dataframe(hold_df, use_container_width=True, hide_index=True)

    st.subheader("交易紀錄")
    if data["all_trades"]:
        trades_df = pd.DataFrame(data["all_trades"])
        for col in ["成交價", "手續費", "證交稅"]:
            if col in trades_df:
                trades_df[col] = trades_df[col].map(lambda x: f"{x:,.2f}")
        st.dataframe(trades_df, use_container_width=True, hide_index=True)
        st.download_button(
            f"下載 {data['label']} 交易紀錄 CSV",
            pd.DataFrame(data["all_trades"]).to_csv(index=False, encoding="utf-8-sig"),
            file_name=f"{data['label']}_交易紀錄.csv",
            mime="text/csv"
        )
    else:
        st.info("所選期間沒有產生交易紀錄。")

    st.warning("研究原型提醒：目前未計入現金股利與股利再投資，未完整處理公司行動；以開盤價近似成交且未模擬滑價。請將結果視為研究比較用途，不構成投資建議。")

st.divider()
st.caption("本網站僅供研究與教學示範，不構成投資建議。不同資料來源、交易成本與規則設定可能造成回測結果差異。")
