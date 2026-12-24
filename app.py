import json
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf

st.set_page_config(page_title="حين تتكلم الشمعة", layout="centered")
st.markdown("""<style>
.stApp{direction:rtl;background:#020817;color:#fff}
.block-container{padding:3rem .7rem 2rem}
.card{border:1px solid #1668d8;border-radius:12px;background:#06142e;padding:10px 14px;margin:6px 0;
display:flex;justify-content:space-between;box-shadow:0 0 10px #1668d866;font-size:1.05rem}
h2{color:#ffd21f!important;text-align:center}
</style>""", unsafe_allow_html=True)

STOCKS = ["COMI", "FWRY", "EAST", "ETEL", "TMGH", "HRHO", "ESRS", "AMOC", "ABUK", "SWDY"]
FRAMES = {"شهري": ("1mo", "max", None), "أسبوعي": ("1wk", "max", None), "يومي": ("1d", "5y", None),
          "4 ساعات": ("1h", "1y", "4h"), "ساعة": ("1h", "1y", None)}

@st.cache_data(ttl=300, show_spinner=False)
def load(code, frame):
    interval, period, rule = FRAMES[frame]
    try:
        df = yf.Ticker(code + ".CA").history(period=period, interval=interval)
    except Exception:
        return pd.DataFrame()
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
    ema = lambda s, n: s.ewm(span=n, adjust=False).mean()
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["rsi"] = 100 * up / (up + down)
    df["macd"] = ema(c, 12) - ema(c, 26)
    df["signal"] = ema(df["macd"], 9)
    df["ok"] = ((df["rsi"] > rsi_min) & (df["macd"] > 0) & (df["macd"] > df["signal"])
                & (ema(c, 5) > ema(c, 10)))
    df.iloc[:26, df.columns.get_loc("ok")] = False
    return df

def reading(df):
    """درجة من 100 من RSI وMACD والمتوسطات. ترجع None لو البيانات قليلة."""
    if len(df) < 60:
        return None
    c = df["Close"]
    last = df.iloc[-1]
    e9, e21, e50 = (c.ewm(span=n, adjust=False).mean().iloc[-1] for n in (9, 21, 50))
    macd = 50 * (last["macd"] > 0) + 50 * (last["macd"] > last["signal"])
    trend = 100 * (int(c.iloc[-1] > e9) + int(e9 > e21) + int(e21 > e50)) / 3
    score = round(float(last["rsi"] * .35 + macd * .35 + trend * .3))
    if score >= 58:
        return score, "صاعد", "#00ff85"
    if score <= 42:
        return score, "هابط", "#ff3347"
    return score, "جانبي", "#ffd900"

def chart(df):
    candles, volume, lines = [], [], {"rsi": [], "macd": [], "signal": []}
    for t, r in df.tail(200).iterrows():
        time = int(t.timestamp())
        bar = {"time": time, "open": float(r["Open"]), "high": float(r["High"]),
               "low": float(r["Low"]), "close": float(r["Close"])}
        if r["ok"]:
            bar.update(color="#00e5ff", wickColor="#00e5ff")
        candles.append(bar)
        volume.append({"time": time, "value": float(r["Volume"]),
                       "color": "#26a69a66" if r["Close"] >= r["Open"] else "#ef535066"})
        for k in lines:
            if pd.notna(r[k]):
                lines[k].append({"time": time, "value": float(r[k])})
    data = json.dumps({"c": candles, "v": volume, **lines})
    components.html("""<body style="margin:0;background:#020817">
<div id="c" style="height:460px;direction:ltr"></div>
<script src="https://cdn.jsdelivr.net/npm/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js"></script>
<script>
const D=__DATA__,ch=LightweightCharts.createChart(document.getElementById('c'),{autoSize:true,
layout:{background:{color:'#020817'},textColor:'#d1d4dc'},grid:{vertLines:{color:'#14233f'},horzLines:{color:'#14233f'}},
timeScale:{timeVisible:true},handleScroll:{vertTouchDrag:false}});
const s=ch.addCandlestickSeries({upColor:'#26a69a',downColor:'#ef5350',wickUpColor:'#26a69a',wickDownColor:'#ef5350',borderVisible:false});
s.setData(D.c);s.priceScale().applyOptions({scaleMargins:{top:.03,bottom:.4}});
const pane=(id,top,bottom)=>ch.priceScale(id).applyOptions({scaleMargins:{top,bottom}});
ch.addHistogramSeries({priceScaleId:'v',priceLineVisible:false,lastValueVisible:false}).setData(D.v);pane('v',.5,.4);
const line=(id,data,color)=>ch.addLineSeries({priceScaleId:id,color,lineWidth:1,priceLineVisible:false}).setData(data);
line('rsi',D.rsi,'#7e57c2');pane('rsi',.63,.19);
line('macd',D.macd,'#2962ff');line('macd',D.signal,'#ff6d00');pane('macd',.83,0);
ch.timeScale().setVisibleLogicalRange({from:D.c.length-60,to:D.c.length+3});
</script></body>""".replace("__DATA__", data), height=470)

st.markdown("## حين تتكلم الشمعة")
code = st.selectbox("اختار السهم", STOCKS)
frame = st.radio("الفريم", list(FRAMES), index=2, horizontal=True)
rsi_min = 60
with st.expander("الإعدادات والفرز"):
    rsi_min = st.slider("الشمعة السماوي: RSI أكبر من", 40, 80, 60)
    scan = st.button("افرز الأسهم")

df = load(code, frame)
if df.empty:
    st.warning("مفيش بيانات دلوقتي. جرّب بعد شوية.")
else:
    df = indicators(df, rsi_min)
    last = df.iloc[-1]
    st.markdown(f'<div class="card"><span>آخر سعر</span><b dir="ltr">{last["Close"]:.2f}</b></div>',
                unsafe_allow_html=True)
    st.caption(f"آخر شمعة: {df.index[-1]:%Y-%m-%d} — المصدر Yahoo وممكن يتأخر")
    chart(df)

st.markdown("### اتجاه الفريمات")
for name in FRAMES:
    data = load(code, name)
    res = reading(indicators(data, rsi_min)) if not data.empty else None
    text, color = (f"{res[1]} — {res[0]}%", res[2]) if res else ("لا توجد بيانات كافية", "#8c96a8")
    st.markdown(f'<div class="card"><span>{name}</span><b style="color:{color}">{text}</b></div>',
                unsafe_allow_html=True)
st.caption("قراءة آلية من RSI وMACD والمتوسطات، وليست توصية.")

if scan:
    st.markdown("### نتيجة الفرز")
    st.caption("الشرط: الشهري والأسبوعي واليومي متحققين، و4 ساعات لسه")
    found, missing = [], []
    for s in STOCKS:
        frames = [load(s, f) for f in ["شهري", "أسبوعي", "يومي", "4 ساعات"]]
        if any(len(x) < 27 for x in frames):
            missing.append(s)
            continue
        ok = [bool(indicators(x, rsi_min)["ok"].iloc[-1]) for x in frames]
        if all(ok[:3]) and not ok[3]:
            found.append(s)
    st.success("، ".join(found) if found else "مفيش سهم محقق الشرط في اللي اتفحص")
    if missing:
        st.warning("بياناتها ناقصة وما اتفحصتش: " + "، ".join(missing))
