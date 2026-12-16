"""Presentation helpers. Dynamic text is escaped before display."""

from html import escape
import streamlit as st

STEPS = ("Search", "Compare", "Landed cost", "Profit", "Supplier")
ICONS = (
    "M10 4a6 6 0 1 0 .01 12A6 6 0 0 0 10 4m5 11 5 5",
    "M4 8h15l-4-4m5 12H5l4 4",
    "M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M8 4l9 5",
    "M3 18l7-7 4 4 7-9m-7 0h7v7",
    "M12 2l8 4v6q0 6-8 10-8-4-8-10V6zM8 12l3 3 5-6",
)


def icon(i):
    return f'<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="{ICONS[i]}"/></svg>'


CSS = """<style>
:root{--ink:#112f37;--green:#006b5d;--muted:#4e676b;--line:#d6e3e0}
[data-testid="stMain"]{overflow-anchor:none;scroll-behavior:auto!important}
.stApp{background:#f4f7f6;color:var(--ink)}
[data-testid="stHeader"]{background:transparent;height:0}
[data-testid="stToolbar"]{display:none}
.block-container{max-width:996px!important;padding:1.15rem 2.2rem 2rem!important}
[data-testid=stVerticalBlock]{gap: .88rem}
.brand{display:flex;align-items:center;gap:12px;font-weight:780;font-size:28px;letter-spacing:-1.35px;line-height:42px}
.brand small{font-size:13px;font-weight:500;letter-spacing:0;color:var(--muted);border-left:1px solid #cfdbd8;padding-left:15px;margin-left:4px;line-height:20px}
.logo{background:#0a383d;color:#85efd2;display:inline-grid;place-items:center;width:39px;height:39px;border-radius:13px}
.logo svg{width:26px;height:26px}
.track{width:100%;display:grid!important;grid-template-columns:repeat(5,1fr);gap:6px;list-style:none;margin:5px 0 9px!important;padding:0!important}
.track > div{margin:0!important;padding:0 1px 12px!important;font-size:14px;font-weight:550;display:flex;gap:9px;align-items:center;border-bottom:4px solid #dce5e3;color:#597175}
.track > div span{display:grid;place-items:center;width:32px;height:32px;border-radius:50%;background:#e6edea}
.track > div.active,.track > div.done{border-color:#008574;color:var(--green)}
.track .active{font-weight:750}.track > div.active span{background:#006b5d;color:white}.track > div.done span{background:#ccece4}
.intro{display:flex;align-items:center;justify-content:space-between;gap:15px;padding:1px 0 8px}
.kicker{letter-spacing:1.6px;font-size:11px;color:var(--green);font-weight:750}
.intro h1{font-size:clamp(30px,3.1vw,42px);line-height:1.1;letter-spacing:-1.45px;font-weight:720;padding:8px 0;color:var(--ink)}
.sub{color:var(--muted);font-size:15px;line-height:1.5}
.badge{background:#ffedcf;color:#804207;font-size:12px;font-weight:650;border-radius:20px;white-space:nowrap;padding:7px 12px;display:inline-block}
.private{background:#d4eee7;color:#075347}
[data-testid=stVerticalBlockBorderWrapper], [data-testid=stVerticalBlock][class*="st-key-card"]{background:white;border-radius:20px}
[class*="st-key-card"]{background:white;border:1px solid var(--line);border-radius:20px;padding:clamp(15px,2vw,26px);box-shadow:0 4px 14px #102e3005}
[class*="st-key-card"] h3{font-size:20px;color:var(--ink);letter-spacing:-.5px;padding:0 0 2px}
[data-testid=stWidgetLabel] p{color:var(--ink);font-weight:600;font-size:14px}
[data-baseweb=input],[data-baseweb=select]>div,[data-baseweb=textarea]{background:#f9fbfb!important;border-radius:11px!important;border:1px solid #d3e0dd!important}
[data-baseweb=input]:focus-within,[data-baseweb=textarea]:focus-within{outline:2px solid #008674}
[data-testid=stFileUploaderDropzone]{border:1px dashed #8cb9b3;background:#f4faf9;border-radius:13px;padding:15px}
.stButton button,.stDownloadButton button,[data-testid=stPopover] button{border-radius:11px;min-height:42px;font-weight:650}
.stButton button[kind=primary],.stDownloadButton button[kind=primary]{min-height:48px;background:#006b5d;color:#fff;box-shadow:0 3px 7px #006b5d15}
.stButton button[kind=primary]:hover,.stDownloadButton button[kind=primary]:hover{background:#005345}
[data-testid=stMetric]{padding:16px 18px;background:#e5f4f0;border-radius:14px}
[data-testid=stMetricValue]{font-size:clamp(19px,2vw,26px);letter-spacing:-.7px;font-weight:650}
.brief{display:flex;align-items:center;gap:14px;justify-content:space-between;background:#103a40;color:white;border-radius:15px;padding:15px 21px;flex-wrap:wrap;overflow-wrap:anywhere}
.brief b{font-weight:650;font-size:17px}.brief small{display:block;font-size:13px;color:#ccdfdd;margin-top:3px}
.brief strong{color:#95eed4}.brief .item{flex:1;min-width:185px}
.foot{font-size:12px;color:#536e71;padding:8px 1px 0}
[data-testid=stExpander]{background:white;border-radius:12px}
@media(max-width:700px){
.block-container{padding:1rem 1rem 1.5rem!important}
.track > div{flex-direction:column;font-size:11px;line-height:1.1;text-align:center;padding-bottom:9px!important;gap:6px}
.track{gap:3px}.brand small,.poster{display:none}.intro{align-items:flex-start;flex-direction:column-reverse;gap:8px}.brand{font-size:23px}
.st-key-top [data-testid=stHorizontalBlock],.st-key-nav [data-testid=stHorizontalBlock]{flex-wrap:nowrap}
.st-key-top [data-testid=stColumn],.st-key-nav [data-testid=stColumn]{width:auto!important;min-width:0!important;flex:1!important}
.st-key-nav [data-testid=stColumn]:last-child{flex:2!important}
}

.stApp{background:radial-gradient(ellipse at top left,#e5f3f0,transparent 57%),#f3f6f8}
.track{background:white;padding:5px!important;border:1px solid #dfebe9;border-radius:16px;gap:3px;margin:0!important}
.track > div{padding:9px 3px!important;border:0;border-radius:11px;justify-content:center;font-size:14px;color:#536871}
.track > div.active{background:#0b4344;color:#fff}
.track > div span{width:24px;height:24px;font-size:12px;font-weight:700;background:#edf2f4}
.track > div.active span{background:#a3f3d6;color:#123d3f}
.banner{position:relative;background:radial-gradient(ellipse at 85% 100%,#146562,transparent 60%),linear-gradient(115deg,#082b34,#103e42);border-radius:20px;overflow:hidden;isolation:isolate;color:white;padding:24px 30px}
.banner h1{color:white;font-size:clamp(29px,3.3vw,42px);font-weight:720;letter-spacing:-1.4px;padding:6px 0 0;line-height:1.18}
.banner .kicker{color:#95ecd6;font-size:11px}
.banner svg{position:absolute;right:20px;top:-8%;height:116%;z-index:-1}
.banner .route{right:0;top:0;height:100%;width:51%}
.ribbon{display:flex;align-items:center;gap:18px}
.ribbon .badge{padding:4px 10px;font-size:12px;letter-spacing:0}
.brief{color:#10383c;background:#e2f0ed;border:1px solid #cfe4df;padding:10px 18px}
.brief b{font-size:15px}.brief small{color:#426163}.brief strong{color:#07594d}
[data-testid=stVerticalBlock]{gap: .76rem}
[class*="st-key-card"]{border-color:#dce7e6;padding:clamp(16px,2vw,24px);box-shadow:0 7px 22px #153c4206}
.stRadio [role=radiogroup]{display:flex;gap:5px;padding:4px;border-radius:12px;background:#eef3f3}
.stRadio [role=radiogroup] label{flex:1;margin:0!important;justify-content:center;border-radius:9px;padding:7px 3px;color:#466168;cursor:pointer}
.stRadio [role=radiogroup] label>div:first-child{position:absolute;opacity:0}
.stRadio [role=radiogroup] label p{font-size:14px;font-weight:600}
.stRadio [role=radiogroup] label:has(input:checked){background:#fff;color:#006554;box-shadow:0 1px 4px #11363921}
.stRadio label:focus-within{outline:2px solid #1e9884}
.stButton button[kind=primary],.stDownloadButton button[kind=primary]{background:#007261;border:0}
.stButton button[kind=primary] p,.stDownloadButton button[kind=primary] p{font-size:17px;font-weight:650}
[data-testid=stFileUploaderDropzone]{padding:12px}
[data-testid=stFileUploaderDropzoneInstructions] small{display:none}
.st-key-cardSearch [data-baseweb=input] input{font-size:16px;min-height:45px}
.st-key-cardSearch [data-testid=stFileUploaderDropzone]{min-height:81px}
.ticket{overflow-wrap:anywhere;font-size:15px;font-weight:650;color:#1c4144}
.ticket strong{display:block;font-size:26px;letter-spacing:-1px;margin:7px 0 4px}
.ticket small{color:#547173;font-size:13px;display:block;font-weight:500}
.ticket section{margin-top:12px;display:flex;justify-content:space-between;border-top:1px dashed #cedcda;padding-top:12px;gap:6px}
[class*="st-key-cardPick"]{background:#effbf6!important;border:2px solid #007261}
.st-key-cardTrust [data-testid=stCheckbox] {padding:5px 0}
.st-key-cardTrust [data-testid=stCheckbox] p{font-weight:500}
[data-testid=stMetricValue] div{white-space:normal;overflow-wrap:anywhere}
@media(max-width:700px){
.track > div{font-size:11px;gap:5px;padding:7px 0!important}
.banner{padding:17px 14px;border-radius:15px}
.banner h1{font-size:24px;letter-spacing:-.85px}
.banner svg{right:-14px;height:95%;top:3%}
.banner .route{display:none}
.ribbon{gap:7px}.ribbon .badge{font-size:10px;padding:3px 7px}
.banner .kicker{font-size:10px}
.stRadio [role=radiogroup] label p{font-size:12px}
.brief{gap:7px}
.st-key-cardSearch [data-testid=stHorizontalBlock]{flex-wrap:nowrap;gap:10px}
.st-key-cardSearch [data-testid=stColumn]{min-width:0!important}
.st-key-cardSearch [data-testid=stNumberInput] button{width:28px}
}
@media(max-width:366px){.banner svg{display:none}.track > div{font-size:10px}}
.track{margin:8px 0 13px!important}.banner{margin-bottom:15px}.brief{margin-bottom:15px}.ticket{margin-bottom:14px}.stRadio [role=radiogroup]{width:100%!important}.stRadio label p{white-space:nowrap}.stRadio{width:100%!important}
[class*="st-key-card"] h3{margin-bottom:8px}
@media(max-width:700px){.track{margin:6px 0 11px!important}.banner,.brief{margin-bottom:11px}.stRadio label p{white-space:normal}}
</style>"""


def html(x):
    st.markdown(x, unsafe_allow_html=True)


def brand():
    html(f'<div class="brand"><span class="logo">{icon(2)}</span>Landed</div>')


ART = """<svg viewBox="0 0 280 188" aria-hidden="true">
<defs><pattern id="grid" width="19" height="19" patternUnits="userSpaceOnUse"><circle cx="4" cy="4" r="1" fill="#90e7cd" opacity=".27"/></pattern>
<linearGradient id="mint" x2=".6" y2="1"><stop stop-color="#c6ffee"/><stop offset="1" stop-color="#83dfc7"/></linearGradient></defs>
<rect width="280" height="188" fill="url(#grid)"/>
<path d="M25 131l105-49 128 46-108 51z" fill="#062e33" opacity=".65"/>
<path d="M69 56l70-31 73 31-71 34z" fill="#e1fff2"/>
<path d="M69 56l72 34v73l-72-36z" fill="url(#mint)"/>
<path d="M141 90l71-34v71l-71 36z" fill="#46b8a4"/>
<path d="M95 44l17-7 73 32-17 8z" fill="#ffbe70"/><path d="M168 77l17-8v29l-9-2-8 9z" fill="#eb9650"/>
<path d="M83 98l33 16v21l-33-16z" fill="#fff"/><path d="M88 106l22 10m-22-5 15 7" stroke="#15515a" stroke-width="2"/>
<path d="M54 60V33h26m120 0h26v27M54 117v27h26m120 0h26v-27" stroke="#85ddc7" stroke-width="2" fill="none" stroke-linecap="round"/>
<circle cx="218" cy="124" r="20" fill="#ffcb8c"/><path d="M209 124l6 6 11-12" stroke="#123a40" fill="none" stroke-width="3.5" stroke-linecap="round"/></svg>"""


def heading(step, demo, online=False):
    nodes = []
    for i, name in enumerate(STEPS, 1):
        state = "active" if step == i else ("done" if i < step else "later")
        mark = "✓" if step > i else i
        aria = 'aria-current="step"' if i == step else ""
        nodes.append(
            f'<div role="listitem" class="{state}" {aria}><span>{mark}</span>{name}</div>'
        )
    html(
        '<div role="list" class="track" aria-label="Sourcing progress">'
        + "".join(nodes)
        + "</div>"
    )
    title = [
        "Find a product",
        "Compare offers",
        "Landed cost",
        "Profit per unit",
        "Check & request",
    ][step - 1]
    badge = (
        '<span class="badge">Sample data</span>'
        if demo
        else '<span class="badge private">Your CSV</span>'
    )
    if online:
        badge = '<span class="badge private">Online · USD</span>'
    html(
        f"""<div class="banner"><div class="ribbon"><div class="kicker">STEP {step} OF 5</div>{badge}</div><h1>{title}</h1><svg class="route" viewBox="0 0 460 130" fill="none" aria-hidden="true"><path d="M0 111C78 95 190 15 138 18S88 126 310 60" stroke="#84d6c0" stroke-dasharray="4 6" opacity=".7"/><circle cx="43" cy="98" r="5" fill="#ffbf71"/></svg>{ART}</div>"""
    )


def offer_card(row):
    price = row["Unit USD"]
    if "." not in price:
        price += ".00"
    elif len(price.split(".")[1]) == 1:
        price += "0"
    pack = (
        f"<small>Case USD {row['Case USD']} · {row['Units / case']} units / case</small>"
        if row.get("Case USD", "—") != "—"
        else ""
    )
    name = escape(str(row["Supplier"]))
    code = escape(str(row["Offer"]))
    html(
        f"""<div class="ticket">{name}<small>{code} · {escape(row["Origin"])}</small><strong>${price} / unit</strong>{pack}<small>MOQ {row["MOQ"]} · Order {row["Order"]}</small><section>Goods <b>${row["Goods USD"]}</b></section></div>"""
    )


def brief(o, n, goods, place):
    html(
        f"""<div class="brief"><div class="item"><b>{escape(o["product"])}</b><small>{escape(o["specification"])}</small></div><div><b>{escape(o["supplier"])}</b><small>{escape(o["origin"])} → {escape(place)}</small></div><div><strong>USD {goods:,.2f}</strong><small>{n:,} units · Goods only</small></div></div>"""
    )
