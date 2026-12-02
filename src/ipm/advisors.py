"""Alternative 'advisors': different decision architectures a PM can compare and choose between.

Rules-based advisors reuse the principles engine with different settings; the Momentum advisor is a
deliberately different architecture (price trend only, ignores the principles) as a contrast.
All share the same simulation conventions: quarterly decisions, execution at the next day's close,
25 bps per side, idle cash at 6% a year (or the Nifty for the Index-Anchored advisor).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest as B
from .config import T

BASE_EXIT_PE = T.exit_pe

ADVISORS = {
    "purist": dict(
        name="Principles Purist", kind="rules", idle="cash", kw={},
        tagline="WISDOM's principles, applied strictly",
        how="Quality score, avoid list and the 25% hurdle with conventional exit multiples (max 28×). Idle money in cash.",
        suits="An investor who wants every position fully justified by the written principles."),
    "compounder": dict(
        name="Quality Compounder", kind="rules", idle="cash",
        kw=dict(exit_pe=((70, 45.0), (55, 30.0), (40, 18.0), (0, 10.0)), trim_exempt_quality=65.0, min_hold_qtrs=8),
        tagline="Pays up for great businesses and holds longer",
        how="Same rules, but allows premium exit multiples (45× for top quality), holds at least 2 years and never trims quality ≥ 65 for valuation.",
        suits="Principle 4 read generously: paying for durable, structural growth."),
    "anchored": dict(
        name="Index-Anchored", kind="rules", idle="index", kw={},
        tagline="Same rules; idle money sits in the Nifty",
        how="Identical stock decisions to the Purist, but money not in qualifying stocks tracks the Nifty 50 instead of cash.",
        suits="Removes cash drag: 'if nothing is great, own the market'."),
    "momentum": dict(
        name="Momentum Quant", kind="momentum", idle="cash", kw={},
        tagline="Ignores the principles; follows price trends",
        how="Each quarter, hold the stocks whose 6-month return is positive and beats the Nifty, equally weighted (max 40% each).",
        suits="A contrast: a common quant architecture with no fundamentals or research."),
}


def merged_kw(adv_key: str) -> dict:
    return dict(ADVISORS[adv_key]["kw"])


# ---------------------------------------------------------------- momentum architecture
def _ret6m(series: pd.Series, d) -> float:
    s = series.loc[:d]
    back = s.loc[:pd.Timestamp(d) - pd.Timedelta(days=182)]
    return float(s.iloc[-1] / back.iloc[-1] - 1) if len(back) and len(s) else np.nan


def momentum_targets(px: dict, d, tickers=B.TICKERS) -> dict:
    """Target weights and reasons as of d."""
    n = _ret6m(px["NIFTY50"]["Close"], d)
    picks, info = [], {}
    for t in tickers:
        r = _ret6m(px[t]["Close"], d)
        ok = r == r and r > 0 and r > n
        info[t] = (r, ok)
        if ok:
            picks.append(t)
    w = min(1 / len(picks), T.max_weight) if picks else 0.0
    return {t: dict(target=w if info[t][1] else 0.0, ret6m=info[t][0], nifty6m=n,
                    reason=f"6-month return {info[t][0]:+.0%} vs Nifty {n:+.0%}" + (" → trend up, hold" if info[t][1] else " → no trend, stay out"))
            for t in tickers}


def run_momentum(data: Path, start="2018-06-30", end=None):
    px = {t: pd.read_csv(data / f"px_{t}.csv", index_col=0, parse_dates=True) for t in B.TICKERS + ["NIFTY50"]}
    end = pd.Timestamp(end) if end else min(p.index.max() for p in px.values())
    cal = px["NIFTY50"].loc[start:end].index
    close = pd.DataFrame({t: px[t]["Close"] for t in B.TICKERS}).reindex(cal).ffill()
    dmonths = {(d.year, d.month) for d in B.decision_dates(start, end)}
    cash, sh, nav, trades, pending = 100.0, {t: 0.0 for t in B.TICKERS}, [], [], None
    for i, day in enumerate(cal):
        if i:
            cash *= (1 + T.cash_yield) ** ((day - cal[i - 1]).days / 365)
        val = cash + sum(sh[t] * close.at[day, t] for t in B.TICKERS if close.at[day, t] == close.at[day, t])
        if pending is not None:
            for side in ("SELL", "BUY"):
                for t, tgt in pending.items():
                    p = close.at[day, t]
                    if p != p:
                        continue
                    cur = sh[t] * p / val
                    if side == "SELL" and cur > tgt + 1e-6:
                        amt = (cur - tgt) * val; sh[t] -= amt / p; cash += amt * (1 - T.cost_per_trade)
                        trades.append((day, t, "SELL", amt, "trend lost"))
                    if side == "BUY" and tgt > cur + 1e-6:
                        amt = min((tgt - cur) * val, cash / (1 + T.cost_per_trade))
                        if amt > 0:
                            sh[t] += amt / p; cash -= amt * (1 + T.cost_per_trade); trades.append((day, t, "BUY", amt, "trend up"))
            pending = None
            val = cash + sum(sh[t] * close.at[day, t] for t in B.TICKERS if close.at[day, t] == close.at[day, t])
        nav.append(val)
        last_of_month = i == len(cal) - 1 or cal[i + 1].month != day.month
        if (day.year, day.month) in dmonths and last_of_month and i < len(cal) - 1:
            pending = {t: v["target"] for t, v in momentum_targets(px, day).items()}
    return pd.Series(nav, index=cal, name="Momentum"), pd.DataFrame(trades, columns=["date", "ticker", "side", "amount", "reason"])
