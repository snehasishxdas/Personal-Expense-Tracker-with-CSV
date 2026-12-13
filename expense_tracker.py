"""Personal Expense Tracker with CSV storage and interactive CLI menu."""

from collections import defaultdict
import csv
from datetime import datetime
import math
import os
from pathlib import Path
import shutil
import tempfile

DEFAULT_FILE = Path(__file__).resolve().parent / "expenses.csv"
FILE = str(DEFAULT_FILE)
TMP_FILE = Path(tempfile.gettempdir()) / "expenses.csv"
FIELDS = ["date", "category", "description", "amount"]
CATEGORIES = ["Food", "Travel", "Study", "Bills", "Fun"]


def is_ephemeral_storage() -> bool:
    """Return True when using ephemeral /tmp storage (e.g. on Vercel)."""
    if FILE != str(DEFAULT_FILE):
        return False
    return bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV")) or not os.access(
        DEFAULT_FILE.parent, os.W_OK
    )


def _resolve_path(filepath=None) -> Path:
    if filepath is not None:
        return Path(filepath)
    if is_ephemeral_storage():
        return TMP_FILE
    return Path(FILE)


def validate_date(date_text: str) -> str:
    """Validate a YYYY-MM-DD date string and return its normalized form."""
    cleaned = date_text.strip()
    parsed = datetime.strptime(cleaned, "%Y-%m-%d")
    return parsed.strftime("%Y-%m-%d")


def validate_month(month_text: str) -> str:
    """Validate a YYYY-MM month string and return its normalized form."""
    cleaned = month_text.strip()
    if len(cleaned) != 7:
        raise ValueError("Month must be in YYYY-MM format (e.g. 2026-10).")
    parsed = datetime.strptime(cleaned, "%Y-%m")
    return parsed.strftime("%Y-%m")


def validate_category(category_text: str) -> str:
    """Validate category against the supported list (name or 1-based number)."""
    cleaned = category_text.strip()
    if not cleaned:
        raise ValueError("Category cannot be empty.")

    if cleaned.isdigit():
        idx = int(cleaned)
        if 1 <= idx <= len(CATEGORIES):
            return CATEGORIES[idx - 1]
        raise ValueError(f"Choose a category number between 1 and {len(CATEGORIES)}.")

    lookup = {cat.lower(): cat for cat in CATEGORIES}
    if cleaned.lower() in lookup:
        return lookup[cleaned.lower()]

    valid_list = ", ".join(CATEGORIES)
    raise ValueError(f"Unknown category '{cleaned}'. Choose from: {valid_list}.")


def validate_description(description_text: str) -> str:
    """Validate that description is non-empty."""
    cleaned = " ".join(description_text.strip().split())
    if not cleaned:
        raise ValueError("Description cannot be empty.")
    return cleaned


def validate_amount(amount_value) -> float:
    """Validate amount as a finite positive number."""
    if isinstance(amount_value, str):
        cleaned = amount_value.strip()
        if not cleaned:
            raise ValueError("Amount cannot be empty.")
        amount = float(cleaned)
    else:
        amount = float(amount_value)

    if math.isnan(amount) or math.isinf(amount):
        raise ValueError("Amount must be a valid finite number.")
    if amount < 0:
        raise ValueError("Amount cannot be negative.")
    if amount == 0:
        raise ValueError("Amount must be greater than 0.")
    return round(amount, 2)


def ensure_csv_exists(filepath=None) -> Path:
    """Create the CSV file with the header row (or seed from bundled CSV on ephemeral FS)."""
    path = _resolve_path(filepath)
    needs_header = not path.exists() or path.stat().st_size == 0
    if needs_header:
        path.parent.mkdir(parents=True, exist_ok=True)
        if (
            filepath is None
            and is_ephemeral_storage()
            and DEFAULT_FILE.exists()
            and DEFAULT_FILE.stat().st_size > 0
        ):
            shutil.copyfile(DEFAULT_FILE, path)
        else:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=FIELDS)
                writer.writeheader()
    return path


def get_seed_count() -> int:
    """Return the number of expense rows in the bundled default CSV file."""
    if not DEFAULT_FILE.exists() or DEFAULT_FILE.stat().st_size == 0:
        return 0
    return len(load_expenses(DEFAULT_FILE))


def load_expenses(filepath=None) -> list[dict[str, str]]:
    """Load all expenses from the CSV file using csv.DictReader."""
    path = _resolve_path(filepath)
    try:
        with open(path, "r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = []
            for row in reader:
                if not row or not any(str(v or "").strip() for v in row.values()):
                    continue
                rows.append(
                    {
                        "date": (row.get("date") or "").strip(),
                        "category": (row.get("category") or "").strip(),
                        "description": (row.get("description") or "").strip(),
                        "amount": f"{float(row['amount']):.2f}",
                    }
                )
            return rows
    except FileNotFoundError:
        return []


def save_expense(row: dict, filepath=None) -> dict[str, str]:
    """Validate and append a single expense row to the CSV file."""
    validated_row = {
        "date": validate_date(str(row["date"])),
        "category": validate_category(str(row["category"])),
        "description": validate_description(str(row["description"])),
        "amount": f"{validate_amount(row['amount']):.2f}",
    }
    path = ensure_csv_exists(filepath)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writerow(validated_row)
    return validated_row


def filter_expenses(
    rows: list[dict[str, str]],
    category: str | None = None,
    month: str | None = None,
) -> list[dict[str, str]]:
    """Filter expenses by category and/or YYYY-MM month prefix."""
    normalized_cat = validate_category(category) if category else None
    normalized_month = validate_month(month) if month else None

    result = []
    for row in rows:
        if normalized_cat and row["category"].lower() != normalized_cat.lower():
            continue
        if normalized_month and row["date"][:7] != normalized_month:
            continue
        result.append(row)
    return result


def totals_by_category(rows: list[dict[str, str]]) -> dict[str, float]:
    """Return total spending grouped by category."""
    totals = defaultdict(float)
    for row in rows:
        totals[row["category"]] += float(row["amount"])
    return {cat: round(amount, 2) for cat, amount in totals.items()}


def summarize_expenses(rows: list[dict[str, str]]) -> dict:
    """Compute category totals, grand total, count, and biggest single expense."""
    cat_totals = totals_by_category(rows)
    grand_total = round(sum(cat_totals.values()), 2)
    biggest = None
    if rows:
        biggest = max(rows, key=lambda r: float(r["amount"]))
    return {
        "count": len(rows),
        "category_totals": cat_totals,
        "grand_total": grand_total,
        "biggest_expense": biggest,
    }


def print_expenses_table(rows: list[dict[str, str]], title: str = "Expenses") -> None:
    """Display expenses in a tidy aligned console table."""
    print(f"\n--- {title} ---")
    if not rows:
        print("No expenses found.")
        return

    desc_width = max(len("Description"), *(len(r["description"]) for r in rows))
    desc_width = min(desc_width, 36)

    header = f"{'#':>3}  {'Date':<10}  {'Category':<8}  {'Description':<{desc_width}}  {'Amount':>10}"
    separator = "-" * len(header)
    print(separator)
    print(header)
    print(separator)

    total = 0.0
    for idx, row in enumerate(rows, start=1):
        amt = float(row["amount"])
        total += amt
        desc = row["description"]
        if len(desc) > desc_width:
            desc = desc[: desc_width - 3] + "..."
        print(
            f"{idx:>3}  {row['date']:<10}  {row['category']:<8}  "
            f"{desc:<{desc_width}}  {amt:>10.2f}"
        )

    print(separator)
    print(f"{'Total (' + str(len(rows)) + ' items)':<{len(header) - 11}} {total:>10.2f}")


def _prompt_until_valid(prompt_text: str, validator):
    """Prompt the user repeatedly until validator succeeds."""
    while True:
        raw = input(prompt_text)
        try:
            return validator(raw)
        except ValueError as err:
            print(f"  Invalid input: {err}")


def handle_add_expense(filepath=None) -> None:
    """Prompt for and save a new expense with immediate field validation."""
    print("\n--- Add Expense ---")
    print("Categories:", ", ".join(f"{i}) {c}" for i, c in enumerate(CATEGORIES, start=1)))

    date_val = _prompt_until_valid("Date (YYYY-MM-DD): ", validate_date)
    category_val = _prompt_until_valid("Category (name or 1-5): ", validate_category)
    desc_val = _prompt_until_valid("Description: ", validate_description)
    amount_val = _prompt_until_valid("Amount: ", validate_amount)

    saved = save_expense(
        {
            "date": date_val,
            "category": category_val,
            "description": desc_val,
            "amount": amount_val,
        },
        filepath=filepath,
    )
    print(
        f"Saved: {saved['date']} | {saved['category']} | "
        f"{saved['description']} | {saved['amount']}"
    )


def handle_view_all(filepath=None) -> None:
    """Load and display all stored expenses."""
    rows = load_expenses(filepath)
    print_expenses_table(rows, title="All Expenses")


def handle_filter(filepath=None) -> None:
    """Filter expenses by category, month, or both."""
    rows = load_expenses(filepath)
    if not rows:
        print("\nNo expenses recorded yet.")
        return

    print("\n--- Filter Expenses ---")
    print("1) By category")
    print("2) By month (YYYY-MM)")
    print("3) By both category and month")
    choice = input("Choose filter option (1-3): ").strip()

    category = None
    month = None
    if choice in ("1", "3"):
        print("Categories:", ", ".join(f"{i}) {c}" for i, c in enumerate(CATEGORIES, start=1)))
        category = _prompt_until_valid("Category (name or 1-5): ", validate_category)
    if choice in ("2", "3"):
        month = _prompt_until_valid("Month (YYYY-MM): ", validate_month)
    if choice not in ("1", "2", "3"):
        print("Invalid filter choice. Returning to menu.")
        return

    filtered = filter_expenses(rows, category=category, month=month)
    parts = [p for p in (category, month) if p]
    print_expenses_table(filtered, title=f"Filtered Expenses ({', '.join(parts)})")


def handle_summary(filepath=None) -> None:
    """Display totals per category, grand total, and biggest single expense."""
    rows = load_expenses(filepath)
    summary = summarize_expenses(rows)

    print("\n--- Expense Summary ---")
    if summary["count"] == 0:
        print("No expenses recorded yet.")
        return

    print(f"{'Category':<12} {'Total':>10}")
    print("-" * 23)
    for category, total in sorted(
        summary["category_totals"].items(), key=lambda item: item[1], reverse=True
    ):
        print(f"{category:<12} {total:>10.2f}")
    print("-" * 23)
    print(f"{'Grand Total':<12} {summary['grand_total']:>10.2f}")

    biggest = summary["biggest_expense"]
    print(
        f"\nBiggest single expense: {biggest['description']} "
        f"({biggest['category']}, {biggest['date']}) - {float(biggest['amount']):.2f}"
    )


def main() -> None:
    """Run the interactive menu loop."""
    ensure_csv_exists()
    print("=== Personal Expense Tracker ===")
    while True:
        print("\nMenu:")
        print("  1. Add expense")
        print("  2. View all expenses")
        print("  3. Filter expenses")
        print("  4. Summary")
        print("  5. Quit")

        choice = input("Choose an option (1-5): ").strip()
        if choice == "1":
            handle_add_expense()
        elif choice == "2":
            handle_view_all()
        elif choice == "3":
            handle_filter()
        elif choice == "4":
            handle_summary()
        elif choice == "5":
            print("Goodbye! Your expenses are saved in expenses.csv.")
            break
        else:
            print("Invalid option. Please enter a number from 1 to 5.")


if __name__ == "__main__":
    main()
