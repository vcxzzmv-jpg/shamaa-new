import json
from pathlib import Path
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf

st.set_page_config(page_title="حين تتكلم الشمعة", layout="wide")
st.markdown("<style>.stApp{direction:rtl}</style>", unsafe_allow_html=True)
st.markdown("<style>.block-container{padding:2.5rem .3rem 1rem}</style>", unsafe_allow_html=True)

FRAMES = {"يومي": ("1d", "5y", None), "أسبوعي": ("1wk", "max", None), "شهري": ("1mo", "max", None),
          "4 ساعات": ("1h", "1y", "4h"), "ساعة": ("1h", "1y", None), "30 دقيقة": ("30m", "60d", None),
          "15 دقيقة": ("15m", "60d", None), "5 دقائق": ("5m", "60d", None)}

@st.cache_data(ttl=300, show_spinner=False)
def load(symbol, frame):
    interval, period, rule = FRAMES[frame]
    df = yf.Ticker(symbol).history(period=period, interval=interval)
    if df.empty:
        return df
    df.index = df.index.tz_localize(None)
    if rule:
        df = df.resample(rule).agg({"Open": "first", "High": "max", "Low": "min",
                                    "Close": "last", "Volume": "sum"})
    return df.dropna(subset=["Open", "High", "Low", "Close"])

def indicators(df, rsi_min):
    df = df.copy()
    c = df["Close"]
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["rsi"] = 100 * up / (up + down)
    df["macd"] = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    df["signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["ok"] = ((df["rsi"] > rsi_min) & (df["macd"] > 0) & (df["macd"] > df["signal"])
                & (c.ewm(span=5, adjust=False).mean() > c.ewm(span=10, adjust=False).mean()))
    df.iloc[:26, df.columns.get_loc("ok")] = False
    return df

ORDER = ["شهري", "أسبوعي", "يومي", "4 ساعات", "ساعة", "30 دقيقة", "15 دقيقة", "5 دقائق"]
GAPS = [2592000, 604800, 86400, 14400, 3600, 1800, 900, 300]

def design(symbol):
    frames, short = [], []
    daily = load(symbol + ".CA", "يومي")
    for name, gap in zip(ORDER, GAPS):
        df = load(symbol + ".CA", name)
        rows = [{"t": int(t.timestamp()), "o": float(r.Open), "h": float(r.High), "l": float(r.Low),
                 "c": float(r.Close), "v": float(r.Volume)} for t, r in df.tail(120).iterrows()]
        if len(rows) < 120:
            short.append(name)
            first = rows[0] if rows else {"t": int(daily.index[-1].timestamp()), "c": float(daily.Close.iloc[-1])}
            flat = {k: first["c"] for k in "ohlc"}
            count = 120 - len(rows)
            rows = [{**flat, "v": 0, "t": first["t"] - (count - i) * gap} for i in range(count)] + rows
        frames.append(rows)
    if short:
        st.warning("بيانات ناقصة، متعتمدش على قراءتها: " + "، ".join(short))
    page = open(Path(__file__).with_name("chart.html"), encoding="utf-8").read()
    page = page.replace("__REAL__", json.dumps(frames)).replace("__SYM__", json.dumps(symbol))
    components.html(page, height=600)

code = st.text_input("رمز السهم", "COMI").strip().upper()
if not code.isalnum() or load(code + ".CA", "يومي").empty:
    st.warning("مفيش بيانات للرمز ده. راجع الرمز أو جرّب بعد شوية.")
else:
    design(code)

with st.expander("فرز السوق"):
    rsi_min = st.slider("RSI أكبر من", 40, 80, 60)
    st.write("الشرط: الشهري والأسبوعي واليومي متحققين، و4 ساعات لسه")
    codes = st.text_area("رموز الأسهم", "COMI,FWRY,EAST,ETEL,TMGH,HRHO,ESRS,AMOC,ABUK,SWDY")
    if st.button("ابدأ الفرز"):
        found, missing = [], []
        for s in [x.strip().upper() for x in codes.split(",") if x.strip()]:
            try:
                res = {}
                for f in ["شهري", "أسبوعي", "يومي", "4 ساعات"]:
                    res[f] = bool(indicators(load(s + ".CA", f), rsi_min)["ok"].iloc[-1])
                if res["شهري"] and res["أسبوعي"] and res["يومي"] and not res["4 ساعات"]:
                    found.append(s)
            except Exception:
                missing.append(s)
        st.success("، ".join(found) if found else "مفيش سهم محقق الشرط دلوقتي")
        if missing:
            st.warning("تعذر تحميل: " + "، ".join(missing))
