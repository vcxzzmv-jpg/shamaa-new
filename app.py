import json
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf

st.set_page_config(page_title="حين تتكلم الشمعة", layout="centered")
st.markdown("""<style>
.stApp{direction:rtl;background:#020817;color:#fff}
.block-container{padding:3rem .7rem 2rem}
.card{gap:10px;border:1px solid #b8860b;border-radius:12px;background:#06142e;padding:10px 14px;margin:6px 0;
display:flex;justify-content:space-between;box-shadow:0 0 8px #b8860b55;font-size:1.05rem}
h2,h3{color:#ffd21f!important;text-align:center}
div[role=radiogroup]{gap:6px;justify-content:center}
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

def card(title, value, color="#fff"):
    st.markdown(f'<div class="card"><span>{title}</span><b style="color:{color}">{value}</b></div>',
                unsafe_allow_html=True)

UP, DOWN, SIDE = "#00ff85", "#ff3347", "#ffd900"

def adx(df, n=14):
    h, l, c = df["High"], df["Low"], df["Close"]
    up, down = h.diff(), -l.diff()
    plus = up.where((up > down) & (up > 0), 0.0)
    minus = down.where((down > up) & (down > 0), 0.0)
    smooth = lambda x: x.ewm(alpha=1/n, adjust=False).mean()
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    pdi, mdi = 100 * smooth(plus) / smooth(tr), 100 * smooth(minus) / smooth(tr)
    return float(smooth(100 * (pdi - mdi).abs() / (pdi + mdi)).iloc[-1])

def analysis(df):
    c, last = df["Close"], df.iloc[-1]
    e20 = c.ewm(span=20, adjust=False).mean().iloc[-1]
    e50 = c.ewm(span=50, adjust=False).mean().iloc[-1]
    st.markdown("### ١. مين الغالب؟")
    if c.iloc[-1] > e20 > e50:
        card("المتوسطات", "المشترين", UP)
    elif c.iloc[-1] < e20 < e50:
        card("المتوسطات", "البايعين", DOWN)
    else:
        card("المتوسطات", "مفيش غالب واضح", SIDE)
    st.markdown("### ٢. قد إيه غالب؟")
    a = adx(df)
    card("قوة الاتجاه ADX", f"{'قوي' if a >= 25 else 'ضعيف'} ({a:.0f})", UP if a >= 25 else SIDE)
    above = last["macd"] > last["signal"]
    card("MACD", "فوق الإشارة" if above else "تحت الإشارة", UP if above else DOWN)
    st.markdown("### ٣. هل الغلبة بتتغير؟")
    delta = last["rsi"] - df["rsi"].iloc[-6]
    card("RSI", f"{last['rsi']:.0f} — {'بيزيد' if delta > 0 else 'بيقل'}", UP if delta > 0 else DOWN)
    vol = df["Volume"].iloc[-21:-1].mean()
    ratio = last["Volume"] / vol if vol else 0
    card("الحجم", f"{ratio:.1f} من متوسط 20 شمعة", UP if ratio >= 1 else SIDE)
    body = (df["Close"] - df["Open"]).abs()
    small = body.iloc[-5:].mean() < 0.7 * body.iloc[-15:-5].mean()
    card("حجم الشموع", "بتصغر (الزخم بيضعف)" if small else "مفيش ضعف واضح", SIDE if small else "#fff")
    st.markdown("### مستويات مهمة")
    recent = df.iloc[-21:-1]
    atr = (df["High"] - df["Low"]).iloc[-14:].mean()
    card("المقاومة (أعلى 20 شمعة)", f"{recent['High'].max():.2f}", DOWN)
    card("الدعم (أقل 20 شمعة)", f"{recent['Low'].min():.2f}", UP)
    card("وقف مقترح للحساب", f"{last['Close'] - 1.5 * atr:.2f}", SIDE)

st.markdown("## حين تتكلم الشمعة")
try:
    STOCKS = sorted(set(fetch_all()) | set(DEFAULT))
except Exception:
    STOCKS = sorted(DEFAULT)
APPS = [("السوق", "📊", "#1e88e5", "#0d47a1"), ("الشارت", "📈", "#263238", "#000000"),
        ("التحليل", "🧠", "#8e24aa", "#4a148c"), ("الفرز", "🔎", "#fb8c00", "#e65100"),
        ("الأدوات", "🧮", "#43a047", "#1b5e20")]

def go(name):
    st.session_state.page = name

page = st.session_state.get("page", "الرئيسية")
css = """.stApp{background:linear-gradient(160deg,#35588c,#2b2670 45%,#7a3b52 80%,#2b2b55)!important}
.st-key-grid{direction:rtl;justify-content:flex-start;gap:14px!important;padding-top:30px}
.st-key-grid button{width:78px;height:86px;border:0;border-radius:26px;color:#fff;box-shadow:0 4px 10px #0006}
.st-key-grid button p{font-size:.8rem;line-height:1.5;text-align:center}
.st-key-grid button p::first-line{font-size:1.9rem}"""
for i, (_, _, c1, c2) in enumerate(APPS):
    css += f".st-key-app{i} button{{background:linear-gradient(145deg,{c1},{c2})!important}}"
st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

if page == "الرئيسية":
    with st.container(key="grid", horizontal=True):
        for i, (name, icon, _, _) in enumerate(APPS):
            st.button(f"{icon}  \n{name}", key=f"app{i}", on_click=go, args=(name,))
    st.stop()

st.button("‹ الرئيسية", key="back", on_click=go, args=("الرئيسية",))

if page in ("الشارت", "التحليل"):
    code = st.selectbox("السهم", STOCKS, index=STOCKS.index("COMI"), key="code")

if page == "السوق":
    st.markdown("### أعلى 10 أسهم في آخر جلسة")
    rows = []
    with st.spinner("بحمّل السوق..."):
        for i in range(0, len(STOCKS), 40):
            group = STOCKS[i:i + 40]
            try:
                data = batch(tuple(group))
            except Exception:
                continue
            for name in group:
                try:
                    d = data[name + ".CA"].dropna(subset=["Close"])
                    change = (d["Close"].iloc[-1] / d["Close"].iloc[-2] - 1) * 100
                    rows.append((name, float(d["Close"].iloc[-1]), float(change), d.index[-1]))
                except Exception:
                    pass
    if not rows:
        st.warning("مفيش بيانات دلوقتي. جرّب بعد شوية.")
    else:
        latest = max(r[3] for r in rows)
        rows = [r for r in rows if r[3] == latest]
        st.caption(f"جلسة {latest:%d-%m-%Y} — {len(rows)} سهم متاح من Yahoo")
        for n, (name, price, change, _) in enumerate(sorted(rows, key=lambda r: -r[2])[:10], 1):
            card(f"{n}. {name}", f'<span dir="ltr">{price:.2f} &nbsp; {change:+.2f}%</span>',
                 UP if change > 0 else DOWN)
        st.markdown("### ملخص الأسهم المتاحة")
        card("صاعدة", sum(r[2] > 0 for r in rows), UP)
        card("هابطة", sum(r[2] < 0 for r in rows), DOWN)
        card("ثابتة", sum(r[2] == 0 for r in rows), SIDE)

elif page == "الشارت":
    pro(code)

elif page == "التحليل":
    frame = st.radio("الفريم", list(FRAMES), index=2, horizontal=True)
    df = load(code, frame)
    if len(df) < 60:
        st.warning("البيانات مش كفاية للتحليل على الفريم ده.")
    else:
        df = indicators(df, 60)
        card("آخر سعر", f"{df['Close'].iloc[-1]:.2f}")
        st.caption(f"آخر شمعة: {df.index[-1]:%d-%m-%Y}")
        st.markdown("### اتجاه الفريمات")
        for name in FRAMES:
            data = load(code, name)
            res = reading(indicators(data, 60)) if len(data) >= 60 else None
            card(name, f"{res[1]} — {res[0]}%" if res else "لا توجد بيانات كافية",
                 res[2] if res else "#8c96a8")
        analysis(df)
        st.caption("قراءة آلية وليست توصية.")

elif page == "الفرز":
    rsi_min = st.slider("RSI أكبر من", 40, 80, 60)
    st.caption("الشرط: الشهري والأسبوعي متحققين، واليومي لسه")
    if st.button("افرز الأسهم"):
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

else:
    st.markdown("### حاسبة المخاطر")
    capital = st.number_input("رأس المال (جنيه)", 0.0, value=10000.0, step=1000.0)
    risk = st.number_input("أقصى خسارة في الصفقة %", 0.1, 10.0, 1.0, 0.5)
    entry = st.number_input("سعر الدخول", 0.0, value=10.0)
    stop = st.number_input("وقف الخسارة", 0.0, value=9.5)
    if entry > stop > 0:
        qty = int(min(capital * risk / 100 / (entry - stop), capital / entry))
        card("عدد الأسهم", qty, "#ffd21f")
        card("قيمة الشراء", f"{qty * entry:,.2f}")
        card("الخسارة لو ضرب الوقف", f"{qty * (entry - stop):,.2f}", DOWN)
        st.caption("من غير العمولات والانزلاق السعري.")
    else:
        st.warning("وقف الخسارة لازم يكون أقل من سعر الدخول.")
