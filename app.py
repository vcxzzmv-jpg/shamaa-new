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

DEFAULT = ["COMI", "FWRY", "EAST", "ETEL", "TMGH", "HRHO", "ESRS", "AMOC", "ABUK", "SWDY"]
FRAMES = {"شهري": ("1mo", "max"), "أسبوعي": ("1wk", "max"), "يومي": ("1d", "5y")}

@st.cache_data(ttl=86400, show_spinner=False)
def fetch_all():
    """كل رموز البورصة المصرية المتاحة على Yahoo."""
    query = yf.EquityQuery("eq", ["region", "eg"])
    found, offset = set(), 0
    while offset < 1000:
        quotes = yf.screen(query, offset=offset, size=250).get("quotes", [])
        found.update(q["symbol"][:-3] for q in quotes if q.get("symbol", "").endswith(".CA"))
        if len(quotes) < 250:
            break
        offset += 250
    if not found:
        raise ValueError("empty list")
    return sorted(found)

@st.cache_data(ttl=900, show_spinner=False)
def batch(codes):
    return yf.download([c + ".CA" for c in codes], period="10y", interval="1d", group_by="ticker",
                       auto_adjust=True, threads=True, progress=False)

@st.cache_data(ttl=300, show_spinner=False)
def load(code, frame):
    interval, period = FRAMES[frame]
    try:
        df = yf.Ticker(code + ".CA").history(period=period, interval=interval)
    except Exception:
        return pd.DataFrame()
    if df.empty:
        return df
    df.index = df.index.tz_localize(None)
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

PRO = r"""<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;background:#131722;color:#d1d4dc;font:13px sans-serif;direction:rtl;height:640px;position:relative;overflow:hidden}
#bar{display:flex;gap:2px;padding:5px;border-bottom:1px solid #2a2e39;overflow-x:auto;white-space:nowrap}
button{font:inherit;background:none;border:0;color:#d1d4dc;padding:8px 10px;border-radius:6px}button.on{background:#2962ff;color:#fff}
#c{height:598px;direction:ltr}#lg{position:absolute;top:50px;left:6px;z-index:3;direction:ltr}
#lg div{background:#131722cc;margin-bottom:2px;border-radius:4px;padding-left:6px}#lg button{padding:2px 7px}
#p{position:absolute;inset:42px 0 0;z-index:5;background:#1e222d;overflow:auto;padding:8px 14px}
label{display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #2a2e39}
input[type=number],select{width:80px;font:inherit}input[type=checkbox]{width:22px;height:22px}</style>
<div id="bar"></div><div id="lg"></div><div id="c"></div><div id="p" hidden></div>
<script src="https://cdn.jsdelivr.net/npm/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js"></script>
<script>
const D=__DATA__,SYM=__SYM__,$=id=>document.getElementById(id);
const DEF={vol:true,ema1:false,p1:9,c1:'#00ff85',ema2:false,p2:21,c2:'#ffd900',ema3:false,p3:50,c3:'#d84bff',bb:false,bbp:20,bbk:2,rsi:true,rp:14,rc:'#7e57c2',macd:true,mf:12,ms:26,mg:9,mc:'#2962ff',sc:'#ff6d00',st:false,sp:14,cyan:true,cl:'#00e5ff',min:60,up:'#26a69a',down:'#ef5350',w:1,tf:'يومي'};
let C={...DEF},ch;try{Object.assign(C,JSON.parse(localStorage.getItem('pro')||'{}'))}catch(e){}
const save=()=>{try{localStorage.setItem('pro',JSON.stringify(C))}catch(e){}};
const NAMES={vol:'الحجم',ema1:'متوسط 1',ema2:'متوسط 2',ema3:'متوسط 3',bb:'بولينجر',rsi:'RSI',macd:'MACD',st:'ستوكاستك',cyan:'الشمعة المتوافقة'};
const SET={p1:'مدة متوسط 1',c1:'لون متوسط 1',p2:'مدة متوسط 2',c2:'لون متوسط 2',p3:'مدة متوسط 3',c3:'لون متوسط 3',bbp:'مدة بولينجر',bbk:'انحراف بولينجر',rp:'مدة RSI',rc:'لون RSI',mf:'MACD السريع',ms:'MACD البطيء',mg:'خط الإشارة',mc:'لون MACD',sc:'لون الإشارة',sp:'مدة ستوكاستك',min:'المتوافقة: RSI أكبر من',cl:'لون المتوافقة',up:'لون الصاعد',down:'لون الهابط',w:'سمك الخطوط'};
const ema=(a,n)=>{let e=a[0];return a.map(x=>e+=(x-e)*2/(n+1))};
const num=k=>Math.max(1,Math.min(400,+C[k]||DEF[k]));
function rsi(c,n){let g=0,l=0;return c.map((x,i)=>{if(!i)return 50;const d=x-c[i-1],m=Math.min(i,n);g+=(Math.max(d,0)-g)/m;l+=(Math.max(-d,0)-l)/m;return 100*g/(g+l||1)})}
function draw(){const b=D[C.tf]||[];if(ch)ch.remove();ch=null;$('lg').textContent='';if(!b.length){$('c').textContent='لا توجد بيانات';return}$('c').textContent='';
const c=b.map(k=>k.close),r=rsi(c,num('rp')),f=ema(c,num('mf')),sl=ema(c,num('ms')),m=f.map((x,i)=>x-sl[i]),g=ema(m,num('mg')),e5=ema(c,5),e10=ema(c,10);
ch=LightweightCharts.createChart($('c'),{autoSize:true,layout:{background:{color:'#131722'},textColor:'#d1d4dc'},grid:{vertLines:{color:'#2a2e39'},horzLines:{color:'#2a2e39'}},crosshair:{mode:0},timeScale:{rightOffset:6,minBarSpacing:2},handleScroll:{vertTouchDrag:true,horzTouchDrag:true},kineticScroll:{touch:true}});
const s=ch.addCandlestickSeries({upColor:C.up,downColor:C.down,wickUpColor:C.up,wickDownColor:C.down,borderVisible:false});
s.setData(b.map((k,i)=>C.cyan&&i>26&&r[i]>num('min')&&m[i]>0&&m[i]>g[i]&&e5[i]>e10[i]?{...k,color:C.cl,wickColor:C.cl}:k));
const panes=['rsi','macd','st'].filter(k=>C[k]),h=.17,base=panes.length*h;
s.priceScale().applyOptions({scaleMargins:{top:.05,bottom:base+.03}});
const line=(v,color,id='right')=>{const l=ch.addLineSeries({priceScaleId:id,color,lineWidth:+C.w,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});l.setData(v.map((x,i)=>({time:b[i].time,value:x})));return l};
const place=id=>{const n=panes.indexOf(id);ch.priceScale(id).applyOptions({scaleMargins:{top:1-(n+1)*h+.02,bottom:n*h}})};
if(C.vol){const v=ch.addHistogramSeries({priceScaleId:'vol',priceLineVisible:false,lastValueVisible:false});v.setData(b.map(k=>({time:k.time,value:k.vol,color:(k.close>=k.open?C.up:C.down)+'66'})));ch.priceScale('vol').applyOptions({scaleMargins:{top:Math.max(0,.86-base),bottom:base}})}
for(const i of[1,2,3])if(C['ema'+i])line(ema(c,num('p'+i)),C['c'+i]);
if(C.bb){const n=num('bbp'),mid=[],sd=[];c.forEach((_,i)=>{const q=c.slice(Math.max(0,i-n+1),i+1),a=q.reduce((x,y)=>x+y)/q.length;mid.push(a);sd.push(Math.sqrt(q.reduce((x,y)=>x+(y-a)**2,0)/q.length))});for(const k of[-1,0,1])line(mid.map((a,i)=>a+k*num('bbk')*sd[i]),'#7fb2ff')}
if(C.rsi){const l=line(r,C.rc,'rsi');for(const p of[30,70])l.createPriceLine({price:p,color:'#787b86',lineStyle:2,axisLabelVisible:false});place('rsi')}
if(C.macd){line(m,C.mc,'macd');line(g,C.sc,'macd');place('macd')}
if(C.st){const n=num('sp'),k=b.map((x,i)=>{const q=b.slice(Math.max(0,i-n+1),i+1),hi=Math.max(...q.map(y=>y.high)),lo=Math.min(...q.map(y=>y.low));return 100*(x.close-lo)/(hi-lo||1)}),sm=a=>a.map((_,i)=>{const q=a.slice(Math.max(0,i-2),i+1);return q.reduce((x,y)=>x+y)/q.length}),kk=sm(k);line(kk,'#00e5ff','st');line(sm(kk),'#ff9f1a','st');place('st')}
ch.timeScale().setVisibleLogicalRange({from:b.length-70,to:b.length+5});
const head=document.createElement('div');$('lg').append(head);
const info=k=>head.textContent=`${SYM}  O ${k.open.toFixed(2)} H ${k.high.toFixed(2)} L ${k.low.toFixed(2)} C ${k.close.toFixed(2)}`;info(b[b.length-1]);ch.subscribeCrosshairMove(e=>info(e.seriesData.get(s)||b[b.length-1]));
Object.keys(NAMES).filter(k=>C[k]).forEach(k=>{const d=document.createElement('div'),x=document.createElement('button');x.textContent='✕';x.onclick=()=>{C[k]=false;save();draw()};d.append(NAMES[k],x);$('lg').append(d)})}
function panel(list,reset){const p=$('p');p.hidden=false;p.textContent='';const close=document.createElement('button');close.textContent='✓ تم';close.className='on';close.onclick=()=>p.hidden=true;p.append(close);
for(const[k,t]of Object.entries(list)){const l=document.createElement('label'),i=document.createElement('input'),v=DEF[k];i.type=typeof v==='boolean'?'checkbox':typeof v==='number'?'number':'color';i[i.type==='checkbox'?'checked':'value']=C[k];i.onchange=()=>{C[k]=i.type==='checkbox'?i.checked:i.value;save();draw()};l.append(t,i);p.append(l)}
if(reset){const x=document.createElement('button');x.textContent='↺ الإعدادات الأصلية';x.onclick=()=>{C={...DEF,tf:C.tf};save();draw();panel(list,reset)};p.append(x)}}
function bar(){$('bar').textContent='';const add=(t,fn,on)=>{const x=document.createElement('button');x.textContent=t;x.onclick=fn;if(on)x.className='on';$('bar').append(x)};
for(const t of Object.keys(D))add(t,()=>{C.tf=t;save();bar();draw()},t===C.tf);
add('ƒx المؤشرات',()=>panel(NAMES));add('⚙',()=>panel(SET,true));add('تلقائي',()=>draw())}
bar();draw();
</script>"""

def pro(code):
    data = {}
    for name in FRAMES:
        df = load(code, name)
        data[name] = [{"time": int(t.timestamp()), "open": float(r.Open), "high": float(r.High),
                       "low": float(r.Low), "close": float(r.Close), "vol": float(r.Volume)}
                      for t, r in df.tail(500).iterrows()]
    components.html(PRO.replace("__DATA__", json.dumps(data)).replace("__SYM__", json.dumps(code)), height=640)

st.markdown("## حين تتكلم الشمعة")
try:
    STOCKS = sorted(set(fetch_all()) | set(DEFAULT))
    st.caption(f"عدد الأسهم المتاحة: {len(STOCKS)}")
except Exception:
    STOCKS = sorted(DEFAULT)
    st.warning("تعذر تحميل قايمة السوق كلها، وظاهر القايمة المختصرة بس. جرّب بعد شوية.")
code = st.selectbox("اختار السهم (اكتب للبحث)", STOCKS, index=STOCKS.index("COMI"))
if st.toggle("وضع الشارت (زي TradingView)"):
    pro(code)
    st.stop()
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
    st.caption("الشرط: الشهري والأسبوعي متحققين، واليومي لسه")
    found, missing, checked = [], [], 0
    bar = st.progress(0.0, "بفحص السوق...")
    rules = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    for i in range(0, len(STOCKS), 40):
        group = STOCKS[i:i + 40]
        try:
            data = batch(tuple(group))
        except Exception:
            data = pd.DataFrame()
        for name in group:
            try:
                day = data[name + ".CA"].dropna(subset=["Open", "High", "Low", "Close"])
                if day.index.tz is not None:
                    day = day.tz_localize(None)
                frames = [day.resample("MS").agg(rules), day.resample("W-THU").agg(rules), day]
                frames = [f.dropna(subset=["Close"]) for f in frames]
                stale = (pd.Timestamp.now() - day.index[-1]).days > 10
                if stale or any(len(f) < 27 for f in frames):
                    missing.append(name)
                    continue
                ok = [bool(indicators(f, rsi_min)["ok"].iloc[-1]) for f in frames]
                checked += 1
                if ok[0] and ok[1] and not ok[2]:
                    found.append({"السهم": name, "آخر سعر": round(float(day["Close"].iloc[-1]), 2),
                                  "آخر شمعة": day.index[-1].strftime("%d-%m")})
            except Exception:
                missing.append(name)
        bar.progress(min(1.0, (i + 40) / len(STOCKS)), "بفحص السوق...")
    bar.empty()
    st.info(f"اتفحص {checked} سهم من {len(STOCKS)}، والمتحقق فيهم الشرط: {len(found)}")
    if found:
        st.dataframe(pd.DataFrame(found), hide_index=True, width="stretch")
    if missing:
        with st.expander(f"أسهم ما اتفحصتش لنقص البيانات: {len(missing)}"):
            st.write("، ".join(missing))
