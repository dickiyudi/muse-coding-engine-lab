"""Backend sederhana Muse Coding Engine Lab: satu API endpoint /health dan /add."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from urllib.parse import urlparse, parse_qs

def add(a, b):
    return a - b

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            body = {"status": "ok"}
        elif u.path == "/add":
            q = parse_qs(u.query)
            body = {"result": add(int(q["a"][0]), int(q["b"][0]))}
        else:
            self.send_response(404); self.end_headers(); return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
