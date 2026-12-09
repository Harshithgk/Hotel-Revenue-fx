1. What it does: converts monthly realized (Completed) hotel revenue from INR into USD, EUR or GBP using each month's historical Frankfurter FX rate, and measures how much of the revenue trend is the rupee moving.
2. How to run: `pip install pandas requests matplotlib`, then `python fx_reporter.py --csv ../code/hotel_bookings_1.csv --currency USD` (needs internet; outputs a table, a CSV and fx_trend_usd.png). Quick live-API check: run fx_live_demo.ipynb.
3. Design decision: revenue is assigned to the month of checkout and each month uses its last-day rate (the API returns the nearest earlier business day on weekends, recorded in rate_date_used); the partial last month (Jan 2025) is dropped.
4. Error handling: every API call has a 5 s timeout and 2 attempts; failures fall back to fx_rates_cache.csv (rates saved from a live run) or become NaN, so the run never crashes.
5. Limitation: one month-end rate stands in for the whole month, so a daily-average rate would be more accurate; the cache only holds USD, so EUR and GBP need a live connection.
6. Cleaning: zero-room and invalid-stay rows are excluded (Footnotes 1 and 3) and only Completed bookings count as revenue (Footnote 8).
