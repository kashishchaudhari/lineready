# LineReady

**See which parts will run out on a factory line, and the cheapest fix.** Made so a ten-year-old can use it.

### [▶ Try it live](https://lineready-demo.vercel.app)

New here? On the Floor page, press **‹** to replay an earlier shift.

![The factory floor when the line has stopped](docs/floor.png)

| Page | What it does |
|---|---|
| **Floor** | Every part as a jar that empties. Red parts show how long is left, why, and what to do. Play any shift back like a movie, or see it in 3D. |
| **Numbers** | Built, running time and money lost per shift; where and why the line stops; both plants side by side. Exports to Excel, Power BI or Tableau. |
| **Try it** | Move a slider (carts, boxes, speed) and see stopped minutes and money before touching the real line. |
| **Check** | Drop in a parts list (CSV). It finds mistakes, fixes them, and tests the result. |
| **Score** | How often the warnings were right, next to the simple way of doing it. |

The factory is simulated: two made-up plants, three shifts a day. The Check page works on your own list.

## How it works

```
plant feed -> clean -> ClickHouse -> forecast -> web page
   (Airflow, every 5 minutes; or one process in light mode)
```

- **Feed** (`feed.py`, `sim.py`): a SimPy factory with hidden trouble (late trucks, broken carts, forgotten refills, waste) and a few junk rows. To use a real plant, replace `read_feed()`.
- **Pipeline** (`pipeline.py`, `dags/`): safe to run twice, catches up after gaps, sets bad rows aside with a reason, stops if more than 10% are broken.
- **Forecast** (`forecast.py`): learns how long refills usually take here, then plays out 400 possible next hours per part. It only sees what a real plant would log.
- **What-if** (`whatif.py`): today and the idea face the same luck, so the difference is real. If it could be chance, it says "about the same".
- **Bo** (`assistant.py`): answers from live facts and `docs_kb/`. Uses Claude Haiku 5.5 if a key is set, simple rules if not. Has a daily limit.
- **New factory**: add a file in `sites/`. No code.

## Does the forecast work?

300 simulated shifts it had never seen, 10 minutes' notice needed:

| | LineReady | Warn when the pile is low |
|---|---|---|
| Stops warned about | 74% | **84%** |
| False alarms per shift | **1.2** | 2.7 |
| Typical notice | **29 min** | 18 min |

A trade, not a clean win: less than half the false alarms and more notice, but it misses more stops. When people need 20 minutes, it catches 62% and the simple rule 33%. It is weaker at River Plant (52%), where one broken cart stops everything. The world and the test are both simulated, so expect different numbers in a real plant. Reproduce with `python -m lineready.backtest final1`.

## What matters most?

A designed experiment ([results](analysis/LEVERS.md), [code](analysis/levers.py)) tried 16 mixes of changes on the same 60 shifts per plant. One more box beside the line helps most at Oak Plant (about 20 fewer stopped minutes a shift); one more cart helps most at River Plant. Extra storeroom stock made no clear difference.

## Where to find things

| Topic | Where |
|---|---|
| Data pipelines, data quality | [`pipeline.py`](backend/lineready/pipeline.py): repeatable loads, catch-up, rejected rows with reasons |
| Airflow in production | [`lineready_dag.py`](dags/lineready_dag.py): every 5 minutes, retries, failure alerts |
| SQL and KPI definitions | [`store.py`](backend/lineready/store.py) (ClickHouse), [`METRICS.md`](docs/METRICS.md) |
| Dashboards, BI export | [`Numbers.tsx`](frontend/src/pages/Numbers.tsx), `/api/numbers.csv` |
| App for non-technical people | [`frontend/`](frontend/src) (React), [`api.py`](backend/lineready/api.py) (FastAPI) |
| Forecasting, tested against a baseline | [`forecast.py`](backend/lineready/forecast.py), [`backtest.py`](backend/lineready/backtest.py) |
| Simulation and statistics | [`sim.py`](backend/lineready/sim.py) (SimPy), [`levers.py`](analysis/levers.py) (pandas, ANOVA), [`ask_the_data.py`](analysis/ask_the_data.py) (SQLAlchemy) |
| AI assistant with sources (RAG) | [`assistant.py`](backend/lineready/assistant.py): search, live facts, daily limit, safe fallback |
| Material-flow setup checks | [`checker.py`](backend/lineready/checker.py) |
| 3D floor on live data | [`Scene3D.tsx`](frontend/src/Scene3D.tsx) |
| More than one factory | [`sites/`](sites): one file each, no code |
| Tests, CI, deployment | [`tests/`](backend/tests), [`e2e/`](frontend/e2e), [`ci.yml`](.github/workflows/ci.yml), [`docker-compose.yml`](docker-compose.yml), [`deploy/`](deploy) |

## Run it on a server

Needs Docker. Light mode fits a 4 GB server; with Airflow use 8 GB.

```bash
cp .env.example .env    # add a password and your web address
docker compose up -d --build                      # light
docker compose --profile airflow up -d --build    # full, with PIPELINE_SECONDS=0 in .env
```

Caddy gets the HTTPS certificate by itself when `SITE_ADDRESS` is a real domain. Airflow is only reachable through an SSH tunnel: `ssh -L 8080:localhost:8080 you@server`.

### On Google Cloud

About $56 a month for an 8 GB server, disk and address. Only the website is public; server login goes through Google's identity check.

```bash
export PROJECT=your-project
bash deploy/gcp/create.sh                                  # makes the server, prints its address
SITE=34-1-2-3.sslip.io bash deploy/gcp/deploy.sh           # sends the code and starts it; run again to update
bash deploy/gcp/delete.sh                                  # removes everything and stops the charges
```

Some networks block addresses that look like a number. [`deploy/vercel/`](deploy/vercel) gives the same server a normal name: `cd deploy/vercel && vercel deploy --prod`. It only passes visitors through; everything still runs on the server.

## Work on it

```bash
bash scripts/wsl_setup.sh uv; for p in clickhouse app airflow; do bash scripts/wsl_setup.sh $p; done
bash scripts/dev_clickhouse.sh &   bash scripts/dev_api.sh          # http://localhost:8000
cd backend && NEED_DB=1 python -m pytest -n 5 --dist loadfile       # backend tests
cd frontend && npm test && npm run e2e                              # web tests
bash scripts/rehearse.sh                                            # clean install, load, outage
```
