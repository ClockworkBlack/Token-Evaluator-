# E1. Merge three CSV files

Three regional order files are in `data/`: `north.csv`, `south.csv` and `west.csv`. All are UTF-8. They come from three different systems, so their formats differ (separator, header order, number format, line endings). Read each file the way it is written.

Every row has `order_id`, `customer`, `amount` and `updated_at`. The header row names the columns; their order can differ between files. A row's region is the file it is in: `north.csv` is North, `south.csv` is South, `west.csv` is West.

An `order_id` can appear more than once, in one file or in several. Only its row with the latest `updated_at` counts. No two rows of one order have the same `updated_at`, and `updated_at` is an ISO 8601 UTC time ending in `Z` in every file. Amounts are exact money amounts with two decimals; work in cents. Refunds are negative amounts.

Write `out/summary.json` (relative to this folder) with exactly these keys:

    {"region_cents": {"North": <int>, "South": <int>, "West": <int>}, "orders": <int>, "top_customer": "<name>"}

- `region_cents`: for each region, the sum in cents of the amounts of the rows that count (the winning row of each order is counted in the region of the file it is in). Integers, not floats.
- `orders`: the number of distinct `order_id` values over all three files.
- `top_customer`: the customer with the largest total amount over the rows that count; on a tie, the alphabetically first. Names are compared exactly as written.

Use the standard library only.
