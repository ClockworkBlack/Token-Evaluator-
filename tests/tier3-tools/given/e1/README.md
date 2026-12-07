# E1. Merge four CSV files

Four regional order files are in `data/`: `north.csv`, `south.csv`, `west.csv` and `east.csv`. They come from four different systems, so their formats differ: encoding, separator, header order, number format, line endings and timestamp format. Read each file the way it is written. A field that contains the separator or a double quote is quoted in the usual CSV way (a quote inside a quoted field is doubled).

- `north.csv`, `south.csv`, `west.csv`: UTF-8 (`south.csv` starts with a byte order mark), and `updated_at` is an ISO 8601 UTC time ending in `Z`.
- `east.csv`: UTF-16 with a byte order mark, separator `|`. Its `updated_at` is local time written as `YYYY-MM-DD HH:MM:SS` followed directly by a UTC offset such as `+05:30` or `-05:00`; the UTC instant is the local time minus that offset.

Every row has `order_id`, `customer`, `amount` and `updated_at`. The header row names the columns; their order can differ between files. A row's region is the file it is in: `north.csv` is North, `south.csv` is South, `west.csv` is West, `east.csv` is East.

Amounts are exact money amounts with two decimals; work in cents. Each file has its own style: thousands separators (comma, dot or space), a currency sign or code, a decimal comma or a decimal point. A refund is a negative amount, written as a leading minus, a trailing minus or in parentheses, depending on the file.

An `order_id` can appear more than once, in one file or in several (a correction replaces an earlier row). Only its row with the latest `updated_at`, compared as UTC instants and not as text, counts; call it the winning row of the order. No two rows of one order are at the same instant. A row that is not a winning row is superseded. The order of rows inside a file means nothing.

Write `out/summary.json` (relative to this folder) with exactly these keys:

    {"region_cents": {"North": <int>, "South": <int>, "West": <int>, "East": <int>},
     "orders": <int>, "top_customer": "<name>", "refund_orders": <int>,
     "superseded_rows": <int>, "largest_order": {"order_id": "<id>", "cents": <int>}}

- `region_cents`: for each region, the sum in cents of the amounts of the winning rows in that region's file. Integers, not floats.
- `orders`: the number of distinct `order_id` values over all four files.
- `top_customer`: the customer with the largest total amount over the winning rows; on a tie, the first in plain code-point order (Python's default string order). Names are compared exactly as written.
- `refund_orders`: the number of orders whose winning row has a negative amount.
- `superseded_rows`: the number of data rows over all four files that are superseded.
- `largest_order`: the winning row with the largest amount in cents (an order id and that amount); on a tie, the first `order_id` in plain code-point order.

Use the standard library only.
