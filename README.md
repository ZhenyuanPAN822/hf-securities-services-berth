<h1 align="center">Berth</h1>

<p align="center">Hong Kong funds, custody and settlement, analysed from public data.</p>

<p align="center"><a href="https://zhenyuanpan.com/berth/"><b>Live site: zhenyuanpan.com/berth</b></a></p>

<p align="center">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-2e3236?style=flat-square">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-backend-2e3236?style=flat-square">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-2e3236?style=flat-square">
  <img alt="Data: public filings" src="https://img.shields.io/badge/data-public%20filings-7b1e2c?style=flat-square">
</p>

<p align="center">
  <img src="docs/hero.png" alt="Berth: overview of Hong Kong funds, custody and settlement with cards from each page" width="100%">
</p>

<p align="center"><a href="#overview">Overview</a> · <a href="#highlights">Highlights</a> · <a href="#model-validation">Model validation</a> · <a href="#pages">Pages</a> · <a href="#research">Research</a> · <a href="#quick-start">Quick start</a></p>

## Overview

Berth is a web app about the work behind Hong Kong funds and securities: fund trusteeship, custody, Stock Connect, client cash and settlement. It reads public data from HKEX, HKEXnews, the SFC, the HKMA and fund managers' own filings, and works out, for example:

- what the trustee of Hong Kong's largest ETF is paid each day, and how that moves with the fund;
- how close two index funds run to the investment limits of the Code on Unit Trusts, day by day;
- how much of the largest stocks one CCASS custody account holds, and why its value moved;
- how many working hours a client in each time zone keeps once Hong Kong settles on T+1.

Everything comes from public data. Market data refreshes on its own; figures taken from documents are stored with their page references.

Three things set it apart from a data terminal:

1. **Rules from the documents themselves.** The fee schedule comes from the fund's prospectus, the limits from the Code on Unit Trusts, the deadlines from HKEX's T+1 paper. Each page cites the page or clause.
2. **Checked against published figures.** The trustee fee is rebuilt from daily NAV and compared with the fund's accounts; Southbound holdings are added up and compared with the value HKEX publishes.
3. **Models you can check.** Every forecasting model is compared with a simple rule, with the error measure and test written out. Where the model does not beat the rule, the page says so.

The interface is in English, 粵語 (Traditional Chinese) and 简体中文.

<!-- glance:start -->
Figures in this file were generated on 4 December 2026 from the product's own calculations, with market data through 4 December 2026.
<!-- glance:end -->

---

## Highlights

Results for the funds and accounts the pages open on. Each gives its date; the page it comes from is named under it.

<!-- highlights:start -->
### The trustee fee on the largest ETF moves one for one with the fund

The Tracker Fund of Hong Kong pays its trustee on a banded schedule: 0.045% a year on the first HK$15bn, falling to 0.015% above HK$45bn. Since 19 September 2025 the average rate is also capped at 0.019%. Below HK$187.5bn the cap is the binding rule, and the fund is at HK$127.6bn on 4 December 2026. So the fee, about **HK$24.2m a year**, falls 10% when the fund falls 10%, not the 7% the bands alone would give.

Rebuilt from the manager's daily NAV filings, the fee comes within **0.94%** of the trustee fee in the fund's accounts in the 2 reported periods since it moved to daily NAV in October 2025. In the 4 earlier periods, 2 miss by more than 2%. Charging the earlier quarter-end rule instead moves them in opposite directions (FY2024 −4.53% → −1.53%; H1 2025 +2.54% → +5.76%), so it does not explain them.

<sub>Page: Funds and ETFs; Trustee oversight</sub>

### How close an index fund runs to the 10% line

Berth runs the Code on Unit Trusts limits on the Tracker Fund's daily creation basket. Its largest holding is **8.24%** of the fund on 4 December 2026. On 6 of 270 daily baskets it was above 10%, the highest **10.62%** on 27 February 2026 and the last on 5 March 2026. That is allowed: an index fund may hold more than 10% of a constituent that is more than 10% of its index, up to the constituent's index weight (Code on Unit Trusts 8.6(h)). The same checks on the ABF Hong Kong Bond Index Fund find 87 issues, the largest 3.76% of NAV against a 30% limit.

<sub>Page: Trustee oversight</sub>

### One trustee is named for most of the ETF book

The 30 largest Hong Kong-domiciled ETFs held **HK$435.5bn** on 30 October 2026. One trustee is named in 24 of their offering documents, 85.9% by value. The largest fund is 33% of that book, which behaves like 6.6 equal-sized funds.

<sub>Page: Trustee oversight</sub>

### T+1 takes the working day away from Asian clients

Hong Kong's cash market moves from T+2 to T+1, targeted for the second half of 2028. Counting working hours between the close and CLS's cut-off for the currency leg, a client in Hong Kong or Singapore goes from **10.8 to 1.8 hours**; one in New York or London from 18.0 to 9.0.

<sub>Page: Settlement and lending</sub>

### The largest custody account's holdings fell more than the market

CCASS account C00019 held **22.5%** of the value of the 150 tracked Southbound-eligible stocks on 3 December 2026. Since 5 December 2025, on the 144 stocks tracked on both dates, its holdings changed −18.6% against −14.3% for those stocks as a whole; −4.8 points of the gap come from which stocks the account holds, −0.8 from shares moving in or out.

C00019 is one participant account in CCASS. It holds client securities of several kinds, so it is not the same thing as a custodian's book.

<sub>Page: Custody</sub>
<!-- highlights:end -->

---

## Model validation

<!-- validation:start -->
Every forecasting model was tested the same way. Before running it, write down the baseline it has to beat, the measure of error and the test. Use only data available at the time, make the forecast, compare it with what happened, and do the same for the baseline.

Out of 5 such tests, read at the 10% level, the model beat its baseline in **2** (by 4.8% and 0.4% in the error measure). In 2 the result was too close to call. In 1 the model lost.

Separately, 3 checks rebuild a published figure from public data: 2 reproduced, 1 partly. 3 more are measurements with no baseline.

The Model lab page shows each one with its numbers, whichever way it went.
<!-- validation:end -->

<details>
<summary>All comparisons</summary>

<!-- scorecard:start -->
| Comparison | Kind | Baseline | Result |
|---|---|---|---|
| Southbound share of each stock, one month ahead | Forecast test | No change | 0.4353 pp → 0.4292 pp, too close to call |
| ETF creations and redemptions, one week ahead | Forecast test | No change in units | 2.517% → 3.010%, does not beat it |
| Tomorrow's overnight HIBOR change | Forecast test | No change | 35.75 bp → 34.02 bp, beats it by 4.8% |
| Hong Kong dollar deposit cost through the rate cycle | Forecast test | Static beta | 45.5 bp → 43.3 bp, too close to call |
| C00019 share of each stock, one period ahead | Forecast test | No change | 0.389 pp → 0.387 pp, beats it by 0.4% (p 0.05) |
| Period-end and liquidity effects on overnight HIBOR, re-estimated | Replication | Published (Table 3, col. 1) | Reproduced |
| A fund's trustee fee, rebuilt from its daily NAV | Replication | Reported, H1 2026 | Partly reproduced |
| HKEX's Southbound portfolio value, rebuilt | Replication | Published by HKEX | Reproduced |
| Working hours to each settlement deadline, T+2 against T+1 | Measurement | — | — |
| C00019 held value: price, holdings and interaction | Measurement | — | — |
| Where Southbound gains come from | Measurement | — | — |

C00019 is one CCASS participant account holding securities for custody, wealth and retail clients; its figures are not a custodian's book.
<!-- scorecard:end -->

</details>

---

## Pages

There are nine pages. The last column is what each page shows today.

<p align="center">
  <img src="docs/tour.gif" width="92%" alt="Berth tour: overview cards, the trustee fee by fund size, working hours to each deadline under T+1, and the model comparisons">
</p>

<!-- pages:start -->
| Page | What it does | Example today |
|---|---|---|
| **Overview** | Cards from each page with their latest figures, the results of every model comparison, and a strip of the day's rates and Southbound share across the top. | 10 cards; every figure matches the page it links to. |
| **Funds and ETFs** | The Hong Kong fund market from SFC statistics, Southbound holdings of ETFs, and the trustee fee of the largest ETF worked out day by day from its published schedule. You can change the bands, the cap, the fund size and the market move. | HK$662.2bn of listed ETFs and leveraged products at 30 September 2026. The trustee fee on the largest ETF is HK$24.2m a year at HK$127.6bn. |
| **Trustee oversight** | Who is trustee of the 30 largest Hong Kong ETFs and what their book is worth each day; Code on Unit Trusts limits run on two index funds' daily holdings; the reporting and compensation thresholds for a pricing error; and the trustee fee rebuilt from daily NAV against the fund's accounts. | Largest single holding 8.24% of the fund on 4 December 2026, against a 10% limit. One trustee is named for 85.9% of the book by value. |
| **Custody** | Holdings of each CCASS participant group in 150 Southbound-eligible stocks (the largest at the 3 December 2026 close): share of market value, how the value changed and why, and where Southbound buying comes from. | Account C00019 holds 22.5% of the value on 3 December 2026; on the 144 stocks tracked since 5 December 2025 its holdings changed −18.6% against −14.3%. C00019 is one participant account, not a custodian's book. |
| **Stock Connect** | Southbound holdings stock by stock, their share of each company, net buying, and a check against the portfolio value HKEX publishes. | HK$5.39tn held, 14.0% of the market value Southbound investors can buy, on 4 December 2026. |
| **Client cash and rates** | HIBOR, the aggregate balance and period-end effects; how fast Hong Kong deposit rates follow HIBOR; the currency mix of deposits; and what a change in rates does to interest earned on a client cash balance you enter. | Overnight HIBOR 2.77%; US dollar deposits 45.6% of customer deposits against 41.7% in Hong Kong dollars (September 2026). |
| **Settlement and lending** | CCASS settlement rates, instructions and netting; working hours left to each deadline for clients in five cities, now and under T+1; and short positions against the pool custodians hold. | 99.91% settled on the due day in October 2026. Under T+1 a Hong Kong client has 1.8 working hours to fund the currency leg, down from 10.8. |
| **Model lab** | Every model with its formula, estimates and limits, and every comparison with its baseline and result. | 16 models; 11 comparisons: 5 forecast tests, 3 rebuilds of published figures and 3 measurements. |
| **Data sources** | Every dataset with its provider, link, latest date and when it was fetched, the history the site keeps, and the documents the rules come from. | 7 live datasets, 5 stored histories and 14 documents. |
<!-- pages:end -->

Each analysis page opens with its findings, each marked with how its comparison came out and linked to the part of the page it comes from. Below them you can open the calculation step by step, see each formula with its symbols explained, and see where the data came from and when.

<p align="center">
  <img src="docs/funds.png" width="49%" alt="Funds and ETFs: trustee fee by fund size with the cap, fee accrued each month, and what changed the fund's size">
  <img src="docs/trustee.png" width="49%" alt="Trustee oversight: largest single holding in the daily creation basket against the 10% limit, and issuer groups against 20%">
</p>

---

## Research

Each row asks one question of Hong Kong data. Where a published paper or a public rule supplies the method or the context, it is named. "Typical miss" means the average forecast error.

<!-- research:start -->
| Question | What Berth does | What came out |
|---|---|---|
| Do period ends and the aggregate balance move overnight HIBOR as much as the HKMA found? | Re-estimates the daily HIBOR regression of Cheung, Luk and Yip (HKMA Research Memorandum 04/2026) on public data, with the memorandum's own period-end and dividend-season definitions. It leaves out the IPO subscription terms and the USD/HKD risk reversal, which the memorandum builds from Bloomberg and HKEX IPO documents. | Reproduced: 4 of 4 published coefficients fall inside the 95% interval and 4 of 4 signs agree. The year-end effect comes out at +31.6 bp against +38.3 published. |
| Can the same terms forecast tomorrow's change in overnight HIBOR? | Re-estimates the model every day from 2016 and forecasts one day ahead, against assuming no change. | Typical miss 34.02 bp against 35.75 for no change and 34.92 for the calendar alone: it beats no change. Not in the upper tail: its 97.5% quantile loss is 3.20 against 3.16 for no change and 3.06 for the calendar alone. On the 176 days HIBOR rose 25 bp or more, it had forecast a rise of at least 10 bp on 22% of them (31% at 5 bp, 11% at 15 bp). |
| How fast do Hong Kong deposit rates follow HIBOR? | Fits a lagged-adjustment model of the composite interest rate, as Dias and Scott (Federal Reserve FEDS 2025-083) do for US banks, and forecasts 2022–2026 on the HIBOR path that happened. | Too close to call: 43.3 bp against 45.5 for a fixed pass-through ratio (p 0.74). By window the two disagree: 2022–23 hikes 53.6 against 44.4; 2024 onwards 34.2 against 46.2. |
| Does the portfolio value HKEX publishes for Southbound add up from the daily holdings? | Values each stock's Southbound holding at the close and adds them up. | Reproduced: all 4 quarter-end figures within 0.35%. |
| When Southbound investors raise their share of a stock, do they keep raising it? | Forecasts each stock's Southbound share a month ahead from its own last month. For context, Ding, Song, Bian and Zhang (Pacific-Basin Finance Journal, 2025) study what Southbound flows predict for returns; this asks whether the flows persist. | Too close to call: 0.4292 points against 0.4353 for no change. |
| Who gives up shares when Southbound buys? | Regresses each CCASS participant group's change in share on the Southbound change, on custodian-level CCASS holdings, the kind of data He, Wang and Zhu (working paper, 2026) use for Northbound. | Account C00019 (one CCASS participant account, not a custodian's book) gives up 0.27 points for each point Southbound gains (95% interval 0.14 to 0.39). As a forecast of the account's share one CCASS date ahead it beats no change by 0.4%: 0.387 against 0.389 points, lower in 7 of 9 periods (p 0.05). |
| Does Southbound buying of an ETF forecast its creations and redemptions? | One-week-ahead flow forecast for 11 ETFs with large Southbound ownership, scored against zero flow, a baseline Fausch, Frigg, Ruenzi and Weigert (working paper, 2025) use for fund flows, and against the fund's own last week. | No. It misses by 3.010% of units against 2.517% for assuming no creations or redemptions, at every inclusion cut tried (a minimum Southbound share of 3%, 5%, 10%, 20%). Against the fund's own last week it gains at the  cuts and is too close to call at the others. |
| Does the fee schedule in the prospectus add up to the trustee fee in the accounts? | Charges the banded schedule and the 0.019% cap on each day's published NAV. | Partly reproduced: 4 of 6 reported periods within 2%, including both periods since the fee moved to daily NAV (within 0.94%). Why two earlier periods miss is not established. |
| How many working hours does T+1 leave clients in other time zones? | Counts working hours to each deadline in HKEX's T+1 paper and CLS's cut-off. For context, Corkum, Ta, Yang and Redman (Ontario Securities Commission, 2025) measure how settlement fails changed with Canada's move. | For the currency leg: Hong Kong and Singapore 10.8 → 1.8 hours; London and New York 18.0 → 9.0. |
<!-- research:end -->

---

## Quick start

You need macOS or Linux, Python 3.12 and Node.js 20.19 or 22.12 and later. [uv](https://docs.astral.sh/uv/) is used if it is installed.

```bash
./start.sh
```

The first time, this creates the Python environment, installs the web packages and builds the interface, which takes a minute or two. Then it serves the app at http://127.0.0.1:8771.

To do the same steps by hand:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm install
npm run build
BERTH_SERVE_UI=1 .venv/bin/python -m uvicorn backend.app:app --host 127.0.0.1 --port 8771
```

For development, run the last line without `BERTH_SERVE_UI=1` and `npm run dev` in a second terminal.

The repository ships the history that public sources no longer show (HKEXnews keeps 12 months; HKEX keeps about a month of quotation sheets) in `data/seed/`. On a fresh start the server takes about 20 seconds to load it, and the first pages take another 15 seconds or so while the latest rates and statistics are downloaded and the models are fitted. After that, results are kept in `data/cache/`.

| Setting | What it does |
|---|---|
| `BERTH_PORT` | Port, 8771 by default. `start.sh` and the public-site warmer read it; when you start uvicorn by hand, pass the same port. |
| `BERTH_COLLECT=1` | Collects each day's quotation sheet, Southbound holdings, Tracker Fund summary and SFC short positions, and the CCASS holdings of the tracked stocks at each month end and every Friday, into `data/live/`. Pages read them together with the seed. |
| `BERTH_PUBLIC=1` | For a public website: visitors get the stored copy of a result at once while it is refreshed in the background, every page is computed ahead in English and Chinese every few hours (`BERTH_WARM_HOURS`, 6 by default; 粵語 is converted from Chinese in the browser), and recomputation requests are ignored. Also turns on collection. |
| `BERTH_THREADS` | Worker threads for requests when `BERTH_PUBLIC=1`, 12 by default. |
| `BERTH_DATA_DIR` | Where the cache and collected files go, `data/` by default. |
| `BERTH_USE_ENV_PROXY=1` | Uses the `HTTP_PROXY` and `HTTPS_PROXY` settings for downloads. |

| Command | What it does |
|---|---|
| `PYTHONPATH=. .venv/bin/python -m pytest -q backend/tests` | Runs the tests: fee and limit rules, settlement hours, parsers, consistency between pages. |
| `.venv/bin/python scripts/readme_blocks.py` | Rewrites the figures in this file from the product's own API, run in-process (it writes to `data/cache/` like the app). `--dry-run` prints them instead. |

No keys are needed. If a page stays empty, open Data sources: it lists every dataset with its latest date and when it was fetched.

## Data sources

| Source | Content | Cadence |
|---|---|---|
| HKEXnews | Southbound shareholding by stock; CCASS holdings by participant; the Tracker Fund manager's daily summary (NAV, units, creation basket); ETF monthly returns and Product Key Facts Statements | Daily; CCASS at month ends and Fridays |
| HKEX | Daily quotations; CCASS settlement statistics; T+1 Information Paper | Daily and monthly |
| Securities and Futures Commission | Fund statistics (Tables D1–D7); aggregated reportable short positions; Code on Unit Trusts and Mutual Funds | Quarterly and weekly |
| Hong Kong Monetary Authority | HIBOR, aggregate balance, customer deposits by currency and type, composite interest rate | Daily and monthly |
| Federal Reserve Bank of New York | SOFR and the effective federal funds rate | Daily |
| Yahoo Finance | Closing prices of Hong Kong stocks before the HKEX quotation sheets the site keeps (secondary source) | Daily, history only |
| Fund managers | ABF Hong Kong Bond Index Fund holdings; Tracker Fund annual and interim reports and prospectus | Monthly and half-yearly |
| CLS Group | FX settlement cut-offs under T+1 | As published |

## Architecture

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#f6f6f5", "primaryBorderColor": "#7b1e2c", "primaryTextColor": "#1d1f21", "lineColor": "#b08a52", "fontFamily": "Inter, sans-serif"}}}%%
flowchart LR
  A[HKEXnews · HKEX<br/>SFC · HKMA · NY Fed<br/>fund filings] --> B[Daily collector<br/>and seed history]
  B --> C[Cache with<br/>freshness registry]
  C --> D[Rules<br/>fees, limits, deadlines]
  C --> E[Holdings panels<br/>CCASS, Southbound, ETFs]
  C --> F[Rates models<br/>HIBOR, deposit pass-through]
  D --> G[Analysis pages]
  E --> G
  F --> G
  G --> H[Model cards and comparisons]
```

- **Rules.** The trustee fee engine charges a banded schedule with an average-rate cap on each day's NAV. The limit checks run Code on Unit Trusts chapters 7 and 8 on a fund's holdings. The T+1 calculator counts working hours in each city to each deadline.
- **Holdings.** CCASS and Southbound holdings are joined to closing prices stock by stock, so values and shares can be split into the part from prices and the part from shares changing hands.
- **Rates.** Daily HIBOR models and a deposit pass-through model are re-estimated on data available at each date, so every forecast is out of sample.
- **Comparisons.** Each comparison states its baseline, measure and test before it runs, and keeps the result whichever way it went.

```
backend/core/       data sources, collector, cache, trace, experiments, model cards, public-site mode
backend/modules/    one file per page with its calculations, API routes, comparisons and model cards
backend/tests/      rule checks, parsers, consistency between pages
frontend/src/       pages, shared components, charts, languages, design tokens
scripts/            the generator of the figures in this file
data/seed/          history shipped with the repository
docs/               screenshots
```

The backend is FastAPI with pandas, numpy, scipy, statsmodels and linearmodels. The interface is React with ECharts and KaTeX.

## Limitations

- CCASS shows holdings by participant account, not by client. An account such as C00019 mixes custody, wealth and retail clients, and some of a custodian's clients hold through other participants. Figures for an account are not a custodian's assets under custody.
- The limit checks use the published creation basket as the fund's portfolio. Derivatives, cash, securities lending and related-party checks need data that is not public.
- Trustee fees are rebuilt for one fund with a published schedule. Other ETFs do not publish theirs.
- Settlement failures are public only as monthly CCASS rates; there are no trade-level fails or lending fees.
- The client-cash calculator works on the balance and pass-through rates you enter.
