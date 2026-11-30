"use strict";

const get = (id) => document.getElementById(id);
const form = get("message-form");
const input = get("message");
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
const money = new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY" });
let session = "";
let version = 0;
let busy = false;
let closed = false;
let canConfirm = false;
let recognition = null;

const formatPrice = (kurus) => money.format(kurus / 100);

async function post(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error);
    error.status = response.status;
    throw error;
  }
  return data;
}

function priceRow(label, value) {
  const li = document.createElement("li");
  const name = document.createElement("span");
  const price = document.createElement("strong");
  name.textContent = label;
  price.textContent = formatPrice(value);
  li.append(name, price);
  return li;
}

function lock() {
  const unavailable = busy || closed || !session;
  get("send").disabled = unavailable || recognition !== null;
  input.disabled = unavailable || recognition !== null;
  get("reset").disabled = busy;
  get("confirm").disabled = unavailable || !canConfirm || recognition !== null;
  get("mic").disabled = unavailable || !Speech || recognition !== null;
}

function render(state) {
  if (state.mode) get("mode").textContent = state.mode;
  version = state.version;
  canConfirm = Boolean(state.cart.items.length);
  closed = Boolean(state.receipt);
  get("cart").replaceChildren(...state.cart.items.map((item) =>
    priceRow(`${item.quantity} × ${item.name}`, item.subtotal)));
  if (!canConfirm) {
    const none = document.createElement("li");
    none.textContent = "Sepet boş.";
    get("cart").append(none);
  }
  get("total").textContent = formatPrice(state.cart.total);
  if (closed) get("feedback").textContent = `Demo sipariş no ${state.receipt.order_id}`;
  lock();
}

function utterance(role, message) {
  const li = document.createElement("li");
  const name = document.createElement("strong");
  li.className = role;
  name.textContent = role === "user" ? "Sen" : "Asistan";
  li.append(name, message);
  const log = get("log");
  log.append(li);
  log.scrollTop = log.scrollHeight;
  if (role === "assistant" && get("speak").checked && "speechSynthesis" in window) {
    speechSynthesis.cancel();
    const audio = new SpeechSynthesisUtterance(message);
    audio.lang = "tr-TR";
    speechSynthesis.speak(audio);
  }
}

async function run(work) {
  if (busy) return;
  busy = true;
  get("feedback").textContent = "";
  lock();
  try {
    await work();
  } catch (error) {
    get("feedback").textContent = error.message;
    if (error.status === 409) {
      try {
        render(await post("/api/state", { session }));
      } catch {
        get("feedback").textContent = "Sepet yenilenemedi. Yeni görüşme başlat.";
      }
    }
  } finally {
    busy = false;
    lock();
  }
}

function start() {
  if (recognition) {
    const previous = recognition;
    recognition = null;
    previous.abort();
  }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  return run(async () => {
    const state = await post("/api/session", {});
    session = state.session;
    get("log").replaceChildren();
    input.value = "";
    render(state);
    utterance("assistant", state.reply);
  });
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message || busy || closed || recognition) return;
  run(async () => {
    const state = await post("/api/turn", { session, version, message });
    utterance("user", message);
    input.value = "";
    render(state);
    utterance("assistant", state.reply);
  });
});
get("confirm").addEventListener("click", () => run(async () => {
  const state = await post("/api/confirm", { session, version });
  render(state);
  utterance("assistant", state.reply);
}));
get("reset").addEventListener("click", start);
get("mic").addEventListener("click", () => {
  if (!Speech || recognition) return;
  const candidate = new Speech();
  candidate.lang = "tr-TR";
  candidate.interimResults = false;
  candidate.maxAlternatives = 1;
  candidate.onresult = (event) => {
    if (recognition !== candidate) return;
    input.value = event.results[0][0].transcript.slice(0, 300);
    get("feedback").textContent = "Metni kontrol et ve göndermek için düğmeye bas.";
  };
  candidate.onerror = () => {
    if (recognition === candidate) get("feedback").textContent = "Konuşma tanınamadı. Mesajını yazabilirsin.";
  };
  candidate.onend = () => {
    if (recognition === candidate) recognition = null;
    lock();
  };
  try {
    recognition = candidate;
    candidate.start();
    get("feedback").textContent = "Dinleniyor…";
  } catch {
    recognition = null;
    get("feedback").textContent = "Mikrofon başlatılamadı. Mesajını yazabilirsin.";
  }
  lock();
});
if (!Speech) get("mic-note").textContent = "Bu tarayıcıda konuşma tanıma yok. Mesajını yazabilirsin.";
if (!("speechSynthesis" in window)) get("speak").disabled = true;
fetch("/api/menu").then((response) => {
  if (!response.ok) throw new Error();
  return response.json();
}).then((menu) => {
  get("menu").replaceChildren(...menu.map((item) => priceRow(item.name, item.price)));
}).catch(() => {
  get("menu").textContent = "Menü yüklenemedi.";
});
start();
