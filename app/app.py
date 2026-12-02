"""WISDOM Intelligent Portfolio Manager: interactive app for investment managers (and engineers).

Run from the repo root:   streamlit run app/app.py
Data comes from <repo>/data (built by notebooks 01-03). Without the WISDOM trade ledger the app runs in
"public mode": advisors, engine, backtests and what-ifs work on public data; holdings-based views are hidden.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import fundamentals as F  # noqa: E402
import settings  # noqa: E402
from ipm import advisors as AD  # noqa: E402
from ipm import backtest as B  # noqa: E402
from ipm import config  # noqa: E402
from ipm.engine import decide, evaluate  # noqa: E402

st.set_page_config(page_title="WISDOM Portfolio Manager", page_icon="📈", layout="wide", initial_sidebar_state="expanded")

DATA = settings.DATA
TICKERS = B.TICKERS
NAME = {"AMBER": "Amber", "DBL": "DBL", "WELSPUN": "Welspun", "ZEE": "Zee"}
FULLNAME = {"AMBER": "Amber Enterprises", "DBL": "Dilip Buildcon", "WELSPUN": "Welspun Living", "ZEE": "Zee Entertainment"}
SECTOR = {"AMBER": "Electronics manufacturing", "DBL": "Infrastructure construction", "WELSPUN": "Home textiles", "ZEE": "Media & broadcasting"}
NAVY, INK, GREY = "#1f3a5f", "#111827", "#9ca3af"
ACTIONS = ["NONE", "BUY", "ADD", "HOLD", "TRIM", "EXIT"]
BADGE = {"BUY": ("#e7f5ee", "#166534"), "ADD": ("#e8f0fb", "#1e40af"), "HOLD": ("#f1f5f9", "#334155"),
         "TRIM": ("#fdf3e3", "#92400e"), "EXIT": ("#fdecec", "#991b1b"), "NONE": ("#f8fafc", "#64748b")}
HEAT = ["#f1f5f9", "#166534", "#3b82f6", "#cbd5e1", "#d97706", "#b91c1c"]
RESEARCH_DATE = pd.Timestamp("2026-05-20")
BASE_EXIT_PE = config.T.exit_pe

# ------------------------------------------------------------------ style
st.markdown("""<style>
html, body, [class*="css"], .stMarkdown, button, input, textarea {font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif !important;}
.block-container {padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1320px;}
h1, h2, h3 {letter-spacing: -0.015em;}
.hero {background: linear-gradient(120deg, #0f223d 0%, #1f3a5f 55%, #2f5a8f 100%); color:#fff; border-radius:18px; padding:30px 34px; margin-bottom:20px;}
.hero h1 {color:#fff; font-size:2.05rem; margin:0 0 8px 0; font-weight:700;}
.hero p {color:#dbe4f0; margin:0; font-size:1.03rem; line-height:1.55; max-width:860px;}
.pill {display:inline-block; background:rgba(255,255,255,.13); border:1px solid rgba(255,255,255,.25); border-radius:999px; padding:3px 12px; margin:12px 8px 0 0; font-size:.8rem; color:#fff;}
.card {background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:18px 20px; height:100%; box-shadow:0 1px 2px rgba(16,24,40,.04),0 4px 12px rgba(16,24,40,.04);}
.card h4 {margin:0 0 2px 0; font-size:1.05rem; color:#111827;}
.card .sub {color:#6b7280; font-size:.85rem; margin-bottom:10px; line-height:1.45;}
.card .big {font-size:1.6rem; font-weight:700; color:#111827; line-height:1.2;}
.card .muted {color:#6b7280; font-size:.82rem;}
.plain {font-size:1.0rem; color:#1f2937; line-height:1.55;}
.badge {display:inline-block; padding:4px 11px; border-radius:999px; font-weight:700; font-size:.76rem; letter-spacing:.03em;}
.badge-lg {font-size:.95rem; padding:6px 16px;}
.qbar {background:#eef2f7; border-radius:999px; height:8px; width:100%; margin:6px 0 2px 0;}
.qbar > div {background:#1f3a5f; height:8px; border-radius:999px;}
.step {display:flex; gap:14px; align-items:flex-start; padding:12px 0; border-bottom:1px solid #f1f5f9;}
.step .n {background:#1f3a5f; color:#fff; border-radius:999px; min-width:28px; height:28px; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:.85rem;}
.check {padding:6px 0; font-size:.95rem;}
table.cmp {width:100%; border-collapse:collapse; font-size:.9rem;}
table.cmp th {text-align:left; color:#6b7280; font-weight:600; border-bottom:2px solid #111827; padding:9px 6px;}
table.cmp td {border-bottom:1px solid #eef0f3; padding:10px 6px; vertical-align:top;}
.small {font-size:.8rem; color:#6b7280; line-height:1.45;}
.callout {background:#f8fafc; border:1px solid #e2e8f0; border-left:4px solid #1f3a5f; border-radius:10px; padding:14px 18px; margin:8px 0 14px 0;}
div[data-testid="stExpander"] details summary p {font-weight:600;}
</style>""", unsafe_allow_html=True)


def badge(action: str, large=False) -> str:
    bg, fg = BADGE.get(action, BADGE["NONE"])
    return f"<span class='badge{' badge-lg' if large else ''}' style='background:{bg};color:{fg}'>{'NO POSITION' if action == 'NONE' else action}</span>"


def pct(x, signed=True, nd=0):
    if x is None or x != x:
        return "n/a"
    return f"{x:+.{nd}%}" if signed else f"{x:.{nd}%}"


def card(html):
    st.markdown(f"<div class='card'>{html}</div>", unsafe_allow_html=True)


# ------------------------------------------------------------------ data
def ensure_public_data():
    need_px = not all((DATA / f"px_{t}.csv").exists() for t in TICKERS + ["NIFTY50"])
    need_f = not (DATA / "fundamentals" / "AMBER_pl.csv").exists()
    if need_px or need_f:
        import subprocess
        with st.spinner("First start: downloading public prices and company financials (about 30 seconds)…"):
            if need_px:
                subprocess.run([sys.executable, str(ROOT / "src" / "prices.py"), str(DATA)], timeout=300, check=False)
            if need_f:
                subprocess.run([sys.executable, str(ROOT / "src" / "fetch_fundamentals.py"), str(DATA / "fundamentals")], timeout=300, check=False)
    if not all((DATA / f"px_{t}.csv").exists() for t in TICKERS + ["NIFTY50"]) or not (DATA / "fundamentals" / "AMBER_pl.csv").exists():
        st.error("Couldn't download the public market data (Yahoo Finance / Screener.in). Please refresh in a minute.")
        st.stop()


ensure_public_data()


@st.cache_data(show_spinner=False)
def load_prices():
    return {t: pd.read_csv(DATA / f"px_{t}.csv", index_col=0, parse_dates=True) for t in TICKERS + ["NIFTY50"]}


@st.cache_resource(show_spinner=False)
def load_fundamentals():
    return ({t: F.annual(DATA / "fundamentals", t) for t in TICKERS}, {t: F.promoter(DATA / "fundamentals", t) for t in TICKERS})


@st.cache_data(show_spinner=False)
def load_ledger():
    p = DATA / "ledger.parquet"
    return pd.read_parquet(p) if p.exists() else None


@st.cache_resource(show_spinner=False)
def load_research():
    try:
        from ipm import research as R
        if not any((DATA / "research_llm").glob("*.json")):
            return {}
        return R.run_all(DATA / "research", DATA / "research_llm")
    except Exception:
        return {}


PX = load_prices()
A_, P_ = load_fundamentals()
LEDGER = load_ledger()
RESEARCH = load_research()
PUBLIC_MODE = LEDGER is None
LATEST = min(p.index.max() for p in PX.values())
CAL = PX["NIFTY50"].index


@st.cache_data(show_spinner=False)
def quarter_dates(latest):
    out = []
    for m in pd.date_range("2018-09-30", latest, freq="ME"):
        if m.month in (3, 6, 9, 12):
            d = CAL[CAL <= m]
            if len(d):
                out.append(d[-1])
    if out[-1] != latest:
        out.append(latest)
    return out


QD = quarter_dates(LATEST)

# ------------------------------------------------------------------ persistent settings (survive page switches)
DEFAULT_CFG = dict(method="B", hurdle=25, top_pe=28, pe_scale=1.0, q_buy=55, q_hold=40, trim=8, maxw=40, minhold=4,
                   exempt=70, step=15, dip=True, idle=False)
PRESETS = {
    "WISDOM default": {},
    "Pay up for quality": dict(top_pe=45, pe_scale=1.35, exempt=65, minhold=8),
    "Own the market when idle": dict(idle=True),
    "Strict value investor": dict(hurdle=30, top_pe=22, q_buy=65),
    "Relaxed hurdle": dict(hurdle=18),
}
if "cfg" not in st.session_state:
    st.session_state.cfg = dict(DEFAULT_CFG)
st.session_state.setdefault("log", [])
st.session_state.setdefault("stock", "AMBER")
CFG = st.session_state.cfg


def cfg_kw(cfg):
    exit_pe = ((70, float(cfg["top_pe"])),) + tuple((t, p * cfg["pe_scale"]) for t, p in BASE_EXIT_PE[1:])
    kw = dict(buy_cagr=cfg["hurdle"] / 100, trim_cagr=cfg["trim"] / 100, exit_pe=exit_pe, min_quality_buy=float(cfg["q_buy"]),
              min_quality_hold=float(cfg["q_hold"]), max_weight=cfg["maxw"] / 100, min_hold_qtrs=int(cfg["minhold"]),
              trim_exempt_quality=float(cfg["exempt"]), max_weight_step=cfg["step"] / 100, dip_filter=bool(cfg["dip"]))
    return tuple(sorted(kw.items())), ("v2" if cfg["method"] == "B" else "v1"), ("index" if cfg["idle"] else "cash")


ADV_ORDER = ["purist", "compounder", "anchored", "momentum", "custom"]
ADV_NAME = {**{k: v["name"] for k, v in AD.ADVISORS.items()}, "custom": "Your custom advisor"}


def adv_settings(k):
    if k == "custom":
        return cfg_kw(st.session_state.cfg)
    return tuple(sorted(AD.merged_kw(k).items())), "v2", AD.ADVISORS[k]["idle"]


# ------------------------------------------------------------------ sidebar (global)
with st.sidebar:
    st.markdown("### ⚙️ View")
    st.segmented_control("Detail level", ["Simple", "Expert"], default="Simple", key="mode",
                         help="Simple: plain-English explanations. Expert: formulas, raw records and configuration.")
    st.markdown("### 💼 Your portfolio")
    book_opts = (["Empty portfolio", "My own weights"] if PUBLIC_MODE else ["WISDOM's actual holdings", "Empty portfolio", "My own weights"])
    st.radio("Give advice for", book_opts, key="book_mode",
             help="Advice depends on what you already own: e.g. EXIT only applies to stocks you hold.")
    MY_W = None
    if st.session_state.book_mode == "My own weights":
        ed = st.data_editor(pd.DataFrame({"Stock": [NAME[t] for t in TICKERS], "Weight %": [25.0, 25.0, 10.0, 0.0]}),
                            hide_index=True, disabled=["Stock"], key="my_weights",
                            column_config={"Weight %": st.column_config.NumberColumn(min_value=0, max_value=100, step=1, format="%.0f%%")})
        tot = float(ed["Weight %"].sum())
        MY_W = {t: v / max(tot, 100.0) for t, v in zip(TICKERS, ed["Weight %"])}
        st.caption(f"{tot:.0f}% in stocks, {max(0, 100 - tot):.0f}% cash. Positions assumed held for over a year.")
    st.toggle("Use research overlay", value=bool(RESEARCH), key="use_research", disabled=not RESEARCH,
              help="Verified broker-research red flags can block new buying (reports dated May 2026).")
    st.caption(("🔒 Public mode: WISDOM holdings and broker research not loaded." if PUBLIC_MODE else "Full mode: WISDOM holdings + verified research.")
               + f"  Prices to {LATEST:%d %b %Y}.")

EXPERT = st.session_state.get("mode") == "Expert"
BOOK = st.session_state.book_mode


# ------------------------------------------------------------------ engine helpers
def book_at(asof):
    if BOOK == "WISDOM's actual holdings" and not PUBLIC_MODE:
        led = LEDGER[LEDGER.date <= asof]
        qty = led.groupby("ticker").signed_qty.sum()
        mv = {t: max(qty.get(t, 0.0), 0.0) * float(PX[t]["Close"].loc[:asof].iloc[-1]) for t in TICKERS}
        tot = sum(mv.values())
        last = led[led.side == "BUY"].groupby("ticker").date.max()
        return ({t: mv[t] / tot if tot else 0.0 for t in TICKERS},
                {t: int((asof - last[t]).days / 91) if t in last else 99 for t in TICKERS})
    if BOOK == "My own weights" and MY_W:
        return dict(MY_W), {t: 99 for t in TICKERS}
    return {t: 0.0 for t in TICKERS}, {t: 99 for t in TICKERS}


def rules_decisions(asof, kw_key, val):
    w, age = book_at(asof)
    with B.with_thresholds(**dict(kw_key)):
        ev = {}
        for t in TICKERS:
            c = PX[t]["Close"].loc[:asof]
            back = c.loc[:asof - pd.Timedelta(days=182)]
            ev[t] = evaluate(t, A_[t], P_[t], PX[t], asof, c.iloc[-1] / back.iloc[-1] - 1 if len(back) else 0.0, val)
        use = st.session_state.get("use_research") and asof >= RESEARCH_DATE and RESEARCH
        decs = decide(asof, ev, w, age, {t: v["overlay"] for t, v in RESEARCH.items()} if use else None)
    return {d.ticker: d for d in decs}, w


def advice_at(asof, k):
    w, _ = book_at(asof)
    if k == "momentum":
        out = {}
        for t, v in AD.momentum_targets(PX, asof).items():
            held = w[t] > 1e-4
            act = ("ADD" if v["target"] > w[t] + 1e-4 else "HOLD") if (held and v["target"] > 0) else ("BUY" if v["target"] > 0 else ("EXIT" if held else "NONE"))
            out[t] = dict(action=act, target=v["target"], reason=v["reason"], plain=v["reason"])
        return out
    kw_key, val, idle = adv_settings(k)
    decs, _ = rules_decisions(asof, kw_key, val)
    return {t: dict(action=d.action, target=d.target_weight, reason=d.reason, plain=plain_reason(d, dict(kw_key).get("buy_cagr", config.T.buy_cagr))) for t, d in decs.items()}


@st.cache_data(show_spinner=False)
def run_rules_bt(kw_key, val, idle):
    with B.with_thresholds(**dict(kw_key)):
        nav, trades, decs, _ = B.run(DATA, valuation=val, idle=idle)
    grid = pd.DataFrame([dict(date=d.date, ticker=d.ticker, action=d.action, quality=d.quality, exp_cagr=d.exp_cagr, reason=d.reason) for d in decs])
    return nav, trades, grid


@st.cache_data(show_spinner=False)
def run_mom_bt():
    return AD.run_momentum(DATA)


def advisor_bt(k):
    if k == "momentum":
        return run_mom_bt()
    nav, tr, _ = run_rules_bt(*adv_settings(k))
    return nav, tr


def benchmarks(index):
    nifty = PX["NIFTY50"]["Close"].reindex(index).ffill()
    ew = pd.concat([PX[t]["Close"].reindex(index).ffill() for t in TICKERS], axis=1)
    return nifty / nifty.iloc[0] * 100, (ew / ew.bfill().iloc[0]).mean(axis=1) * 100


GATE_PLAIN = {
    "TURNAROUND: loss": "it has been loss-making, and WISDOM avoids turnaround situations",
    "TURNAROUND: ROCE": "its return on capital has halved with no growth, a sign of a business in decline",
    "LEVERAGE": "it carries heavy debt that it can barely service",
    "EXTERNAL CAPITAL": "it spent more cash than it generated over 3 years and borrowed to fill the gap; WISDOM avoids businesses that depend on outside money",
    "ALIGNMENT": "the founders own less than 10% of the company, so management isn't 'owner-operated'",
}


def plain_reason(d, hurdle):
    r, q, c = d.reason, d.quality, d.exp_cagr
    if "insufficient history" in r:
        return "Not enough published financial history yet."
    if d.gates:
        g = next((v for k, v in GATE_PLAIN.items() if d.gates[0].startswith(k)), d.gates[0])
        return f"Because {g}."
    if "falling-knife" in r:
        return f"Good enough to buy on paper, but the share price fell sharply in the last 6 months, so the system waits for it to settle."
    if "Research overlay veto" in r:
        return "The numbers could justify buying, but verified broker research shows a turnaround story, which WISDOM avoids."
    if d.action in ("BUY", "ADD"):
        return f"A good-quality business ({q:.0f}/100) that could return about {pct(c)} a year at today's price, above the {hurdle:.0%} target."
    if d.action == "TRIM":
        return f"Expected return of only {pct(c)} a year is too low for a business of this quality ({q:.0f}/100), so reduce the position."
    if "protected by min-hold" in r:
        return "Quality is below WISDOM's bar, but it was bought less than a year ago; positions get at least a year before selling."
    if d.action == "EXIT" and "Quality" in r:
        return f"Business quality ({q:.0f}/100) has fallen below WISDOM's bar for holding."
    if "below bar" in r and d.action == "NONE":
        return f"The business doesn't meet WISDOM's quality bar to buy ({q:.0f}/100)."
    if c == c and c < hurdle:
        return f"Fine to keep, but at today's price the expected return ({pct(c)} a year) is below the {hurdle:.0%} target, so don't buy more."
    return r


def record(date, stock, suggested, final, decision, reason, source):
    st.session_state.log.append(dict(date=str(pd.Timestamp(date).date()), stock=stock, advisor=source,
                                     suggested=suggested, final=final, decision=decision, reason=reason))


def nav_chart(series: dict, colors: list, height=320):
    # weekly points: visually identical at this scale, ~5x less data to send and draw
    long = pd.concat([v.resample("W-FRI").last().dropna().rename("value").to_frame().assign(series=k) for k, v in series.items()]).reset_index(names="date")
    return alt.Chart(long).mark_line(strokeWidth=2.2).encode(
        x=alt.X("date:T", title=None), y=alt.Y("value:Q", scale=alt.Scale(type="log"), title="Value of ₹100 invested (log scale)"),
        color=alt.Color("series:N", scale=alt.Scale(domain=list(series), range=colors), legend=alt.Legend(orient="top", title=None, labelFontSize=12)),
        strokeDash=alt.condition(alt.datum.series == "Nifty 50", alt.value([5, 3]), alt.value([0])),
        tooltip=["series", alt.Tooltip("date:T", title="date"), alt.Tooltip("value:Q", format=",.0f", title="value of ₹100")],
    ).properties(height=height).interactive(bind_y=False)


# ================================================================== PAGES
def page_home():
    st.markdown(f"""<div class='hero'><h1>WISDOM Intelligent Portfolio Manager</h1>
<p>Turns WISDOM's written investment principles into clear <b>buy · hold · sell</b> advice for Amber, DBL, Welspun and Zee,
and shows exactly why. Code makes every number and decision, AI reads the research and explains it, and <b>you make the final call</b>.</p>
<span class='pill'>📅 Prices to {LATEST:%d %b %Y}</span><span class='pill'>🧭 5 advisors to compare</span>
<span class='pill'>{'🔒 Public mode' if PUBLIC_MODE else '💼 WISDOM holdings loaded'}</span></div>""", unsafe_allow_html=True)

    adv = advice_at(LATEST, "purist")
    w, _ = book_at(LATEST)
    st.markdown(f"#### Today's advice · *{BOOK.lower()}* · Principles Purist advisor")
    cols = st.columns(4)
    for col, t in zip(cols, TICKERS):
        a = adv[t]
        with col:
            card(f"<h4>{NAME[t]} &nbsp; {badge(a['action'])}</h4><div class='sub'>{SECTOR[t]}</div>"
                 f"<div class='muted'>now {w[t]:.0%} → target {a['target']:.0%}</div>"
                 f"<div class='plain' style='font-size:.9rem;margin-top:8px'>{a['plain']}</div>")
            if st.button("See full analysis →", key=f"home_{t}", width="stretch"):
                st.session_state.stock = t
                st.switch_page(PAGES["stock"])

    st.markdown("#### What would you like to do?")
    c = st.columns(4)
    tiles = [("advisors", "🧭", "Compare advisors", "Five different ways of advising, from strict principles to price trends. See their records and pick whose advice to follow."),
             ("stock", "🔎", "Analyse a stock", "Why the system says what it says, in plain English, and your own what-if on growth and price."),
             ("lab", "🧪", "Design your own advisor", "Change the rules with one-click scenarios or sliders and see 8 years of results instantly."),
             ("how", "🏗️", "How it works", "The method, where AI is used safely, and the architecture choices and trade-offs.")]
    for col, (key, icon, h, b) in zip(c, tiles):
        with col:
            card(f"<h4>{icon} {h}</h4><div class='sub'>{b}</div>")
            st.page_link(PAGES[key], label=f"Open {h.lower()}", icon="➡️")

    st.markdown(f"<div class='small'>📖 New to the app? Read the <a href='{GUIDE_URL}' target='_blank'>user guide</a>, or see <b>Strategies explained</b> in the menu.</div>", unsafe_allow_html=True)
    with st.expander("🎯 New here? A 10-minute guided tour", expanded=False):
        tour = [("Would the rules have bought Amber?", "Open <b>Design your own advisor</b> and click the <i>Pay up for quality</i> scenario. The advisor now buys Amber and the return changes. WISDOM's principles never say how much premium to pay, and this one setting decides the outcome."),
                ("Pick between advisors.", "In <b>Compare advisors</b>, Momentum has the best record but trades 5× more and ignores the business. Choose an advisor for each stock and adopt your plan."),
                ("Question a decision.", "In <b>Analyse a stock</b>, pick Amber. Read why the system says EXIT, and the best argument against it."),
                ("Try your own view.", "Still on Amber, move the <i>Your view</i> sliders: what growth and price multiple would you need to believe to buy?"),
                ("Go back in time.", "Set the date to June 2019 to see what the system would have advised then" + ("" if PUBLIC_MODE else ", and what WISDOM actually did") + ".")]
        for i, (h, b) in enumerate(tour, 1):
            st.markdown(f"<div class='step'><div class='n'>{i}</div><div><b>{h}</b><br><span class='small' style='font-size:.9rem;color:#374151'>{b}</span></div></div>", unsafe_allow_html=True)


def page_advisors():
    st.title("🧭 Compare advisors")
    st.markdown("<div class='plain'>Five different <b>decision architectures</b> applied to the same four stocks and the same data. "
                "Compare their 8-year records and today's advice, then choose whose advice to follow for each stock.</div>", unsafe_allow_html=True)
    with st.spinner("Running all advisors…"):
        results = {k: advisor_bt(k) for k in ADV_ORDER}
    nifty, _ = benchmarks(results["purist"][0].index)
    sn = B.stats(nifty)
    st.write("")
    cols = st.columns(5)
    for col, k in zip(cols, ADV_ORDER):
        nav, tr = results[k]
        s = B.stats(nav)
        meta = AD.ADVISORS.get(k, dict(tagline="Rules you set yourself", how="Every rule set on the 'Design your own advisor' page."))
        d = (s["CAGR"] - sn["CAGR"]) * 100
        with col:
            card(f"<h4>{ADV_NAME[k]}</h4><div class='sub'>{meta['tagline']}</div><div class='big'>{s['CAGR']:.1%}</div>"
                 f"<div class='muted'>a year · <b style='color:{'#166534' if d >= 0 else '#991b1b'}'>{d:+.1f} pts</b> vs Nifty</div>"
                 f"<div class='muted' style='margin-top:6px'>Worst fall {s['maxDD']:.0%} · {len(tr)} trades</div>")
    st.altair_chart(nav_chart({**{ADV_NAME[k]: results[k][0] for k in ADV_ORDER}, "Nifty 50": nifty},
                              ["#1f3a5f", "#3b82f6", "#16a34a", "#d97706", "#9333ea", "#111827"]), width="stretch")
    st.markdown("<div class='callout'><b>How to read this.</b> Momentum has the best record here, but it is 4 stocks over 8 years, it trades about 5× more "
                "(capital-gains tax, ignored for all advisors, would eat into it) and it has no view on whether a business is worth owning. "
                "Index-Anchored edges past the Nifty but falls further in crashes. Results lean heavily on one stock, Amber.</div>", unsafe_allow_html=True)
    st.page_link(PAGES["strategies"], label="How each strategy works, in detail", icon="📘")
    with st.expander("How each advisor decides, and who it suits"):
        for k in ADV_ORDER[:-1]:
            a = AD.ADVISORS[k]
            st.markdown(f"**{a['name']}**: {a['how']}  \n*Suits:* {a['suits']}")
        st.markdown("**Your custom advisor**: the rules you set on *Design your own advisor*.")

    st.subheader("Today's advice from each advisor")
    adv_today = {k: advice_at(LATEST, k) for k in ADV_ORDER}
    w, _ = book_at(LATEST)
    head = "".join(f"<th>{ADV_NAME[k]}</th>" for k in ADV_ORDER)
    body = "".join(f"<tr><td><b>{NAME[t]}</b><br><span class='small'>now {w[t]:.0%}</span></td>"
                   + "".join(f"<td>{badge(adv_today[k][t]['action'])}<br><span class='small'>target {adv_today[k][t]['target']:.0%}</span></td>" for k in ADV_ORDER)
                   + "</tr>" for t in TICKERS)
    st.markdown(f"<table class='cmp'><tr><th>Stock</th>{head}</tr>{body}</table>", unsafe_allow_html=True)
    st.caption(f"As of {LATEST:%d %b %Y} · advice for: {BOOK}.")
    plan_builder(adv_today)


@st.fragment
def plan_builder(adv_today):
    st.subheader("Build your plan")
    st.markdown("<div class='plain'>For each stock, choose whose advice to follow. Add a note if you like, then adopt the plan.</div>", unsafe_allow_html=True)
    plan = []
    cols = st.columns(4)
    for col, t in zip(cols, TICKERS):
        with col:
            k = st.selectbox(f"**{NAME[t]}**: follow", ADV_ORDER, format_func=lambda x: ADV_NAME[x], key=f"plan_{t}")
            a = adv_today[k][t]
            st.markdown(f"{badge(a['action'])} → target **{a['target']:.0%}**", unsafe_allow_html=True)
            st.caption(a["plain"])
            note = st.text_input("Note", key=f"plan_note_{t}", placeholder="optional")
            plan.append(dict(Stock=NAME[t], Advisor=ADV_NAME[k], Action=a["action"], Target=a["target"], Note=note))
    tot = sum(p["Target"] for p in plan)
    st.markdown(f"**Your plan:** {tot:.0%} in these stocks, {max(0, 1 - tot):.0%} in cash" + ("  ⚠️ over 100%, scale down" if tot > 1 else ""))
    c1, c2 = st.columns([1, 4])
    if c1.button("✅ Adopt this plan", type="primary"):
        for p in plan:
            record(LATEST, p["Stock"], p["Action"], p["Action"], "Adopted plan", p["Note"], p["Advisor"])
        st.toast("Plan saved to your decision log", icon="✅")
    c2.download_button("⬇️ Download plan (CSV)", pd.DataFrame(plan).to_csv(index=False), "wisdom_plan.csv", "text/csv")


def page_stock():
    st.title("🔎 Analyse a stock")
    t = st.segmented_control("Stock", TICKERS, format_func=lambda x: f"{NAME[x]}", key="stock", label_visibility="collapsed") or "AMBER"
    c1, c2, c3 = st.columns([1, 1.2, 2])
    date_opts = {d.strftime("%d %b %Y"): d for d in QD[::-1]}
    asof = date_opts[c1.selectbox("As of date", list(date_opts), index=0, help="The system only uses information public on this date.")]
    k = c2.selectbox("Advisor", ["purist", "compounder", "anchored", "custom"], format_func=lambda x: ADV_NAME[x])
    c3.markdown(f"<div class='small' style='padding-top:30px'>{FULLNAME[t]} · {SECTOR[t]} · advice for <b>{BOOK.lower()}</b></div>", unsafe_allow_html=True)

    kw_key, val, _ = adv_settings(k)
    hurdle = dict(kw_key).get("buy_cagr", config.T.buy_cagr)
    decs, w = rules_decisions(asof, kw_key, val)
    d = decs[t]
    e = d.details or {}
    if not e:
        st.info("Not enough published financial history at this date. Pick a later date.")
        return

    st.markdown(f"<div class='callout'><div style='margin-bottom:6px'>{badge(d.action, True)} &nbsp; <b>{NAME[t]}</b> · now {w[t]:.0%} → target {d.target_weight:.0%}</div>"
                f"<div class='plain'>{plain_reason(d, hurdle)}</div></div>", unsafe_allow_html=True)
    m = st.columns(4)
    m[0].metric("Business quality", f"{d.quality:.0f} / 100", help="Scored on WISDOM's principles. Needs 55 to buy, 40 to keep holding (default rules).")
    m[1].metric("Expected return", f"{pct(d.exp_cagr)} / yr", f"target {hurdle:.0%}", delta_color="off")
    m[2].metric("Price today", f"₹{e['price']:,.0f}", f"{e['pe_now']:.0f}× normal earnings", delta_color="off")
    m[3].metric("Fair value in 3 yrs", f"₹{e['target_price']:,.0f}", f"at {e['exit_pe']:.0f}× earnings", delta_color="off")

    # price history with engine decisions and WISDOM trades
    _, _, grid = run_rules_bt(*adv_settings(k))
    p = PX[t]["Close"].loc["2017-01-01":].resample("W-FRI").last().dropna().rename("price").to_frame().reset_index(names="date")
    ev = grid[(grid.ticker == t) & grid.action.isin(["BUY", "ADD", "TRIM", "EXIT"])].copy()
    ev["price"] = [float(PX[t]["Close"].loc[:x].iloc[-1]) for x in ev.date]
    ev["kind"] = ev.action.map(lambda a: "System buys" if a in ("BUY", "ADD") else "System sells")
    layers = [alt.Chart(p).mark_line(color=NAVY, strokeWidth=1.6).encode(x=alt.X("date:T", title=None), y=alt.Y("price:Q", title="Share price (₹)", scale=alt.Scale(type="log")),
                                                                      tooltip=[alt.Tooltip("date:T"), alt.Tooltip("price:Q", format=",.0f")])]
    if len(ev):
        layers.append(alt.Chart(ev).mark_point(size=150, filled=True, opacity=.95).encode(
            x="date:T", y="price:Q", shape=alt.Shape("kind:N", scale=alt.Scale(domain=["System buys", "System sells"], range=["triangle-up", "triangle-down"]), legend=alt.Legend(orient="top", title=None)),
            color=alt.Color("kind:N", scale=alt.Scale(domain=["System buys", "System sells"], range=["#16a34a", "#dc2626"]), legend=None),
            tooltip=[alt.Tooltip("date:T"), "action", "reason"]))
    if not PUBLIC_MODE and BOOK == "WISDOM's actual holdings":
        tr = LEDGER[LEDGER.ticker == t].copy()
        tr["month"] = tr.date.dt.to_period("M").dt.to_timestamp()
        agg = tr.groupby(["month", "side"]).agg(amt=("amt", "sum"), price=("vwap", "median")).reset_index()
        agg["kind"] = agg.side.map({"BUY": "WISDOM bought", "SELL": "WISDOM sold"})
        layers.append(alt.Chart(agg).mark_circle(opacity=.45).encode(
            x=alt.X("month:T"), y="price:Q", size=alt.Size("amt:Q", legend=None, scale=alt.Scale(range=[20, 400])),
            color=alt.Color("kind:N", scale=alt.Scale(domain=["WISDOM bought", "WISDOM sold"], range=["#93c5fd", "#fca5a5"]), legend=alt.Legend(orient="top", title=None)),
            tooltip=["kind", alt.Tooltip("month:T", title="month"), alt.Tooltip("amt:Q", format=",.0f", title="₹")]))
    st.markdown(f"**Price history with {ADV_NAME[k]}'s quarterly decisions**" + (" and WISDOM's actual trades" if len(layers) == 3 else ""))
    st.altair_chart(alt.layer(*layers).resolve_scale(color="independent", shape="independent").properties(height=300).interactive(bind_y=False), width="stretch")

    left, right = st.columns(2)
    with left:
        st.markdown("#### Business quality")
        parts = pd.DataFrame({"Principle": ["Growth", "Return on capital", "Steady through bad years", "Cash generation", "Low debt", "Founder ownership"],
                              "Points": [e["q_growth"], e["q_returns"], e["q_durability"], e["q_cash"], e["q_balance"], e["q_alignment"]],
                              "Max": [20, 25, 10, 15, 20, 10]})
        parts["Score"] = (parts.Points / parts.Max * 100).round()
        base = alt.Chart(parts).encode(y=alt.Y("Principle:N", sort=None, title=None, axis=alt.Axis(labelFontSize=12)))
        st.altair_chart((base.mark_bar(color="#e5e7eb", cornerRadiusEnd=4).encode(x=alt.X("Max:Q", title="points"))
                         + base.mark_bar(color=NAVY, cornerRadiusEnd=4).encode(x="Points:Q", tooltip=["Principle", alt.Tooltip("Points:Q", format=".1f"), "Max"])
                         ).properties(height=220), width="stretch")
        s = e.get("snap", {})
        st.markdown(f"<div class='small'>Revenue growth {pct(s.get('rev_cagr_3y'))} a year · return on capital {pct(e.get('roce3'), False)} · "
                    f"debt/equity {s.get('de', float('nan')):.2f}× · free cash flow (3 yrs) ₹{s.get('fcf_3y', float('nan')):,.0f} cr · founders own {pct(s.get('promoter'), False)}</div>", unsafe_allow_html=True)
    with right:
        st.markdown("#### Red-flag checks (WISDOM's “what we avoid”)")
        checks = [("Turnaround", "TURNAROUND"), ("Heavy debt", "LEVERAGE"), ("Depends on outside money", "EXTERNAL CAPITAL"), ("Founders own little", "ALIGNMENT")]
        for lab, key in checks:
            hit = next((g for g in d.gates if g.startswith(key)), None)
            plain = next((v for kk, v in GATE_PLAIN.items() if hit and hit.startswith(kk)), "")
            st.markdown(f"<div class='check'>{'❌' if hit else '✅'} <b>{lab}</b>" + (f"<br><span class='small'>{plain[0].upper() + plain[1:]}</span>" if hit else "") + "</div>", unsafe_allow_html=True)
        st.markdown("#### Is it worth the price?")
        fwd = e["target_price"] / e["exit_pe"]
        st.markdown(f"<div class='plain'>At <b>₹{e['price']:,.0f}</b> you pay <b>{e['pe_now']:.0f}×</b> its normal yearly earnings. If earnings grow "
                    f"<b>{e['growth_used']:.0%}</b> a year, a fair price in 3 years is about <b>₹{e['target_price']:,.0f}</b>, "
                    f"which means <b>{pct(d.exp_cagr)} a year</b>. WISDOM's target is <b>{hurdle:.0%}</b>.</div>", unsafe_allow_html=True)
        if EXPERT:
            need = e["price"] * (1 + hurdle) ** 3 / fwd if fwd > 0 else float("nan")
            st.code(f"normal EPS today    = revenue × 5y-median margin ÷ shares = ₹{e['norm_eps']:.2f}\n"
                    f"future EPS (4 yrs)  = {e['norm_eps']:.2f} × (1 + {e['growth_used']:.3f})^4 = ₹{fwd:.2f}\n"
                    f"fair value (3 yrs)  = {fwd:.2f} × exit P/E {e['exit_pe']:.1f} = ₹{e['target_price']:,.0f}\n"
                    f"expected return     = ({e['target_price']:,.0f} / {e['price']:,.0f})^(1/3) − 1 = {d.exp_cagr:+.3f}\n"
                    f"exit P/E needed for {hurdle:.0%}: {need:.0f}×", language="text")

    your_view(t, asof, e, d, hurdle)

    ri = RESEARCH.get(t) if asof >= RESEARCH_DATE else None
    if ri:
        st.markdown("#### What the broker research says (verified)")
        ev_ = ri["evidence"]
        st.markdown(f"<div class='small'>Broker view: <b>{ev_['analyst_view'].get('rating') or 'no rating'}</b> · "
                    f"{ev_['audit']['kept']} points checked against the report, {ev_['audit']['dropped']} thrown out</div>", unsafe_allow_html=True)
        if ri["overlay"].get("veto_buy"):
            st.warning(f"Research blocks new buying: {ri['overlay']['veto_buy']}")
        for f in ev_["red_flags"][: (8 if EXPERT else 3)]:
            st.markdown(f"- **{f['category'].replace('_', ' ').title()}** ({f['severity']}): {f['statement']}  \n  <span class='small'>“{f['quote']}” (p.{f['page']})</span>", unsafe_allow_html=True)
        try:
            from ipm import explain as X
            ex = X.explain(d, ri, DATA / "research_llm", allow_call=False)
            if ex is None and st.button("🤖 Explain this decision with AI", help="Calls Claude locally; every number it writes is checked against the decision record"):
                with st.spinner("Asking Claude and checking every number…"):
                    ex = X.explain(d, ri, DATA / "research_llm", allow_call=True)
            if ex:
                st.markdown(f"#### AI explanation <span class='small'>· {ex['source']}</span>", unsafe_allow_html=True)
                st.info(ex["summary"])
                for kd in ex["key_drivers"]:
                    st.markdown(f"- {kd}")
                st.markdown(f"**What would change it:** {ex['what_would_change_it']}  \n**Best argument against:** {ex['counterpoint']}")
        except Exception as err:
            st.caption(f"AI explanation unavailable here: {err}")

    if not PUBLIC_MODE and BOOK == "WISDOM's actual holdings":
        nxt = LEDGER[(LEDGER.ticker == t) & (LEDGER.date > asof) & (LEDGER.date <= asof + pd.Timedelta(days=91))]
        if len(nxt):
            b = nxt[nxt.side == "BUY"].amt.sum() / 1e7
            sl = nxt[nxt.side == "SELL"].amt.sum() / 1e7
            st.markdown(f"<div class='callout'>📒 <b>What WISDOM actually did in the next 3 months:</b> bought ₹{b:.2f} cr, sold ₹{sl:.2f} cr.</div>", unsafe_allow_html=True)

    decision_box(t, asof, d, k)
    if EXPERT:
        with st.expander("🛠️ Developer view: raw decision record"):
            from ipm import explain as X
            st.json(json.loads(json.dumps(X.decision_record(d, ri), default=str)))


@st.fragment
def your_view(t, asof, e, d, hurdle):
    st.markdown("#### ✍️ Your view: what would you need to believe?")
    a = A_[t][A_[t].avail <= asof]
    rev = float(a.revenue.iloc[-1])
    margin0 = float(max((a.pat / a.revenue).tail(5).median(), 0.0))
    ok = a[(a.eps > 0) & (a.pat > 0)]
    shares = float((ok.pat / ok.eps).iloc[-1]) if len(ok) else float("nan")
    c1, c2, c3 = st.columns(3)
    g = c1.slider("Earnings growth per year (%)", -10, 50, int(round(e["growth_used"] * 100)), key=f"yv_g_{t}") / 100
    mg = c2.slider("Net profit margin (%)", 0.0, 30.0, round(margin0 * 100, 1), 0.1, key=f"yv_m_{t}") / 100
    pe = c3.slider("Price-to-earnings in 3 years (×)", 5, 120, int(round(e["exit_pe"])), key=f"yv_pe_{t}")
    if shares == shares and shares > 0:
        tgt = rev * (1 + g) ** 4 * mg / shares * pe
        c = (tgt / e["price"]) ** (1 / 3) - 1 if tgt > 0 else -1
        ok_ = c >= hurdle
        st.markdown(f"<div class='callout'>On your assumptions, a fair price in 3 years is <b>₹{tgt:,.0f}</b> (today ₹{e['price']:,.0f}), so "
                    f"<b style='color:{'#166534' if ok_ else '#991b1b'}'>{pct(c)} a year</b>. That <b>{'clears' if ok_ else 'does not clear'}</b> "
                    f"WISDOM's {hurdle:.0%} target. The system's estimate: {pct(d.exp_cagr)}.</div>", unsafe_allow_html=True)


@st.fragment
def decision_box(t, asof, d, k):
    st.markdown("#### Your decision")
    c1, c2, c3, c4 = st.columns([1.1, 1, 2.4, 1])
    choice = c1.radio("Decision", ["Approve", "Override"], key=f"ap_{t}_{asof.date()}", horizontal=True, label_visibility="collapsed")
    new = c2.selectbox("Change to", ACTIONS[1:], key=f"ov_{t}_{asof.date()}", disabled=choice == "Approve", label_visibility="collapsed")
    note = c3.text_input("Reason", key=f"nt_{t}_{asof.date()}", placeholder="Reason (required to override)", label_visibility="collapsed")
    if c4.button("Save", type="primary", key=f"rec_{t}_{asof.date()}", width="stretch"):
        if choice == "Override" and not note.strip():
            st.error("Please give a reason for the override.")
        else:
            record(asof, NAME[t], d.action, d.action if choice == "Approve" else new, choice, note, ADV_NAME[k])
            st.toast("Saved to your decision log", icon="✅")


def _apply_preset(name):
    st.session_state.cfg = {**DEFAULT_CFG, **PRESETS[name]}
    for key, v in st.session_state.cfg.items():
        st.session_state[f"w_{key}"] = v


def page_lab():
    st.title("🧪 Design your own advisor")
    st.markdown("<div class='plain'>Change WISDOM's rules and see what would have happened from July 2018 to today. "
                "Start from a scenario, then fine-tune. The result re-runs instantly and becomes <b>your custom advisor</b> everywhere in the app.</div>", unsafe_allow_html=True)
    st.write("")
    pc = st.columns(len(PRESETS))
    for col, name in zip(pc, PRESETS):
        col.button(name, key=f"preset_{name}", on_click=_apply_preset, args=(name,), width="stretch")
    cfg = st.session_state.cfg
    for key, v in cfg.items():
        st.session_state.setdefault(f"w_{key}", v)

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**💰 Return target & price**")
        st.slider("Minimum expected return to buy (% a year)", 10, 40, key="w_hurdle", help="WISDOM's principle: target price growth above 25% a year.")
        st.slider("Highest price-to-earnings you'll accept for top-quality businesses (×)", 15, 90, key="w_top_pe",
                  help="The decisive setting. Amber always traded at 40–90×. WISDOM's principles say 'premium' but give no number.")
        st.slider("…and for other businesses (× of the default)", 0.5, 3.0, key="w_pe_scale", step=0.05)
    with c2:
        st.markdown("**🏢 Business quality**")
        st.slider("Quality needed to buy (out of 100)", 30, 90, key="w_q_buy")
        st.slider("Quality needed to keep holding", 10, 70, key="w_q_hold")
        st.radio("How to value growth", ["B", "A"], key="w_method", horizontal=True,
                 format_func=lambda x: "Sales × normal margin" if x == "B" else "Past 3-year profit", help="Sales × normal margin is fairer to businesses still scaling up.")
    with c3:
        st.markdown("**🛡️ Discipline**")
        st.slider("Maximum in one stock (%)", 10, 100, key="w_maxw", step=5)
        st.slider("Minimum holding period (quarters)", 0, 8, key="w_minhold")
        st.toggle("Don't buy right after a sharp fall", key="w_dip")
        st.toggle("Keep spare money in the Nifty, not cash", key="w_idle")
    with st.expander("More rules"):
        e1, e2, e3 = st.columns(3)
        e1.slider("Trim when expected return falls below (% a year)", 0, 20, key="w_trim")
        e2.slider("Never trim for price when quality ≥ (101 = off)", 50, 101, key="w_exempt")
        e3.slider("Largest change per quarter (% of portfolio)", 5, 100, key="w_step", step=5)
    st.session_state.cfg = {k_: st.session_state[f"w_{k_}"] for k_ in DEFAULT_CFG}
    lab_results(st.session_state.cfg)


def lab_results(cfg):
    kw_key, val, idle = cfg_kw(cfg)
    nav, trades, grid = run_rules_bt(kw_key, val, idle)
    nav0, _, _ = run_rules_bt(*adv_settings("purist"))
    nifty, ew = benchmarks(nav.index)
    sy, sd, sn = B.stats(nav), B.stats(nav0), B.stats(nifty)
    st.divider()
    m = st.columns(4)
    m[0].metric("Your advisor: return per year", f"{sy['CAGR']:.1%}", f"{(sy['CAGR'] - sn['CAGR']) * 100:+.1f} pts vs Nifty")
    m[1].metric("Default rules", f"{sd['CAGR']:.1%}", f"{(sy['CAGR'] - sd['CAGR']) * 100:+.1f} pts yours vs default", delta_color="off")
    m[2].metric("Worst fall", f"{sy['maxDD']:.0%}", f"Nifty {sn['maxDD']:.0%}", delta_color="off")
    bought = sorted({NAME[t] for t in trades[trades.side == "BUY"].ticker})
    m[3].metric("Stocks it bought", ", ".join(bought) or "none", f"{len(trades)} trades", delta_color="off")
    st.altair_chart(nav_chart({"Your advisor": nav, "Default rules": nav0, "Nifty 50": nifty, "Equal-weight buy & hold": ew},
                              [NAVY, "#93c5fd", INK, GREY]), width="stretch")
    g = grid.assign(Stock=grid.ticker.map(NAME), Quarter=grid.date.dt.strftime("%Y-%m"))
    st.markdown("**What your advisor decided each quarter**")
    st.altair_chart(alt.Chart(g).mark_rect(stroke="white", strokeWidth=1.5, cornerRadius=2).encode(
        x=alt.X("Quarter:O", title=None, axis=alt.Axis(labelAngle=-90, labelFontSize=9)), y=alt.Y("Stock:N", title=None),
        color=alt.Color("action:N", scale=alt.Scale(domain=ACTIONS, range=HEAT), legend=alt.Legend(orient="top", title=None)),
        tooltip=["Stock", "Quarter", "action", alt.Tooltip("quality:Q", format=".0f"), alt.Tooltip("exp_cagr:Q", format="+.0%"), "reason"]
    ).properties(height=170), width="stretch")
    with st.expander(f"Every trade and why ({len(trades)})"):
        st.dataframe(trades.assign(ticker=trades.ticker.map(NAME), amount=trades.amount.round(1)), hide_index=True, width="stretch")
    st.caption("Four stocks over eight years tests the logic, not skill. Results don't rise steadily with any one setting.")


def page_insights():
    st.title("📊 Investor insights")
    st.markdown("<div class='plain'>What ten years of WISDOM's trades show (analysis as of 14 Jan 2026), and how it shaped the system.</div>", unsafe_allow_html=True)
    st.write("")
    k = st.columns(4)
    for col, (lab, val, sub) in zip(k, [("Profit", "₹88.1 cr", "on ₹68.7 cr invested"), ("Annual return", "27.5%", "money-weighted (XIRR)"),
                                        ("Beat the Nifty by", "+14.6%", "a year, same cash flows"), ("From one stock", "84%", "of profit came from Amber")]):
        with col:
            card(f"<div class='muted'>{lab}</div><div class='big'>{val}</div><div class='muted'>{sub}</div>")
    st.write("")
    l, r = st.columns(2)
    with l:
        st.markdown("#### Strengths")
        st.markdown("- **Picks great businesses.** Amber returned 34% a year, 21 points above the index.\n- **Cuts losers fast**: about 3× more readily than winners.\n- **Good exits** in weaker businesses (DBL, Welspun).")
    with r:
        st.markdown("#### Habits to guard against")
        st.markdown("- **Sold the best stock too early**: Amber kept rising after the sales.\n- **Buys after falls**: worked in Amber, not elsewhere.\n- **Very concentrated**: behaved like fewer than 2 stocks.")
    sc_path = DATA / "scorecard_portfolio.csv"
    if sc_path.exists():
        sc = pd.read_csv(sc_path)
        st.markdown("#### Investor scorecard")
        st.altair_chart(alt.Chart(sc).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("dimension:N", sort=None, title=None), x=alt.X("score:Q", scale=alt.Scale(domain=[0, 10]), title="score out of 10"),
            color=alt.condition(alt.datum.score >= 6, alt.value(NAVY), alt.value(GREY)), tooltip=["dimension", "evidence", alt.Tooltip("score:Q", format=".1f")]
        ).properties(height=240), width="stretch")
    figs = ROOT / "docs" / "figures"
    cols = st.columns(2)
    for i, (f, cap) in enumerate([("01_performance.png", "Profit by stock and return vs the Nifty"), ("05_timing.png", "Did buying and selling help?"),
                                  ("03_exposure.png", "Portfolio value by stock"), ("04_holding.png", "How long money stayed invested")]):
        if (figs / f).exists():
            cols[i % 2].image(str(figs / f), caption=cap, width="stretch")
    st.markdown("<div class='callout'><b>How this shaped the system:</b> keep the strengths, and add guardrails for the habits: max 40% in one stock, "
                "hold at least a year, never trim a top-quality business just for price, and be careful buying after a sharp fall.</div>", unsafe_allow_html=True)


def page_how():
    st.title("🏗️ How it works")
    st.markdown("#### How a decision is made")
    steps = [("Gather facts", "Prices, company financials and broker research, using only what was public on the decision date."),
             ("Score the business", "Quality out of 100 on WISDOM's principles: growth, return on capital, steadiness, cash, debt, founder ownership."),
             ("Check red flags", "WISDOM's 'what we avoid': turnarounds, heavy debt, dependence on outside money, founders owning little."),
             ("Test the price", "Can it return 25% a year over 3 years at today's price? This uses normal earnings and a fair price multiple for its quality."),
             ("Apply discipline", "Max 40% in one stock, hold at least a year, keep great compounders, be careful after sharp falls."),
             ("Explain and decide", "AI explains the suggestion in plain English (every number checked). A person approves or overrides.")]
    cols = st.columns(3)
    for i, (h, b) in enumerate(steps):
        with cols[i % 3]:
            card(f"<div class='muted'>STEP {i + 1}</div><h4>{h}</h4><div class='sub'>{b}</div>")
            st.write("")
    a, b_ = st.columns(2)
    with a:
        card("<h4>✅ AI is used for</h4><div class='sub'>• Reading broker reports: evidence for each principle and red flags, each with a page number and exact quote<br>"
             "• Explaining each decision in plain English, including the best counter-argument</div>")
    with b_:
        card("<h4>🚫 AI is never used for</h4><div class='sub'>• Any number, ratio or valuation<br>• Any buy/sell decision or position size<br>• Seeing WISDOM's trades or holdings<br>"
             "Code checks every quote and number the AI writes; anything unverifiable is thrown away.</div>")

    st.markdown("#### System architectures WISDOM could choose from")
    arch = [("A. Rules engine + verified AI", "✅ Built here", "Principles coded as transparent rules; AI only reads and explains; code verifies; a person approves",
             "Auditable, repeatable, safe with little data", "Rigid; only as good as its thresholds"),
            ("B. RAG + LLM analyst", "Option", "Retrieve filings and research for each question; an LLM drafts the view; a person decides",
             "Uses far more unstructured information", "Harder to verify; answers vary run to run"),
            ("C. Quant / factor model", "Option (see Momentum advisor)", "Score many stocks on factors and build portfolios statistically",
             "Systematic, scalable", "Needs many stocks; ignores business judgment; turnover and tax"),
            ("D. Multi-step AI agents", "Later", "Agents fetch data, analyse, propose trades and monitor, with sign-off",
             "Automates the workflow", "Most failure modes; needs strict limits and evaluation")]
    st.markdown("<table class='cmp'><tr><th>Architecture</th><th>Status</th><th>How it works</th><th>Strength</th><th>Weakness</th></tr>"
                + "".join(f"<tr><td><b>{r[0]}</b></td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4]}</td></tr>" for r in arch)
                + "</table>", unsafe_allow_html=True)
    st.markdown("<div class='callout'><b>Recommendation:</b> start with A, add B-style retrieval as the research library grows, and use C only as a "
                "challenger, never as the decision-maker for a concentrated book.</div>", unsafe_allow_html=True)

    st.markdown("#### The production design")
    st.graphviz_chart("""
    digraph G { rankdir=LR; bgcolor="transparent"; node [shape=box, style="rounded,filled", fillcolor="white", color="#111827", fontname="Helvetica", fontsize=11];
      edge [color="#4b5563", fontname="Helvetica", fontsize=9];
      subgraph cluster_src { label="Sources"; color="#d1d5db"; fontname="Helvetica";
        trades [label="WISDOM trades", fillcolor="#f3f4f6"]; prices [label="Exchange prices", fillcolor="#f3f4f6"];
        filings [label="Company filings", fillcolor="#f3f4f6"]; reports [label="Broker research", fillcolor="#f3f4f6"]; }
      subgraph cluster_cloud { label="WISDOM private cloud · India region"; color="#1f3a5f"; style=dashed; fontname="Helvetica"; fontcolor="#1f3a5f";
        load [label="Loaders\\nreconcile or stop"]; store [label="Point-in-time store\\n(encrypted)", shape=cylinder];
        quant [label="Quality · red flags ·\\n25% test"]; adv [label="Advisors"]; engine [label="Decision engine\\n+ guardrails", fillcolor="#1f3a5f", fontcolor="white"];
        verify [label="Verification\\nquotes · numbers"]; ui [label="PM app\\nchoose · approve · override"]; audit [label="Audit log", shape=cylinder]; }
      llm [label="Claude (private endpoint)\\nreads research · explains", color="#1f3a5f"];
      trades -> load; prices -> load; filings -> load; reports -> load; load -> store; store -> quant -> adv -> engine -> ui -> audit;
      store -> llm [label="research text only"]; llm -> verify -> engine; engine -> llm [label="decision record\\n(no holdings)", style=dashed]; }""", width="stretch")

    with st.expander("Design decisions and their trade-offs", expanded=EXPERT):
        TO = [("Decision engine", "Transparent rules from the written principles", "ML model or LLM agent deciding", "Explainable and repeatable; 4 stocks is too little data to train on", "Rigid; conventional limits never buy Amber"),
              ("Role of the LLM", "Reads research and explains; never calculates or decides", "LLM decides or sizes", "Keeps hallucination away from costly decisions", "Less 'intelligence' in the decision itself"),
              ("Research processing", "Whole-report extraction with page-cited quotes", "RAG (chunk, embed, retrieve)", "Short reports; full context; easy to verify", "Doesn't scale to thousands of documents"),
              ("Hallucination control", "Code checks every quote and every number", "Trust the model / human review only", "Wrong facts can't reach engine or PM", "Fuzzy matching can rarely misjudge a quote"),
              ("Data timing", "Point-in-time (results usable 60 days after year-end)", "Latest restated data", "No look-ahead bias", "More plumbing; filing dates approximated"),
              ("Decision frequency", "Quarterly, after results season", "Daily / event-driven", "Fits a 1–20 year investor; low turnover", "Slower to react between results"),
              ("Idle money", "Cash (Purist) or Nifty (Index-Anchored), user's choice", "Always cash", "Shows the cash-drag trade-off openly", "Index version falls further in crashes"),
              ("Reproducibility", "LLM outputs cached by input hash", "Live calls every time", "Same input → same answer; auditable", "Cache goes stale if prompt/model change"),
              ("Privacy", "Trades and holdings never sent to the LLM", "Full context for richer explanations", "Proprietary data stays inside WISDOM", "Explanations can't mention position size"),
              ("Cloud", "Amazon Bedrock (Claude) + S3, India region", "Self-hosted model / always-on servers", "Enterprise data terms, private network, low cost", "Vendor dependence; region availability to confirm"),
              ("Front end", "Streamlit on the same Python engine", "Custom React app", "Built fast on tested code; nothing re-implemented", "Production needs login and an approvals backend")]
        st.dataframe(pd.DataFrame(TO, columns=["Area", "Chosen", "Alternative", "Why", "What it costs"]), hide_index=True, width="stretch", height=430)
    if EXPERT:
        with st.expander("🛠️ Developer view: engine configuration (defaults)", expanded=False):
            st.json({k_: (list(v) if isinstance(v, tuple) else v) for k_, v in config.T.__dict__.items()})
            st.markdown("Code: `src/ipm/` (scoring, engine, backtest, advisors, research, explain) · notebooks 01–03 · app: `app/app.py`.")


GUIDE_URL = "https://github.com/gauravsharma98765/wisdom-ipm/blob/main/docs/USER_GUIDE.md"

STRATEGY = {
    "purist": dict(
        icon="📏", idea="Apply WISDOM's written principles exactly as written, with conventional valuation limits.",
        steps=["Score each business 0–100 on six principles (growth, return on capital, steadiness, cash, debt, founder ownership).",
               "Rule out anything on WISDOM's “what we avoid” list: turnarounds, heavy debt, dependence on outside money, founders owning under 10%.",
               "Buy only if quality ≥ 55 **and** the stock can plausibly return **25%+ a year** over 3 years, valuing it at no more than **28×** earnings for the best businesses (22× / 16× / 10× for lower quality).",
               "Guardrails: max 40% in one stock, hold at least a year, never trim a top-quality (≥70) business just for price, wait after a sharp fall, build positions gradually.",
               "Money not invested stays in **cash** (6% a year)."],
        buys="High quality and clearly undervalued.", sells="A red flag appears, quality falls below 40, or expected return drops under 8% for a business below 70 quality.",
        good="Every position is fully justified by the principles; low turnover; smallest losses in crashes.",
        watch="Strict valuation limits mean it never owns expensive compounders like Amber, and idle cash drags returns.",
        best="An investor who wants every decision traceable to the written principles."),
    "compounder": dict(
        icon="💎", idea="The same principles, read generously: pay up for great businesses and give them time.",
        steps=["Same quality score, red-flag checks and 25% return target as the Purist.",
               "Allows **premium valuations**: up to **45×** earnings for top-quality businesses (30× / 18× / 10× for lower quality).",
               "Holds every position at least **2 years**, and never trims a business with quality ≥ 65 just because it looks expensive.",
               "Money not invested stays in cash."],
        buys="Good businesses even at a premium price.", sells="Only on red flags or falling quality, and only after 2 years.",
        good="Can own structural compounders (it buys Amber); closer to how WISDOM actually made its money.",
        watch="Paying more means deeper falls when sentiment turns; results depend on which multiple you allow.",
        best="Principle 4 taken seriously: 'willing to pay for durable, structural growth'."),
    "anchored": dict(
        icon="⚓", idea="Make exactly the Purist's stock decisions, but keep unused money in the Nifty 50 instead of cash.",
        steps=["Identical stock picks, sizes and sells to the Purist.",
               "Whatever isn't in a qualifying stock tracks the **Nifty 50**: 'if nothing is great, own the market'."],
        buys="Same as the Purist.", sells="Same as the Purist.",
        good="Removes cash drag; slightly beats the Nifty over this period.",
        watch="Falls further in crashes, because both the index and the stocks drop together (e.g. 2020).",
        best="A WISDOM that wants market exposure while it waits for great opportunities."),
    "momentum": dict(
        icon="📈", idea="A deliberately different architecture: ignore the principles and follow price trends.",
        steps=["Every quarter, look at each stock's **6-month return**.",
               "Hold the stocks whose 6-month return is **positive and beats the Nifty's**; split money equally between them (max 40% each).",
               "Everything else goes to cash. No financials, no research, no valuation."],
        buys="Stocks that have been rising faster than the market.", sells="Stocks whose trend has faded.",
        good="Best record over this period, and fully systematic.",
        watch="Trades about 5× more (tax and costs would bite), has no view on whether a business is worth owning, and results lean on a few big trends in 4 stocks.",
        best="A challenger or screening signal, not a decision-maker for a concentrated, long-term book."),
}


def page_strategies():
    st.title("📘 Strategies explained")
    st.markdown("<div class='plain'>The app offers several <b>advisors</b>: different ways of turning the same data into buy / hold / sell advice. "
                "They all use the same stocks, the same prices and financials, and the same simulation (quarterly decisions, trades at the next day's price, "
                "0.25% cost per trade, tax ignored). Only the <b>decision logic</b> differs.</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='small' style='margin-top:6px'>📖 Full user guide: <a href='{GUIDE_URL}' target='_blank'>docs/USER_GUIDE.md</a></div>", unsafe_allow_html=True)
    with st.spinner("Loading results…"):
        res = {k: advisor_bt(k) for k in ["purist", "compounder", "anchored", "momentum"]}
    nifty, _ = benchmarks(res["purist"][0].index)
    sn = B.stats(nifty)
    st.write("")
    for k in ["purist", "compounder", "anchored", "momentum"]:
        a, x = AD.ADVISORS[k], STRATEGY[k]
        s = B.stats(res[k][0])
        with st.container(border=True):
            h1, h2 = st.columns([3, 2])
            with h1:
                st.markdown(f"### {x['icon']} {a['name']}")
                st.markdown(f"<div class='plain'><i>{x['idea']}</i></div>", unsafe_allow_html=True)
            with h2:
                m = st.columns(3)
                m[0].metric("Return / yr", f"{s['CAGR']:.1%}", f"{(s['CAGR'] - sn['CAGR']) * 100:+.1f} vs Nifty")
                m[1].metric("Worst fall", f"{s['maxDD']:.0%}")
                m[2].metric("Trades", f"{len(res[k][1])}")
            l, r = st.columns([3, 2])
            with l:
                st.markdown("**How it decides**")
                st.markdown("\n".join(f"{i}. {t}" for i, t in enumerate(x["steps"], 1)))
            with r:
                st.markdown(f"**Buys:** {x['buys']}  \n**Sells:** {x['sells']}")
                st.markdown(f"✅ **Strength:** {x['good']}  \n⚠️ **Watch out:** {x['watch']}  \n🎯 **Best for:** {x['best']}")
    with st.container(border=True):
        st.markdown("### 🛠️ Your custom advisor")
        st.markdown("Built on **Design your own advisor**: start from a one-click scenario and change any rule (return target, valuation limits, "
                    "quality bars, position size, holding period, falling-knife filter, cash or Nifty for spare money). It then appears in "
                    "*Compare advisors* and *Analyse a stock* like the others.")
        st.page_link(PAGES["lab"], label="Design your own advisor", icon="🧪")
    st.markdown(f"<div class='callout'><b>Which should I trust?</b> None blindly. Four stocks over eight years can't prove skill: one stock (Amber) "
                f"drives most differences. Use the advisors to see <i>how much each assumption matters</i>, then choose per stock on "
                f"<b>Compare advisors</b> and record your reasoning. The Nifty 50 returned {sn['CAGR']:.1%} a year over the same period.</div>",
                unsafe_allow_html=True)


def page_log():
    st.title("📒 Decision log")
    log = st.session_state.log
    if not log:
        st.info("Nothing recorded yet. Approve or override a suggestion on **Analyse a stock**, or adopt a plan on **Compare advisors**.")
        return
    df = pd.DataFrame(log)
    st.dataframe(df, hide_index=True, width="stretch")
    c1, c2 = st.columns([1, 4])
    c1.download_button("⬇️ Download (CSV)", df.to_csv(index=False), "wisdom_decision_log.csv", "text/csv")
    if c2.button("Clear log"):
        st.session_state.log = []
        st.rerun()
    st.caption("Overrides are recorded with a reason. Over time, the log shows where human judgment and the rules disagree.")


import os  # noqa: E402
START = os.environ.get("WISDOM_PAGE", "home")   # lets tests (or a link) open a specific page
PAGES = {
    "home": st.Page(page_home, title="Home", icon="🏠", default=START == "home", url_path="home"),
    "advisors": st.Page(page_advisors, title="Compare advisors", icon="🧭", url_path="advisors", default=START == "advisors"),
    "stock": st.Page(page_stock, title="Analyse a stock", icon="🔎", url_path="stock", default=START == "stock"),
    "lab": st.Page(page_lab, title="Design your own advisor", icon="🧪", url_path="lab", default=START == "lab"),
    "insights": st.Page(page_insights, title="Investor insights", icon="📊", url_path="insights", default=START == "insights"),
    "how": st.Page(page_how, title="How it works", icon="🏗️", url_path="how", default=START == "how"),
    "strategies": st.Page(page_strategies, title="Strategies explained", icon="📘", url_path="strategies", default=START == "strategies"),
    "log": st.Page(page_log, title="Decision log", icon="📒", url_path="log", default=START == "log"),
}
st.navigation({"": [PAGES["home"]], "Decide": [PAGES["advisors"], PAGES["stock"], PAGES["lab"], PAGES["log"]],
               "Understand": [PAGES["strategies"], PAGES["insights"], PAGES["how"]]}).run()
