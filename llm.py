"""Loopback Ollama adapter for structured cart proposals."""

import json
from urllib.request import ProxyHandler, Request, build_opener

from orders import MENU, validate


SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["intent", "edits"],
    "properties": {
        "intent": {"type": "string", "enum": ["edit", "menu", "summary", "clarify"]},
        "edits": {"type": "array", "maxItems": 6, "items": {
            "type": "object", "additionalProperties": False, "required": ["op", "sku", "quantity"],
            "properties": {
                "op": {"type": "string", "enum": ["add", "remove", "set"]},
                "sku": {"type": "string", "enum": list(MENU)},
                "quantity": {"type": "integer", "minimum": 1, "maximum": 10},
            },
        }},
    },
}


class Ollama:
    def __init__(self, model, port=11434):
        self.model = model
        self.url = f"http://127.0.0.1:{port}/api/chat"
        self.http = build_opener(ProxyHandler({}))

    def plan(self, message, cart):
        aliases = {sku: item[2] for sku, item in MENU.items()}
        system = (
            "Translate a Turkish restaurant turn into the given JSON schema. "
            "Propose edits only for explicitly mentioned menu products and quantities. "
            "Use clarify for ambiguous requests, unknown items, requests to confirm orders or off-topic turns. "
            "Never infer substitutions. Only edit has a nonempty edits list. "
            f"Menu aliases: {json.dumps(aliases, ensure_ascii=False)}. "
            f"Current cart: {json.dumps(cart)}. Schema: {json.dumps(SCHEMA)}"
        )
        payload = {"model": self.model, "stream": False, "format": SCHEMA, "options": {"temperature": 0},
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": message}]}
        request = Request(self.url, data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        with self.http.open(request, timeout=15) as response:
            envelope = json.loads(response.read(64_000))
        return validate(json.loads(envelope["message"]["content"]))
