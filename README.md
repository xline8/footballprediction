<div id="top"></div>

<div align="center">

# ⚽ Football Prediction

<p align="center">
  <em>Walk-forward football outcome prediction for the top five European leagues, plus a per-league model programme covering 156 leagues.</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/Model-Dixon--Coles%20%2B%20xG%20blend-0EA5E9?style=flat-square" alt="Dixon-Coles plus xG blend" />
  <img src="https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Tests-72%20Passing-0EA5E9?style=flat-square" alt="72 Tests Passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-F59E0B?style=flat-square" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="#-overview">Overview</a> |
  <a href="#-results">Results</a> |
  <a href="#-how-it-works">How It Works</a> |
  <a href="#-getting-started">Getting Started</a> |
  <a href="#-cli-usage">CLI Usage</a> |
  <a href="#-league-programme">League Programme</a> |
  <a href="#-project-structure">Project Structure</a> |
  <a href="#-testing">Testing</a>
</p>

</div>

---

> Pre-match prediction engine for the Premier League, La Liga, Bundesliga, Serie A, and Ligue 1, plus cup ties. It publishes calibrated probabilities for match outcome, goals totals, both teams to score, corners, shots on target, and cards. A separate programme builds and gates one model per league across 156 leagues worldwide.

## 📍 Overview

Every model here is validated walk-forward: predictions for a date use only matches played before it, and constants are chosen on development windows before sealed test windows are read. Experiments that fail their gates stay out of production, with the verdict recorded.

The top-five pipeline runs daily: refresh fixtures and results, refit, score upcoming fixtures, and publish prediction files plus a small API. The league programme runs its own daily runner over the leagues whose models passed their gates.

> [!IMPORTANT]
> This is a prediction system, not a betting system. It publishes probabilities and their measured calibration. What anyone does with a probability is outside this repository.

---

## 📊 Results

| Check | Result |
| :--- | :--- |
| **Top-five calibration** | Pooled Brier 0.5766, RPS 0.1956 on stored walk-forward probabilities, level with the opening market (0.5764 / 0.1955) |
| **External benchmark** | Log loss 0.9740 vs FiveThirtyEight SPI 0.9821 on 9,946 shared matches (Jan 2018 to Jun 2023) |
| **xG blend fit** | Dixon-Coles on a 0.5 goals + 0.5 xG target: log loss 0.98624 vs 0.99304 goals-only, walk-forward 2021/22 to 2025/26, n = 8,889. Production default |
| **Corner calibration** | Walk-forward against actual counts, n = 12,457: per-division bias between -0.06 and +0.23 corners, ladder deviation -0.0015 at the 9.5 line |
| **League programme** | 156 leagues completed through build and gate stages; per-league verdicts in `league/PROGRAM_STATUS.md` |

---

## ⚙️ How It Works

| Layer | Details |
| :--- | :--- |
| **Goals model** | Dixon-Coles bivariate Poisson with attack/defence ratings, home advantage, low-score correction, and a 0.5 goals + 0.5 xG blend fit. Half-life decay 270 days. |
| **Feature model** | Gradient-free feature stack for 1X2 from rolling form, rest, and shot statistics. |
| **Meta stack** | Multinomial logistic blend of the goals model, the feature model, and market-implied probabilities. Market prices are a model input here; the output is a probability, and calibration is reported against outcomes. |
| **Corners** | Poisson team corner counts from rolling shot statistics, with a territorial multiplier. Assessed on calibration against actual counts. |
| **Shots on target** | Poisson ridge rates with a negative-binomial total and a beta-binomial on-target ratio. |
| **Cards** | Total yellow cards from team card rates and match context. |
| **Halves** | First-half goals and corners from frozen league shares of the full-time expectation. |
| **Cups** | EFL Cup and DFB Pokal ties priced with cross-division rating offsets. |

Fixtures, results, shot data, and current xG come from FotMob. The historical archive underneath the training data was built from football-data.co.uk results and Understat xG dumps, retained as-is; new seasons merge in from FotMob in the same schema.

```mermaid
flowchart TD
    subgraph Sources["Data sources"]
        FM[FotMob<br/>fixtures, results, shot data, current xG]
        US[Historical archive<br/>football-data.co.uk results,<br/>Understat xG dumps]
    end

    subgraph State["Committed state snapshot"]
        TRAIN[(all_matches_clean.csv<br/>training data)]
        XG[(xg_matches.csv)]
        PARAMS[(fitted parameters<br/>corner params, ratings)]
        LEDGER[(grading ledgers<br/>settled predictions)]
    end

    subgraph Top5["Top-five pipeline, daily"]
        DC[Goals model<br/>Dixon-Coles, goals + xG blend]
        FEAT[Feature model<br/>rolling form and shots]
        META[Meta stack<br/>logistic blend]
        CORN[Corners and corners by half]
        SOT[Shots on target]
        CARDS[Cards]
        HALVES[Goals by half]
    end

    subgraph League["League programme, daily runner"]
        RUNNER[Runner over gated leagues]
        ENGINES[Per-league engines<br/>one model per league]
    end

    OUT[Prediction files<br/>probabilities per fixture]
    API[API server<br/>JSON endpoints]
    CLI[Menu CLI<br/>football.py]
    GRADE[Grading<br/>settled matches scored<br/>against promised probabilities]

    FM --> TRAIN
    US --> XG
    TRAIN --> DC
    XG --> DC
    TRAIN --> FEAT
    PARAMS --> CORN
    DC --> META
    FEAT --> META
    META --> OUT
    CORN --> OUT
    SOT --> OUT
    CARDS --> OUT
    HALVES --> OUT
    TRAIN --> RUNNER
    RUNNER --> ENGINES
    ENGINES --> OUT
    OUT --> API
    OUT --> CLI
    OUT --> GRADE
    FM --> GRADE
    GRADE --> LEDGER
    LEDGER -.->|calibration evidence<br/>for the next refit| PARAMS
```

The loop at the bottom is the point of the committed snapshot: graded outcomes feed the next refit, so a clone continues from the measured state instead of starting over.

---

## 🚀 Getting Started

### Prerequisites

| Requirement | Notes |
| :--- | :--- |
| **Python** | 3.12 |
| **Dependencies** | `requirements.txt`; API server extras in `pyproject.toml` |
| **Git LFS** | Required: the data snapshot ships through LFS |
| **Data** | State snapshot as of 19 December 2026 is in the repo; setup scripts refresh it |

### Install

```sh
git lfs install
git clone https://github.com/xline8/footballprediction.git
cd footballprediction
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### First run

```sh
.venv/bin/python football.py demo     # bundled sample, no download needed
.venv/bin/python football.py update   # download and prepare data
.venv/bin/python football.py predict  # run the daily pipeline
.venv/bin/python football.py results  # show upcoming fixtures, all markets
```

### Data snapshot

A fresh clone starts from the same model state as the machine that
produced it, not from zero. The snapshot is dated **19 December 2026**
and contains the exact state files the pipeline reads:

| State | Files |
| :--- | :--- |
| Training data | `all_matches_clean.csv`, `xg_raw/xg_matches.csv` |
| Current predictions | `predictions_*_upcoming.csv` (goals, corners, shots on target, cards, goals by half) |
| Grading state | `ledger/new_market_grades.jsonl`, `ledger/new_market_summary.json` |
| Fitted parameters | `ta/corner_params.json`, `v2_config.json` |
| League programme | `league/*/data/*.csv`, `league/*/predictions/ledger.jsonl`, `settled_keys.json`, latest daily predictions, grading ledgers |

The names, locations, and column sets of the prediction products
above are declared in one place, `paths.PRODUCTS`; producers and
consumers refer to products by name through that contract.

Large files are stored with Git LFS, so install it before cloning.
To move the state forward, run `python football.py update` and
`python football.py predict`; the weekly refit
(`weekly_refit.sh`) refits the models on the refreshed data. The
snapshot then drifts from this branch until a new one is committed,
which is expected: the branch is a dated starting point, not a live
mirror.

---

## 💻 CLI Usage

There is an interactive menu. One command, then pick a number:

```sh
python football.py
```

```text
  1. Update data
  2. Predict upcoming fixtures
  3. Show last predictions
  4. Run the sample demo
  0. Exit
```

Direct commands work too: `python football.py update`, `predict`, `results`, `demo`.

For scripts and automation:

```sh
.venv/bin/python setup_cache.py
.venv/bin/python run_daily_shadow.py            # daily prediction run
.venv/bin/python run_daily_shadow.py --run-all  # weekly refit (full run)
.venv/bin/python api_server.py        # predictions API on port 8000
```

<details>
<summary><strong>API endpoints</strong></summary>

| Endpoint | Description |
| :--- | :--- |
| `/api/status` | Pipeline and product freshness |
| `/api/predictions` | Upcoming fixture probabilities |
| `/api/predictions/{div}/{date}` | Predictions for one division and date |
| `/api/models` | Model inventory |
| `/api/corners` | Corner predictions |
| `/api/health` | Health check |

</details>

---

## 🌍 League Programme

One league, one model, one gate. Each league under `league/<CC>-<League>/` carries its config and per-market engines (goals, corners, shots on target, total shots, cards) with fitted parameters. A candidate model only joins the daily runner after passing pre-registered gates on sealed windows: calibration and log-loss legs, no retroactive passes.

| Piece | Details |
| :--- | :--- |
| `league/runner/` | Daily runner and `active.yaml`, the list of gated league markets in production |
| `league/gate_lib/` | Shared gate metrics, preregistration, and sealed-window guards |
| `league/PROGRAM_STATUS.md` | Status ledger: 156 leagues completed, verdicts including failures |
| `league/IMPROVEMENT_PROGRAM.md` | Improvement charter and gate rules |
| `league/AUDIT.md` | Programme audit record |

Per-league raw data, analysis scratch, and generated predictions stay in the local workspace. The engines rebuild from the FotMob warehouse pullers in `data_enrichment/`.

---

## 📁 Project Structure

```text
footballprediction/
├── football.py            # Interactive menu CLI
├── model_v2.py            # Dixon-Coles goals model
├── model_corners_v3.py    # Corner model
├── model_sot.py           # Shots-on-target model
├── model_cards.py         # Cards model
├── run_daily_shadow.py    # Daily run and weekly refit (--run-all)
├── paths.py               # Product contract: names, locations, columns
├── api_server.py          # FastAPI predictions service
├── fotmob_fixtures.py     # Fixtures, results, xG from FotMob
├── data_enrichment/       # Warehouse pullers and curated label datasets
├── league/                # Per-league engines, runner, gate library
│   └── shared/            # Frozen models shared across leagues
├── demo/                  # Bundled sample prediction
├── docs/                  # Experiment records that shipped
├── tests/                 # Unit tests
├── pyproject.toml
├── requirements.txt
└── LICENSE
```

---

## 🧪 Testing

```sh
.venv/bin/python -m pytest tests/ -q
.venv/bin/python league/gate_lib/tests/run_tests.py
.venv/bin/python demo/demo_predict.py
```

94 tests cover model math, the product contract, the daily-run step order, shared league models, and data handling, plus the gate library suite. The demo fits the production goals model on the bundled sample and prints one fixture, which doubles as a behaviour check after refactors.

---

## ⚠️ Limitations

The meta stack uses market-implied probabilities as one input, so its output is not independent of market prices; calibration numbers above are the honest measure of what that buys. Corner and shots-on-target models are assessed on calibration against actual counts, not against any price. League engines need their per-league data rebuilt from the warehouse before the runner can price a league. Live calibration drifts: promised probabilities have run a few points optimistic in some markets, and the daily grading files are the record to check, not this README.

---

## Contributing

Changes are expected to arrive with tests, or a golden-output check when model behaviour is touched, documentation updated in the same commit, and green CI. Structural changes should be discussed in an issue before implementation.

---

## 📝 License

Released under the [MIT License](LICENSE).

---

<div align="center">
  <sub>Not affiliated with any league, club, or data provider.</sub>
  <br /><br />
  <a href="#top"><strong>Back to Top</strong></a>
</div>
