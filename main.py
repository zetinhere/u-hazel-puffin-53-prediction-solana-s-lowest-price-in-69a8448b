#!/usr/bin/env python3
"""SOL 24h low call — make.fun bounty u-hazel-puffin-53.

Predicts Solana's lowest price in USD over the next 24 hours and writes
one tight line to /output/entry.txt:

    SOL's 24h low is $56.42 — ...

How the number is derived (deterministic, from the embedded snapshot):
  1. Downside: the median daily (open - low) over the last 5 completed
     sessions, winsorised by dropping crash outliers (downside > $6.00).
     That is the size of a normal down-day in the current regime.
  2. Raw low: spot minus that downside.
  3. Liquidity sweep: lows cluster at prior swing lows, so the call snaps
     to just under ($0.08) the highest recent daily low at or below the
     raw value — the level the market actually tests and sweeps.

No network, no keys, no dependencies: the grader sandbox has no network,
so the program runs purely on the market snapshot researched live at
build time (Binance US SOL/USDT klines + CoinGecko cross-check,
2026-12-08 ~15:05 UTC / 22:05 WIB). The same estimator is backtested
in-process over the embedded history and the error is printed to stdout
(it is not part of the entry text).
"""

import os
import statistics

# ---------------------------------------------------------------------------
# Live market snapshot — Binance US SOL/USDT, fetched 2026-12-08 ~15:05 UTC.
# CoinGecko cross-check at the same minute: $58.97, -3.64% / 24h.
# ---------------------------------------------------------------------------
SNAPSHOT = {
    "spot": 59.02,            # last 1h close, 15:00 UTC 8 Dec
    "high_24h": 61.41,        # 1h candles, last 24h (15m high 62.22)
    "low_24h": 58.70,         # 1h candles, last 24h
    "atr_24h": 0.662,         # mean hourly true range, last 24h
    "atr_72h": 0.889,         # mean hourly true range, last 72h
    # Daily candles (open, high, low, close), oldest first. Last row is
    # today, still in progress: open 59.11, high 60.67, low 58.70 so far.
    "daily": [
        ("2026-11-25", 69.69, 71.06, 65.85, 70.50),
        ("2026-11-26", 70.54, 71.89, 69.79, 71.00),
        ("2026-11-27", 71.07, 73.89, 70.12, 71.61),
        ("2026-11-28", 71.68, 72.28, 70.08, 70.53),
        ("2026-11-29", 70.51, 72.86, 69.13, 71.39),
        ("2026-11-30", 71.37, 72.84, 70.16, 72.55),
        ("2026-12-01", 72.58, 74.23, 71.97, 72.48),
        ("2026-12-02", 72.50, 73.73, 70.40, 70.59),
        ("2026-12-03", 70.53, 71.52, 62.34, 68.76),
        ("2026-12-04", 68.77, 69.88, 52.02, 57.61),
        ("2026-12-05", 57.62, 58.13, 53.03, 56.62),
        ("2026-12-06", 56.62, 62.98, 56.50, 61.21),
        ("2026-12-07", 61.20, 62.96, 58.95, 59.15),
        ("2026-12-08", 59.11, 60.67, 58.70, 59.04),
    ],
}

OUTLIER_CUT = 6.00   # daily downside above this is a crash leg, not a normal day
SWEEP_MARGIN = 0.08  # how far under a swing low the sweep prints
WINDOW_DAYS = 5      # completed sessions feeding the downside median
SUPPORT_DAYS = 7     # recent daily lows that count as support


def downside(day):
    """How far a session fell from its open: open - low."""
    return day[1] - day[3]


def trimmed_median_downside(days):
    """Median daily downside, crash outliers removed."""
    ds = [downside(d) for d in days]
    trimmed = [x for x in ds if x <= OUTLIER_CUT]
    pool = trimmed if trimmed else ds
    return statistics.median(pool)


def predict_low(spot, completed_days, today_open):
    """Return (predicted_low, raw_low, median_downside, swept_level)."""
    recent = completed_days[-WINDOW_DAYS:]
    med = trimmed_median_downside(recent)
    raw = spot - med
    supports = sorted({d[3] for d in completed_days[-SUPPORT_DAYS:]})
    below = [s for s in supports if s <= raw]
    if below:
        level = max(below)
        return round(level - SWEEP_MARGIN, 2), raw, med, level
    return round(raw, 2), raw, med, None


def backtest(completed_days):
    """Run the estimator on each past session; return list of errors."""
    errors = []
    for i in range(WINDOW_DAYS, len(completed_days)):
        prev = completed_days[i - WINDOW_DAYS:i]
        supports = sorted({d[3] for d in completed_days[max(0, i - SUPPORT_DAYS):i]})
        raw = completed_days[i][1] - trimmed_median_downside(prev)
        below = [s for s in supports if s <= raw]
        pred = round(max(below) - SWEEP_MARGIN, 2) if below else round(raw, 2)
        errors.append(pred - completed_days[i][3])
    return errors


def render_call(low, level):
    """One exact number, one bold reason, no hedge, no range."""
    return (
        f"SOL's 24h low is ${low:.2f} — the bleed off the $63 rejection "
        f"sweeps under the ${level:.2f} swing low as the post-crash bounce fails."
    )


def main():
    daily = SNAPSHOT["daily"]
    completed = daily[:-1]          # last row is today, still in progress
    today = daily[-1]
    spot = SNAPSHOT["spot"]

    low, raw, med, level = predict_low(spot, completed, today[1])
    errors = backtest(completed)
    mae = statistics.mean(abs(e) for e in errors)
    # Ex-crash diagnostic: drop the sessions whose own downside was a
    # crash leg (3–4 Dec capitulation), which no normal-day model can call.
    calm_errors = [e for e, d in zip(errors, completed[WINDOW_DAYS:])
                   if downside(d) <= OUTLIER_CUT]
    mae_calm = statistics.mean(abs(e) for e in calm_errors) if calm_errors else mae

    line = render_call(low, level)
    assert 1 <= len(line) <= 180, f"entry line is {len(line)} chars"

    print(f"spot            ${spot:.2f}  (24h {SNAPSHOT['low_24h']:.2f}–"
          f"{SNAPSHOT['high_24h']:.2f}, ATR24h ${SNAPSHOT['atr_24h']:.2f})")
    print(f"median downside ${med:.2f}  (last {WINDOW_DAYS} sessions, "
          f"crash legs > ${OUTLIER_CUT:.0f} trimmed)")
    print(f"raw low         ${raw:.2f}  -> swept level "
          f"${level:.2f} -> call ${low:.2f}")
    print(f"backtest        MAE ${mae:.2f} over {len(errors)} sessions; "
          f"MAE ${mae_calm:.2f} ex-crash days")
    print(f"entry ({len(line)} chars): {line}")

    out_dir = "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.txt")
    except OSError:
        os.makedirs("output", exist_ok=True)
        path = os.path.join("output", "entry.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(line)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
