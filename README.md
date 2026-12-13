# Personal Expense Tracker with CSV

A Python 3.10+ Personal Expense Tracker that records daily expenses by category, validates inputs immediately, persists data to `expenses.csv`, and provides both:

1. **Interactive Terminal CLI** (`expense_tracker.py`) built strictly with Python's standard library (`csv`, `datetime`, `collections`, `pathlib`, `math`).
2. **Local & Vercel Web Dashboard** (`web_app.py`, `api/index.py`, `public/`) built with Python's built-in `http.server` so you can view KPIs, category charts, filterable tables, and add new expenses directly in your browser. Locally, both interfaces read from and write to the exact same `expenses.csv`.

---

## Features

- **Persistent CSV Storage**: Uses `csv.DictReader` and `csv.DictWriter` with `newline=""` and `encoding="utf-8"`. Automatically creates `expenses.csv` with the header `date,category,description,amount` if missing or empty.
- **Immediate Input Validation**:
  - Dates validated with `datetime.strptime(..., "%Y-%m-%d")`.
  - Categories validated against `Food`, `Travel`, `Study`, `Bills`, `Fun` (supports name or `1–5` shortcut in CLI).
  - Descriptions must be non-empty.
  - Amounts validated with `float()`, rejecting negative numbers, `0`, `NaN`, and `inf`.
- **View & Filter**: Displays expenses in a formatted table and supports filtering by **category** and/or **month** (`YYYY-MM`, matching the first 7 characters of `date`).
- **Summary Statistics**: Totals per category, grand total, and the biggest single expense.
- **Web Interface**: Live dashboard with KPI cards, SVG donut & category progress bars, instant form validation, search/category/month filters, and a one-click CSV download (`/api/expenses.csv`).

---

## Project Structure

```text
.
├── api/
│   └── index.py         # Vercel Python serverless function entrypoint
├── public/
│   ├── index.html       # Web dashboard layout
│   ├── styles.css       # Responsive styling
│   └── app.js           # Interactive client logic & SVG chart rendering
├── expense_tracker.py   # Core CSV storage, validation, summary helpers, and CLI menu
├── web_app.py           # Zero-dependency HTTP server & JSON API backed by expenses.csv
├── expenses.csv         # Persistent ledger (used locally and as seed data on Vercel)
├── test_tracker.py      # Automated unit & web API tests (unittest)
├── vercel.json          # Vercel rewrites and serverless function bundle configuration
└── README.md            # Documentation and deployment instructions
```

---

## How to Run

### 1. Run the CLI Program

Requires **Python 3.10 or newer** (no external packages needed):

```bash
python expense_tracker.py
```

Menu options:
1. `Add expense`
2. `View all expenses`
3. `Filter expenses` (by category, by month `YYYY-MM`, or both)
4. `Summary` (category totals, grand total, biggest single expense)
5. `Quit`

### 2. Run the Website

Start the local web server:

```bash
python web_app.py
```

Then open **http://127.0.0.1:8000** in your browser.

*(Optional)* Use a custom port with:

```bash
python web_app.py --port 8080
```

### 3. Deploy to Vercel

The project is pre-configured for zero-dependency Vercel hosting:
- `public/` serves `index.html`, `styles.css`, and `app.js` as static assets.
- `api/index.py` exposes the Python `BaseHTTPRequestHandler` serverless API.
- `vercel.json` rewrites `/api/expenses` and `/api/expenses.csv` to `/api/index`.
- On Vercel, the deployment filesystem is read-only, so the backend automatically seeds a writable CSV in `/tmp/expenses.csv` from `expenses.csv`, and the browser also caches newly added entries in `localStorage` so they persist across serverless cold starts and appear in CSV downloads.

Deploy with the Vercel CLI (or import the Git repository in the Vercel dashboard with Framework Preset set to **Other**):

```bash
vercel
```

### 4. Run the Automated Tests

```bash
python -m unittest test_tracker.py -v
```

---

## Example `expenses.csv`

```csv
date,category,description,amount
2026-11-03,Food,Campus cafeteria lunch,145.00
2026-11-06,Travel,Metro smart card recharge,300.00
2026-11-10,Study,Python reference handbook,480.00
2026-11-14,Bills,Mobile data monthly plan,299.00
2026-11-18,Fun,Weekend movie ticket,260.00
2026-12-01,Bills,Home broadband internet bill,699.00
```

---

## Note on One Problem Fixed

**Problem:** Empty CSV file header loss & Windows blank-row formatting.

Initially, checking only for `FileNotFoundError` before appending to `expenses.csv` failed if an empty `0`-byte `expenses.csv` file already existed—rows would be appended without the `date,category,description,amount` header, causing `csv.DictReader` to treat the first data row as column names. Additionally, omitting `newline=""` on Windows causes `csv.DictWriter` to write extra `\r` characters, producing blank rows between records.

**Fix:** Implemented `ensure_csv_exists()` in `expense_tracker.py` to check `not path.exists() or path.stat().st_size == 0` before writing the header row, and standardized all `csv` file opens on `newline=""` and `encoding="utf-8"`. `load_expenses()` also skips any stray blank lines safely.
