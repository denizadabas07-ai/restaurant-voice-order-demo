"""Serve a local Turkish restaurant order simulation."""

import argparse
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock
from uuid import uuid4

from llm import Ollama
from orders import Conflict, MENU, OrderBook, apply, compact, rule_based, summarize


WEB = Path(__file__).resolve().parent / "web"
REPLIES = {
    "edit": "Sepeti güncelledim. Sipariş özetini kontrol edebilirsiniz.",
    "menu": "Menüde Margherita, Klasik Burger, Ayran ve Patates Kızartması var.",
    "summary": "Özet sepet bölümünde. Siparişi tamamlamak için açık onay gerekli.",
    "clarify": "Bunu menüyle eşleştiremedim. Örneğin iki pizza ve bir ayran diyebilirsiniz.",
}


@dataclass
class Session:
    cart: dict = field(default_factory=dict)
    version: int = 0
    receipt: dict | None = None

    def snapshot(self):
        return {"version": self.version, "cart": summarize(self.cart), "receipt": self.receipt}

    def check(self, version):
        if type(version) is not int or version != self.version:
            raise Conflict("Sepet değişti. Güncel özeti kontrol et.")


class App:
    def __init__(self, orders, model=None):
        self.orders = orders
        self.model = model
        self.sessions = {}
        self.lock = Lock()

    def start(self):
        with self.lock:
            if len(self.sessions) >= 128:
                self.sessions.pop(next(iter(self.sessions)))
            key = uuid4().hex
            session = self.sessions[key] = Session()
            return {"session": key, **session.snapshot(), "mode": "Ollama" if self.model else "Kurallı demo",
                    "reply": "Merhaba! Ne sipariş etmek istersiniz?"}

    def get(self, key):
        if not isinstance(key, str) or key not in self.sessions:
            raise KeyError("Görüşme bulunamadı. Yeni bir görüşme başlat.")
        return self.sessions[key]

    def state(self, key):
        with self.lock:
            return self.get(key).snapshot()

    def turn(self, key, version, message):
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 300:
            raise ValueError("1–300 karakter arası bir mesaj yaz.")
        if compact(message) == "siparişi onaylıyorum":
            return self.confirm(key, version)
        with self.lock:
            session = self.get(key)
            session.check(version)
            if session.receipt:
                raise Conflict("Görüşme tamamlandı. Yeni bir görüşme başlat.")
            cart = session.cart.copy()
        if self.model:
            try:
                plan, mode = self.model.plan(message, cart), "Ollama"
            except (OSError, ValueError, KeyError, TypeError):
                plan, mode = rule_based(message), "Kurallı mod (yedek)"
        else:
            plan, mode = rule_based(message), "Kurallı demo"
        edited = apply(cart, plan)
        with self.lock:
            current = self.get(key)
            current.check(version)
            if current.receipt:
                raise Conflict("Görüşme tamamlandı.")
            if edited != cart:
                current.cart = edited
                current.version += 1
            return {**current.snapshot(), "mode": mode, "reply": REPLIES[plan["intent"]]}

    def confirm(self, key, version):
        with self.lock:
            session = self.get(key)
            session.check(version)
            if session.receipt is None:
                session.receipt = self.orders.confirm(key, summarize(session.cart))
            return {**session.snapshot(), "reply": "Demo siparişiniz kaydedildi."}


class Handler(BaseHTTPRequestHandler):
    def response(self, status, payload, mime="application/json"):
        raw = json.dumps(payload, ensure_ascii=False).encode() if mime == "application/json" else payload
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                 "/styles.css": ("styles.css", "text/css")}
        if self.path in files:
            filename, mime = files[self.path]
            self.response(200, (WEB / filename).read_bytes(), mime)
        elif self.path == "/api/menu":
            self.response(200, [{"name": name, "price": price} for name, price, _ in MENU.values()])
        else:
            self.response(404, {"error": "Sayfa bulunamadı."})

    def do_POST(self):
        if self.headers.get_content_type() != "application/json":
            self.response(415, {"error": "application/json gerekli."})
            return
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.response(403, {"error": "Siteler arası istek kabul edilmiyor."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8000:
                self.response(413, {"error": "İstek boyutu geçersiz."})
                return
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("JSON nesnesi bekleniyor.")
            app, key, version = self.server.app, data.get("session"), data.get("version")
            if self.path == "/api/session":
                self.response(201, app.start())
            elif self.path == "/api/state":
                self.response(200, app.state(key))
            elif self.path == "/api/turn":
                self.response(200, app.turn(key, version, data.get("message")))
            elif self.path == "/api/confirm":
                self.response(200, app.confirm(key, version))
            else:
                self.response(404, {"error": "Sayfa bulunamadı."})
        except KeyError as error:
            self.response(404, {"error": error.args[0]})
        except Conflict as error:
            self.response(409, {"error": str(error)})
        except ValueError as error:
            self.response(400, {"error": str(error)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/orders.sqlite"))
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--model", help="Name of an installed local Ollama model")
    args = parser.parse_args()
    model = Ollama(args.model) if args.model else None
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.app = App(OrderBook(args.db), model)
        print(f"Voice order demo: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
