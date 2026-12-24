import json
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf

st.set_page_config(page_title="حين تتكلم الشمعة", layout="wide")
st.markdown("<style>.stApp{direction:rtl}</style>", unsafe_allow_html=True)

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

def chart(df):
    candles, volume, lines = [], [], {"rsi": [], "macd": [], "signal": []}
    for t, r in df.tail(600).iterrows():
        time = int(t.timestamp())
        up = r["Close"] >= r["Open"]
        bar = {"time": time, "open": r["Open"], "high": r["High"], "low": r["Low"], "close": r["Close"]}
        if r["ok"]:
            bar.update(color="#00e5ff", wickColor="#00e5ff")
        candles.append(bar)
        volume.append({"time": time, "value": r["Volume"], "color": "#26a69a66" if up else "#ef535066"})
        for k in lines:
            if pd.notna(r[k]):
                lines[k].append({"time": time, "value": r[k]})
    data = json.dumps({"c": candles, "v": volume, **lines})
    components.html("""<div id="i" style="direction:ltr;color:#d1d4dc;background:#131722;font:13px sans-serif;padding:6px"></div>
<div id="c" style="height:580px;direction:ltr"></div>
<script src="https://cdn.jsdelivr.net/npm/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js"></script>
<script>
const D=__DATA__,ch=LightweightCharts.createChart(document.getElementById('c'),{autoSize:true,
layout:{background:{color:'#131722'},textColor:'#d1d4dc'},grid:{vertLines:{color:'#2a2e39'},horzLines:{color:'#2a2e39'}},
crosshair:{mode:0},timeScale:{timeVisible:true},handleScroll:{vertTouchDrag:false}});
const s=ch.addCandlestickSeries({upColor:'#26a69a',downColor:'#ef5350',wickUpColor:'#26a69a',wickDownColor:'#ef5350',borderVisible:false});
s.setData(D.c);s.priceScale().applyOptions({scaleMargins:{top:.04,bottom:.4}});
const pane=(id,top,bottom)=>ch.priceScale(id).applyOptions({scaleMargins:{top,bottom}});
ch.addHistogramSeries({priceScaleId:'v',priceLineVisible:false,lastValueVisible:false}).setData(D.v);pane('v',.5,.4);
const line=(id,data,color)=>ch.addLineSeries({priceScaleId:id,color,lineWidth:1,priceLineVisible:false}).setData(data);
line('rsi',D.rsi,'#7e57c2');pane('rsi',.63,.19);
line('macd',D.macd,'#2962ff');line('macd',D.signal,'#ff6d00');pane('macd',.83,0);
const info=b=>document.getElementById('i').textContent=`O ${b.open.toFixed(2)}  H ${b.high.toFixed(2)}  L ${b.low.toFixed(2)}  C ${b.close.toFixed(2)}`;
info(D.c[D.c.length-1]);ch.subscribeCrosshairMove(e=>info(e.seriesData.get(s)||D.c[D.c.length-1]));
ch.timeScale().setVisibleLogicalRange({from:D.c.length-70,to:D.c.length+4});
</script>""".replace("__DATA__", data), height=630)

st.title("حين تتكلم الشمعة")
code = st.text_input("رمز السهم", "COMI").strip().upper()
frame = st.selectbox("الفريم", list(FRAMES))
rsi_min = st.slider("RSI أكبر من", 40, 80, 60)

tab1, tab2 = st.tabs(["الشارت", "الفرز"])
with tab1:
    df = load(code + ".CA", frame)
    if df.empty:
        st.warning("مفيش بيانات للرمز ده. راجع الرمز أو جرّب بعد شوية.")
    else:
        st.caption(f"آخر شمعة: {df.index[-1]:%Y-%m-%d %H:%M} (ممكن تكون متأخرة)")
        chart(indicators(df, rsi_min))
with tab2:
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
