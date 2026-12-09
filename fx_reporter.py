"""Multi-currency revenue reporter.

Converts monthly realized (Completed) hotel revenue from INR into a chosen currency using each
MONTH's historical FX rate from the Frankfurter API (free, no key), then measures how much of the
revenue trend is just the rupee moving.

Usage:
    python fx_reporter.py --csv hotel_bookings_1.csv --currency USD
"""
import argparse
import os
import sys
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests

API = "https://api.frankfurter.app"
CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fx_rates_cache.csv")


def load_cache():
    if os.path.exists(CACHE_FILE):
        return pd.read_csv(CACHE_FILE)
    return pd.DataFrame(columns=["fx_date", "currency", "rate", "rate_date_used"])


def get_rate(date_str, symbol, timeout=5, retries=2):
    """One live API call. Returns (rate, date_used), or (None, None) if every attempt fails.
    Timeouts, HTTP errors and malformed/missing data are caught so the run never crashes."""
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(f"{API}/{date_str}", params={"base": "INR", "symbols": symbol}, timeout=timeout)
            r.raise_for_status()
            j = r.json()
            return float(j["rates"][symbol]), j["date"]
        except (requests.RequestException, KeyError, ValueError, TypeError) as e:
            print(f"  [api] {date_str} {symbol} attempt {attempt}/{retries} failed: {type(e).__name__}")
            time.sleep(0.5)
    return None, None


def monthly_revenue(csv_path):
    # keep_default_na=False so the loyalty tier "None" is not read as missing (Footnote 7)
    df = pd.read_csv(csv_path, keep_default_na=False, na_values=[""])
    for c in ("checkin_date", "checkout_date"):
        df[c] = pd.to_datetime(df[c])
    bad = (df["num_rooms"] == 0) | (df["checkout_date"] <= df["checkin_date"])   # Footnotes 3 and 1
    done = df[(df["booking_status"] == "Completed") & ~bad].copy()               # Footnote 8
    done["month"] = done["checkout_date"].dt.to_period("M")                       # revenue realized at checkout
    monthly = done.groupby("month")["total_amount"].sum().rename("revenue_inr").reset_index()
    # drop a trailing month the data does not fully cover (here: Jan 2025, data ends 7 Jan)
    last_seen = df["checkout_date"].max()
    if last_seen < monthly["month"].iloc[-1].end_time.normalize():
        dropped = monthly["month"].iloc[-1]
        monthly = monthly.iloc[:-1]
        print(f"Dropped partial month {dropped} (data ends {last_seen.date()}).")
    return monthly


def attach_rates(monthly, currency, timeout, retries):
    cache = load_cache()
    out = monthly.copy()
    out["fx_date"] = out["month"].dt.to_timestamp("M").dt.strftime("%Y-%m-%d")   # month-end date
    rates, used, source = [], [], []
    for d in out["fx_date"]:
        rate, date_used = get_rate(d, currency, timeout, retries)
        src = "live"
        if rate is None:                                                        # offline fallback
            hit = cache[(cache["fx_date"] == d) & (cache["currency"] == currency)]
            if len(hit):
                rate, date_used, src = float(hit["rate"].iloc[0]), hit["rate_date_used"].iloc[0], "cache"
            else:
                src = "missing"
        rates.append(rate); used.append(date_used); source.append(src)
    out["rate"], out["rate_date_used"], out["rate_source"] = rates, used, source
    return out


def save_new_rates_to_cache(table, currency):
    live = table[table["rate_source"] == "live"]
    if live.empty:
        return
    cache = load_cache()
    new = pd.DataFrame({"fx_date": live["fx_date"], "currency": currency,
                        "rate": live["rate"], "rate_date_used": live["rate_date_used"]})
    cache = pd.concat([cache, new]).drop_duplicates(["fx_date", "currency"], keep="last")
    cache.sort_values(["currency", "fx_date"]).to_csv(CACHE_FILE, index=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="hotel_bookings_1.csv")
    ap.add_argument("--currency", default="USD", choices=["USD", "EUR", "GBP"])
    ap.add_argument("--out", default=".")
    ap.add_argument("--timeout", type=float, default=5)
    ap.add_argument("--retries", type=int, default=2)
    a = ap.parse_args()
    cur = a.currency

    monthly = monthly_revenue(a.csv)
    t = attach_rates(monthly, cur, a.timeout, a.retries)
    save_new_rates_to_cache(t, cur)

    print("\nrate sources:", t["rate_source"].value_counts().to_dict())
    ok = t.dropna(subset=["rate"]).copy()
    if len(ok) < 2:
        print("Not enough FX rates to report a trend (API unreachable and no cached rates). Nothing crashed; exiting.")
        sys.exit(0)

    ok[f"revenue_{cur.lower()}"] = ok["revenue_inr"] * ok["rate"]
    col = f"revenue_{cur.lower()}"
    ok["inr_mom_pct"] = ok["revenue_inr"].pct_change() * 100
    ok[f"{cur.lower()}_mom_pct"] = ok[col].pct_change() * 100
    ok.to_csv(os.path.join(a.out, f"monthly_revenue_{cur.lower()}.csv"), index=False)

    first, last = ok.iloc[0], ok.iloc[-1]
    inr_g = (last["revenue_inr"] / first["revenue_inr"] - 1) * 100
    cur_g = (last[col] / first[col] - 1) * 100
    fx_move = (last["rate"] / first["rate"] - 1) * 100
    lost = inr_g - cur_g
    show = ok[["month", "revenue_inr", col, "rate", "rate_date_used", "inr_mom_pct", f"{cur.lower()}_mom_pct"]].copy()
    show[["revenue_inr", col, "rate", "inr_mom_pct", f"{cur.lower()}_mom_pct"]] = show[["revenue_inr", col, "rate", "inr_mom_pct", f"{cur.lower()}_mom_pct"]].round(4)
    print(show.to_string(index=False))
    print(f"\nINR growth {first['month']} -> {last['month']}: {inr_g:.1f}%")
    print(f"{cur} growth over the same months:  {cur_g:.1f}%")
    print(f"INR vs {cur} move:                  {fx_move:.1f}%")
    print(f"Growth lost to FX: {lost:.1f} points ({lost / inr_g * 100:.0f}% of the apparent growth)")
    valid = ok.dropna(subset=["inr_mom_pct"])          # the first month has no month-on-month change
    flips = valid[(valid["inr_mom_pct"] > 0) != (valid[f"{cur.lower()}_mom_pct"] > 0)]
    for _, r in flips.iterrows():
        print(f"Direction reverses in {r['month']}: {r['inr_mom_pct']:+.1f}% in INR, {r[f'{cur.lower()}_mom_pct']:+.1f}% in {cur}.")

    x = ok["month"].astype(str)
    plt.figure(figsize=(9, 4.5))
    plt.plot(x, ok["revenue_inr"] / first["revenue_inr"] * 100, marker="o", label="Revenue in INR")
    plt.plot(x, ok[col] / first[col] * 100, marker="o", label=f"Revenue in {cur} (month-end FX)")
    plt.axhline(100, color="grey", lw=0.8, ls="--")
    plt.xticks(rotation=45); plt.ylabel(f"Index ({x.iloc[0]} = 100)")
    plt.title(f"Monthly realized revenue: INR vs FX-adjusted {cur}")
    plt.legend(); plt.tight_layout()
    plt.savefig(os.path.join(a.out, f"fx_trend_{cur.lower()}.png"), dpi=200)
    print("saved chart and table to", os.path.abspath(a.out))


if __name__ == "__main__":
    main()
