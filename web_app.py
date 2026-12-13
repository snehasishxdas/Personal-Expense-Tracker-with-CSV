"""Lightweight HTTP server exposing the Personal Expense Tracker as a website."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import parse_qs, urlparse

from expense_tracker import (
    CATEGORIES,
    ensure_csv_exists,
    filter_expenses,
    get_seed_count,
    is_ephemeral_storage,
    load_expenses,
    save_expense,
    summarize_expenses,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "public"
CSV_LOCK = threading.Lock()

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".svg": "image/svg+xml",
}


class ExpenseRequestHandler(BaseHTTPRequestHandler):
    """Serve static frontend assets and CSV-backed JSON API endpoints."""

    def log_message(self, format: str, *args) -> None:
        # Keep console output concise and safe under serverless request adapters.
        client = self.client_address[0] if getattr(self, "client_address", None) else "-"
        print(f"[web] {client} - {format % args}")

    def _send_bytes(self, status: int, content_type: str, body: bytes, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body)

    def _serve_static(self, rel_path: str):
        target = (STATIC_DIR / rel_path).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "File not found."})
            return
        content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send_bytes(HTTPStatus.OK, content_type, target.read_bytes())

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)
        route_override = (params.get("route") or [""])[0].strip().lower()

        if path == "/":
            self._serve_static("index.html")
            return
        if path in ("/styles.css", "/app.js"):
            self._serve_static(path.lstrip("/"))
            return

        if path == "/api/expenses.csv" or route_override == "csv":
            with CSV_LOCK:
                csv_path = ensure_csv_exists()
                data = csv_path.read_bytes()
            self._send_bytes(
                HTTPStatus.OK,
                "text/csv; charset=utf-8",
                data,
                extra_headers={"Content-Disposition": 'attachment; filename="expenses.csv"'},
            )
            return

        if path in ("/api/expenses", "/api/index", "/api") or route_override == "expenses":
            category = (params.get("category") or [""])[0].strip() or None
            month = (params.get("month") or [""])[0].strip() or None

            with CSV_LOCK:
                ensure_csv_exists()
                all_rows = load_expenses()

            try:
                filtered_rows = filter_expenses(all_rows, category=category, month=month)
            except ValueError as err:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(err)})
                return

            months = sorted({row["date"][:7] for row in all_rows if len(row["date"]) >= 7}, reverse=True)
            overall_summary = summarize_expenses(all_rows)
            filtered_summary = summarize_expenses(filtered_rows)
            ephemeral = is_ephemeral_storage()

            response_payload = {
                "expenses": filtered_rows,
                "filtered_summary": filtered_summary,
                "overall_summary": overall_summary,
                "categories": CATEGORIES,
                "months": months,
                "storage": "ephemeral" if ephemeral else "local-csv",
            }
            if ephemeral:
                response_payload["seed_count"] = get_seed_count()

            self._send_json(HTTPStatus.OK, response_payload)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def do_POST(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        route_override = (params.get("route") or [""])[0].strip().lower()
        is_expenses_route = (
            route_override == "expenses"
            or (route_override == "" and parsed.path in ("/api/expenses", "/api/index", "/api"))
        )
        if not is_expenses_route:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length header."})
            return

        if content_length <= 0 or content_length > 65536:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid request body size."})
            return

        raw_body = self.rfile.read(content_length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Request body must be valid JSON."})
            return

        required = ("date", "category", "description", "amount")
        missing = [field for field in required if field not in payload]
        if missing:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": f"Missing required field(s): {', '.join(missing)}."},
            )
            return

        try:
            with CSV_LOCK:
                saved = save_expense(payload)
        except (ValueError, TypeError) as err:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(err)})
            return

        self._send_json(HTTPStatus.CREATED, {"expense": saved})


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the HTTP server until interrupted."""
    ensure_csv_exists()
    server = ThreadingHTTPServer((host, port), ExpenseRequestHandler)
    print(f"Personal Expense Tracker website running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down web server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the Personal Expense Tracker web UI.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on (default: 8000)")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port)
