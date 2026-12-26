import assert from 'node:assert/strict';
import test from 'node:test';
import worker from './worker.js';

const KEY = 'a-long-secret-path';
function setup({ allowed = true, broken = false, rows = [] } = {}) {
  const saved = [];
  const env = {
    ASSETS: { fetch: () => new Response('page') },
    LIMIT: { limit: async () => ({ success: allowed }) },
    ADMIN_KEY: KEY, ADMIN_USER: 'crow', ADMIN_PASSWORD: 'nest',
    sql: async (parts, ...values) => {
      if (broken) throw new Error('down');
      if (parts[0].startsWith('select')) return rows;
      if (saved.includes(values[0])) return [];
      saved.push(...values);
      return [{ code: 'CAW-1A2B3-4C5D6' }];
    },
  };
  const send = (path, fields, headers) => worker.fetch(new Request(`https://getcaw.com${path}`, fields ? { method: 'POST', body: new URLSearchParams(fields), headers } : { headers }), env);
  return { env, saved, send, post: (fields) => send('/api/early-access', fields) };
}
const signIn = async (send) => (await send(`/admin/${KEY}`, { user: 'crow', password: 'nest' })).headers.get('set-cookie').split(';')[0];

test('saves a trimmed, lower-case email', async () => {
  const { saved, post } = setup();
  assert.equal((await post({ email: ' Sam@Example.com ' })).status, 200);
  assert.deepEqual(saved, ['sam@example.com']);
});

test('gives a code to a new email, and never shows it again', async () => {
  const { saved, post } = setup();
  assert.deepEqual(await (await post({ email: 'sam@example.com' })).json(), { ok: true, code: 'CAW-1A2B3-4C5D6' });
  assert.deepEqual(await (await post({ email: 'SAM@example.com' })).json(), { ok: true });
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
  assert.equal((await setup().send('/api/early-access')).status, 405);
});

const people = [{ email: '<img src=x>@evil.com', code: 'CAW-AAAAA-11111', created_at: '2026-12-26T10:00:00Z' }, { email: '=cmd@evil.com', code: 'CAW-BBBBB-22222', created_at: '2026-12-25T10:00:00Z' }];

test('the admin page does not exist at any other address, or without its settings', async () => {
  const { env, send } = setup({ rows: people });
  for (const path of ['/admin/', '/admin/wrong', `/admin/${KEY}/`, `/admin/${KEY}x`]) assert.equal((await send(path)).status, 404);
  delete env.ADMIN_PASSWORD;
  assert.equal((await send(`/admin/${KEY}`)).status, 404);
});

test('the admin list needs a sign-in', async () => {
  const { send } = setup({ rows: people });
  const forged = `caw_admin=${Math.floor(Date.now() / 1000) + 9999}.${'0'.repeat(64)}`;
  for (const headers of [{}, { cookie: forged }, { cookie: 'caw_admin=' }]) {
    for (const path of ['', '?csv']) assert.doesNotMatch(await (await send(`/admin/${KEY}${path}`, null, headers)).text(), /evil/);
  }
  assert.equal((await send(`/admin/${KEY}`, { user: 'crow', password: 'no' })).status, 401);
  assert.equal((await send(`/admin/${KEY}`, { user: 'no', password: 'nest' })).status, 401);
  assert.equal((await setup({ allowed: false }).send(`/admin/${KEY}`, { user: 'crow', password: 'nest' })).status, 429);
});

test('signed in, the list and the CSV are complete and safe', async () => {
  const { send } = setup({ rows: people });
  const cookie = await signIn(send);
  const html = await (await send(`/admin/${KEY}`, null, { cookie })).text();
  assert.match(html, /&#60;img src=x&#62;@evil.com/);
  assert.doesNotMatch(html, /<img src=x>/);
  const csv = await (await send(`/admin/${KEY}?csv`, null, { cookie })).text();
  assert.match(csv, /"'=cmd@evil.com","CAW-BBBBB-22222","2026-12-25T10:00:00.000Z"/);
});

test('an expired sign-in stops working', async (t) => {
  const { send } = setup({ rows: people });
  const cookie = await signIn(send);
  t.mock.timers.enable({ apis: ['Date'], now: Date.now() + 8 * 24 * 60 * 60 * 1000 });
  assert.doesNotMatch(await (await send(`/admin/${KEY}`, null, { cookie })).text(), /evil/);
});
