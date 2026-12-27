# Which change matters most?

A designed experiment: all 16 mixes of four changes, each tried on the same 60 simulated shifts per plant (1,920 shifts in total). Made by [`levers.py`](levers.py).

## Oak Plant

With no changes the line stops **25.8 minutes** a shift.

| Change | Effect on stopped minutes | 95% range | Real or luck? |
|---|---|---|---|
| One more box by the line | -20.2 min | -24.0 to -16.5 | Helps |
| One more cart | -7.3 min | -9.9 to -4.7 | Helps |
| Three more boxes in the storeroom | -0.2 min | -0.5 to +0.1 | Could be luck |
| Line 10% faster | +8.1 min | +5.2 to +11.0 | Hurts |

Luck of the shift explains 48% of all the variation, which is why every mix is tried on the same shifts.

## River Plant

With no changes the line stops **16.1 minutes** a shift.

| Change | Effect on stopped minutes | 95% range | Real or luck? |
|---|---|---|---|
| One more cart | -10.9 min | -15.7 to -6.2 | Helps |
| One more box by the line | -8.2 min | -10.7 to -5.7 | Helps |
| Three more boxes in the storeroom | -0.0 min | -0.1 to +0.0 | Could be luck |
| Line 10% faster | +2.9 min | +1.6 to +4.3 | Hurts |

*One more cart* and *one more box by the line* overlap, so doing both helps less than you would expect (+9.7 min, 95% range +6.3 to +13.1).

Luck of the shift explains 42% of all the variation, which is why every mix is tried on the same shifts.

## How to read this

- An effect is the average change in stopped minutes a shift when that change is made, over every mix of the others.
- Ranges come from a linear model with shift as a block and errors clustered by shift.
- Stopped minutes are lopsided (many zeros, a few long stops), so treat the ranges as good guides, not exact limits.
- This describes the simulator. A real plant needs its own trial.
