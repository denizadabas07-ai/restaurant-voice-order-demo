# Restaurant Voice Order Bot

The original Node.js and Express backend for a Turkish restaurant phone-order assistant. A Vapi function call reaches the order webhook with a phone field, order summary, total, and delivery address. The portfolio revision validates these fields and returns a result correlated to each Vapi call.

## Run the original project

Requires Node.js 22 or newer. From the repository root:

```bash
cd original
npm ci --ignore-scripts
npm test
```

To run the endpoint in PowerShell, set a local test credential and start the app:

```powershell
$env:VAPI_WEBHOOK_SECRET = [guid]::NewGuid().ToString('N')
npm start
```

The server binds to `127.0.0.1:3000`. A configured Vapi function tool can use a Bearer credential and send requests to `POST /api/siparis-al`. The default function name in the portfolio copy is `siparis_al`. Set `VAPI_TOOL_NAME` to match the configured tool. The tests include synthetic request examples.

## Review changes

- Match every tool result or error to its `toolCallId`. Read the current Vapi call list and the formats used by the original project.
- Authenticate the request before parsing the body, limit payload size, and validate order fields.
- Print a receipt event without logging the raw payload, phone number, or delivery address.

The supplied archive contains the webhook source. The assistant prompt, model configuration and phone number are account-side. The tests exercise the local HTTP contract. A live call, persistent order storage and kitchen integration were outside that test scope. [Vapi function tools](https://docs.vapi.ai/tools/custom-tools) · [Vapi server authentication](https://docs.vapi.ai/server-url/server-authentication)

## Türkçe

Bu depo, özgün restoran telefon siparişi projesinin gözden geçirilmiş webhook kaynaklarını içerir. Vapi araç çağrılarını doğrular ve her çağrı için kimliğiyle eşleşen bir yanıt verir. Testler sentetik sipariş verisi kullanır.

[Earlier rule-based simulator](DEMO.md)
