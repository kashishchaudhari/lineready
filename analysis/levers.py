"""Which change matters most? A designed experiment on the simulated factory.

Every mix of four changes is tried on the same shifts (same late trucks, same broken carts), so each shift is
its own comparison ("block"). An analysis of variance then splits the difference in stopped minutes between the changes.

    python analysis/levers.py            # writes levers.csv and LEVERS.md next to this file
"""

from __future__ import annotations

import itertools
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "backend"))

from lineready.config import sites  # noqa: E402
from lineready.sim import run_shift  # noqa: E402
from lineready.whatif import Change, apply  # noqa: E402

SHIFTS = 60
CHANGES = {"cart": "One more cart", "box": "One more box by the line", "stock": "Three more boxes in the storeroom", "speed": "Line 10% faster"}


def one(job: tuple) -> dict:
    site_id, shift, cart, box, stock, speed = job
    site = sites()[site_id]
    r = run_shift(apply(site, Change(carts=site.carts + cart, boxes=box, store=3 * stock, speed=100 + 10 * speed)), f"doe|{site_id}|{shift}", log=False)
    return {"site": site_id, "shift": shift, "cart": cart, "box": box, "stock": stock, "speed": speed, "stop_min": round(r.stop_minutes, 2), "units": r.units}


def run(shifts: int = SHIFTS, workers: int = 6) -> pd.DataFrame:
    jobs = [(s, i, *mix) for s in sites() for i in range(shifts) for mix in itertools.product((0, 1), repeat=4)]
    with ProcessPoolExecutor(workers) as ex:
        return pd.DataFrame(ex.map(one, jobs, chunksize=32))


def analyse(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Effects with 95% ranges, and the ANOVA table. Errors are clustered by shift because one shift's 16 runs share their luck."""
    two_way = "(cart + box + stock + speed) ** 2"
    coded = df.assign(**{c: df[c] - 0.5 for c in CHANGES})  # -0.5 / +0.5, so each effect is the average over the other changes
    fit = smf.ols(f"stop_min ~ C(shift) + {two_way}", coded).fit()
    safe = fit.get_robustcov_results("cluster", groups=coded["shift"])
    names = safe.model.exog_names
    ci = pd.DataFrame(safe.conf_int(), index=names)
    effects = pd.DataFrame({"effect": pd.Series(safe.params, names), "low": ci[0], "high": ci[1], "p": pd.Series(safe.pvalues, names)})
    effects = effects[~effects.index.str.contains("Intercept|shift")]
    anova = sm.stats.anova_lm(fit, typ=2)
    return effects, anova


def report(df: pd.DataFrame) -> str:
    out = ["# Which change matters most?", "", f"A designed experiment: all 16 mixes of four changes, each tried on the same {df['shift'].nunique()} simulated shifts "
           f"per plant ({len(df):,} shifts in total). Made by [`levers.py`](levers.py).", ""]
    for site_id, g in df.groupby("site", sort=False):
        effects, anova = analyse(g)
        base = g[(g[list(CHANGES)] == 0).all(axis=1)]["stop_min"].mean()
        out += [f"## {sites()[site_id].name}", "", f"With no changes the line stops **{base:.1f} minutes** a shift.", "",
                "| Change | Effect on stopped minutes | 95% range | Real or luck? |", "|---|---|---|---|"]
        main = effects.loc[list(CHANGES)].sort_values("effect")
        for k, r in main.iterrows():
            sure = "Helps" if r.high < 0 else "Hurts" if r.low > 0 else "Could be luck"
            out.append(f"| {CHANGES[k]} | {r.effect:+.1f} min | {r.low:+.1f} to {r.high:+.1f} | {sure} |")
        both = effects[effects.index.str.contains(":")]
        big = both.loc[both["effect"].abs().idxmax()]
        a, b = big.name.split(":")
        if big.low > 0 or big.high < 0:
            how = "overlap, so doing both helps less than you would expect" if big.effect > 0 else "help each other"
            out += ["", f"*{CHANGES[a]}* and *{CHANGES[b].lower()}* {how} ({big.effect:+.1f} min, 95% range {big.low:+.1f} to {big.high:+.1f})."]
        share = anova["sum_sq"] / anova["sum_sq"].sum() * 100
        out += ["", f"Luck of the shift explains {share['C(shift)']:.0f}% of all the variation, which is why every mix is tried on the same shifts.", ""]
    out += ["## How to read this", "", "- An effect is the average change in stopped minutes a shift when that change is made, over every mix of the others.",
            "- Ranges come from a linear model with shift as a block and errors clustered by shift.", "- Stopped minutes are lopsided (many zeros, a few long stops), "
            "so treat the ranges as good guides, not exact limits.", "- This describes the simulator. A real plant needs its own trial.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    data = run()
    data.to_csv(HERE / "levers.csv", index=False)
    text = report(data)
    (HERE / "LEVERS.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
