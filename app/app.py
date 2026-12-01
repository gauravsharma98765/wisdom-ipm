"""WISDOM Intelligent Portfolio Manager: interactive app for an investment manager.

Run from the repo root:   streamlit run app/app.py
Data comes from <repo>/data (built by notebooks 01-03). Without the WISDOM trade ledger the app runs in
"public mode": the engine, backtest and sliders work on public data; holdings-based views are hidden.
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
from ipm import backtest as B  # noqa: E402
from ipm import config  # noqa: E402
from ipm.engine import decide, evaluate  # noqa: E402

DATA = settings.DATA
TICKERS = B.TICKERS
NAME = {"AMBER": "Amber", "DBL": "DBL", "WELSPUN": "Welspun", "ZEE": "Zee"}
NAVY, GREY, INK = "#1f3a5f", "#8a8a8a", "#111111"
ACTIONS = ["NONE", "BUY", "ADD", "HOLD", "TRIM", "EXIT"]
ACTION_COL = ["#eeeeee", "#1f3a5f", "#5b7aa3", "#c9d3e0", "#b0b0b0", "#3d3d3d"]
RESEARCH_DATE = pd.Timestamp("2026-05-20")      # broker reports are dated 15-19 May 2026
BASE_EXIT_PE = config.T.exit_pe

st.set_page_config(page_title="WISDOM Portfolio Manager", layout="wide")
st.markdown("""<style>
  .block-container {padding-top: 1.6rem;}
  h1, h2, h3 {letter-spacing: -0.01em;}
  [data-testid="stMetricValue"] {font-size: 1.6rem;}
  div[data-testid="stExpander"] details summary p {font-weight: 600;}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ data
def ensure_public_data():
    """On a fresh machine (e.g. a cloud deployment) download the PUBLIC inputs the engine needs:
    prices (Yahoo Finance) and fundamentals (Screener.in). No WISDOM data is needed for this."""
    need_px = not all((DATA / f"px_{t}.csv").exists() for t in TICKERS + ["NIFTY50"])
    need_f = not (DATA / "fundamentals" / "AMBER_pl.csv").exists()
    if need_px or need_f:
        import subprocess
        with st.spinner("First start: downloading public prices and financials (about 30 seconds)…"):
            # separate processes: the download libraries' threads can stall inside Streamlit's script thread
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
    """Verified research evidence + overlay. Uses only cached LLM outputs (no live calls here)."""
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


# ------------------------------------------------------------------ sidebar: assumptions
st.sidebar.title("Assumptions")
st.sidebar.caption("Every rule the engine applies. Change any value and the decisions and backtest update.")
with st.sidebar:
    method = st.radio("Valuation method", ["B: revenue × normal margin", "A: 3-year average EPS"], index=0,
                      help="B is fairer to businesses that are still scaling (Principle 4).")
    valuation = "v2" if method.startswith("B") else "v1"
    st.markdown("**Return hurdle (Principle 1.2)**")
    hurdle = st.slider("Minimum expected return to buy, % a year", 10, 40, 25, 1) / 100
    trim_cagr = st.slider("Trim if expected return below, % a year", 0, 20, 8, 1) / 100
    st.markdown("**Premium valuation (Principle 4)**")
    top_pe = st.slider("Exit P/E allowed for top quality (≥70)", 15, 90, 28, 1,
                       help="The decisive setting. Amber traded at 40–90× earnings.")
    pe_scale = st.slider("Scale exit P/E for other tiers", 0.5, 3.0, 1.0, 0.05)
    st.markdown("**Quality bars**")
    q_buy = st.slider("Quality needed to buy", 30, 90, 55, 1)
    q_hold = st.slider("Quality needed to keep holding", 10, 70, 40, 1)
    st.markdown("**Guardrails from the trade analysis**")
    max_w = st.slider("Max weight in one stock, %", 10, 100, 40, 5) / 100
    min_hold = st.slider("Minimum hold, quarters", 0, 8, 4, 1)
    exempt_q = st.slider("No valuation-trim when quality ≥", 50, 101, 70, 1, help="101 = rule off")
    step = st.slider("Max weight change per quarter, %", 5, 100, 15, 5) / 100
    dip = st.toggle("Falling-knife filter", value=True, help="After a >20% fall in 6 months, buy only if quality ≥ 70")
    use_research = st.toggle("Use research overlay (from May-2026)", value=bool(RESEARCH), disabled=not RESEARCH)

exit_pe = ((70, float(top_pe)),) + tuple((t, p * pe_scale) for t, p in BASE_EXIT_PE[1:])
KW = dict(buy_cagr=hurdle, trim_cagr=trim_cagr, exit_pe=exit_pe, min_quality_buy=float(q_buy),
          min_quality_hold=float(q_hold), max_weight=max_w, min_hold_qtrs=int(min_hold),
          trim_exempt_quality=float(exempt_q), max_weight_step=step, dip_filter=dip)
KW_KEY = tuple(sorted(KW.items()))
DEFAULT_KEY = tuple(sorted(dict(
    buy_cagr=0.25, trim_cagr=0.08, exit_pe=BASE_EXIT_PE, min_quality_buy=55.0, min_quality_hold=40.0, max_weight=0.40,
    min_hold_qtrs=4, trim_exempt_quality=70.0, max_weight_step=0.15, dip_filter=True).items()))
if KW_KEY != DEFAULT_KEY:
    st.sidebar.info("Custom assumptions active.")


# ------------------------------------------------------------------ engine helpers
def book_at(asof):
    """WISDOM's actual weights and quarters since last buy, from the trade ledger."""
    led = LEDGER[LEDGER.date <= asof]
    qty = led.groupby("ticker").signed_qty.sum()
    mv = {t: max(qty.get(t, 0.0), 0.0) * float(PX[t]["Close"].loc[:asof].iloc[-1]) for t in TICKERS}
    tot = sum(mv.values())
    w = {t: mv[t] / tot if tot else 0.0 for t in TICKERS}
    last = led[led.side == "BUY"].groupby("ticker").date.max()
    age = {t: int((asof - last[t]).days / 91) if t in last else 99 for t in TICKERS}
    return w, age


def decisions_at(asof, kw_key, valuation, actual_book, use_research):
    kw = dict(kw_key)
    with B.with_thresholds(**kw):
        ev = {}
        for t in TICKERS:
            c = PX[t]["Close"].loc[:asof]
            back = c.loc[:asof - pd.Timedelta(days=182)]
            tr = c.iloc[-1] / back.iloc[-1] - 1 if len(back) else 0.0
            ev[t] = evaluate(t, A_[t], P_[t], PX[t], asof, tr, valuation)
        if actual_book and not PUBLIC_MODE:
            w, age = book_at(asof)
        else:
            w, age = {t: 0.0 for t in TICKERS}, {t: 99 for t in TICKERS}
        overlay = {t: v["overlay"] for t, v in RESEARCH.items()} if (use_research and asof >= RESEARCH_DATE) else None
        decs = decide(asof, ev, w, age, overlay)
    return decs, w, age


@st.cache_data(show_spinner=False)
def run_backtest(kw_key, valuation):
    with B.with_thresholds(**dict(kw_key)):
        nav, trades, decs, _ = B.run(DATA, valuation=valuation)
    grid = pd.DataFrame([dict(date=d.date, ticker=d.ticker, action=d.action, quality=d.quality,
                              exp_cagr=d.exp_cagr, target_weight=d.target_weight, reason=d.reason) for d in decs])
    return nav, trades, grid


def benchmarks(index):
    nifty = PX["NIFTY50"]["Close"].reindex(index).ffill()
    ew = pd.concat([PX[t]["Close"].reindex(index).ffill() for t in TICKERS], axis=1)
    return nifty / nifty.iloc[0] * 100, (ew / ew.bfill().iloc[0]).mean(axis=1) * 100


def pct(x, signed=True):
    return "n/a" if x is None or x != x else (f"{x:+.0%}" if signed else f"{x:.0%}")


# ------------------------------------------------------------------ header
st.title("WISDOM Intelligent Portfolio Manager")
st.caption("Rules-first decisions from WISDOM's investment principles · AI reads research and explains, code verifies · "
           "a person approves every decision." + ("  **Public mode:** WISDOM holdings not loaded." if PUBLIC_MODE else ""))

tab_desk, tab_lab, tab_insights, tab_arch = st.tabs(["Decision desk", "Backtest lab", "Investor insights", "Architecture & trade-offs"])

# ================================================================== DECISION DESK
with tab_desk:
    qd = quarter_dates()
    c1, c2, c3 = st.columns([1.2, 1.4, 2])
    date_opts = {d.strftime("%d %b %Y"): d for d in qd[::-1]}
    asof = date_opts[c1.selectbox("Decision date", list(date_opts), index=0)]
    book_opt = c2.radio("Portfolio", ["WISDOM's actual holdings", "Fresh portfolio (all cash)"],
                        index=1 if PUBLIC_MODE else 0, disabled=PUBLIC_MODE, horizontal=False)
    actual = book_opt.startswith("WISDOM")
    c3.markdown("The engine uses **only information public on this date**: annual results count from 60 days after "
                "year-end. Research overlay applies from 20 May 2026, the date of the broker reports.")

    decs, w, age = decisions_at(asof, KW_KEY, valuation, actual, use_research)
    rows = []
    for d in decs:
        rows.append({"Stock": NAME[d.ticker], "Current weight": w[d.ticker], "Suggestion": d.action,
                     "Target weight": d.target_weight, "Quality (0-100)": d.quality,
                     "Expected return / yr": d.exp_cagr, "Reason": d.reason})
    tbl = pd.DataFrame(rows)
    st.dataframe(tbl.style.format({"Current weight": "{:.0%}", "Target weight": "{:.0%}", "Quality (0-100)": "{:.0f}",
                                   "Expected return / yr": "{:+.0%}"}, na_rep="–"),
                 hide_index=True, width="stretch")

    if actual and not PUBLIC_MODE:
        nxt = LEDGER[(LEDGER.date > asof) & (LEDGER.date <= asof + pd.Timedelta(days=91))]
        if len(nxt):
            s = nxt.pivot_table(index="ticker", columns="side", values="amt", aggfunc="sum").fillna(0) / 1e7
            s.index = [NAME[t] for t in s.index]
            st.markdown("**What WISDOM actually did in the next 3 months** (₹ crore), to compare with the engine:")
            st.dataframe(s.style.format("{:.2f}"), width="content")
        elif asof < LEDGER.date.max():
            st.caption("WISDOM made no trades in the 3 months after this date.")

    st.subheader("Inside each decision")
    for d in decs:
        e = d.details or {}
        with st.expander(f"{NAME[d.ticker]}  ·  {d.action}  ·  {d.reason}", expanded=False):
            if not e:
                st.write("Not enough published history at this date.")
                continue
            left, right = st.columns([1, 1.2])
            with left:
                st.markdown("**Quality score by principle**")
                parts = pd.DataFrame({
                    "Principle": ["Growth", "Return on capital", "Durability", "Cash generation", "Balance sheet", "Founder stake"],
                    "Points": [e["q_growth"], e["q_returns"], e["q_durability"], e["q_cash"], e["q_balance"], e["q_alignment"]],
                    "Max": [20, 25, 10, 15, 20, 10]})
                base = alt.Chart(parts).encode(y=alt.Y("Principle:N", sort=None, title=None))
                chart = (base.mark_bar(color="#e6e6e6").encode(x=alt.X("Max:Q", title="points"))
                         + base.mark_bar(color=NAVY).encode(x="Points:Q", tooltip=["Principle", alt.Tooltip("Points:Q", format=".1f"), "Max"]))
                st.altair_chart(chart.properties(height=210), width="stretch")
                st.metric("Quality", f"{d.quality:.0f} / 100", help=f"Buy bar {q_buy}, hold bar {q_hold}")
                st.markdown("**Avoid-list checks**")
                if d.gates:
                    for g in d.gates:
                        st.markdown(f"- ❌ {g}")
                else:
                    st.markdown("- ✅ All passed (turnaround, leverage, outside capital, founder stake)")
            with right:
                s = e.get("snap", {})
                st.markdown("**Key financials (latest published year)**")
                st.markdown(
                    f"- Revenue growth, 3 yrs: **{pct(s.get('rev_cagr_3y'))}** a year\n"
                    f"- Return on capital (3-yr avg): **{pct(e.get('roce3'), False)}**\n"
                    f"- Debt / equity: **{s.get('de', float('nan')):.2f}×** · interest cover **{s.get('int_cover', float('nan')):.1f}×**\n"
                    f"- Free cash flow, last 3 yrs: **₹{s.get('fcf_3y', float('nan')):,.0f} cr**\n"
                    f"- Promoter holding: **{pct(s.get('promoter'), False)}**")
                fwd = e["target_price"] / e["exit_pe"] if e.get("exit_pe") else float("nan")
                st.markdown("**The 25% test, step by step**")
                st.markdown(
                    f"1. Normal earnings per share today: **₹{e['norm_eps']:.1f}** (price ₹{e['price']:,.0f}, "
                    f"so **{e['pe_now']:.0f}×** earnings)\n"
                    f"2. Grow at **{e['growth_used']:.0%}** a year for 4 years (cap depends on quality) → **₹{fwd:.1f}**\n"
                    f"3. × exit P/E **{e['exit_pe']:.0f}×** → fair value in 3 years **₹{e['target_price']:,.0f}**\n"
                    f"4. Expected return = (fair value ÷ price)^(1/3) − 1 = **{pct(d.exp_cagr)} a year** vs hurdle **{hurdle:.0%}**")
                need = e["price"] * (1 + hurdle) ** 3 / fwd if fwd and fwd > 0 else float("nan")
                if d.exp_cagr == d.exp_cagr and d.exp_cagr < hurdle and need == need:
                    st.caption(f"To clear the hurdle, the exit multiple would need to be about **{need:.0f}×**.")

            ri = RESEARCH.get(d.ticker) if asof >= RESEARCH_DATE else None
            if ri:
                ev_ = ri["evidence"]
                st.markdown(f"**Broker research (verified quotes)** · broker view: "
                            f"**{ev_['analyst_view'].get('rating') or 'no rating'}** · "
                            f"{ev_['audit']['kept']} points verified, {ev_['audit']['dropped']} dropped")
                if ri["overlay"].get("veto_buy"):
                    st.warning(f"Research blocks new buying: {ri['overlay']['veto_buy']}")
                flags = pd.DataFrame(ev_["red_flags"])
                if len(flags):
                    st.dataframe(flags[["category", "severity", "statement", "page", "quote"]], hide_index=True, width="stretch")
                try:
                    from ipm import explain as X
                    ex = X.explain(d, ri, DATA / "research_llm", allow_call=False)
                    key = f"gen_{d.ticker}_{asof.date()}"
                    if ex is None and st.button("Explain this decision with Claude", key=key,
                                                help="Calls the local Claude CLI; every number is checked against the record"):
                        with st.spinner("Asking Claude and checking every number…"):
                            ex = X.explain(d, ri, DATA / "research_llm", allow_call=True)
                    if ex:
                        st.markdown(f"**Plain-English explanation** · _{ex['source']}_")
                        st.info(ex["summary"])
                        for k in ex["key_drivers"]:
                            st.markdown(f"- {k}")
                        st.markdown(f"**What would change it:** {ex['what_would_change_it']}")
                        st.markdown(f"**Best argument against:** {ex['counterpoint']}")
                except Exception as err:  # explanation is optional
                    st.caption(f"Explanation unavailable: {err}")

            st.markdown("**Your decision**")
            a1, a2, a3 = st.columns([1, 1, 2.2])
            choice = a1.radio("Approve?", ["Approve", "Override"], key=f"ap_{d.ticker}_{asof.date()}", horizontal=True)
            new_action = a2.selectbox("Override to", ACTIONS[1:], key=f"ov_{d.ticker}_{asof.date()}",
                                      disabled=choice == "Approve")
            note = a3.text_input("Reason (required for overrides)", key=f"nt_{d.ticker}_{asof.date()}")
            if st.button("Record decision", key=f"rec_{d.ticker}_{asof.date()}"):
                if choice == "Override" and not note.strip():
                    st.error("Please give a reason for the override.")
                else:
                    st.session_state.setdefault("log", []).append(dict(
                        date=asof.date(), stock=NAME[d.ticker], engine=d.action,
                        final=d.action if choice == "Approve" else new_action, decision=choice, reason=note,
                        assumptions="default" if KW_KEY == DEFAULT_KEY else "custom"))
                    st.success("Recorded.")

    if st.session_state.get("log"):
        st.subheader("Decision log")
        log = pd.DataFrame(st.session_state["log"])
        st.dataframe(log, hide_index=True, width="stretch")
        st.download_button("Download log (CSV)", log.to_csv(index=False), "wisdom_decision_log.csv", "text/csv")

# ================================================================== BACKTEST LAB
with tab_lab:
    st.markdown("Quarterly decisions from **Jul 2018** to the latest price, using only data public at each date. "
                "Trades at the next day's close, 0.25% cost each way, idle cash earns 6%. Change the assumptions in the sidebar.")
    nav, trades, grid = run_backtest(KW_KEY, valuation)
    nav0, _, _ = run_backtest(DEFAULT_KEY, "v2")
    nifty, ew = benchmarks(nav.index)
    series = {"Your settings": nav, "Default settings (Method B)": nav0, "Nifty 50": nifty, "Equal-weight buy & hold": ew}
    stats = pd.DataFrame({k: B.stats(v) for k, v in series.items()}).T
    m1, m2, m3, m4 = st.columns(4)
    s_you, s_n = stats.loc["Your settings"], stats.loc["Nifty 50"]
    m1.metric("Your return / yr", f"{s_you.CAGR:.1%}", f"{(s_you.CAGR - s_n.CAGR) * 100:+.1f} pp vs Nifty")
    m2.metric("Worst fall", f"{s_you.maxDD:.0%}", f"Nifty {s_n.maxDD:.0%}", delta_color="off")
    m3.metric("Sharpe", f"{s_you.sharpe:.2f}", f"Nifty {s_n.sharpe:.2f}", delta_color="off")
    bought = sorted({NAME[t] for t in trades[trades.side == "BUY"].ticker})
    m4.metric("Trades", f"{len(trades)}", ", ".join(bought) or "nothing bought", delta_color="off")

    long = pd.concat([v.rename("value").to_frame().assign(series=k) for k, v in series.items()]).reset_index(names="date")
    line = alt.Chart(long).mark_line().encode(
        x=alt.X("date:T", title=None), y=alt.Y("value:Q", scale=alt.Scale(type="log"), title="Value of 100 (log scale)"),
        color=alt.Color("series:N", scale=alt.Scale(domain=list(series), range=[NAVY, "#9fb3cc", INK, GREY]), legend=alt.Legend(orient="top", title=None)),
        strokeDash=alt.condition(alt.datum.series == "Nifty 50", alt.value([5, 3]), alt.value([0])),
        tooltip=["series", alt.Tooltip("date:T"), alt.Tooltip("value:Q", format=".1f")])
    st.altair_chart(line.properties(height=330), width="stretch")
    st.dataframe(stats[["CAGR", "vol", "maxDD", "sharpe"]].rename(columns={"CAGR": "Return / yr", "vol": "Volatility", "maxDD": "Worst fall", "sharpe": "Sharpe"})
                 .style.format({"Return / yr": "{:.1%}", "Volatility": "{:.1%}", "Worst fall": "{:.0%}", "Sharpe": "{:.2f}"}), width="stretch")

    st.markdown("**What the engine decided each quarter**")
    g = grid.assign(Stock=grid.ticker.map(NAME), Quarter=grid.date.dt.strftime("%Y-%m"))
    heat = alt.Chart(g).mark_rect(stroke="white", strokeWidth=1).encode(
        x=alt.X("Quarter:O", title=None, axis=alt.Axis(labelAngle=-90, labelFontSize=9)),
        y=alt.Y("Stock:N", title=None),
        color=alt.Color("action:N", scale=alt.Scale(domain=ACTIONS, range=ACTION_COL), legend=alt.Legend(orient="top", title=None)),
        tooltip=["Stock", "Quarter", "action", alt.Tooltip("quality:Q", format=".0f"), alt.Tooltip("exp_cagr:Q", format="+.0%"), "reason"])
    st.altair_chart(heat.properties(height=170), width="stretch")
    with st.expander(f"Every trade with its reason ({len(trades)})"):
        st.dataframe(trades.assign(ticker=trades.ticker.map(NAME), amount=trades.amount.round(1)), hide_index=True, width="stretch")
    st.caption("Four stocks over eight years is a test of the logic, not proof of skill. Try raising the top-tier exit P/E "
               "above ~35× to see the engine start buying Amber, and notice the result does not rise steadily.")

# ================================================================== INVESTOR INSIGHTS
with tab_insights:
    st.markdown("What ten years of WISDOM's trades show (analysis as of 14 Jan 2026). Full method in notebook 01 and the write-up.")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Profit", "₹88.1 cr", "on ₹68.7 cr invested", delta_color="off")
    k2.metric("Annual return (XIRR)", "27.5%")
    k3.metric("vs Nifty 50, per year", "+14.6%")
    k4.metric("Share of profit from Amber", "84%")
    sc_path = DATA / "scorecard_portfolio.csv"
    if sc_path.exists():
        sc = pd.read_csv(sc_path)
        bars = alt.Chart(sc).mark_bar().encode(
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
    st.markdown("**How this shaped the engine:** keep the strengths (stock selection, cutting losers fast) and add guardrails "
                "for the weaknesses: a 40% position cap (concentration), a one-year minimum hold and no valuation-trim of "
                "high-quality compounders (Amber sold early), and a falling-knife filter (buying after falls).")

# ================================================================== ARCHITECTURE
with tab_arch:
    st.markdown("### How the system is built")
    st.graphviz_chart("""
    digraph G {
      rankdir=LR; bgcolor="transparent"; node [shape=box, style="filled", fillcolor="white", color="#111111", fontname="Helvetica", fontsize=11];
      edge [color="#3d3d3d", fontname="Helvetica", fontsize=9];
      subgraph cluster_src { label="Sources"; color="#bbbbbb"; fontname="Helvetica";
        trades [label="WISDOM trades\\n(custodian feed)", fillcolor="#f4f4f4"];
        prices [label="Exchange prices", fillcolor="#f4f4f4"];
        filings [label="Company filings", fillcolor="#f4f4f4"];
        reports [label="Broker research", fillcolor="#f4f4f4"]; }
      subgraph cluster_cloud { label="WISDOM private cloud · India region"; color="#1f3a5f"; style=dashed; fontname="Helvetica"; fontcolor="#1f3a5f";
        load [label="Loaders\\nreconcile or stop"];
        store [label="Point-in-time store\\n(encrypted, dated by\\npublication date)", shape=cylinder];
        quant [label="Quant layer\\nquality · avoid list ·\\n25% return test"];
        engine [label="Decision engine\\n+ guardrails", fillcolor="#1f3a5f", fontcolor="white"];
        verify [label="Verification code\\nquotes · numbers"];
        ui [label="PM app\\napprove / override"];
        audit [label="Audit log", shape=cylinder]; }
      llm [label="Claude (private endpoint)\\nreads research, explains", color="#1f3a5f"];
      trades -> load; prices -> load; filings -> load; reports -> load; load -> store; store -> quant -> engine -> ui -> audit;
      store -> llm [label="research text only"]; llm -> verify -> engine; engine -> llm [label="decision record\\n(no holdings)", style=dashed];
    }""", width="stretch")

    st.markdown("### Key design decisions and their trade-offs")
    TO = [
        ("Decision engine", "Transparent rules built from the written principles", "Machine learning or an LLM agent deciding trades",
         "Every decision is explainable and repeatable, and 4 stocks is far too little data to train a model.", "Rigid: conventional limits never let it buy Amber; thresholds are judgment calls."),
        ("Role of the LLM", "Reads research and explains decisions; never calculates or decides", "LLM makes or sizes decisions",
         "Contains hallucination risk where mistakes are costly.", "Less 'intelligence' in the decision itself; quality depends on the extraction prompt."),
        ("Research processing", "Whole-report structured extraction with page-cited quotes", "RAG: chunk, embed, retrieve",
         "Reports are 4–9 pages; whole-document reading keeps context and is simpler to verify.", "Does not scale to thousands of documents; at scale, add retrieval per principle with the same verification."),
        ("Hallucination control", "Code checks every quote on its page and every number against the decision record", "Trust the model / human review only",
         "Wrong facts cannot reach the engine or the PM.", "Fuzzy quote matching (80% of 4-word chunks) can, rarely, accept a near-miss or reject a valid quote."),
        ("Data timing", "Point-in-time: results usable 60 days after year-end", "Use latest restated data",
         "No look-ahead bias, so the backtest is honest.", "More plumbing; filing dates are approximated by a fixed lag."),
        ("Decision frequency", "Quarterly, after results season", "Daily or event-driven",
         "Matches a 1–20 year investor and keeps turnover low.", "Slower to react to news between results."),
        ("Valuation", "Revenue × 5-year median margin, growth capped by quality", "Trailing P/E or DCF",
         "Fairer to businesses that are scaling; resistant to one-off years.", "Still conservative for structural compounders; the exit multiple drives the result."),
        ("Idle cash", "Hold cash when nothing qualifies", "Hold the index",
         "Pure expression of 'only great businesses'.", "Cash drag is the main reason the backtest trails Nifty. Planned change."),
        ("Reproducibility", "Cache LLM outputs by a hash of the input", "Call the model live every time",
         "Same input gives the same answer; cheaper; auditable.", "Cached answers go stale if prompts or models change (the cache key includes both)."),
        ("Privacy", "Trades and holdings never sent to the LLM", "Send full context for richer explanations",
         "Proprietary data stays inside WISDOM's boundary.", "Explanations can't reference position size or holding age."),
        ("Cloud", "Amazon Bedrock (Claude) + S3, India region, scheduled jobs", "Self-hosted open model / always-on servers",
         "Enterprise data terms, private connectivity, low running cost.", "Vendor dependence; regional model availability must be confirmed."),
        ("This app", "Streamlit on the same Python engine", "Custom React front end",
         "Built in hours on the tested engine; nothing re-implemented.", "Less polished, single-user; production needs auth and a proper approvals backend."),
    ]
    st.dataframe(pd.DataFrame(TO, columns=["Area", "Chosen", "Alternative", "Why chosen", "What it costs"]),
                 hide_index=True, width="stretch", height=470)
    st.markdown("### Where AI sits, and where it does not")
    c1, c2 = st.columns(2)
    c1.markdown("**AI is used for**\n- Reading broker reports: evidence per principle and red flags, each with page and exact quote\n"
                "- Explaining each decision in plain English, including the best counter-argument\n- Later: earnings-call summaries, review memos")
    c2.markdown("**AI is not used for**\n- Any number, ratio or valuation\n- Any buy/sell decision or position size\n"
                "- Seeing WISDOM's trades or holdings\n\nA verified serious red flag can only **block a new buy** or **ask for review**, never force a sale.")
