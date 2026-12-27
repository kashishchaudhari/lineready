"""Airflow: run the LineReady pipeline every 5 minutes, one lane per factory."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.environ.get("LINEREADY_BACKEND", "/app/backend"))

from airflow.sdk import dag, task  # noqa: E402

from lineready.config import sites  # noqa: E402


def alert(context) -> None:
    """Tell a person when a task has failed for good. Set ALERT_WEBHOOK to a Slack or Discord style URL."""
    import json
    import urllib.request

    url = os.environ.get("ALERT_WEBHOOK", "")
    ti = context["ti"]
    text = f"LineReady: {ti.task_id} failed (run {ti.run_id})"
    print(text)
    if url.startswith("https://"):
        body = json.dumps({"text": text, "content": text}).encode()
        urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=10)  # noqa: S310 (https only, checked above)


@dag(schedule="*/5 * * * *", start_date=datetime(2026, 1, 1, tzinfo=timezone.utc), catchup=False, max_active_runs=1, tags=["lineready"],
     default_args={"retries": 2, "retry_delay": timedelta(seconds=20), "execution_timeout": timedelta(minutes=4), "on_failure_callback": alert})
def lineready():
    @task
    def setup() -> None:
        from lineready.store import Store
        Store().setup()

    @task
    def load(site_id: str) -> dict:
        from lineready.pipeline import load as step
        from lineready.store import Store
        return step(Store(), sites()[site_id], datetime.now(timezone.utc))

    @task
    def predict(info: dict) -> int:
        from lineready.pipeline import predict as step
        from lineready.store import Store
        return len(step(Store(), sites()[info["site"]], info["shift"], info["minute"]))

    @task
    def score(info: dict, _predicted: int) -> list[str]:
        from lineready.pipeline import score as step
        from lineready.store import Store
        return step(Store(), sites()[info["site"]], datetime.now(timezone.utc))

    @task
    def explain(info: dict, _predicted: int) -> list[str]:
        from lineready.pipeline import explain_stops as step
        from lineready.store import Store
        return step(Store(), sites()[info["site"]], datetime.now(timezone.utc))

    ready = setup()
    for site_id in sites():
        info = load.override(task_id=f"load_{site_id}")(site_id)
        ready >> info
        predicted = predict.override(task_id=f"predict_{site_id}")(info)
        score.override(task_id=f"score_{site_id}")(info, predicted)
        explain.override(task_id=f"explain_{site_id}")(info, predicted)


lineready()
