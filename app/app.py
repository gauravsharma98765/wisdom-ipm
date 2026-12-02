"""WISDOM Intelligent Portfolio Manager: interactive app for an investment manager.

Run from the repo root:   streamlit run app/app.py
Data comes from <repo>/data (built by notebooks 01-03). Without the WISDOM trade ledger the app runs in
"public mode": advisors, engine, backtests and sliders work on public data; holdings-based views are hidden.
"""
from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import numpy as np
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

DATA = settings.DATA
TICKERS = B.TICKERS
NAME = {"AMBER": "Amber", "DBL": "DBL", "WELSPUN": "Welspun", "ZEE": "Zee"}
FULLNAME = {"AMBER": "Amber Enterprises", "DBL": "Dilip Buildcon", "WELSPUN": "Welspun Living", "ZEE": "Zee Entertainment"}
NAVY, GREY, INK = "#1f3a5f", "#9ca3af", "#111827"
ACTIONS = ["NONE", "BUY", "ADD", "HOLD", "TRIM", "EXIT"]
BADGE = {"BUY": ("#e7f5ee", "#166534"), "ADD": ("#e8f0fb", "#1e40af"), "HOLD": ("#f1f5f9", "#334155"),
         "TRIM": ("#fdf3e3", "#92400e"), "EXIT": ("#fdecec", "#991b1b"), "NONE": ("#f8fafc", "#94a3b8")}
HEAT = ["#f1f5f9", "#166534", "#3b82f6", "#cbd5e1", "#d97706", "#b91c1c"]
RESEARCH_DATE = pd.Timestamp("2026-05-20")
BASE_EXIT_PE = config.T.exit_pe

st.set_page_config(page_title="WISDOM Portfolio Manager", page_icon="📈", layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stDataFrame {font-family: 'Inter', -apple-system, Helvetica, sans-serif;}
.block-container {padding-top: 1.2rem; max-width: 1400px;}
.hero {background: linear-gradient(120deg, #0f223d 0%, #1f3a5f 60%, #2b4f7e 100%); color: #fff; border-radius: 16px;
       padding: 28px 32px; margin-bottom: 18px;}
.hero h1 {color:#fff; font-size: 2.0rem; margin: 0 0 6px 0; font-weight: 700;}
.hero p {color: #dbe4f0; margin: 0; font-size: 1.02rem;}
.hero .pill {display:inline-block; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.25);
             border-radius: 999px; padding: 3px 12px; margin: 10px 8px 0 0; font-size: .82rem; color:#fff;}
.card {background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px 18px; height:100%;
       box-shadow: 0 1px 2px rgba(16,24,40,.04), 0 2px 8px rgba(16,24,40,.04);}
.card h4 {margin:0 0 4px 0; font-size:1.02rem; color:#111827;}
.card .sub {color:#6b7280; font-size:.84rem; margin-bottom:10px;}
.card .big {font-size:1.55rem; font-weight:700; color:#111827;}
.card .muted {color:#6b7280; font-size:.8rem;}
.badge {display:inline-block; padding:3px 10px; border-radius:999px; font-weight:600; font-size:.78rem; letter-spacing:.02em;}
.qbar {background:#eef2f7; border-radius:999px; height:8px; width:100%; margin:6px 0 2px 0;}
.qbar > div {background:#1f3a5f; height:8px; border-radius:999px;}
.step {border-left:3px solid #1f3a5f; padding:6px 0 6px 14px; margin:8px 0;}
.step b {color:#1f3a5f;}
table.cmp {width:100%; border-collapse:collapse; font-size:.9rem;}
table.cmp th {text-align:left; color:#6b7280; font-weight:600; border-bottom:2px solid #111827; padding:8px 6px;}
table.cmp td {border-bottom:1px solid #eef0f3; padding:9px 6px; vertical-align:top;}
.small {font-size:.78rem; color:#6b7280;}
div[data-testid="stExpander"] details summary p {font-weight:600;}
.stTabs [data-baseweb="tab-list"] {gap: 4px;}
.stTabs [data-baseweb="tab"] {padding: 8px 14px; border-radius: 8px 8px 0 0;}
</style>""", unsafe_allow_html=True)


def badge(action: str) -> str:
    bg, fg = BADGE.get(action, BADGE["NONE"])
    label = "NO POSITION" if action == "NONE" else action
    return f"<span class='badge' style='background:{bg};color:{fg}'>{label}</span>"


def pct(x, signed=True, nd=0):
    if x is None or x != x:
        return "n/a"
    return f"{x:+.{nd}%}" if signed else f"{x:.{nd}%}"


# ------------------------------------------------------------------ data
def ensure_public_data():
    need_px = not all((DATA / f"px_{t}.csv").exists() for t in TICKERS + ["NIFTY50"])
    need_f = not (DATA / "fundamentals" / "AMBER_pl.csv").exists()
    if need_px or need_f:
        import subprocess
        with st.spinner("First start: downloading public prices and financials (about 30 seconds)…"):
            if need_px:
                subprocess.run([sys.executable, str(ROOT / "src" / "prices.py"), str(DATA)], timeout=300, check=False)
            if need_f:
                subprocess.run([sys.executable, str(ROOT / "src" / "fetch_fundamentals.py"), str(DATA / "fundamentals")],
                               timeout=300, check=False)


ensure_public_data()


@st.cache_data(show_spinner=False)
def load_prices():
    return {t: pd.read_csv(DATA / f"px_{t}.csv", index_col=0, parse_dates=True) for t in TICKERS + ["NIFTY50"]}


@st.cache_resource(show_spinner=False)
def load_fundamentals():
    return ({t: F.annual(DATA / "fundamentals", t) for t in TICKERS},
            {t: F.promoter(DATA / "fundamentals", t) for t in TICKERS})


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


def quarter_dates():
    out = []
    for m in pd.date_range("2018-09-30", LATEST, freq="ME"):
        if m.month in (3, 6, 9, 12):
            d = CAL[CAL <= m]
            if len(d):
                out.append(d[-1])
    if out[-1] != LATEST:
        out.append(LATEST)
    return out


QD = quarter_dates()

# ------------------------------------------------------------------ sidebar: portfolio + custom advisor
with st.sidebar:
    st.markdown("### Your portfolio")
    opts = ["Fresh portfolio (all cash)", "Enter my own weights"] if PUBLIC_MODE else \
        ["WISDOM's actual holdings", "Fresh portfolio (all cash)", "Enter my own weights"]
    book_mode = st.radio("Advice is given for", opts, index=0, label_visibility="collapsed")
    my_w = None
    if book_mode == "Enter my own weights":
        st.caption("Current weight of each stock in your portfolio (the rest is cash). Held for over a year is assumed.")
        ed = st.data_editor(pd.DataFrame({"Stock": [NAME[t] for t in TICKERS], "Weight %": [25.0, 25.0, 10.0, 0.0]}),
                            hide_index=True, disabled=["Stock"], key="my_weights",
                            column_config={"Weight %": st.column_config.NumberColumn(min_value=0, max_value=100, step=1, format="%.0f%%")})
        tot = ed["Weight %"].sum()
        my_w = {t: (v / max(tot, 100.0)) for t, v in zip(TICKERS, ed["Weight %"])}
        if tot > 100:
            st.warning(f"Weights add to {tot:.0f}%; scaled to 100%.")

    st.divider()
    st.markdown("### Custom advisor settings")
    st.caption("Your own version of the rules. Used by the **Custom** advisor, the Decision desk and the Backtest lab.")
    method = st.radio("Valuation method", ["B: revenue × normal margin", "A: 3-year average EPS"], index=0,
                      help="B is fairer to businesses that are still scaling (Principle 4).")
    valuation = "v2" if method.startswith("B") else "v1"
    hurdle = st.slider("Minimum expected return to buy (% a year)", 10, 40, 25, 1) / 100
    top_pe = st.slider("Exit P/E allowed for top quality (≥70)", 15, 90, 28, 1, help="The decisive setting. Amber traded at 40–90×.")
    pe_scale = st.slider("Scale exit P/E for other quality tiers", 0.5, 3.0, 1.0, 0.05)
    q_buy = st.slider("Quality needed to buy", 30, 90, 55, 1)
    q_hold = st.slider("Quality needed to keep holding", 10, 70, 40, 1)
    with st.expander("More guardrails"):
        trim_cagr = st.slider("Trim if expected return below (% a year)", 0, 20, 8, 1) / 100
        max_w = st.slider("Max weight in one stock (%)", 10, 100, 40, 5) / 100
        min_hold = st.slider("Minimum hold (quarters)", 0, 8, 4, 1)
        exempt_q = st.slider("No valuation-trim when quality ≥ (101 = off)", 50, 101, 70, 1)
        step = st.slider("Max weight change per quarter (%)", 5, 100, 15, 5) / 100
        dip = st.toggle("Falling-knife filter", value=True, help="After a >20% fall in 6 months, buy only if quality ≥ 70")
        idle_index = st.toggle("Park idle money in the Nifty", value=False)
    use_research = st.toggle("Use research overlay (from May-2026)", value=bool(RESEARCH), disabled=not RESEARCH)

exit_pe = ((70, float(top_pe)),) + tuple((t, p * pe_scale) for t, p in BASE_EXIT_PE[1:])
KW = dict(buy_cagr=hurdle, trim_cagr=trim_cagr, exit_pe=exit_pe, min_quality_buy=float(q_buy),
          min_quality_hold=float(q_hold), max_weight=max_w, min_hold_qtrs=int(min_hold),
          trim_exempt_quality=float(exempt_q), max_weight_step=step, dip_filter=dip)
KW_KEY = tuple(sorted(KW.items()))
IDLE = "index" if idle_index else "cash"


def adv_key_kw(k):
    """Settings for each advisor: built-in ones are fixed; 'custom' follows the sidebar."""
    if k == "custom":
        return KW_KEY, valuation, IDLE
    return tuple(sorted(AD.merged_kw(k).items())), "v2", AD.ADVISORS[k]["idle"]


ADV_ORDER = ["purist", "compounder", "anchored", "momentum", "custom"]
ADV_NAME = {**{k: v["name"] for k, v in AD.ADVISORS.items()}, "custom": "Custom (your settings)"}


# ------------------------------------------------------------------ engine helpers
def book_at(asof):
    if book_mode == "WISDOM's actual holdings" and not PUBLIC_MODE:
        led = LEDGER[LEDGER.date <= asof]
        qty = led.groupby("ticker").signed_qty.sum()
        mv = {t: max(qty.get(t, 0.0), 0.0) * float(PX[t]["Close"].loc[:asof].iloc[-1]) for t in TICKERS}
        tot = sum(mv.values())
        w = {t: mv[t] / tot if tot else 0.0 for t in TICKERS}
        last = led[led.side == "BUY"].groupby("ticker").date.max()
        age = {t: int((asof - last[t]).days / 91) if t in last else 99 for t in TICKERS}
        return w, age
    if book_mode == "Enter my own weights" and my_w:
        return dict(my_w), {t: 99 for t in TICKERS}
    return {t: 0.0 for t in TICKERS}, {t: 99 for t in TICKERS}


def rules_decisions(asof, kw_key, val, research_on):
    w, age = book_at(asof)
    with B.with_thresholds(**dict(kw_key)):
        ev = {}
        for t in TICKERS:
            c = PX[t]["Close"].loc[:asof]
            back = c.loc[:asof - pd.Timedelta(days=182)]
            tr = c.iloc[-1] / back.iloc[-1] - 1 if len(back) else 0.0
            ev[t] = evaluate(t, A_[t], P_[t], PX[t], asof, tr, val)
        overlay = {t: v["overlay"] for t, v in RESEARCH.items()} if (research_on and asof >= RESEARCH_DATE) else None
        decs = decide(asof, ev, w, age, overlay)
    return {d.ticker: d for d in decs}, w


def advice_at(asof, k):
    """{ticker: dict(action, target, reason)} for any advisor."""
    w, _ = book_at(asof)
    if k == "momentum":
        out = {}
        for t, v in AD.momentum_targets(PX, asof).items():
            held = w[t] > 1e-4
            act = ("ADD" if v["target"] > w[t] + 1e-4 else "HOLD") if (held and v["target"] > 0) else \
                  ("BUY" if v["target"] > 0 else ("EXIT" if held else "NONE"))
            out[t] = dict(action=act, target=v["target"], reason=v["reason"])
        return out
    kw_key, val, idle = adv_key_kw(k)
    decs, _ = rules_decisions(asof, kw_key, val, use_research)
    return {t: dict(action=d.action, target=d.target_weight, reason=d.reason + (" · idle money in Nifty" if idle == "index" else ""))
            for t, d in decs.items()}


@st.cache_data(show_spinner=False)
def run_rules_bt(kw_key, val, idle):
    with B.with_thresholds(**dict(kw_key)):
        nav, trades, decs, _ = B.run(DATA, valuation=val, idle=idle)
    grid = pd.DataFrame([dict(date=d.date, ticker=d.ticker, action=d.action, quality=d.quality,
                              exp_cagr=d.exp_cagr, reason=d.reason) for d in decs])
    return nav, trades, grid


@st.cache_data(show_spinner=False)
def run_mom_bt():
    return AD.run_momentum(DATA)


def advisor_bt(k):
    if k == "momentum":
        nav, tr = run_mom_bt()
        return nav, tr
    nav, tr, _ = run_rules_bt(*adv_key_kw(k))
    return nav, tr


def benchmarks(index):
    nifty = PX["NIFTY50"]["Close"].reindex(index).ffill()
    ew = pd.concat([PX[t]["Close"].reindex(index).ffill() for t in TICKERS], axis=1)
    return nifty / nifty.iloc[0] * 100, (ew / ew.bfill().iloc[0]).mean(axis=1) * 100


def record(date, stock, engine, final, decision, reason, source):
    st.session_state.setdefault("log", []).append(dict(date=str(pd.Timestamp(date).date()), stock=stock, advisor=source,
                                                       suggested=engine, final=final, decision=decision, reason=reason))


# ------------------------------------------------------------------ header
mode_pill = "Public mode · no WISDOM holdings loaded" if PUBLIC_MODE else "Full mode · WISDOM holdings + verified research"
st.markdown(f"""<div class='hero'>
<h1>WISDOM Intelligent Portfolio Manager</h1>
<p>Turns WISDOM's written investment principles into transparent buy / hold / sell advice for Amber, DBL, Welspun and Zee.
Code makes every number and decision · AI reads research and explains · <b>you decide</b>.</p>
<span class='pill'>Prices to {LATEST:%d %b %Y}</span><span class='pill'>5 advisors to compare</span><span class='pill'>{mode_pill}</span>
</div>""", unsafe_allow_html=True)

t_start, t_adv, t_desk, t_lab, t_ins, t_arch = st.tabs(
    ["🏠 Start here", "🧭 Compare advisors", "📋 Decision desk", "🧪 Backtest lab", "📊 Investor insights", "🏗️ Architecture & trade-offs"])

# ================================================================== START HERE
with t_start:
    c = st.columns(4)
    feats = [("🧭 Compare advisors", "Five decision architectures, from strict principles to pure price trend. See each one's track record and today's advice, then pick whose advice to follow, stock by stock."),
             ("📋 Decision desk", "Any quarter since 2018. Open a stock to see exactly why: quality by principle, avoid-list checks, the 25% test step by step, verified research quotes and an AI explanation."),
             ("✍️ Your view", "Disagree with the engine? Enter your own growth, margin and exit multiple for a stock and see the expected return recalculated. Then approve or override, with a reason."),
             ("🧪 Backtest lab", "Every rule is a slider in the sidebar. Move one and the 2018–2026 backtest re-runs in under a second, against the Nifty and the default rules.")]
    for col, (h, b) in zip(c, feats):
        col.markdown(f"<div class='card'><h4>{h}</h4><div class='sub'>{b}</div></div>", unsafe_allow_html=True)
    st.markdown("#### Five things to try (about 10 minutes)")
    steps = [
        ("Would the rules have bought Amber?", "In the sidebar, raise <i>Exit P/E allowed for top quality</i> from 28× to 35× and open <b>Backtest lab</b>. The engine starts buying Amber and the return rises. Try 40×: it falls again. With four stocks there's no single right number."),
        ("Pick between advisors.", "Open <b>Compare advisors</b>. The Momentum advisor has the best record but trades 5× more and ignores the business. The Compounder owns Amber. Choose an advisor per stock and adopt the plan."),
        ("Question a decision.", "In <b>Decision desk</b>, open Amber. The engine says EXIT: free cash flow negative while debt rose 86%. Read the AI explanation and the counter-argument."),
        ("Enter your own view.", "Still in Amber, set growth to 25%, margin to 3% and exit P/E to 60× under <i>Your view</i>. See whether Amber clears the 25% hurdle on your assumptions."),
        ("Go back in time.", "Set the decision date to <b>28 Jun 2019</b> with <i>WISDOM's actual holdings</i>. Compare the engine's advice with what WISDOM actually did in the next three months."),
    ]
    for i, (h, b) in enumerate(steps, 1):
        st.markdown(f"<div class='step'><b>{i}. {h}</b><br><span class='small' style='font-size:.9rem;color:#374151'>{b}</span></div>", unsafe_allow_html=True)
    st.markdown("#### Where you give input")
    st.markdown(
        "- **Sidebar → Your portfolio:** get advice for WISDOM's real holdings, an empty portfolio, or **weights you type in**.\n"
        "- **Sidebar → Custom advisor settings:** your own hurdle, valuation limits, quality bars and guardrails. This becomes the *Custom* advisor.\n"
        "- **Compare advisors → Build your plan:** choose which advisor to follow for each stock, add a note, adopt.\n"
        "- **Decision desk → Your view:** your own growth, margin and exit-multiple assumptions for any stock.\n"
        "- **Decision desk → Your decision:** approve or override each suggestion (overrides need a reason). Everything lands in a downloadable **decision log**.")

# ================================================================== COMPARE ADVISORS
with t_adv:
    st.markdown("##### Five ways to turn the same data into advice")
    st.caption("Built-in advisors use fixed settings; *Custom* follows your sidebar. All share the same simulation: quarterly decisions, "
               "next-day execution, 0.25% cost each way, idle cash at 6% a year (or the Nifty). Tax is ignored for all.")
    results = {k: advisor_bt(k) for k in ADV_ORDER}
    nifty, ew = benchmarks(results["purist"][0].index)
    sn = B.stats(nifty)
    cols = st.columns(5)
    for col, k in zip(cols, ADV_ORDER):
        nav, tr = results[k]
        s = B.stats(nav)
        meta = AD.ADVISORS.get(k, dict(tagline="Your own sidebar settings", how="Every rule set by you in the sidebar."))
        diff = (s["CAGR"] - sn["CAGR"]) * 100
        col.markdown(f"""<div class='card'><h4>{ADV_NAME[k]}</h4><div class='sub'>{meta['tagline']}</div>
<div class='big'>{s['CAGR']:.1%}</div><div class='muted'>a year · <b style='color:{"#166534" if diff >= 0 else "#991b1b"}'>{diff:+.1f} pp</b> vs Nifty</div>
<div class='muted' style='margin-top:6px'>Worst fall {s['maxDD']:.0%} · Sharpe {s['sharpe']:.2f} · {len(tr)} trades</div></div>""", unsafe_allow_html=True)

    long = pd.concat([results[k][0].rename("value").to_frame().assign(series=ADV_NAME[k]) for k in ADV_ORDER]
                     + [nifty.rename("value").to_frame().assign(series="Nifty 50")]).reset_index(names="date")
    dom = [ADV_NAME[k] for k in ADV_ORDER] + ["Nifty 50"]
    rng = ["#1f3a5f", "#3b82f6", "#16a34a", "#d97706", "#9333ea", "#111827"]
    chart = alt.Chart(long).mark_line(strokeWidth=2).encode(
        x=alt.X("date:T", title=None), y=alt.Y("value:Q", scale=alt.Scale(type="log"), title="Value of 100 (log scale)"),
        color=alt.Color("series:N", scale=alt.Scale(domain=dom, range=rng), legend=alt.Legend(orient="top", title=None)),
        strokeDash=alt.condition(alt.datum.series == "Nifty 50", alt.value([5, 3]), alt.value([0])),
        tooltip=["series", alt.Tooltip("date:T"), alt.Tooltip("value:Q", format=".1f")])
    st.altair_chart(chart.properties(height=320), width="stretch")
    with st.expander("How each advisor works, and who it suits"):
        for k in ADV_ORDER[:-1]:
            a = AD.ADVISORS[k]
            st.markdown(f"**{a['name']}:** {a['how']} *Suits:* {a['suits']}")
        st.markdown("**Custom (your settings):** whatever you set in the sidebar.")
        st.info("Reading the results: Momentum's record is the best here, but it is 4 stocks over 8 years, it trades about 5× more "
                "(short-term capital-gains tax would eat into it), and it gives no view on whether a business is worth owning. "
                "Index-Anchored beats the Nifty slightly but falls further in crashes. Results depend heavily on one stock, Amber.")

    st.markdown("##### Today's advice from each advisor")
    asof_adv = LATEST
    adv_today = {k: advice_at(asof_adv, k) for k in ADV_ORDER}
    w_now, _ = book_at(asof_adv)
    head = "".join(f"<th>{ADV_NAME[k]}</th>" for k in ADV_ORDER)
    body = ""
    for t in TICKERS:
        cells = "".join(f"<td>{badge(adv_today[k][t]['action'])}<br><span class='small'>target {adv_today[k][t]['target']:.0%}</span></td>" for k in ADV_ORDER)
        body += f"<tr><td><b>{NAME[t]}</b><br><span class='small'>now {w_now[t]:.0%}</span></td>{cells}</tr>"
    st.markdown(f"<table class='cmp'><tr><th>Stock</th>{head}</tr>{body}</table>", unsafe_allow_html=True)
    st.caption(f"As of {asof_adv:%d %b %Y}, for: {book_mode}. Hover-free summary; see Decision desk for full reasoning.")

    st.markdown("##### Build your plan: choose whose advice to follow")
    plan = []
    pc = st.columns(4)
    for col, t in zip(pc, TICKERS):
        with col:
            st.markdown(f"<div class='card'><h4>{NAME[t]}</h4><div class='sub'>{FULLNAME[t]}</div></div>", unsafe_allow_html=True)
            k = st.selectbox("Follow", ADV_ORDER, format_func=lambda x: ADV_NAME[x], key=f"plan_{t}")
            a = adv_today[k][t]
            st.markdown(f"{badge(a['action'])} → target **{a['target']:.0%}**", unsafe_allow_html=True)
            st.caption(a["reason"])
            note = st.text_input("Your note (optional)", key=f"plan_note_{t}")
            plan.append(dict(Stock=NAME[t], Advisor=ADV_NAME[k], Action=a["action"], **{"Target weight": a["target"]}, Note=note))
    pdf = pd.DataFrame(plan)
    tot = pdf["Target weight"].sum()
    st.markdown(f"**Your plan:** {tot:.0%} in these stocks, {max(0, 1 - tot):.0%} in cash" + (" (over 100%: scale down)" if tot > 1 else ""))
    if st.button("✅ Adopt this plan", type="primary"):
        for r in plan:
            record(asof_adv, r["Stock"], r["Action"], r["Action"], "Adopted plan", r["Note"], r["Advisor"])
        st.success("Plan recorded in the decision log (Decision desk tab).")
    st.download_button("Download plan (CSV)", pdf.to_csv(index=False), "wisdom_plan.csv", "text/csv")

# ================================================================== DECISION DESK
with t_desk:
    c1, c2, c3 = st.columns([1, 1.3, 2])
    date_opts = {d.strftime("%d %b %Y"): d for d in QD[::-1]}
    asof = date_opts[c1.selectbox("Decision date", list(date_opts), index=0)]
    desk_adv = c2.selectbox("Advisor logic", ["purist", "compounder", "anchored", "custom"], index=0, format_func=lambda x: ADV_NAME[x])
    c3.markdown(f"<div class='small' style='padding-top:6px'>Only information <b>public on this date</b> is used: annual results count "
                f"60 days after year-end. Research overlay applies from 20 May 2026. Portfolio: <b>{book_mode}</b>.</div>", unsafe_allow_html=True)
    kw_key_d, val_d, _ = adv_key_kw(desk_adv)
    decs, w = rules_decisions(asof, kw_key_d, val_d, use_research)
    hurdle_d = dict(kw_key_d).get("buy_cagr", config.T.buy_cagr)

    cards = st.columns(4)
    for col, t in zip(cards, TICKERS):
        d = decs[t]
        q = d.quality if d.quality == d.quality else 0
        col.markdown(f"""<div class='card'><h4>{NAME[t]} &nbsp;{badge(d.action)}</h4>
<div class='sub'>now {w[t]:.0%} → target {d.target_weight:.0%}</div>
<div class='muted'>Quality {q:.0f}/100</div><div class='qbar'><div style='width:{q:.0f}%'></div></div>
<div class='muted'>Expected return <b>{pct(d.exp_cagr)}</b> a year (hurdle {hurdle_d:.0%})</div>
<div class='small' style='margin-top:8px'>{d.reason}</div></div>""", unsafe_allow_html=True)

    if book_mode == "WISDOM's actual holdings" and not PUBLIC_MODE:
        nxt = LEDGER[(LEDGER.date > asof) & (LEDGER.date <= asof + pd.Timedelta(days=91))]
        if len(nxt):
            s = nxt.pivot_table(index="ticker", columns="side", values="amt", aggfunc="sum").fillna(0) / 1e7
            s.index = [NAME[t] for t in s.index]
            st.markdown("**What WISDOM actually did in the next 3 months** (₹ crore), to compare with the engine")
            st.dataframe(s.style.format("{:.2f}"), width="content")
        elif asof < LEDGER.date.max():
            st.caption("WISDOM made no trades in the 3 months after this date.")

    st.markdown("##### Inside each decision")
    for t in TICKERS:
        d = decs[t]
        e = d.details or {}
        with st.expander(f"{NAME[t]} · {d.action} · {d.reason}"):
            if not e:
                st.write("Not enough published history at this date.")
                continue
            left, right = st.columns([1, 1.25])
            with left:
                parts = pd.DataFrame({"Principle": ["Growth", "Return on capital", "Durability", "Cash generation", "Balance sheet", "Founder stake"],
                                      "Points": [e["q_growth"], e["q_returns"], e["q_durability"], e["q_cash"], e["q_balance"], e["q_alignment"]],
                                      "Max": [20, 25, 10, 15, 20, 10]})
                base = alt.Chart(parts).encode(y=alt.Y("Principle:N", sort=None, title=None))
                ch = (base.mark_bar(color="#e5e7eb", cornerRadiusEnd=4).encode(x=alt.X("Max:Q", title="points"))
                      + base.mark_bar(color=NAVY, cornerRadiusEnd=4).encode(x="Points:Q", tooltip=["Principle", alt.Tooltip("Points:Q", format=".1f"), "Max"]))
                st.markdown(f"**Quality {d.quality:.0f}/100 by principle**")
                st.altair_chart(ch.properties(height=200), width="stretch")
                st.markdown("**Avoid-list checks**")
                st.markdown("\n".join(f"- ❌ {g}" for g in d.gates) if d.gates else "- ✅ All passed (turnaround, leverage, outside capital, founder stake)")
            with right:
                s = e.get("snap", {})
                st.markdown(f"**Key facts (latest published year)** · revenue growth {pct(s.get('rev_cagr_3y'))}/yr · "
                            f"ROCE {pct(e.get('roce3'), False)} · debt/equity {s.get('de', float('nan')):.2f}× · "
                            f"FCF 3 yrs ₹{s.get('fcf_3y', float('nan')):,.0f} cr · promoter {pct(s.get('promoter'), False)}")
                fwd = e["target_price"] / e["exit_pe"] if e.get("exit_pe") else float("nan")
                st.markdown(
                    f"**The 25% test** · normal EPS ₹{e['norm_eps']:.1f} (price ₹{e['price']:,.0f} = **{e['pe_now']:.0f}×**) → "
                    f"grow {e['growth_used']:.0%}/yr for 4 yrs → ₹{fwd:.1f} → × exit P/E {e['exit_pe']:.0f}× = "
                    f"**₹{e['target_price']:,.0f}** in 3 yrs → **{pct(d.exp_cagr)} a year** vs hurdle {hurdle_d:.0%}")

                # ---------------- your view
                a = A_[t][A_[t].avail <= asof]
                rev = float(a.revenue.iloc[-1])
                margin0 = float(max((a.pat / a.revenue).tail(5).median(), 0.0))
                ok = a[(a.eps > 0) & (a.pat > 0)]
                shares = float((ok.pat / ok.eps).iloc[-1]) if len(ok) else float("nan")
                st.markdown("**✍️ Your view** (same formula, your assumptions)")
                v1, v2, v3 = st.columns(3)
                g_u = v1.number_input("Growth % / yr", -20.0, 60.0, round(e["growth_used"] * 100, 1), 1.0, key=f"g_{t}_{asof.date()}") / 100
                m_u = v2.number_input("Net margin %", 0.0, 40.0, round(margin0 * 100, 2), 0.25, key=f"m_{t}_{asof.date()}") / 100
                pe_u = v3.number_input("Exit P/E ×", 5.0, 150.0, float(round(e["exit_pe"])), 1.0, key=f"pe_{t}_{asof.date()}")
                if shares == shares and shares > 0:
                    tgt_u = rev * (1 + g_u) ** 4 * m_u / shares * pe_u
                    cagr_u = (tgt_u / e["price"]) ** (1 / 3) - 1 if tgt_u > 0 else -1
                    verdict = "clears" if cagr_u >= hurdle_d else "does not clear"
                    color = "#166534" if cagr_u >= hurdle_d else "#991b1b"
                    st.markdown(f"Fair value in 3 yrs **₹{tgt_u:,.0f}** → expected **<span style='color:{color}'>{pct(cagr_u)} a year</span>**, "
                                f"which **{verdict}** the {hurdle_d:.0%} hurdle (engine: {pct(d.exp_cagr)}).", unsafe_allow_html=True)

            ri = RESEARCH.get(t) if asof >= RESEARCH_DATE else None
            if ri:
                ev_ = ri["evidence"]
                st.markdown(f"**Broker research (verified quotes)** · broker view **{ev_['analyst_view'].get('rating') or 'no rating'}** · "
                            f"{ev_['audit']['kept']} points verified, {ev_['audit']['dropped']} dropped")
                if ri["overlay"].get("veto_buy"):
                    st.warning(f"Research blocks new buying: {ri['overlay']['veto_buy']}")
                flags = pd.DataFrame(ev_["red_flags"])
                if len(flags):
                    st.dataframe(flags[["category", "severity", "statement", "page", "quote"]], hide_index=True, width="stretch")
                try:
                    from ipm import explain as X
                    ex = X.explain(d, ri, DATA / "research_llm", allow_call=False)
                    if ex is None and st.button("Explain this decision with Claude", key=f"gen_{t}_{asof.date()}",
                                                help="Calls the local Claude CLI; every number is checked against the decision record"):
                        with st.spinner("Asking Claude and checking every number…"):
                            ex = X.explain(d, ri, DATA / "research_llm", allow_call=True)
                    if ex:
                        st.markdown(f"**Plain-English explanation** · _{ex['source']}_")
                        st.info(ex["summary"])
                        for k_ in ex["key_drivers"]:
                            st.markdown(f"- {k_}")
                        st.markdown(f"**What would change it:** {ex['what_would_change_it']}")
                        st.markdown(f"**Best argument against:** {ex['counterpoint']}")
                except Exception as err:
                    st.caption(f"Explanation unavailable: {err}")

            st.markdown("**Your decision**")
            a1, a2, a3 = st.columns([1, 1, 2.2])
            choice = a1.radio("Approve?", ["Approve", "Override"], key=f"ap_{t}_{asof.date()}", horizontal=True)
            new_action = a2.selectbox("Override to", ACTIONS[1:], key=f"ov_{t}_{asof.date()}", disabled=choice == "Approve")
            note = a3.text_input("Reason (required for overrides)", key=f"nt_{t}_{asof.date()}")
            if st.button("Record decision", key=f"rec_{t}_{asof.date()}"):
                if choice == "Override" and not note.strip():
                    st.error("Please give a reason for the override.")
                else:
                    record(asof, NAME[t], d.action, d.action if choice == "Approve" else new_action, choice, note, ADV_NAME[desk_adv])
                    st.success("Recorded.")

    if st.session_state.get("log"):
        st.markdown("##### Decision log")
        log = pd.DataFrame(st.session_state["log"])
        st.dataframe(log, hide_index=True, width="stretch")
        st.download_button("Download log (CSV)", log.to_csv(index=False), "wisdom_decision_log.csv", "text/csv")

# ================================================================== BACKTEST LAB
with t_lab:
    st.markdown("Your sidebar settings (**Custom** advisor) against the default rules, the Nifty 50 and holding all four stocks equally. "
                "Jul 2018 to the latest price; only data public at each date.")
    nav, trades, grid = run_rules_bt(KW_KEY, valuation, IDLE)
    nav0, _, _ = run_rules_bt(*adv_key_kw("purist"))
    nifty, ew = benchmarks(nav.index)
    series = {"Your settings": nav, "Default rules (Purist)": nav0, "Nifty 50": nifty, "Equal-weight buy & hold": ew}
    stats = pd.DataFrame({k: B.stats(v) for k, v in series.items()}).T
    s_you, s_n = stats.loc["Your settings"], stats.loc["Nifty 50"]
    m = st.columns(4)
    m[0].metric("Your return / yr", f"{s_you.CAGR:.1%}", f"{(s_you.CAGR - s_n.CAGR) * 100:+.1f} pp vs Nifty")
    m[1].metric("Worst fall", f"{s_you.maxDD:.0%}", f"Nifty {s_n.maxDD:.0%}", delta_color="off")
    m[2].metric("Sharpe", f"{s_you.sharpe:.2f}", f"Nifty {s_n.sharpe:.2f}", delta_color="off")
    bought = sorted({NAME[t] for t in trades[trades.side == "BUY"].ticker})
    m[3].metric("Trades", f"{len(trades)}", ", ".join(bought) or "nothing bought", delta_color="off")
    long = pd.concat([v.rename("value").to_frame().assign(series=k) for k, v in series.items()]).reset_index(names="date")
    line = alt.Chart(long).mark_line(strokeWidth=2).encode(
        x=alt.X("date:T", title=None), y=alt.Y("value:Q", scale=alt.Scale(type="log"), title="Value of 100 (log scale)"),
        color=alt.Color("series:N", scale=alt.Scale(domain=list(series), range=[NAVY, "#93c5fd", INK, GREY]), legend=alt.Legend(orient="top", title=None)),
        strokeDash=alt.condition(alt.datum.series == "Nifty 50", alt.value([5, 3]), alt.value([0])),
        tooltip=["series", alt.Tooltip("date:T"), alt.Tooltip("value:Q", format=".1f")])
    st.altair_chart(line.properties(height=320), width="stretch")
    st.markdown("**What your settings decided each quarter**")
    g = grid.assign(Stock=grid.ticker.map(NAME), Quarter=grid.date.dt.strftime("%Y-%m"))
    heat = alt.Chart(g).mark_rect(stroke="white", strokeWidth=1.5, cornerRadius=2).encode(
        x=alt.X("Quarter:O", title=None, axis=alt.Axis(labelAngle=-90, labelFontSize=9)), y=alt.Y("Stock:N", title=None),
        color=alt.Color("action:N", scale=alt.Scale(domain=ACTIONS, range=HEAT), legend=alt.Legend(orient="top", title=None)),
        tooltip=["Stock", "Quarter", "action", alt.Tooltip("quality:Q", format=".0f"), alt.Tooltip("exp_cagr:Q", format="+.0%"), "reason"])
    st.altair_chart(heat.properties(height=170), width="stretch")
    with st.expander(f"Every trade with its reason ({len(trades)})"):
        st.dataframe(trades.assign(ticker=trades.ticker.map(NAME), amount=trades.amount.round(1)), hide_index=True, width="stretch")
    st.caption("Four stocks over eight years tests the logic, not skill. Tip: raise the top-tier exit P/E above ~35× to see Amber bought; "
               "notice the result does not rise steadily.")

# ================================================================== INVESTOR INSIGHTS
with t_ins:
    st.markdown("What ten years of WISDOM's trades show (analysis as of 14 Jan 2026). Method in notebook 01 and the write-up.")
    k = st.columns(4)
    for col, (lab, val, sub) in zip(k, [("Profit", "₹88.1 cr", "on ₹68.7 cr invested"), ("Annual return (XIRR)", "27.5%", "money-weighted"),
                                        ("vs Nifty 50", "+14.6%", "per year, same cash flows"), ("From Amber", "84%", "of total profit")]):
        col.markdown(f"<div class='card'><div class='muted'>{lab}</div><div class='big'>{val}</div><div class='muted'>{sub}</div></div>", unsafe_allow_html=True)
    st.write("")
    sc_path = DATA / "scorecard_portfolio.csv"
    if sc_path.exists():
        sc = pd.read_csv(sc_path)
        bars = alt.Chart(sc).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("dimension:N", sort=None, title=None), x=alt.X("score:Q", scale=alt.Scale(domain=[0, 10]), title="score (0–10)"),
            color=alt.condition(alt.datum.score >= 6, alt.value(NAVY), alt.value(GREY)), tooltip=["dimension", "evidence", alt.Tooltip("score:Q", format=".1f")])
        st.markdown("**Investor scorecard**")
        st.altair_chart(bars.properties(height=240), width="stretch")
    figs = ROOT / "docs" / "figures"
    cols = st.columns(2)
    for i, (f, cap) in enumerate([("01_performance.png", "Profit by stock and return vs Nifty"), ("05_timing.png", "Did buying and selling help?"),
                                  ("03_exposure.png", "Portfolio value by stock"), ("04_holding.png", "How long money stayed invested")]):
        if (figs / f).exists():
            cols[i % 2].image(str(figs / f), caption=cap, width="stretch")
    st.markdown("**How this shaped the engine:** keep the strengths (stock selection, cutting losers fast) and add guardrails for the "
                "weaknesses: a 40% position cap, a one-year minimum hold and no valuation-trim of high-quality compounders, and a falling-knife filter.")

# ================================================================== ARCHITECTURE
with t_arch:
    st.markdown("##### The system as built")
    st.graphviz_chart("""
    digraph G {
      rankdir=LR; bgcolor="transparent"; node [shape=box, style="rounded,filled", fillcolor="white", color="#111827", fontname="Helvetica", fontsize=11];
      edge [color="#4b5563", fontname="Helvetica", fontsize=9];
      subgraph cluster_src { label="Sources"; color="#d1d5db"; fontname="Helvetica";
        trades [label="WISDOM trades", fillcolor="#f3f4f6"]; prices [label="Exchange prices", fillcolor="#f3f4f6"];
        filings [label="Company filings", fillcolor="#f3f4f6"]; reports [label="Broker research", fillcolor="#f3f4f6"]; }
      subgraph cluster_cloud { label="WISDOM private cloud · India region"; color="#1f3a5f"; style=dashed; fontname="Helvetica"; fontcolor="#1f3a5f";
        load [label="Loaders\\nreconcile or stop"]; store [label="Point-in-time store\\n(encrypted)", shape=cylinder];
        quant [label="Quant layer\\nquality · avoid list · 25% test"];
        adv [label="Advisors\\nPurist · Compounder · Index · Momentum · Custom"];
        engine [label="Decision engine\\n+ guardrails", fillcolor="#1f3a5f", fontcolor="white"];
        verify [label="Verification\\nquotes · numbers"]; ui [label="PM app\\nchoose · approve · override"]; audit [label="Audit log", shape=cylinder]; }
      llm [label="Claude (private endpoint)\\nreads research · explains", color="#1f3a5f"];
      trades -> load; prices -> load; filings -> load; reports -> load; load -> store; store -> quant -> adv -> engine -> ui -> audit;
      store -> llm [label="research text only"]; llm -> verify -> engine; engine -> llm [label="decision record\\n(no holdings)", style=dashed];
    }""", width="stretch")

    st.markdown("##### System architectures WISDOM could choose from")
    arch = pd.DataFrame([
        ("A. Rules engine + verified AI (built)", "Principles coded as transparent rules; AI only reads research and explains; code checks every quote and number; human approves",
         "Fully auditable and repeatable; hallucinations can't reach decisions; works with tiny data", "Rigid; only as good as the thresholds; misses what rules don't capture", "Regulated, high-conviction investors who must explain every decision"),
        ("B. RAG + LLM analyst", "Retrieve filings and research per question; an LLM drafts the investment view; human decides",
         "Uses far more unstructured information; flexible questions", "Harder to verify; answers can vary run to run; needs a large, clean corpus", "Research teams wanting faster reading and first drafts"),
        ("C. Quant / factor model", "Score many stocks on factors (quality, value, momentum) and build portfolios statistically (Momentum advisor is a simple example)",
         "Systematic, scalable, easy to backtest", "Needs many stocks and years; ignores business judgment; higher turnover and tax", "Broad universes, not a 4-stock concentrated book"),
        ("D. Multi-step AI agents", "Agents fetch data, analyse, propose trades and monitor holdings, with human sign-off",
         "Automates the workflow end to end", "Most failure modes; needs strict tool limits, step caps and evaluation before trust", "Later stage, once A is trusted and evaluated"),
    ], columns=["Architecture", "How it works", "Strengths", "Weaknesses", "Best for"])
    st.dataframe(arch, hide_index=True, width="stretch")
    st.caption("Recommendation: start with A (built here), add B-style retrieval as the research corpus grows, and use C only as a "
               "challenger or screening input, never as the decision-maker for a concentrated book.")

    st.markdown("##### Key design decisions and their trade-offs")
    TO = [
        ("Decision engine", "Transparent rules from the written principles", "ML model or LLM agent deciding", "Explainable and repeatable; 4 stocks is too little data to train on", "Rigid; conventional limits never buy Amber"),
        ("Role of the LLM", "Reads research and explains; never calculates or decides", "LLM decides or sizes", "Keeps hallucination away from costly decisions", "Less 'intelligence' in the decision itself"),
        ("Research processing", "Whole-report extraction with page-cited quotes", "RAG (chunk, embed, retrieve)", "Short reports; whole-document context; easy to verify", "Doesn't scale to thousands of documents"),
        ("Hallucination control", "Code checks every quote and every number", "Trust the model / human review only", "Wrong facts can't reach engine or PM", "Fuzzy matching can rarely misjudge a quote"),
        ("Data timing", "Point-in-time (results usable 60 days after year-end)", "Latest restated data", "No look-ahead bias", "More plumbing; filing dates approximated"),
        ("Decision frequency", "Quarterly, after results season", "Daily / event-driven", "Fits a 1–20 year investor; low turnover", "Slower to react between results"),
        ("Idle money", "Choice: cash (Purist) or Nifty (Index-Anchored)", "Always cash", "Shows the cash-drag trade-off openly", "Index version falls further in crashes"),
        ("Reproducibility", "LLM outputs cached by input hash", "Live calls every time", "Same input → same answer; auditable", "Cache goes stale if prompt/model change (key includes both)"),
        ("Privacy", "Trades and holdings never sent to the LLM", "Full context for richer explanations", "Proprietary data stays inside WISDOM", "Explanations can't mention position size"),
        ("Cloud", "Amazon Bedrock (Claude) + S3, India region", "Self-hosted model / always-on servers", "Enterprise data terms, private network, low cost", "Vendor dependence; region availability to confirm"),
        ("Front end", "Streamlit on the same engine", "Custom React app", "Built fast on tested code; nothing re-implemented", "Single-user; production needs login and approvals backend"),
    ]
    st.dataframe(pd.DataFrame(TO, columns=["Area", "Chosen", "Alternative", "Why", "What it costs"]), hide_index=True, width="stretch", height=430)
    c1, c2 = st.columns(2)
    c1.markdown("**AI is used for**\n- Reading broker reports: evidence per principle and red flags, each with page and exact quote\n"
                "- Explaining each decision in plain English, including the best counter-argument")
    c2.markdown("**AI is not used for**\n- Any number, ratio or valuation\n- Any buy/sell decision or position size\n- Seeing WISDOM's trades or holdings")
