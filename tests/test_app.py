import http.client
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import Store, make_handler, validate  # noqa: E402

class TaskBoardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
            make_handler(Store(str(Path(self.tmp.name) / "t.db"))))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()
    def call(self, method, path, body=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    def test_health_and_empty(self):
        self.assertEqual(self.call("GET", "/health")[1]["status"], "ok")
        self.assertEqual(self.call("GET", "/api/tasks")[1], {"tasks": []})
    def test_crud_cycle(self):
        code, task = self.call("POST", "/api/tasks", {"title": "Belajar CI"})
        self.assertEqual((code, task["status"]), (201, "pending"))
        tid = task["id"]
        self.assertEqual(self.call("GET", "/api/tasks")[1]["tasks"][0]["id"], tid)
        self.assertEqual(self.call("GET", f"/api/tasks/{tid}")[1]["title"], "Belajar CI")
        code, task = self.call("PATCH", f"/api/tasks/{tid}", {"status": "done", "title": "CI beres"})
        self.assertEqual((code, task["status"]), (200, "done"))
        self.assertEqual(self.call("DELETE", f"/api/tasks/{tid}")[0], 200)
        self.assertEqual(self.call("GET", f"/api/tasks/{tid}")[0], 404)
    def test_bad_input_rejected(self):
        for body in ({"title": ""}, {"title": "   "}, {"title": 123}, {"title": {"x": 1}},
                     {"title": "ok", "status": "bogus"}, {"title": "ok", "surprise": 1}, {}):
            code, resp = self.call("POST", "/api/tasks", body)
            self.assertEqual(code, 400, body)
            self.assertIn("error", resp)
    def test_missing_id_404(self):
        self.assertEqual(self.call("GET", "/api/tasks/999")[0], 404)
        self.assertEqual(self.call("PATCH", "/api/tasks/999", {"status": "done"})[0], 404)
        self.assertEqual(self.call("DELETE", "/api/tasks/999")[0], 404)
    def test_invalid_json(self):
        code, resp = self.call("POST", "/api/tasks", raw=b"{bukan json")
        self.assertEqual((code, resp["error"]), (400, "invalid JSON"))
    def test_sql_injection_harmless(self):
        payload = "x'); DROP TABLE tasks;--"
        code, task = self.call("POST", "/api/tasks", {"title": payload})
        self.assertEqual((code, task["title"]), (201, payload))
        self.assertEqual(len(self.call("GET", "/api/tasks")[1]["tasks"]), 1)
    def test_frontend_served(self):
        with urllib.request.urlopen(self.base + "/") as r:
            html = r.read().decode()
        self.assertIn("Lab Task Board", html)
        self.assertIn("textContent", html)
        self.assertNotIn("innerHTML", html)
    def test_bad_content_length_and_huge_id(self):
        host, port = self.base.split("://")[1].split(":")
        for value in ("abc", "-1", "99999999"):
            conn = http.client.HTTPConnection(host, int(port), timeout=5)
            conn.putrequest("POST", "/api/tasks")
            conn.putheader("Content-Length", value)
            conn.endheaders()
            resp = conn.getresponse()
            self.assertEqual(resp.status, 400, value)
            resp.read()
            conn.close()
        self.assertEqual(self.call("GET", "/api/tasks/" + "9" * 5000)[0], 404)
    def test_validate_unit(self):
        self.assertEqual(validate({"title": " a "})[0], {"title": "a"})
        self.assertEqual(validate({"status": "done"}, partial=True)[0], {"status": "done"})
        self.assertTrue(validate({}, partial=True)[1])
        self.assertTrue(validate("nope")[1])

if __name__ == "__main__":
    unittest.main()
