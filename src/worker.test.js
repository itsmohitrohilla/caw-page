import assert from 'node:assert/strict';
import test from 'node:test';
import worker from './worker.js';

function setup({ allowed = true, broken = false } = {}) {
  const saved = [];
  const env = {
    ASSETS: { fetch: () => new Response('page') },
    LIMIT: { limit: async () => ({ success: allowed }) },
    DB: { prepare: () => ({ bind: (email) => ({ run: async () => { if (broken) throw new Error('down'); saved.push(email); } }) }) },
  };
  const post = (fields) => worker.fetch(new Request('https://getcaw.com/api/early-access', { method: 'POST', body: new URLSearchParams(fields) }), env);
  return { env, saved, post };
}

test('saves a trimmed, lower-case email', async () => {
  const { saved, post } = setup();
  assert.equal((await post({ email: ' Sam@Example.com ' })).status, 200);
  assert.deepEqual(saved, ['sam@example.com']);
});

test('refuses bad emails', async () => {
  const { saved, post } = setup();
  for (const email of ['', 'sam', 'sam@', 'a b@c.com', `${'a'.repeat(250)}@b.com`]) assert.equal((await post({ email })).status, 400);
  assert.deepEqual(saved, []);
});

test('drops bots without saying so', async () => {
  const { saved, post } = setup();
  assert.equal((await post({ email: 'bot@example.com', website: 'x' })).status, 200);
  assert.deepEqual(saved, []);
});

test('reports rate limits, a broken database and wrong methods', async () => {
  console.error = () => {};
  assert.equal((await setup({ allowed: false }).post({ email: 'a@b.co' })).status, 429);
  assert.equal((await setup({ broken: true }).post({ email: 'a@b.co' })).status, 500);
  assert.equal((await worker.fetch(new Request('https://getcaw.com/api/early-access'), setup().env)).status, 405);
});
