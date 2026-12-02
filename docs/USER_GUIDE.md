# WISDOM Intelligent Portfolio Manager: user guide

**Live app:** https://wisdom-ipm.streamlit.app/ (no login needed)

This guide is for **investment managers and advisors**. Engineers should also read [section 8](#8-for-engineers).

> **First visit:** the free host puts the app to sleep when nobody uses it. If you see *"This app has gone to sleep"*, click **"Yes, get this app back up!"**. The first load then takes about 30 seconds while it downloads market data; after that it's fast.

---

## 1. What the app does, in one paragraph

The app turns **WISDOM's written investment principles** into clear **buy / add / hold / trim / exit** advice for four stocks: Amber Enterprises, Dilip Buildcon (DBL), Welspun Living and Zee Entertainment. For every suggestion it shows **why**: business quality, red-flag checks, and whether the price can deliver WISDOM's 25%-a-year target. You can compare **different advisors** (strategies), test your own assumptions, and **approve or override** every suggestion. Nothing is ever traded automatically: **you make the final call.**

**The principle behind it:**
- code calculates every number and makes every suggestion;
- AI only reads broker research and explains decisions, and code checks every quote and number it writes;
- a person decides.

---

## 2. A 10-minute tour

| # | Do this | What you'll learn |
|---|---|---|
| 1 | **Home**: read the four stock cards | Today's advice, each with a one-line reason in plain English |
| 2 | **Design your own advisor** → click **"Pay up for quality"** | Allowing a higher price multiple makes the system buy Amber. WISDOM's principles don't say how much premium to pay, and this one setting decides the outcome. |
| 3 | **Compare advisors** | Four strategies plus your own, side by side: 8-year records and today's advice |
| 4 | **Analyse a stock** → Amber | Why the system says EXIT, and the best argument against it |
| 5 | Still on Amber, move the **Your view** sliders | What growth and price multiple you'd need to believe to buy |
| 6 | **Analyse a stock** → set the date to **28 Jun 2019** | What the system would have advised back then |

---

## 3. The pages

The menu on the left has three groups.

### Home
- **Today's advice:** one card per stock with the action badge, current and target weight, and the reason.
- **What would you like to do?:** shortcuts to each page.

### Decide
| Page | What it's for | What you can change |
|---|---|---|
| 🧭 **Compare advisors** | See five advisors' 8-year records and today's advice side by side, then **build your plan** by choosing whose advice to follow for each stock | Which advisor per stock, plus notes. Click **Adopt this plan** to save it |
| 🔎 **Analyse a stock** | Everything about one stock: the decision in plain English, a price chart with the system's past buys and sells, quality by principle, red-flag checks, "is it worth the price?", verified research and the AI explanation | Stock, date, advisor, **Your view** sliders, **Approve / Override** |
| 🧪 **Design your own advisor** | Change the rules and see what would have happened from 2018 to today | One-click scenarios, or any slider |
| 📒 **Decision log** | Everything you approved, overrode or adopted | Download as CSV, or clear |

### Understand
| Page | What it's for |
|---|---|
| 📘 **Strategies explained** | How each advisor decides, its strengths and weaknesses, and live results |
| 📊 **Investor insights** | What ten years of WISDOM's trades show (Step 1 of the assessment) |
| 🏗️ **How it works** | The six-step method, where AI is and isn't used, architecture options and design trade-offs |

### The sidebar (always visible)
- **Detail level:**
  - *Simple* shows plain-English explanations.
  - *Expert* adds formulas, raw decision records and configuration.
- **Your portfolio:** advice depends on what you already own, since EXIT only applies to a stock you hold. Choose:
  - **Empty portfolio:** advice as if starting from cash;
  - **My own weights:** type the percentage you hold in each stock;
  - **WISDOM's actual holdings:** only when the app runs with WISDOM's private data (see section 8).
- **Use research overlay:** verified broker-research red flags can block new buying. Available only with the research data loaded.

---

## 4. The strategies (advisors)

All advisors use the **same data and the same rules of the game**:
- decisions once a quarter;
- trades at the next day's closing price;
- 0.25% cost per trade;
- spare money earns 6% a year in cash (or tracks the Nifty, where stated);
- tax and dividends ignored for all.

Only the **decision logic** differs.

### 📏 Principles Purist: *WISDOM's principles, applied strictly*
1. **Scores each business 0–100** on six principles: growth (20 points), return on capital (25), steadiness through bad years (10), cash generation (15), low debt (20), founder ownership (10).
2. **Rules out** anything on WISDOM's "what we avoid" list:
   - **Turnaround:** losses, or return on capital halved with no growth.
   - **Heavy debt:** debt above 2× equity *and* barely covering interest.
   - **Dependence on outside money:** negative free cash flow over 3 years while debt rose more than 25%.
   - **Founders own under 10%.**
3. **Buys only if** quality ≥ 55 **and** the stock can plausibly return **25%+ a year** over 3 years. The "fair price in 3 years" uses normal earnings, growth capped by quality, and a price multiple of at most **28×** earnings for the best businesses (22× / 16× / 10× for lower quality).
4. **Guardrails**, taken from WISDOM's own trading history:
   - max 40% in one stock;
   - hold at least a year;
   - never trim a top-quality business (≥ 70) just because it looks expensive;
   - don't buy straight after a sharp fall unless quality ≥ 70;
   - build positions gradually (at most +15% per quarter).
5. **Spare money stays in cash.**

- **Best for:** an investor who wants every decision traceable to the written principles.
- **Watch out:** strict price limits mean it never owns expensive compounders like Amber.

### 💎 Quality Compounder: *pays up for great businesses and holds longer*
- Same scoring, red flags and 25% target.
- Allows **premium price multiples**: up to **45×** earnings for top quality (30× / 18× / 10× below that).
- Holds at least **2 years**, and never trims quality ≥ 65 just for price.
- **Best for:** reading Principle 4 ("we are willing to pay premium valuations for structural growth") generously.
- **Watch out:** paying more means deeper falls when sentiment turns.

### ⚓ Index-Anchored: *same decisions, spare money in the Nifty*
- **Identical stock decisions** to the Purist, but money not in a qualifying stock tracks the **Nifty 50** instead of sitting in cash.
- **Best for:** "if nothing is great, own the market".
- **Watch out:** falls further in crashes, because the stocks and the index drop together.

### 📈 Momentum Quant: *ignores the principles, follows price trends*
- Every quarter, holds the stocks whose **6-month return is positive and beats the Nifty's**, split equally (max 40% each). Everything else is in cash.
- It uses no financials, no research and no valuation. It's included as a **contrast**: a common quant architecture.
- **Watch out:**
  - it trades about 5× more, so tax and costs would bite;
  - it has no view on whether a business is worth owning;
  - with only 4 stocks, a few big trends drive the result.

### 🛠️ Your custom advisor
Built on **Design your own advisor**. Start from a scenario, then change any rule:

| Scenario | What it changes |
|---|---|
| WISDOM default | The Purist's rules |
| Pay up for quality | Top-quality multiple 45×, other tiers × 1.35, hold 2 years, no price-trims above quality 65 |
| Own the market when idle | Spare money in the Nifty |
| Strict value investor | 30% return target, max 22× for top quality, quality 65 to buy |
| Relaxed hurdle | 18% return target |

Your custom advisor then appears in *Compare advisors* and *Analyse a stock* like the others.

### Results over Jul 2018 – Nov 2026

| Advisor | Return / year | Worst fall | Trades |
|---|---|---|---|
| Principles Purist | 8.9% | −28% | 14 |
| Quality Compounder | 9.2% | −36% | 21 |
| Index-Anchored | 11.3% | −49% | 16 |
| Momentum Quant | 15.0% | −38% | 71 |
| *Nifty 50* | *10.9%* | *−38%* | — |

The live app recalculates these as new prices arrive, so the figures move slightly over time.

**How to read this:** four stocks over eight years can't prove skill, because one stock (Amber) drives most of the differences. Use the advisors to see **how much each assumption matters**, then choose per stock and record your reasoning.

---

## 5. Giving your own input

| Where | What you can do |
|---|---|
| Sidebar → **Your portfolio** | Get advice for an empty portfolio, your own typed-in weights, or WISDOM's real holdings |
| **Design your own advisor** | Set every rule yourself (return target, price limits, quality bars, position size, holding period, falling-knife filter, cash or Nifty) |
| **Compare advisors** → *Build your plan* | Choose which advisor to follow for each stock, add notes, **adopt** |
| **Analyse a stock** → *Your view* | Your own growth, profit margin and price multiple, giving the expected return on *your* assumptions |
| **Analyse a stock** → *Your decision* | **Approve** or **Override** (an override needs a reason) |
| **Decision log** | Review and **download** everything as CSV |

The decision log is kept for your session only. Download it before closing the browser.

---

## 6. Reading a stock analysis

- **The badge:**
  - **BUY / ADD:** good quality and the price can deliver the target.
  - **HOLD:** fine to keep, but don't buy more at this price.
  - **TRIM:** reduce, because the expected return is too low.
  - **EXIT:** a red flag or falling quality.
  - **NO POSITION:** not owned, and not a buy.
- **Business quality (0–100):** the bars show points per principle against the maximum. You need 55 to buy and 40 to keep holding under the default rules.
- **Red-flag checks:** ✅ passed, ❌ failed, with a plain explanation.
- **Is it worth the price?:**
  - "You pay *N×* normal earnings";
  - if earnings grow *g%*, the fair price in 3 years is *₹X*;
  - so the expected return is *Y%* a year, compared with WISDOM's 25% target.
  - In *Expert* mode you also see the full formula and the price multiple needed to reach the target.
- **Price chart:** green ▲ marks where the advisor would have bought, red ▼ where it would have sold. With WISDOM's data loaded, light circles show WISDOM's actual trades.
- **Broker research and AI explanation:** each red flag comes with an exact quote and page number that code has verified. The AI explanation also lists *what would change the call* and the *best argument against it*. Every number in it is checked against the decision record.

---

## 7. Glossary

| Term | Meaning |
|---|---|
| **Quality score** | 0–100 score of a business against WISDOM's principles |
| **Return on capital (ROCE)** | Profit earned on all money invested in the business |
| **Free cash flow** | Cash from operations minus investment spending |
| **P/E (price multiple)** | Share price ÷ yearly earnings per share: how many years of profit you pay for |
| **Expected return** | (fair price in 3 years ÷ today's price)^(1/3) − 1 |
| **Hurdle / target** | WISDOM's minimum: 25% a year |
| **Worst fall (drawdown)** | Largest drop from a previous peak |
| **Nifty 50** | India's main large-company index, used as the benchmark |
| **Promoter** | Founder or controlling family shareholder |
| **Point-in-time** | Using only information that was public on the decision date (no hindsight) |

---

## 8. For engineers

**Running locally:**
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app/app.py       # http://localhost:8501
```

**Two modes:**
- **Public mode** (the hosted app): on first start, downloads public prices (Yahoo Finance) and financials (Screener.in). All advisors, backtests and what-ifs work.
- **Full mode** (local only): run notebooks 01–03 first, which needs the trade Excel and password in `.env`. The app then also shows WISDOM's actual holdings, its real trades on the charts, and the verified broker-research evidence and AI explanations. WISDOM's data and the broker reports are never deployed.

**Where things live:**
| Path | What |
|---|---|
| `src/ipm/config.py` | Every threshold, each tied to a principle |
| `src/ipm/scoring.py` | Quality score, red-flag gates, 25% return test |
| `src/ipm/engine.py` | Decisions and guardrails |
| `src/ipm/backtest.py` | Quarterly walk-forward simulation (`idle="cash"` or `"index"`) |
| `src/ipm/advisors.py` | Compounder, Index-Anchored and Momentum advisors |
| `src/ipm/research.py`, `explain.py` | Claude extraction with quote verification; plain-English explanations with a number check |
| `app/app.py` | The Streamlit app (multi-page; *Expert* mode shows raw decision records and configuration) |
| `docs/WRITEUP.md` | Full write-up: findings, method, architecture and trade-offs |

**Deploying:**
- Streamlit Community Cloud: main file `app/app.py`; it uses `app/requirements.txt`.
- Any Docker host (Railway, Render, Cloud Run): use the included `Dockerfile` (with `railway.json` for Railway).

---

## 9. FAQ

**Is this investment advice?** No. It's a prototype that applies WISDOM's written principles transparently. Every suggestion needs a person's approval.

**Why does it say EXIT for Amber, WISDOM's best stock?** Amber's free cash flow over 3 years was negative (−₹326 cr) while debt rose 86%, which trips the "dependence on outside money" rule. But the borrowing funds factory expansion, which Principle 3 favours. The system shows this conflict so that a person can decide; that's exactly what *Override* is for.

**Why doesn't the default advisor beat the Nifty?** It often sits in cash (few stocks pass every test), and it never buys Amber, because its price was always above the allowed multiple. Try *Index-Anchored* or *Pay up for quality* to see each effect separately.

**Why does Momentum do best?** Over this short window, following strong trends in four stocks paid off. It trades five times more, ignores whether a business is good, and would lose a meaningful share of returns to tax. Treat it as a challenger, not a replacement.

**Can I save my work?** Download the plan and the decision log as CSV. The hosted app doesn't keep them between sessions.
