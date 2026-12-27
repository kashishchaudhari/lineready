# LineReady

**See which parts will run out on a factory line, and the cheapest fix.** Made so a ten-year-old can use it.

### [▶ Try it live](https://34-171-116-80.sslip.io)

New here? On the Floor page, press **‹** to replay an earlier shift.

![The factory floor when the line has stopped](docs/floor.png)

| Page | What it does |
|---|---|
| **Floor** | Every part as a jar that empties. Red parts show how long is left, why, and what to do. Play any shift back like a movie, or see it in 3D. |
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

## Work on it

```bash
bash scripts/wsl_setup.sh uv; for p in clickhouse app airflow; do bash scripts/wsl_setup.sh $p; done
bash scripts/dev_clickhouse.sh &   bash scripts/dev_api.sh          # http://localhost:8000
cd backend && NEED_DB=1 python -m pytest -n 5 --dist loadfile       # backend tests
cd frontend && npm test && npm run e2e                              # web tests
bash scripts/rehearse.sh                                            # clean install, load, outage
```
