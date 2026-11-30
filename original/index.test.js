const { once } = require('node:events');
const assert = require('node:assert/strict');
const { test } = require('node:test');
const { createApp } = require('./index');

const secret = 'synthetic-webhook-test-token';
const order = {
  musteri_telefonu: 'TEST',
  siparis_ozeti: 'Bir demo pide',
  toplam_tutar: '150,50',
  teslimat_adresi: 'Sentetik adres',
};
const call = (id, args, name = 'siparis_al') => ({ id, function: { name, arguments: args } });

async function setup(t) {
  let deliveries = 0;
  const app = createApp({ secret, onReceipt: () => deliveries++ });
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => { server.closeAllConnections(); server.close(); });
  const url = `http://127.0.0.1:${server.address().port}/api/siparis-al`;
  return {
    delivered: () => deliveries,
    async post(message, token = secret) {
      return await fetch(url, { method: 'POST',
        headers: { 'content-type': 'application/json', ...(token ? { authorization: `Bearer ${token}` } : {}) },
        body: JSON.stringify({ message }),
      });
    },
  };
}

test('matches every Vapi call, including JSON-string arguments', async (t) => {
  const api = await setup(t);
  const response = await api.post({ type: 'tool-calls',
    toolCallList: [call('call_one', order), call('call_two', JSON.stringify(order))] });
  assert.equal(response.status, 200);
  const { results } = await response.json();
  assert.deepEqual(results.map((item) => item.toolCallId), ['call_one', 'call_two']);
  assert.ok(results.every((item) => typeof item.result === 'string'));
  assert.equal(api.delivered(), 2);
});

test('validates legacy wrapped calls and correlates errors too', async (t) => {
  const api = await setup(t);
  const response = await api.post({ toolWithToolCallList: [
    { toolCall: call('valid', order) },
    { toolCall: call('bad', { ...order, toplam_tutar: 'unpriced' }) },
  ] });
  assert.equal(response.status, 200);
  const { results } = await response.json();
  assert.equal(results[1].toolCallId, 'bad');
  assert.ok(results[1].error);
  assert.equal(api.delivered(), 1);
});

test('rejects a missing or invalid credential before processing', async (t) => {
  const api = await setup(t);
  const request = { toolCalls: [call('call_1', order)] };
  assert.equal((await api.post(request, '')).status, 401);
  assert.equal((await api.post(request, 'wrong')).status, 401);
  assert.equal(api.delivered(), 0);
});

test('rejects duplicate call IDs and does not echo private fields', async (t) => {
  const api = await setup(t);
  const duplicate = await api.post({ toolCalls: [call('same', order), call('same', order)] });
  assert.equal(duplicate.status, 400);
  const response = await api.post({ toolCalls: [call('ok', order), call('wrong', order, 'other_tool')] });
  const text = await response.text();
  assert.doesNotMatch(text, /Sentetik adres|demo pide/);
  assert.equal(api.delivered(), 1);
});
