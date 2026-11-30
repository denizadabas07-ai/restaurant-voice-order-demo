from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import tempfile
from threading import Thread
import unittest

from app import App
from llm import Ollama
from orders import Conflict, OrderBook


class OrderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "orders.sqlite"
        self.app = App(OrderBook(self.db))
        self.key = self.app.start()["session"]

    def test_multi_turn_and_confirm_once(self):
        first = self.app.turn(self.key, 0, "İki pizza ve bir ayran")
        second = self.app.turn(self.key, first["version"], "Bir pizza çıkar")
        self.assertEqual(second["cart"]["total"], 29000)
        done = self.app.turn(self.key, second["version"], "Siparişi onaylıyorum.")
        again = self.app.confirm(self.key, second["version"])
        self.assertEqual(again, done)
        self.assertEqual(done["receipt"]["total"], 29000)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM demo_orders").fetchone(), (1,))

    def test_no_partial_edit(self):
        result = self.app.turn(self.key, 0, "bir pizza ve bir çorba")
        self.assertEqual(result["cart"]["items"], [])
        with self.assertRaises(ValueError):
            self.app.turn(self.key, 0, "bir ayran ekle ve bir pizza çıkar")
        self.assertEqual(self.app.state(self.key)["cart"]["items"], [])

    def test_checkout_rejects_empty_and_stale_cart(self):
        with self.assertRaises(ValueError):
            self.app.confirm(self.key, 0)
        self.app.turn(self.key, 0, "bir burger ekle")
        with self.assertRaises(Conflict):
            self.app.confirm(self.key, 0)

    def test_only_explicit_confirmation_and_session_isolation(self):
        self.app.turn(self.key, 0, "iki pizza")
        result = self.app.turn(self.key, 1, "evet")
        self.assertIsNone(result["receipt"])
        self.assertEqual(self.app.start()["cart"]["items"], [])


class FakeModelHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.request_data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.request_path = self.path
        answer = json.dumps({"message": {"content": json.dumps(self.server.answer)}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    def log_message(self, *args):
        pass


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModelHandler)
        self.runner = Thread(target=self.server.serve_forever)
        self.runner.start()
        self.addCleanup(self.stop_server)
        self.client = Ollama("demo-model", self.server.server_port)

    def stop_server(self):
        self.server.shutdown()
        self.runner.join()
        self.server.server_close()

    def test_structured_answer_round_trip(self):
        self.server.answer = {"intent": "edit", "edits": [{"op": "add", "sku": "ayran", "quantity": 2}]}
        self.assertEqual(self.client.plan("iki ayran", {}), self.server.answer)
        self.assertEqual(self.server.request_path, "/api/chat")
        self.assertEqual(self.server.request_data["format"]["required"], ["intent", "edits"])
        self.assertEqual(self.server.request_data["messages"][-1]["role"], "user")

    def test_model_cannot_confirm_or_invent_product(self):
        self.server.answer = {"intent": "confirm", "edits": []}
        with self.assertRaises(ValueError):
            self.client.plan("tamam", {"pizza": 1})
        self.server.answer = {"intent": "edit", "edits": [{"op": "add", "sku": "soup", "quantity": 1}]}
        with self.assertRaises(ValueError):
            self.client.plan("çorba", {})

    def test_invalid_model_reply_falls_back_without_confirmation(self):
        self.server.answer = {"intent": "confirm", "edits": []}
        with tempfile.TemporaryDirectory() as tmp:
            app = App(OrderBook(Path(tmp) / "demo.sqlite"), self.client)
            session = app.start()
            result = app.turn(session["session"], 0, "iki ayran")
        self.assertEqual(result["mode"], "Kurallı mod (yedek)")
        self.assertEqual(result["cart"]["total"], 9000)
        self.assertIsNone(result["receipt"])


if __name__ == "__main__":
    unittest.main()
