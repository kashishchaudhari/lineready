# What the numbers mean

Each number is worked out once, in SQL (`kpi_shift` in [`store.py`](../backend/lineready/store.py)). The web page, the CSV file and any BI tool read that same view, so they always agree. Tests compare it with what really happened in the simulator.

| Column | Meaning | How it is worked out |
|---|---|---|
| `units` | Units finished in the shift | Units started, minus the one still on the line at the end |
| `goal` | Units possible with no stops | 480 minutes ÷ minutes per unit |
| `goal_pct` | Share of the goal reached | `units` ÷ (480 ÷ minutes per unit) |
| `stops` | Times the line stood still | Count of `stop` events |
| `stop_minutes` | Minutes the line stood still | Sum of stop lengths, including a stop that is still open when the shift ends |
| `running_pct` | Availability | 1 − `stop_minutes` ÷ 480 |
| `money_lost` | Cost of standing still | `stop_minutes` × the plant's cost per minute (in `sites/*.yaml`) |

**Good to know**

- Only finished shifts are included. A shift is 8 hours; days start at midnight UTC.
- `units` can be off by one. The log shows when a unit starts, not when it ends, so the last unit can land in either shift.
- This is availability, not full OEE. The plants do not record speed loss or quality, so those parts are not claimed.
- **Why did it stop?** is the reason our data gave just before each stop. Hidden waste cannot be seen directly, so some stops show as "a surprise".
- The money figures use made-up costs for made-up plants.

**Use it elsewhere:** `/api/numbers.csv` works as a web source in Power BI (*Get data → Web*) and Excel, and as a text file in Tableau.
