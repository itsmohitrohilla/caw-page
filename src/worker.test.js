import assert from 'node:assert/strict';
import test from 'node:test';
import worker from './worker.js';

const KEY = 'a-long-secret-path';
const SCRAMBLED = /^[0-9a-f]{64}$/;
function setup({ allowed = true, free = 1, broken = false, rows = [] } = {}) {
  const saved = [];
  const env = {
    ASSETS: { fetch: () => new Response('page') },
    LIMIT: { limit: async () => ({ success: allowed }) },
    VISITS: { limit: async () => ({ success: allowed }) },
    ADMIN_KEY: KEY, ADMIN_USER: 'crow', ADMIN_PASSWORD: 'nest',
    sql: async (parts, ...values) => {
      if (broken) throw new Error('down');
      if (parts[0].startsWith('select')) return rows;
      if (parts[0].startsWith('delete')) return [];
      const kept = values.filter((value) => !SCRAMBLED.test(value));
      const known = saved.includes(kept[0]);
      if (free && !known) saved.push(...kept);
      return parts.join('').includes('caw_early_access') ? [{ allowed: free }] : known || !free ? [] : [{ id: 1 }];
    },
  };
  const send = (path, fields, headers) => worker.fetch(new Request(`https://getcaw.com${path}`, fields ? { method: 'POST', body: new URLSearchParams(fields), headers } : { headers }), env);
  return { env, saved, send, post: (fields) => send('/api/early-access', fields) };
}
const signIn = async (send) => (await send(`/admin/${KEY}`, { user: 'crow', password: 'nest' })).headers.get('set-cookie').split(';')[0];

test('saves a trimmed, lower-case email', async () => {
  const { saved, post } = setup();
  assert.equal((await post({ email: ' Sam@Example.com ' })).status, 200);
  assert.deepEqual(saved.filter(Boolean), ['sam@example.com']);
});

test('answers a new and a known email the same, without the code', async () => {
  const { saved, post } = setup();
  assert.deepEqual(await (await post({ email: 'sam@example.com' })).json(), { ok: true });
  assert.deepEqual(await (await post({ email: 'SAM@example.com' })).json(), { ok: true });
  assert.deepEqual(saved.filter(Boolean), ['sam@example.com']);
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

test('counts by a scrambled connection, one for a whole IPv6 block', async () => {
  const { env, send } = setup();
  const keys = [];
  env.sql = async (parts, ...values) => { keys.push(values.filter((value) => SCRAMBLED.test(value))); return [{ allowed: 1 }]; };
  for (const ip of ['1.2.3.4', '1.2.3.5', '2001:db8:1:2:a::1', '2001:db8:1:2:b::9']) await send('/api/early-access', { email: 'a@b.co' }, { 'cf-connecting-ip': ip });
  assert.equal(new Set(keys.flat()).size, 3);
  assert.equal((await setup({ free: 0 }).post({ email: 'a@b.co' })).status, 429);
  assert.equal((await setup().send('/api/early-access', { email: 'a@b.co' }, { 'content-length': '99999' })).status, 413);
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
  assert.match(csv, /"'=cmd@evil.com","CAW-BBBBB-22222","2026-12-25T10:00:00.000Z","","","","",""/);
});

const said = { name: ' Sam  Lee ', email: 'Sam@Example.com', comment: 'Close\nall my tabs' };
const remark = { id: '0b9a4c1e-1111-4222-8333-123456789abc', name: '<b>Sam</b>', email: 'sam@evil.com', comment: '=1+1 "hi"', shown: false, reserved: true, place: 'Pune, IN', created_at: '2026-12-26T10:00:00Z' };

test('saves a tidy comment and refuses incomplete, long or bot ones', async () => {
  const { saved, send } = setup();
  assert.equal((await send('/api/comments', said)).status, 200);
  assert.deepEqual(saved, ['sam@example.com', 'Sam Lee', 'Close all my tabs', null, null, null, null, null]);
  for (const bad of [{ name: ' ' }, { name: 'a'.repeat(41) }, { email: 'sam' }, { comment: '\n' }, { comment: 'a'.repeat(201) }]) {
    assert.equal((await send('/api/comments', { ...said, ...bad })).status, 400);
  }
  assert.equal((await send('/api/comments', { ...said, website: 'x' })).status, 200);
  assert.equal((await send('/api/comments', said)).status, 429); // a second one within the hour
  assert.equal(saved.length, 8);
  assert.equal((await setup({ allowed: false }).send('/api/comments', said)).status, 429);
  assert.equal((await setup({ broken: true }).send('/api/comments', said)).status, 500);
});

test('saves where a visitor is, their browser and where they came from', async () => {
  const { env, saved } = setup();
  const request = new Request('https://getcaw.com/api/early-access', {
    method: 'POST', body: new URLSearchParams({ email: 'sam@example.com', source: 'https://news.example/ ?utm_source=x' }), headers: { 'user-agent': 'Test', 'accept-language': 'hi-IN' },
  });
  Object.defineProperty(request, 'cf', { value: { city: 'Pune', country: 'IN', timezone: 'Asia/Kolkata' } });
  await worker.fetch(request, env);
  assert.deepEqual(saved, ['sam@example.com', 'Pune, IN', 'Asia/Kolkata', 'Test', 'hi-IN', 'https://news.example/ ?utm_source=x']);
});

test('the wall asks only for shown comments and never gives out an email', async () => {
  const { env, send } = setup();
  let query;
  env.sql = async (parts) => { query = parts.join(''); return [{ ...remark, shown: true, total: 7 }]; };
  assert.deepEqual(await (await send('/api/comments')).json(), { total: 7, comments: [{ name: remark.name, comment: remark.comment }] });
  assert.match(query, /where shown/);
});

test('only someone signed in can read, show or hide comments', async () => {
  const { saved, send } = setup({ rows: [remark] });
  const press = { id: remark.id, show: '1' };
  assert.equal((await send(`/admin/${KEY}?comments`, press)).status, 401);
  for (const path of ['?comments', '?comments&csv']) assert.doesNotMatch(await (await send(`/admin/${KEY}${path}`)).text(), /evil/);
  assert.deepEqual(saved, []);
  const cookie = await signIn(send);
  assert.equal((await send(`/admin/${KEY}?comments`, press, { cookie })).status, 303);
  assert.deepEqual(saved, [true, remark.id]);
  assert.equal((await send(`/admin/${KEY}?comments`, { ...press, id: 'x' }, { cookie })).status, 400);
  const html = await (await send(`/admin/${KEY}?comments`, null, { cookie })).text();
  assert.match(html, /&#60;b&#62;Sam/);
  assert.doesNotMatch(html, /<b>Sam/);
  const csv = await (await send(`/admin/${KEY}?comments&csv`, null, { cookie })).text();
  assert.match(csv, /"<b>Sam<\/b>","sam@evil.com","'=1\+1 ""hi""","2026-12-26T10:00:00.000Z","no","yes","Pune, IN","","","",""/);
});

const visit = { id: remark.id, seconds: '75', depth: '3', source: 'https://www.news.example/a' };
const browser = { 'user-agent': 'Mozilla/5.0 (Macintosh) Chrome/140', 'cf-connecting-ip': '1.2.3.4' };

test('counts a visit without its IP address, and leaves out bots, nonsense and floods', async () => {
  const { env, send } = setup();
  let saved = [];
  env.sql = async (parts, ...values) => { saved = values; return []; };
  assert.equal((await send('/api/visit', visit, browser)).status, 200);
  assert.deepEqual([saved[0], ...saved.slice(2, 4)], [remark.id, 75, 3]);
  assert.match(saved[1], SCRAMBLED);
  assert.doesNotMatch(saved.join(), /1\.2\.3\.4/);
  await send('/api/visit', { ...visit, seconds: '999999', depth: 'x' }, browser);
  assert.deepEqual(saved.slice(2, 4), [1800, 1]);
  saved = [];
  assert.equal((await send('/api/visit', visit, { 'user-agent': 'Googlebot/2.1' })).status, 200);
  assert.equal((await send('/api/visit', { ...visit, id: 'x' }, browser)).status, 400);
  assert.equal((await send('/api/visit', null, browser)).status, 405);
  assert.deepEqual(saved, []);
  assert.equal((await setup({ allowed: false }).send('/api/visit', visit, browser)).status, 429);
});

test('only someone signed in sees the visits, and they are safe to show', async () => {
  const { env, send } = setup();
  const row = { ...visit, visitor: 'abcdef123456', seconds: 75, depth: 3, created_at: '2026-12-26T10:00:00Z', place: '<img src=x>', device: browser['user-agent'], source: '=1 ?utm_source=<b>x' };
  const total = { views: 1234, visitors: 5, again: 2, seconds: 75, reserved: 1, comments: 0, at: '2026-12-26' };
  env.sql = async (parts) => { const query = parts.join('?'); return query.includes('grouping') ? [{ kind: 0b01111, name: '<img src=x>', views: 3 }] : query.includes('unnest') || query.includes('generate_series') ? [total] : [row]; };
  for (const path of ['?visits', '?visits&csv']) assert.doesNotMatch(await (await send(`/admin/${KEY}${path}`)).text(), /1,234|abcdef/);
  const cookie = await signIn(send);
  for (const unit of ['', '=week', '=month', '=constructor']) {
    const html = await (await send(`/admin/${KEY}?visits${unit}`, null, { cookie })).text();
    assert.match(html, /1,234/); assert.match(html, /1m 15s/); assert.match(html, /Chrome on Mac/);
    assert.doesNotMatch(html, /<img src=x>|<b>x/);
  }
  assert.match(await (await send(`/admin/${KEY}?visits&csv`, null, { cookie })).text(), /"abcdef123456","75","Your voice stays home"/);
});

test('an expired sign-in stops working', async (t) => {
  const { send } = setup({ rows: people });
  const cookie = await signIn(send);
  t.mock.timers.enable({ apis: ['Date'], now: Date.now() + 8 * 24 * 60 * 60 * 1000 });
  assert.doesNotMatch(await (await send(`/admin/${KEY}`, null, { cookie })).text(), /evil/);
});
