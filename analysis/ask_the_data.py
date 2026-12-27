"""Quick one-off questions, straight from the KPI view with SQLAlchemy and pandas.

    python analysis/ask_the_data.py          # uses the CLICKHOUSE_* settings, like the app
"""

from __future__ import annotations

import os

import pandas as pd
from sqlalchemy import URL, create_engine, text


def engine():
    env = os.environ.get
    return create_engine(URL.create("clickhousedb", env("CLICKHOUSE_USER", "default"), env("CLICKHOUSE_PASSWORD") or None,
                                    env("CLICKHOUSE_HOST", "localhost"), int(env("CLICKHOUSE_PORT", "8123")), env("CLICKHOUSE_DB", "lineready")))


def load(eng) -> pd.DataFrame:
    with eng.connect() as c:
        return pd.read_sql(text("SELECT * FROM kpi_shift ORDER BY site, shift"), c)


def by_shift_type(df: pd.DataFrame) -> pd.DataFrame:
    """Is one time of day worse than the others?"""
    return df.pivot_table(index="plant", columns="shift_name", values="stop_minutes", aggfunc="mean").round(1)


def worst(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    return df.nlargest(n, "money_lost")[["plant", "shift", "stops", "stop_minutes", "money_lost"]]


if __name__ == "__main__":
    kpi = load(engine())
    print(f"{len(kpi)} finished shifts\n\nAverage minutes stopped by time of day\n{by_shift_type(kpi)}\n\nCostliest shifts\n{worst(kpi).to_string(index=False)}")
