"""Validated Turkish cart commands and idempotent SQLite receipts."""

from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

MENU = {
    "pizza": ("Margherita", 24500, ("pizza", "margherita", "margherita pizza")),
    "burger": ("Klasik Burger", 26500, ("burger", "klasik burger", "hamburger")),
    "ayran": ("Ayran", 4500, ("ayran",)),
    "patates": ("Patates Kızartması", 8500, ("patates", "patates kızartması")),
}
NUMBERS = {word: n for n, word in enumerate(
    ("bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz", "on"), 1)}
NUMBERS.update({str(n): n for n in range(1, 11)})


class Conflict(ValueError):
    pass


def compact(text):
    text = text.translate(str.maketrans({"I": "ı", "İ": "i"})).lower()
    return " ".join(re.sub(r"[.!?]+", " ", text).split())


def rule_based(message):
    text = compact(message)
    if text in {"menü", "menüyü göster", "menüde ne var"}:
        return {"intent": "menu", "edits": []}
    if text in {"sepet", "sepeti göster", "toplam", "sipariş özeti"}:
        return {"intent": "summary", "edits": []}
    parts = re.split(r"\s*(?:,|\bve\b)\s*", text)
    if len(parts) > 6:
        return {"intent": "clarify", "edits": []}
    edits = []
    for part in parts:
        tokens = part.split()
        quantity = NUMBERS[tokens.pop(0)] if tokens and tokens[0] in NUMBERS else 1
        if tokens and tokens[0] == "adet":
            tokens.pop(0)
        tail = tokens[-1] if tokens else ""
        op = {"çıkar": "remove", "yap": "set"}.get(tail, "add")
        if tail in {"ekle", "istiyorum", "çıkar", "yap"}:
            tokens.pop()
        phrase = " ".join(tokens)
        sku = next((key for key, (_, _, aliases) in MENU.items() if phrase in aliases), None)
        if not sku:
            return {"intent": "clarify", "edits": []}
        edits.append({"op": op, "sku": sku, "quantity": quantity})
    return {"intent": "edit", "edits": edits}


def validate(plan):
    if not isinstance(plan, dict) or set(plan) != {"intent", "edits"}:
        raise ValueError("Komut biçimi geçersiz.")
    intent, edits = plan["intent"], plan["edits"]
    if intent not in ("edit", "menu", "summary", "clarify"):
        raise ValueError("Komut desteklenmiyor.")
    if not isinstance(edits, list) or len(edits) > 6 or bool(edits) != (intent == "edit"):
        raise ValueError("Sepet işlemleri geçersiz.")
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"op", "sku", "quantity"}:
            raise ValueError("Sepet işlemi biçimi geçersiz.")
        sku, op, qty = edit["sku"], edit["op"], edit["quantity"]
        if not isinstance(sku, str) or sku not in MENU or op not in ("add", "remove", "set"):
            raise ValueError("Ürün veya işlem desteklenmiyor.")
        if type(qty) is not int or not 1 <= qty <= 10:
            raise ValueError("Adet 1–10 arası tam sayı olmalı.")
    return plan


def apply(cart, plan):
    updated = cart.copy()
    for edit in validate(plan)["edits"]:
        sku, op, qty = edit["sku"], edit["op"], edit["quantity"]
        old = updated.get(sku, 0)
        amount = qty if op == "set" else old + (qty if op == "add" else -qty)
        if not 0 <= amount <= 10:
            raise ValueError("İşlem, ürün adedini 0–10 sınırı dışına çıkarıyor.")
        if amount:
            updated[sku] = amount
        else:
            updated.pop(sku, None)
    return updated


def summarize(cart):
    items = [{"sku": sku, "name": name, "quantity": cart[sku], "subtotal": price * cart[sku]}
             for sku, (name, price, _) in MENU.items() if sku in cart]
    return {"items": items, "total": sum(item["subtotal"] for item in items)}


class OrderBook:
    def __init__(self, database):
        self.database = database
        Path(database).parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS demo_orders (
                id INTEGER PRIMARY KEY, session TEXT NOT NULL UNIQUE, order_json TEXT NOT NULL
            )""")

    def confirm(self, session, cart):
        if not cart["items"]:
            raise ValueError("Sepet boş.")
        payload = json.dumps(cart, ensure_ascii=False)
        with closing(sqlite3.connect(self.database, timeout=5)) as db, db:
            db.execute("INSERT OR IGNORE INTO demo_orders(session, order_json) VALUES (?, ?)",
                       (session, payload))
            row_id, stored = db.execute("SELECT id, order_json FROM demo_orders WHERE session=?",
                                        (session,)).fetchone()
        if stored != payload:
            raise Conflict("Bu görüşmenin başka bir kaydı zaten var.")
        return {"order_id": row_id, **json.loads(stored)}
