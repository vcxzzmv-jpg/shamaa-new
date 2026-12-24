# -*- coding: utf-8 -*-
"""
حين تتكلم الشمعة — النسخة الجديدة
تطبيق Streamlit عربي لتحليل الأسهم، الشارت التفاعلي، بناء المؤشرات، الفرز والاختبار التاريخي.
ملاحظة: بيانات Yahoo Finance قد تكون متأخرة أو غير متاحة لبعض رموز EGX.
"""

import json
import math
import os
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import yfinance as yf

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(APP_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
INDICATORS_FILE = os.path.join(DATA_DIR, "custom_indicators.json")
STRATEGIES_FILE = os.path.join(DATA_DIR, "strategies.json")
FAVORITES_FILE = os.path.join(DATA_DIR, "favorites.json")

st.set_page_config(page_title="حين تتكلم الشمعة", page_icon="🕯️", layout="wide", initial_sidebar_state="collapsed")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&display=swap');
html, body, [class*="css"] {font-family:'Cairo',sans-serif;}
.stApp {background:#0B132B;color:#f3f6ff;direction:rtl;}
.block-container {padding:1.1rem 1rem 3rem;max-width:1500px;}
h1,h2,h3 {color:#f4c95d!important;}
div[data-testid="stMetric"] {background:#1C2541;border:1px solid #34415f;padding:12px;border-radius:14px;}
div[data-testid="stButton"] button {border-radius:12px;font-weight:700;}
div[data-testid="stTabs"] button {font-weight:700;}
.small-note {color:#aebbd3;font-size:.88rem;}
.hero {background:linear-gradient(120deg,#1C2541,#17213d);padding:18px;border:1px solid #34415f;border-radius:18px;margin-bottom:12px;}
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="hero"><h1 style="margin:0;text-align:center">🕯️ حين تتكلم الشمعة</h1><p style="text-align:center;color:#c7d2e8;margin:5px 0 0">مساحة تحليل مرنة — الشارت هو مساحة العمل الأساسية</p></div>', unsafe_allow_html=True)

# ---------- Persistence ----------
def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

# ---------- Market universe ----------
FALLBACK_STOCKS = [
    "COMI","FWRY","EAST","ETEL","TMGH","HRHO","ESRS","AMOC","ABUK","SWDY",
    "EFID","ORWE","PHDC","MNHD","OCDI","JUFO","AUTO","CIEB","ADIB","CLHO",
    "EKHO","EKHOA","MASR","SKPC","EGAL","HELI","ISPH","RAYA","ORAS","CCAP"
]
FRAME_CONFIG = {
    "شهري": ("1mo", "max"),
    "أسبوعي": ("1wk", "max"),
    "يومي": ("1d", "10y"),
    "4 ساعات": ("1h", "730d"),
    "3 ساعات": ("1h", "730d"),
    "ساعتان": ("1h", "730d"),
    "ساعة": ("1h", "730d"),
    "30 دقيقة": ("30m", "60d"),
    "15 دقيقة": ("15m", "60d"),
    "5 دقائق": ("5m", "60d"),
}
INTRADAY = {"4 ساعات","3 ساعات","ساعتان","ساعة","30 دقيقة","15 دقيقة","5 دقائق"}

@st.cache_data(ttl=86400, show_spinner=False)
def fetch_egx_symbols():
    found = set()
    try:
        query = yf.EquityQuery("eq", ["region", "eg"])
        offset = 0
        while offset < 2000:
            result = yf.screen(query, offset=offset, size=250)
            quotes = result.get("quotes", [])
            for q in quotes:
                sym = q.get("symbol", "")
                if sym.endswith(".CA"):
                    found.add(sym[:-3])
            if len(quotes) < 250:
                break
            offset += 250
    except Exception:
        pass
    return sorted(found)

@st.cache_data(ttl=600, show_spinner=False)
def get_history(symbol, frame):
    interval, period = FRAME_CONFIG[frame]
    ticker = symbol if symbol.endswith(".CA") else symbol + ".CA"
    try:
        # Yahoo does not provide true 3h/2h bars through this endpoint; aggregate hourly bars.
        raw = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False)
        if raw is None or raw.empty:
            return pd.DataFrame()
        raw = raw.copy()
        if raw.index.tz is not None:
            raw.index = raw.index.tz_localize(None)
        raw = raw.rename(columns=str.title)
        needed = ["Open","High","Low","Close","Volume"]
        if not all(c in raw.columns for c in needed):
            return pd.DataFrame()
        raw = raw.dropna(subset=["Open","High","Low","Close"])
        if frame in {"4 ساعات","3 ساعات","ساعتان"}:
            rule = {"4 ساعات":"4h","3 ساعات":"3h","ساعتان":"2h"}[frame]
            raw = raw.resample(rule).agg({
                "Open":"first","High":"max","Low":"min","Close":"last","Volume":"sum"
            }).dropna(subset=["Open","High","Low","Close"])
        return raw
    except Exception:
        return pd.DataFrame()

# ---------- Indicators ----------
def calc_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100/(1+rs)).fillna(50)

def enrich(df):
    d = df.copy()
    c, h, l, v = d["Close"], d["High"], d["Low"], d["Volume"]
    d["RSI"] = calc_rsi(c, 14)
    d["EMA9"] = c.ewm(span=9, adjust=False).mean()
    d["EMA21"] = c.ewm(span=21, adjust=False).mean()
    d["EMA50"] = c.ewm(span=50, adjust=False).mean()
    d["MACD"] = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    d["MACD_Signal"] = d["MACD"].ewm(span=9, adjust=False).mean()
    d["Volume_MA20"] = v.rolling(20).mean()
    tr = pd.concat([(h-l), (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    d["ATR"] = tr.rolling(14).mean()
    d["OBV"] = (np.sign(c.diff()).fillna(0) * v).cumsum()
    mid = c.rolling(20).mean()
    std = c.rolling(20).std()
    d["BB_Upper"], d["BB_Mid"], d["BB_Lower"] = mid+2*std, mid, mid-2*std
    low14, high14 = l.rolling(14).min(), h.rolling(14).max()
    d["Stoch"] = 100*(c-low14)/(high14-low14).replace(0,np.nan)
    d["MFI"] = money_flow_index(d, 14)
    return d

def money_flow_index(df, period=14):
    typical = (df["High"]+df["Low"]+df["Close"])/3
    flow = typical*df["Volume"]
    direction = typical.diff()
    positive = flow.where(direction>0,0).rolling(period).sum()
    negative = flow.where(direction<0,0).rolling(period).sum().replace(0,np.nan)
    ratio = positive/negative
    return (100-100/(1+ratio)).fillna(50)

# ---------- User-defined indicator rule engine ----------
AVAILABLE_FIELDS = {
    "RSI": "RSI", "MACD": "MACD", "MACD signal": "MACD_Signal",
    "EMA 9": "EMA9", "EMA 21": "EMA21", "EMA 50": "EMA50",
    "الحجم": "Volume", "متوسط الحجم 20": "Volume_MA20",
    "السعر": "Close", "ATR": "ATR", "MFI": "MFI", "Stochastic": "Stoch"
}
OPS = {"أكبر من": ">", "أقل من": "<", "أعلى من": ">", "أقل من أو يساوي": "<=",
       "أكبر من أو يساوي": ">=", "يساوي": "=="}

def apply_rules(df, rules):
    result = pd.Series(True, index=df.index)
    for rule in rules:
        left = rule.get("left")
        op = rule.get("op")
        right = rule.get("right")
        if left not in df.columns:
            return pd.Series(False, index=df.index)
        a = df[left]
        if isinstance(right, str) and right in df.columns:
            b = df[right]
        else:
            try:
                b = float(right)
            except Exception:
                return pd.Series(False, index=df.index)
        if op == ">": cond = a > b
        elif op == "<": cond = a < b
        elif op == ">=": cond = a >= b
        elif op == "<=": cond = a <= b
        elif op == "==": cond = a == b
        else: cond = pd.Series(False, index=df.index)
        result &= cond.fillna(False)
    return result

def candle_colors(df, mode, threshold):
    colors = []
    for _, row in df.iterrows():
        natural = "#26a69a" if row["Close"] >= row["Open"] else "#ef5350"
        if mode == "natural":
            colors.append(natural)
            continue
        bullish = int(row["RSI"] >= threshold) + int(row["MACD"] > row["MACD_Signal"]) + int(row["Close"] > row["EMA9"]) + int(row["Volume"] >= row["Volume_MA20"] if pd.notna(row["Volume_MA20"]) else False)
        bearish = int(row["RSI"] < 45) + int(row["MACD"] < row["MACD_Signal"]) + int(row["Close"] < row["EMA9"])
        if bullish >= 3:
            colors.append("#00e676")
        elif bearish >= 2:
            colors.append("#ff3b55")
        else:
            colors.append("#f4c542")
    return colors

# ---------- Chart ----------
def build_chart(df, symbol, frame, show_volume, overlays, panes, candle_mode, rsi_threshold):
    d = df.copy().tail(700)
    colors = candle_colors(d, candle_mode, rsi_threshold)
    fig = make_subplots(
        rows=1+len(panes), cols=1, shared_xaxes=True, vertical_spacing=0.025,
        row_heights=[0.68]+[0.32/max(1,len(panes)) for _ in panes],
        specs=[[{"secondary_y": True}]] + [[{"secondary_y":False}] for _ in panes]
    )
    fig.add_trace(go.Candlestick(
        x=d.index, open=d["Open"], high=d["High"], low=d["Low"], close=d["Close"],
        increasing_line_color="#26a69a", decreasing_line_color="#ef5350",
        increasing_fillcolor="#26a69a", decreasing_fillcolor="#ef5350",
        name="الشموع", whiskerwidth=0.5
    ), row=1, col=1, secondary_y=False)
    # Overlay colored candles as narrow colored markers to retain standard candle body behavior.
    if candle_mode != "natural":
        fig.add_trace(go.Bar(x=d.index, y=(d["Close"]-d["Open"]).abs(),
                             base=np.minimum(d["Open"],d["Close"]), marker_color=colors,
                             opacity=0.88, width=None, name="قوة الشمعة",
                             hoverinfo="skip"), row=1, col=1, secondary_y=False)
    if "EMA9" in overlays: fig.add_trace(go.Scatter(x=d.index,y=d["EMA9"],name="EMA 9",line=dict(color="#00e5ff",width=1.3)),row=1,col=1,secondary_y=False)
    if "EMA21" in overlays: fig.add_trace(go.Scatter(x=d.index,y=d["EMA21"],name="EMA 21",line=dict(color="#ffd54f",width=1.3)),row=1,col=1,secondary_y=False)
    if "EMA50" in overlays: fig.add_trace(go.Scatter(x=d.index,y=d["EMA50"],name="EMA 50",line=dict(color="#ce93d8",width=1.3)),row=1,col=1,secondary_y=False)
    if "Bollinger" in overlays:
        for col,name in [("BB_Upper","BB Upper"),("BB_Mid","BB Mid"),("BB_Lower","BB Lower")]:
            fig.add_trace(go.Scatter(x=d.index,y=d[col],name=name,line=dict(width=1,color="#78909c",dash="dot")),row=1,col=1,secondary_y=False)
    if show_volume:
        fig.add_trace(go.Bar(x=d.index,y=d["Volume"],name="الحجم",marker_color=["#26a69a" if c>=o else "#ef5350" for c,o in zip(d["Close"],d["Open"])],opacity=.35),row=1,col=1,secondary_y=True)
    for i,pane in enumerate(panes, start=2):
        if pane=="RSI":
            fig.add_trace(go.Scatter(x=d.index,y=d["RSI"],name="RSI",line=dict(color="#ab87ff",width=1.4)),row=pane,col=1)
            fig.add_hline(y=70,line_dash="dot",line_color="#78839a",row=pane,col=1)
            fig.add_hline(y=30,line_dash="dot",line_color="#78839a",row=pane,col=1)
        elif pane=="MACD":
            fig.add_trace(go.Scatter(x=d.index,y=d["MACD"],name="MACD",line=dict(color="#42a5f5",width=1.3)),row=pane,col=1)
            fig.add_trace(go.Scatter(x=d.index,y=d["MACD_Signal"],name="Signal",line=dict(color="#ff9800",width=1.2)),row=pane,col=1)
        elif pane=="Stochastic":
            fig.add_trace(go.Scatter(x=d.index,y=d["Stoch"],name="Stochastic",line=dict(color="#00e5ff",width=1.3)),row=pane,col=1)
            fig.add_hline(y=80,line_dash="dot",line_color="#78839a",row=pane,col=1)
            fig.add_hline(y=20,line_dash="dot",line_color="#78839a",row=pane,col=1)
        elif pane=="MFI":
            fig.add_trace(go.Scatter(x=d.index,y=d["MFI"],name="MFI",line=dict(color="#ffb74d",width=1.3)),row=pane,col=1)
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="#0B132B", plot_bgcolor="#131d35",
        height=max(650, 680+len(panes)*155), margin=dict(l=12,r=12,t=45,b=20),
        title=dict(text=f"{symbol} — {frame}",x=.5,font=dict(size=17,color="#f4c95d")),
        xaxis_rangeslider_visible=False, hovermode="x unified",
        legend=dict(orientation="h",y=1.02,x=0), dragmode="pan",
        uirevision=f"{symbol}-{frame}"
    )
    fig.update_xaxes(showgrid=True,gridcolor="#263653",rangeslider_visible=False)
    fig.update_yaxes(showgrid=True,gridcolor="#263653",row=1,col=1,secondary_y=False)
    fig.update_yaxes(showgrid=False,row=1,col=1,secondary_y=True,showticklabels=False)
    return fig

# ---------- Scoring, signal and backtest ----------
def signal_series(df, rsi_min=60):
    return ((df["RSI"] > rsi_min) & (df["MACD"] > df["MACD_Signal"]) &
            (df["Close"] > df["EMA9"]) & (df["Volume"] >= df["Volume_MA20"])).fillna(False)

def backtest(df, entry_rules=None, exit_rsi=45, fee_pct=0.2):
    d = df.copy()
    entry = signal_series(d) if not entry_rules else apply_rules(d, entry_rules)
    position = False
    entry_price = 0.0
    trades = []
    for i in range(1,len(d)):
        price = float(d["Close"].iloc[i])
        if not position and bool(entry.iloc[i-1]):
            position=True
            entry_price=float(d["Open"].iloc[i]) * (1+fee_pct/100)
            entry_date=d.index[i]
        elif position and (d["RSI"].iloc[i-1] < exit_rsi or d["MACD"].iloc[i-1] < d["MACD_Signal"].iloc[i-1]):
            exit_price=float(d["Open"].iloc[i]) * (1-fee_pct/100)
            trades.append({"الدخول":entry_date,"الخروج":d.index[i],"سعر الدخول":entry_price,
                           "سعر الخروج":exit_price,"العائد %":(exit_price/entry_price-1)*100})
            position=False
    if position:
        exit_price=float(d["Close"].iloc[-1])*(1-fee_pct/100)
        trades.append({"الدخول":entry_date,"الخروج":d.index[-1],"سعر الدخول":entry_price,
                       "سعر الخروج":exit_price,"العائد %":(exit_price/entry_price-1)*100})
    t=pd.DataFrame(trades)
    if t.empty:
        return t, {"عدد الصفقات":0,"نسبة الصفقات الرابحة":0.0,"متوسط العائد %":0.0,"العائد التراكمي %":0.0}
    returns=t["العائد %"]
    stats={"عدد الصفقات":len(t),"نسبة الصفقات الرابحة":round((returns>0).mean()*100,1),
           "متوسط العائد %":round(returns.mean(),2),
           "العائد التراكمي %":round(((1+returns/100).prod()-1)*100,2)}
    return t,stats

# ---------- Session defaults ----------
if "page" not in st.session_state: st.session_state.page="الشارت"
if "symbol" not in st.session_state: st.session_state.symbol="COMI"
if "custom_rules" not in st.session_state: st.session_state.custom_rules=[]

# ---------- Navigation ----------
pages=["الشارت","السوق","الفرز الذكي","مصنع المؤشرات","المختبر التاريخي","المفضلة","إدارة المخاطر"]
selected=st.radio("التنقل",pages,horizontal=True,label_visibility="collapsed",key="nav")
st.session_state.page=selected

with st.sidebar:
    st.markdown("### إعدادات السوق")
    use_yahoo=st.toggle("تحديث قائمة EGX من Yahoo",value=True)
    st.caption("قائمة Yahoo قد لا تكون كاملة أو محدثة؛ يمكن إضافة رموز يدويًا.")
    extra_symbol=st.text_input("إضافة رمز سهم يدويًا",placeholder="مثال: COMI")
    if st.button("إضافة الرمز"):
        sym=extra_symbol.strip().upper().replace(".CA","")
        if sym:
            fav=read_json(FAVORITES_FILE,[])
            universe=st.session_state.get("manual_symbols",[])
            if sym not in universe: universe.append(sym)
            st.session_state.manual_symbols=universe
            st.success(f"تمت إضافة {sym} إلى جلسة العمل.")

with st.spinner("تحميل قائمة الأسهم..."):
    yahoo_symbols=fetch_egx_symbols() if use_yahoo else []
manual=st.session_state.get("manual_symbols",[])
STOCKS=sorted(set(FALLBACK_STOCKS+yahoo_symbols+manual))
st.caption(f"قائمة الرموز المتاحة: {len(STOCKS)} — المصدر: Yahoo Finance مع قائمة احتياطية وإضافات يدوية.")

# Common symbol selector
if selected in ["الشارت","الفرز الذكي","المختبر التاريخي","إدارة المخاطر"]:
    col1,col2=st.columns([2,1])
    with col1:
        default_index=STOCKS.index(st.session_state.symbol) if st.session_state.symbol in STOCKS else 0
        symbol=st.selectbox("السهم",STOCKS,index=default_index)
        st.session_state.symbol=symbol
    with col2:
        frame=st.selectbox("الفريم",list(FRAME_CONFIG.keys()),index=2)
else:
    symbol=st.session_state.symbol
    frame="يومي"

# ---------- Pages ----------
if selected=="الشارت":
    c1,c2,c3,c4=st.columns(4)
    with c1: candle_mode_label=st.selectbox("لون الشموع",["اجتماع المؤشرات","طبيعي"],index=0)
    with c2: rsi_threshold=st.slider("حد RSI للصعود",50,75,60)
    with c3: show_volume=st.toggle("الحجم",value=True)
    with c4: chart_days=st.selectbox("عدد الشموع",["150","300","500","700"],index=2)
    candle_mode="combined" if candle_mode_label=="اجتماع المؤشرات" else "natural"
    overlays=st.multiselect("مؤشرات على السعر",["EMA9","EMA21","EMA50","Bollinger"],default=["EMA9","EMA21"])
    panes=st.multiselect("نوافذ المؤشرات",["RSI","MACD","Stochastic","MFI"],default=["RSI","MACD"])
    df=get_history(symbol,frame)
    if df.empty:
        st.error("لم تصل بيانات لهذا السهم والفريم من Yahoo Finance. جرّب سهمًا آخر أو فريمًا آخر.")
    else:
        df=enrich(df)
        chart=build_chart(df.tail(int(chart_days)),symbol,frame,show_volume,overlays,panes,candle_mode,rsi_threshold)
        st.plotly_chart(chart,use_container_width=True,config={
            "scrollZoom":True,"displaylogo":False,"responsive":True,
            "modeBarButtonsToAdd":["drawline","drawopenpath","drawrect","drawcircle","eraseshape"],
            "modeBarButtonsToRemove":["lasso2d","select2d"]
        })
        last=df.iloc[-1]
        trend="صاعد" if last["Close"]>last["EMA9"]>last["EMA21"] else ("هابط" if last["Close"]<last["EMA9"]<last["EMA21"] else "متذبذب")
        score=sum([last["RSI"]>60,last["MACD"]>last["MACD_Signal"],last["Close"]>last["EMA9"],last["Volume"]>last["Volume_MA20"] if pd.notna(last["Volume_MA20"]) else False])
        m1,m2,m3,m4=st.columns(4)
        m1.metric("آخر إغلاق",f'{last["Close"]:.2f}')
        m2.metric("RSI",f'{last["RSI"]:.1f}')
        m3.metric("الاتجاه",trend)
        m4.metric("توافق العوامل",f"{score}/4")
        st.caption(f'آخر شمعة: {df.index[-1]} — اللون الأخضر = توافق صاعد، الأحمر = ضغط هابط، الأصفر = تعارض/عدم وضوح. هذه قراءة آلية وليست توصية.')

elif selected=="السوق":
    st.subheader("سوق الأسهم المصرية")
    st.write("تحميل آخر بيانات متاحة للرموز المدرجة في القائمة.")
    scan_max=max(1, min(len(STOCKS), 150))
    limit=st.slider("عدد الأسهم للفحص",1,scan_max,min(scan_max,60))
    rows=[]
    progress=st.progress(0)
    for i,sym in enumerate(STOCKS[:limit]):
        hist=get_history(sym,"يومي")
        if len(hist)>=2:
            change=(hist["Close"].iloc[-1]/hist["Close"].iloc[-2]-1)*100
            rows.append({"السهم":sym,"آخر سعر":round(float(hist["Close"].iloc[-1]),3),"التغير %":round(float(change),2),"التاريخ":str(hist.index[-1].date())})
        progress.progress((i+1)/max(1,limit))
    progress.empty()
    if rows:
        table=pd.DataFrame(rows).sort_values("التغير %",ascending=False)
        st.dataframe(table,use_container_width=True,hide_index=True)
        st.download_button("تنزيل النتائج CSV",table.to_csv(index=False).encode("utf-8-sig"),"egx_market.csv","text/csv")
    else:
        st.warning("لم تتوفر بيانات كافية من المصدر الحالي.")

elif selected=="الفرز الذكي":
    st.subheader("الفرز الذكي")
    rsi_min=st.slider("RSI أكبر من",45,80,60)
    require_volume=st.toggle("اشتراط حجم أعلى من متوسط 20 شمعة",value=True)
    scan_limit=st.slider("عدد الرموز التي سيتم فحصها",min_value=5,max_value=max(5,min(len(STOCKS),150)),value=min(40,max(5,len(STOCKS))))
    if st.button("ابدأ فحص الأسهم",type="primary"):
        matches=[]; errors=[]
        prog=st.progress(0)
        for i,sym in enumerate(STOCKS[:scan_limit]):
            d=get_history(sym,"يومي")
            if len(d)>=60:
                d=enrich(d); last=d.iloc[-1]
                ok=(last["RSI"]>rsi_min and last["MACD"]>last["MACD_Signal"] and last["Close"]>last["EMA9"])
                if require_volume: ok=ok and pd.notna(last["Volume_MA20"]) and last["Volume"]>last["Volume_MA20"]
                if ok:
                    matches.append({"السهم":sym,"السعر":round(float(last["Close"]),3),"RSI":round(float(last["RSI"]),1),"الحجم/متوسطه":round(float(last["Volume"]/last["Volume_MA20"]),2) if last["Volume_MA20"] else np.nan})
            else: errors.append(sym)
            prog.progress((i+1)/max(1,scan_limit))
        prog.empty()
        st.success(f"عدد الأسهم المطابقة: {len(matches)}")
        if matches: st.dataframe(pd.DataFrame(matches),use_container_width=True,hide_index=True)
        if errors:
            with st.expander(f"رموز لم تتوفر لها بيانات كافية ({len(errors)})"): st.write("، ".join(errors))

elif selected=="مصنع المؤشرات":
    st.subheader("مصنع المؤشرات — بدون كتابة كود")
    saved=read_json(INDICATORS_FILE,[])
    with st.form("indicator_builder"):
        name=st.text_input("اسم المؤشر",placeholder="مثال: قوة الشمعة الاستباقية")
        st.caption("أنشئ شروطًا من الحقول الجاهزة. تتحقق جميع الشروط معًا (AND).")
        count=st.number_input("عدد الشروط",1,8,3)
        rules=[]
        for i in range(int(count)):
            a,b,c=st.columns([2,1,2])
            with a: left_label=st.selectbox(f"المتغير {i+1}",list(AVAILABLE_FIELDS.keys()),key=f"left_{i}")
            with b: op_label=st.selectbox(f"المقارنة {i+1}",list(OPS.keys()),key=f"op_{i}")
            with c:
                right_type=st.selectbox(f"نوع القيمة {i+1}",["رقم","حقل آخر"],key=f"rt_{i}")
                if right_type=="رقم":
                    right_value=st.number_input(f"القيمة {i+1}",value=60.0,key=f"rv_{i}")
                else:
                    right_value=AVAILABLE_FIELDS[st.selectbox(f"الحقل المقارن {i+1}",list(AVAILABLE_FIELDS.keys()),key=f"rr_{i}")]
            rules.append({"left":AVAILABLE_FIELDS[left_label],"op":OPS[op_label],"right":right_value})
        submitted=st.form_submit_button("حفظ المؤشر",type="primary")
    if submitted:
        if not name.strip(): st.error("اكتب اسمًا للمؤشر.")
        else:
            saved=[x for x in saved if x.get("name")!=name.strip()]
            saved.append({"name":name.strip(),"rules":rules,"created":datetime.now().isoformat(timespec="seconds")})
            write_json(INDICATORS_FILE,saved); st.success("تم حفظ المؤشر على مساحة ملفات التطبيق.")
    st.markdown("#### المؤشرات المحفوظة")
    if saved:
        for item in saved:
            with st.expander(item["name"]):
                st.json(item["rules"])
                if st.button("حذف المؤشر",key="del_"+item["name"]):
                    saved=[x for x in saved if x.get("name")!=item["name"]]
                    write_json(INDICATORS_FILE,saved); st.rerun()
    else: st.info("لم تحفظ مؤشرات بعد.")
    st.markdown("#### تجربة المؤشر على سهم")
    test_symbol=st.selectbox("السهم للتجربة",STOCKS,key="test_symbol")
    chosen=st.selectbox("المؤشر",["المؤشر الافتراضي"]+[x["name"] for x in saved])
    if st.button("اختبر الآن"):
        d=get_history(test_symbol,"يومي")
        if len(d)>=60:
            d=enrich(d)
            if chosen=="المؤشر الافتراضي": sig=signal_series(d)
            else:
                rule=next(x["rules"] for x in saved if x["name"]==chosen); sig=apply_rules(d,rule)
            st.metric("عدد مرات تحقق الشروط",int(sig.sum()))
            st.dataframe(pd.DataFrame({"التاريخ":d.index,"السعر":d["Close"],"تحقق":sig}).tail(30),use_container_width=True,hide_index=True)
        else: st.warning("البيانات غير كافية.")

elif selected=="المختبر التاريخي":
    st.subheader("المختبر التاريخي — اختبار مبدئي")
    fee=st.number_input("عمولة/انزلاق تقديري لكل جانب %",0.0,2.0,0.2,0.05)
    exit_rsi=st.slider("الخروج عندما RSI أقل من",20,60,45)
    d=get_history(symbol,frame)
    if len(d)>=80:
        d=enrich(d)
        trades,stats=backtest(d,exit_rsi=exit_rsi,fee_pct=fee)
        cols=st.columns(4)
        for col,(k,v) in zip(cols,stats.items()): col.metric(k,str(v))
        if not trades.empty:
            st.dataframe(trades,use_container_width=True,hide_index=True)
            st.download_button("تنزيل سجل الصفقات",trades.to_csv(index=False).encode("utf-8-sig"),"backtest_trades.csv","text/csv")
        else: st.info("لم تنتج الاستراتيجية صفقات في الفترة المتاحة.")
        st.caption("اختبار تعليمي مبسط: يدخل عند تحقق شروط الشمعة السابقة ويخرج عند ضعف RSI أو تقاطع MACD. لا يشمل حدود السيولة أو حدود الأسعار أو الضرائب والعمولات الفعلية.")
    else: st.warning("البيانات التاريخية غير كافية للاختبار.")

elif selected=="المفضلة":
    st.subheader("قائمة المفضلة")
    fav=read_json(FAVORITES_FILE,[])
    add=st.selectbox("اختر سهمًا للإضافة",STOCKS)
    if st.button("إضافة للمفضلة"):
        if add not in fav: fav.append(add); write_json(FAVORITES_FILE,fav)
        st.rerun()
    if fav:
        for sym in fav:
            a,b=st.columns([3,1])
            a.write(sym)
            if b.button("حذف",key="fav_"+sym):
                fav.remove(sym); write_json(FAVORITES_FILE,fav); st.rerun()
    else: st.info("قائمة المفضلة فارغة.")

elif selected=="إدارة المخاطر":
    st.subheader("حاسبة حجم الصفقة")
    capital=st.number_input("رأس المال (جنيه)",min_value=0.0,value=110000.0,step=1000.0)
    risk=st.number_input("نسبة المخاطرة من رأس المال %",min_value=0.1,max_value=10.0,value=1.0,step=0.1)
    entry=st.number_input("سعر الدخول",min_value=0.0,value=10.0,step=0.1)
    stop=st.number_input("وقف الخسارة",min_value=0.0,value=9.5,step=0.1)
    if entry>stop>0:
        qty=int(min(capital*risk/100/(entry-stop),capital/entry))
        st.metric("عدد الأسهم النظري",f"{qty:,}")
        st.metric("قيمة الشراء",f"{qty*entry:,.2f} جنيه")
        st.metric("الخسارة عند الوقف",f"{qty*(entry-stop):,.2f} جنيه")
        st.caption("الحساب لا يشمل العمولات والانزلاق السعري، ويجب مراعاة أحجام الأوامر والسيولة.")
    else: st.warning("يجب أن يكون وقف الخسارة أقل من سعر الدخول.")

st.divider()
st.markdown('<p class="small-note" style="text-align:center">حين تتكلم الشمعة — أداة تحليل ومساعدة على التعلم، وليست توصية استثمارية. جودة النتائج تعتمد على مصدر البيانات وتوافرها.</p>',unsafe_allow_html=True)
