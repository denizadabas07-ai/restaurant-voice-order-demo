// Original order webhook route, with authenticated and validated tool responses.
const express = require('express');
const { timingSafeEqual } = require('node:crypto');

function bearerMatches(header, secret) {
  const provided = Buffer.from(header ?? '');
  const expected = Buffer.from(`Bearer ${secret}`);
  return provided.length === expected.length && timingSafeEqual(provided, expected);
}

function readCalls(message) {
  if (!message || (message.type && message.type !== 'tool-calls')) {
    throw new Error('Beklenen tool-calls olayı bulunamadı.');
  }
  const raw = message.toolCallList ?? message.toolCalls ??
    (Array.isArray(message.toolWithToolCallList) ?
      message.toolWithToolCallList.map((entry) => entry?.toolCall) : undefined);
  if (!Array.isArray(raw) || raw.length === 0 || raw.length > 10) {
    throw new Error('Araç çağrısı listesi geçersiz.');
  }
  const ids = raw.map((call) => call?.id);
  if (ids.some((id) => typeof id !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(id)) ||
      new Set(ids).size !== ids.length) {
    throw new Error('Çağrı kimlikleri eksik veya yinelenmiş.');
  }
  return raw;
}

function fields(raw) {
  let data;
  try {
    data = typeof raw === 'string' ? JSON.parse(raw) : raw;
  } catch {
    throw new Error('Sipariş verisi geçerli JSON olmalı.');
  }
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error('Sipariş alanları bir JSON nesnesi olmalı.');
  }
  for (const [key, max] of Object.entries({ musteri_telefonu: 32, siparis_ozeti: 1000, teslimat_adresi: 500 })) {
    if (typeof data[key] !== 'string' || !data[key].trim() || data[key].length > max) {
      throw new Error(`Eksik veya geçersiz alan: ${key}.`);
    }
  }
  const rawTotal = data.toplam_tutar;
  const total = typeof rawTotal === 'string' && /^\d+(?:[.,]\d{1,2})?$/.test(rawTotal.trim()) ?
    Number(rawTotal.trim().replace(',', '.')) : rawTotal;
  if (typeof total !== 'number' || !Number.isFinite(total) || total < 0 || total > 1000000) {
    throw new Error('Toplam tutar geçerli bir sayı olmalı.');
  }
}

function createApp({ secret, toolName = 'siparis_al', onReceipt = () => {} }) {
  if (typeof secret !== 'string' || secret.trim().length < 16) {
    throw new Error('VAPI_WEBHOOK_SECRET en az 16 karakter olmalı.');
  }
  const app = express();
  app.disable('x-powered-by');
  app.post('/api/siparis-al', (req, res, next) => {
    if (!bearerMatches(req.get('authorization'), secret)) {
      res.status(401).json({ error: 'Kimlik doğrulanamadı.' });
      return;
    }
    if (!req.is('application/json')) {
      res.status(415).json({ error: 'application/json gerekli.' });
      return;
    }
    next();
  }, express.json({ limit: '32kb' }), (req, res) => {
    let calls;
    try {
      calls = readCalls(req.body?.message);
    } catch (error) {
      res.status(400).json({ error: error.message });
      return;
    }
    const results = calls.map((call) => {
      const toolCallId = call.id;
      if (call.function?.name !== toolName) {
        return { toolCallId, error: 'Bu araç adı desteklenmiyor.' };
      }
      try {
        fields(call.function.arguments);
      } catch (error) {
        return { toolCallId, error: error.message };
      }
      onReceipt();
      return { toolCallId, result: 'Sipariş bilgileri demo webhook’unda doğrulandı.' };
    });
    res.json({ results });
  });
  app.use((error, req, res, next) => {
    if (res.headersSent) return next(error);
    const status = error.type === 'entity.too.large' ? 413 : error.type === 'entity.parse.failed' ? 400 : 500;
    res.status(status).json({ error: status === 413 ? 'İstek çok büyük.' :
      status === 400 ? 'Geçersiz JSON.' : 'İşlem tamamlanamadı.' });
  });
  return app;
}

if (require.main === module) {
  const app = createApp({
    secret: process.env.VAPI_WEBHOOK_SECRET,
    toolName: process.env.VAPI_TOOL_NAME || 'siparis_al',
    onReceipt: () => console.log('Bir demo sipariş isteği doğrulandı.'),
  });
  const port = Number(process.env.PORT || 3000);
  app.listen(port, '127.0.0.1', () => console.log(`Sipariş webhook: http://127.0.0.1:${port}`));
}

module.exports = { createApp };
