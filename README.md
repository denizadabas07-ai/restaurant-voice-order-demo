# Restaurant Voice Order Demo

A browser-based simulation of a Turkish phone order. It supports typed turns, optional browser speech input and output, a menu-backed cart, and explicit confirmation before creating a local SQLite receipt.

![Restaurant demo with a sample cart](examples/preview.png)

## Run

Python 3.10 or newer. No external Python packages are required.

```bash
python app.py
python -m unittest -v
```

Open **http://127.0.0.1:8766**. Try “iki pizza ve bir ayran”, then “bir pizza çıkar”. Confirm with the button or submit the exact phrase “siparişi onaylıyorum”. A microphone transcript appears in the input for review before submission. Some browsers use a network service to recognize speech. Text entry works without it.

## Optional local LLM mode

With a locally installed, structured-output-capable [Ollama](https://docs.ollama.com/capabilities/structured-outputs) model, start the Ollama service and run:

```bash
python app.py --model YOUR_INSTALLED_MODEL
```

The adapter sends a JSON Schema to the local chat API. The model proposes menu edits. The application validates the commands, looks up prices, enforces quantity and cart version limits, and handles confirmation independently. If the service is unavailable or returns an invalid response, the app shows that it switched to its rule-based mode. Adapter tests use a simulated HTTP model server.

## Scope

The app simulates a telephone flow inside the browser. The menu and prices are fictional, receipts stay in local SQLite, and no telephony, merchant, or payment integration is present. The microphone and speech output depend on the browser and its speech services. The default rule-based mode supports simple add, remove, set quantity, menu, and summary requests.

## Türkçe özet

Türkçe restoran sipariş görüşmesini tarayıcıda simüle eder. Menü doğrulaması yapar, sepeti tutar ve açık onayla demo siparişi kaydeder. İsteğe bağlı Ollama entegrasyonu yapılandırılmış JSON komutları üretir.

*AI-assisted portfolio recreation based on a prior project idea.*
