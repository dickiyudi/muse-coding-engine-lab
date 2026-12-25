"""Lab Task Board: backend API CRUD + SQLite, standard library only."""
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent
DB_PATH = os.environ.get("TASK_DB", str(BASE / "tasks.db"))
STATUSES = ("pending", "in_progress", "done")
FIELDS = {"title", "description", "status"}


def connect(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE IF NOT EXISTS tasks ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,"
        " description TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending',"
        " created_at TEXT NOT NULL DEFAULT (datetime('now')),"
        " updated_at TEXT NOT NULL DEFAULT (datetime('now')))"
    )
    return conn


def validate(data, partial=False):
    """Return (clean_dict, error). Rejects unknown fields and wrong types."""
    if not isinstance(data, dict):
        return None, "body must be a JSON object"
    unknown = set(data) - FIELDS
    if unknown:
        return None, f"unknown field(s): {', '.join(sorted(unknown))}"
    clean = {}
    if not partial or "title" in data:
        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            return None, "title is required and must be non-empty text"
        clean["title"] = title.strip()
    if "description" in data:
        if not isinstance(data["description"], str):
            return None, "description must be text"
        clean["description"] = data["description"]
    if "status" in data:
        if data["status"] not in STATUSES:
            return None, f"status must be one of {', '.join(STATUSES)}"
        clean["status"] = data["status"]
    if partial and not clean:
        return None, "no updatable field provided"
    return clean, None


class Store:
    def __init__(self, db_path=None):
        self.db_path = db_path

    def _conn(self):
        return connect(self.db_path)

    def list_tasks(self):
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM tasks ORDER BY id")]

    def create(self, data):
        clean, err = validate(data)
        if err:
            return None, err
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO tasks (title, description, status) VALUES (?, ?, ?)",
                (clean["title"], clean.get("description", ""), clean.get("status", "pending")),
            )
            row = c.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row), None

    def get(self, task_id):
        with self._conn() as c:
            row = c.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return dict(row) if row else None

    def update(self, task_id, data):
        clean, err = validate(data, partial=True)
        if err:
            return None, err
        # Column names come only from this fixed whitelist; values stay bound.
        columns = {"title": "title = ?", "description": "description = ?",
                   "status": "status = ?"}
        sets = ", ".join(columns[k] for k in clean)
        with self._conn() as c:
            cur = c.execute(
                "UPDATE tasks SET " + sets + ", updated_at = datetime('now') WHERE id = ?",  # nosec B608
                (*clean.values(), task_id),
            )
            if cur.rowcount == 0:
                return None, "not_found"
            return dict(c.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()), None

    def delete(self, task_id):
        with self._conn() as c:
            return c.execute("DELETE FROM tasks WHERE id = ?", (task_id,)).rowcount > 0


def make_handler(store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, payload, content_type="application/json"):
            body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None, "invalid Content-Length"
            if length < 0 or length > 65536:
                return None, "body too large"
            raw = self.rfile.read(length) if length else b""
            try:
                return json.loads(raw or b"{}"), None
            except (json.JSONDecodeError, UnicodeDecodeError):
                return None, "invalid JSON"

        def _task_id(self, path):
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[:2] == ["api", "tasks"] and parts[2].isdigit() and len(parts[2]) <= 18:
                return int(parts[2])
            return None

        def _do_get(self):
            path = urlparse(self.path).path
            if path == "/health":
                try:
                    store.list_tasks()
                    return self._send(200, {"status": "ok", "database": "ok"})
                except sqlite3.Error:
                    return self._send(503, {"status": "error", "database": "unavailable"})
            if path == "/api/tasks":
                return self._send(200, {"tasks": store.list_tasks()})
            task_id = self._task_id(path)
            if task_id is not None:
                task = store.get(task_id)
                return self._send(200, task) if task else self._send(404, {"error": "task not found"})
            if path in ("/", "/index.html"):
                return self._send(200, (BASE / "static" / "index.html").read_bytes(), "text/html; charset=utf-8")
            return self._send(404, {"error": "not found"})

        def _do_post(self):
            if urlparse(self.path).path != "/api/tasks":
                return self._send(404, {"error": "not found"})
            data, err = self._body()
            if err:
                return self._send(400, {"error": err})
            task, err = store.create(data)
            return self._send(201, task) if task else self._send(400, {"error": err})

        def _do_patch(self):
            task_id = self._task_id(urlparse(self.path).path)
            if task_id is None:
                return self._send(404, {"error": "not found"})
            data, err = self._body()
            if err:
                return self._send(400, {"error": err})
            task, err = store.update(task_id, data)
            if err == "not_found":
                return self._send(404, {"error": "task not found"})
            return self._send(200, task) if task else self._send(400, {"error": err})

        def _do_delete(self):
            task_id = self._task_id(urlparse(self.path).path)
            if task_id is None or not store.delete(task_id):
                return self._send(404, {"error": "task not found"})
            return self._send(200, {"deleted": task_id})

        def _guard(self, fn):
            try:
                fn()
            except (sqlite3.Error, OSError):
                try:
                    self._send(500, {"error": "internal error"})
                except OSError:
                    pass

        def do_GET(self):
            self._guard(self._do_get)

        def do_POST(self):
            self._guard(self._do_post)

        def do_PATCH(self):
            self._guard(self._do_patch)

        def do_DELETE(self):
            self._guard(self._do_delete)

    return Handler


def main():
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("127.0.0.1", port), make_handler(Store())).serve_forever()


if __name__ == "__main__":
    main()
