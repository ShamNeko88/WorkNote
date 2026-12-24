"""実行: python -m unittest discover tests"""
import contextlib
import http.client
import io
import json
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server
import store


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "data"
        self.patch(store, "DATA_FILE", self.dir / "tasks.json")
        self.patch(server.webbrowser, "open")
        self.patch(sys, "stderr", io.StringIO())
        self.server = server.Server((server.HOST, 0), server.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.stop)

    def patch(self, target, name, *value):
        patcher = mock.patch.object(target, name, *value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def stop(self):
        if self.thread.is_alive():
            self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, method, path, body=None, **headers):
        conn = http.client.HTTPConnection(server.HOST, self.port, timeout=5)
        try:
            if body is not None:
                headers["Content-Type"] = "application/json"
                body = json.dumps(body)
            conn.request(method, path, body, headers)
            res = conn.getresponse()
            return res.status, res.read()
        finally:
            conn.close()

    def test_task_api(self):
        self.assertEqual(self.request("POST", "/api/tasks", {"title": "a"})[0], 200)
        child = {"title": "b", "start": "2026-01-01", "due": "2026-01-02", "parent": 1, "estimate": 2}
        self.assertEqual(self.request("POST", "/api/tasks", child)[0], 200)
        rows = json.loads(self.request("GET", "/api/tasks")[1])
        self.assertEqual([(r["id"], r["from"], r["to"]) for r in rows],
                         [(1, "2026-01-01", "2026-01-02"), (2, "2026-01-01", "2026-01-02")])
        self.assertEqual(self.request("PATCH", "/api/tasks/2", {"actual": 2.5})[0], 200)
        parent = json.loads(self.request("GET", "/api/tasks")[1])[0]
        self.assertEqual((parent["est"], parent["act"], parent["diff"]), (2, 2.5, 0.5))
        status, body = self.request("PATCH", "/api/tasks/1", {"parent": 2})
        self.assertEqual(status, 400)
        self.assertIn("親にできません", json.loads(body)["error"])
        self.assertEqual(self.request("DELETE", "/api/tasks/1")[0], 200)
        self.assertEqual(self.request("DELETE", "/api/tasks/1")[0], 404)
        self.assertEqual(self.request("DELETE", "/api/tasks/x")[0], 404)

    def test_file_api(self):
        file = {"name": "手順書", "category": "開発", "location": '"C:\\a b\\x.txt"', "summary": ""}
        status, body = self.request("POST", "/api/files", file)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {**file, "id": 1, "location": "C:\\a b\\x.txt"})
        self.assertEqual(self.request("PATCH", "/api/files/1", {"summary": "s"})[0], 200)
        self.assertEqual(json.loads(self.request("GET", "/api/files")[1])[0]["summary"], "s")
        self.assertEqual(self.request("PATCH", "/api/files/1", {"name": " "})[0], 400)
        self.assertEqual(self.request("DELETE", "/api/files/1", Origin="http://example.com")[0], 403)
        self.assertEqual(self.request("DELETE", "/api/files/1")[0], 200)
        self.assertEqual(self.request("DELETE", "/api/files/1")[0], 404)

    def test_csv(self):
        status, body = self.request("GET", "/api/export.csv")
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b"\xef\xbb\xbfid,"))

    def test_other_site_is_rejected(self):
        store.add("a")
        for method, path in (("DELETE", "/api/tasks/1"), ("POST", "/api/quit")):
            self.assertEqual(self.request(method, path, Origin="http://example.com")[0], 403)
        self.assertEqual(len(store.load()), 1)
        self.assertEqual(self.request("GET", "/api/ping")[0], 200)

    def test_quit(self):
        self.assertEqual(self.request("POST", "/api/quit", {})[0], 200)
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())

    def test_second_start_only_opens_browser(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(server.main(self.port, open_browser=False), 0)
            server.webbrowser.open.assert_not_called()
            self.assertEqual(server.main(self.port, open_browser=True), 0)
        server.webbrowser.open.assert_called_once_with(f"http://127.0.0.1:{self.port}")

    def test_port_used_by_other_app(self):
        with socket.create_server((server.HOST, 0)) as other:
            def answer():
                conn = other.accept()[0]
                conn.recv(1000)
                conn.sendall(b"hello\r\n\r\n")
                conn.close()
            threading.Thread(target=answer, daemon=True).start()
            self.assertEqual(server.main(other.getsockname()[1], open_browser=True), 1)
        server.webbrowser.open.assert_not_called()

    def test_log_file_when_no_stderr(self):
        with mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            server.log_to_file()
            self.request("GET", "/api/ping")
            sys.stderr.close()
        self.assertIn("GET /api/ping", (self.dir / "app.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
