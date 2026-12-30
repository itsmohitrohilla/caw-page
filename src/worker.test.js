import assert from 'node:assert/strict';
import { createHmac } from 'node:crypto';
import test from 'node:test';
import { bought, commented } from './mails.js';
import { memoryStore } from './store.memory.js';
import { readVisits } from './visits.js';
import worker from './worker.js';
import { createWriter } from './writer.js';

const KEY = 'a-long-secret-path';
const SCRAMBLED = /^[0-9a-f]{64}$/;
function setup({ full = false, broken = false } = {}) {
  const store = memoryStore();
  if (full) store.take = async () => false;
  if (broken) for (const name of ['join', 'comment', 'comments', 'visit', 'people', 'order', 'pay']) store[name] = async () => { throw new Error('down'); };
  const sent = [];
  const env = {
    store, mail: async (to, letter) => { sent.push([to, letter]); }, MAIL_USER: 'help@tarkova.test', PAID_EMAILS: 'a@tarkova.test,b@tarkova.test',
    ADMIN_KEY: KEY, ADMIN_USER: 'crow', ADMIN_PASSWORD: 'nest',
    RAZORPAY_KEY_ID: 'rzp_test_1', RAZORPAY_KEY_SECRET: 'quiet', RAZORPAY_WEBHOOK_SECRET: 'louder',
  };
  const send = (path, fields, headers) => worker.fetch(new Request(`https://getcaw.com${path}`, fields ? { method: 'POST', body: new URLSearchParams(fields), headers } : { headers }), env);
  let ip = 0;
  // Each one from another connection, so only the test about limits meets them.
  const from = () => ({ 'cf-connecting-ip': `10.0.0.${ip += 1}` });
  return { env, store, sent, send, post: (fields) => send('/api/early-access', { name: 'Sam', country: 'IN', ...fields }, from()), say: (fields) => send('/api/comments', { ...said, ...fields }, from()) };
}
const signIn = async (send) => (await send(`/admin/${KEY}`, { user: 'crow', password: 'nest' })).headers.get('set-cookie').split(';')[0];
const said = { name: ' Sam  Lee ', email: 'Sam@Example.com', comment: 'Close\nall my tabs' };

test('saves someone once, tidy, and a later form only fills what was empty', async () => {
  const { store, post } = setup();
  assert.deepEqual(await (await post({ email: ' Sam@Example.com ' })).json(), { ok: true });
  assert.deepEqual(await (await post({ email: 'SAM@example.com', name: 'Other', phone: '+91 98765 43210' })).json(), { ok: true });
  const [sam, ...others] = await store.people();
  assert.deepEqual([sam.email, sam.name, sam.country, sam.phone, others.length], ['sam@example.com', 'Sam', 'India', '+91 98765 43210', 0]);
  assert.match(sam.code, /^CAW-[0-9A-F]{5}-[0-9A-F]{5}$/);
});

test('refuses bad emails, names and numbers, and drops bots without saying so', async () => {
  const { store, post } = setup();
  for (const email of ['', 'sam', 'sam@', 'a b@c.com', `${'a'.repeat(250)}@b.com`]) assert.equal((await post({ email })).status, 400);
  for (const bad of [{ name: ' ' }, { name: 'a'.repeat(61) }, { country: '' }, { country: 'India' }, { country: 'QX' }, { phone: '12' }, { phone: '=1+1 call me' }]) assert.equal((await post({ email: 'a@b.co', ...bad })).status, 400);
  assert.equal((await post({ email: 'bot@example.com', website: 'x' })).status, 200);
  assert.deepEqual(await store.people(), []);
});

test('counts by a scrambled connection, one for a whole IPv6 block', async () => {
  const { store, send } = setup();
  const keys = new Set();
  const { take } = store;
  store.take = (id, ...rest) => { keys.add(id); return take(id, ...rest); };
  const join = (ip, headers) => send('/api/early-access', { name: 'Sam', email: 'a@b.co', country: 'IN' }, { 'cf-connecting-ip': ip, ...headers });
  for (const ip of ['1.2.3.4', '1.2.3.5', '2001:db8:1:2:a::1', '2001:db8:1:2:b::9']) await join(ip);
  assert.equal(keys.size, 3); // one for each of three connections
  for (const key of keys) assert.match(key, SCRAMBLED);
  for (let i = 0; i < 29; i += 1) assert.equal((await join('1.2.3.4')).status, 200);
  assert.equal((await join('1.2.3.4')).status, 429);
  assert.equal((await join('9.9.9.9', { 'content-length': '99999' })).status, 413);
});

test('limits, wrong methods, a broken database and unknown addresses', async () => {
  assert.equal((await setup({ full: true }).post({ email: 'a@b.co' })).status, 429);
  assert.equal((await setup({ full: true }).say()).status, 429);
  assert.equal((await setup({ broken: true }).post({ email: 'a@b.co' })).status, 500);
  assert.equal((await setup({ broken: true }).say()).status, 500);
  assert.equal((await setup({ broken: true }).send('/api/comments')).status, 500);
  assert.equal((await setup().send('/api/early-access')).status, 405);
  assert.equal((await setup().send('/api/nothing')).status, 404);
});

test('saves where a visitor is, their browser and where they came from', async () => {
  const { env, store } = setup();
  const request = new Request('https://getcaw.com/api/early-access', {
    method: 'POST', body: new URLSearchParams({ name: 'Sam', email: 'sam@example.com', country: 'IN', source: 'https://news.example/ ?utm_source=x' }), headers: { 'user-agent': 'Test', 'accept-language': 'hi-IN' },
  });
  Object.defineProperty(request, 'cf', { value: { city: 'Pune', country: 'IN', timezone: 'Asia/Kolkata' } });
  await worker.fetch(request, env);
  const { place, timezone, device, language, source } = await store.person('sam@example.com');
  assert.deepEqual([place, timezone, device, language, source], ['Pune, IN', 'Asia/Kolkata', 'Test', 'hi-IN', 'https://news.example/ ?utm_source=x']);
});

test('saves a tidy comment and refuses incomplete, long, bot or too many ones', async () => {
  const { store, say, send } = setup();
  assert.equal((await say()).status, 200);
  for (const bad of [{ name: ' ' }, { name: 'a'.repeat(41) }, { email: 'sam' }, { comment: '\n' }, { comment: 'a'.repeat(201) }]) assert.equal((await say(bad)).status, 400);
  assert.equal((await say({ website: 'x' })).status, 200);
  assert.equal((await say()).status, 429); // the same email within the hour
  assert.equal((await send('/api/comments', { ...said, email: 'b@b.co' }, { 'cf-connecting-ip': '10.0.0.1' })).status, 429); // the same connection
  const [mine, ...others] = await store.comments();
  assert.deepEqual([mine.email, mine.name, mine.comment, mine.shown, others.length], ['sam@example.com', 'Sam Lee', 'Close all my tabs', true, 0]);
});

test('the wall shows 80 comments at most, never a hidden one or an email', async () => {
  const { store, send } = setup();
  for (let i = 0; i < 100; i += 1) await store.comment({ name: `N${i}`, email: `${i % 90}@evil.com`, comment: 'Hi', shown: i !== 99 });
  const text = await (await send('/api/comments')).text();
  const { total, comments } = JSON.parse(text);
  assert.deepEqual([total, comments.length, comments[0].name, new Set(comments.map((item) => item.name)).size], [90, 80, 'N98', 80]);
  assert.doesNotMatch(text, /evil|N99/);
});

test('the admin page hides itself, and needs the right username and password', async () => {
  const { send } = setup();
  assert.equal((await send('/admin/wrong')).status, 404);
  assert.match(await (await send(`/admin/${KEY}`)).text(), /Who goes there/);
  assert.equal((await send(`/admin/${KEY}`, { user: 'crow', password: 'no' })).status, 401);
  assert.equal((await send(`/admin/${KEY}`, { user: 'no', password: 'nest' })).status, 401);
  assert.equal((await send(`/admin/${KEY}`, null, { cookie: 'caw_admin=9999999999.abc' })).headers.get('content-type'), 'text/html; charset=utf-8');
  assert.doesNotMatch(await (await send(`/admin/${KEY}`, null, { cookie: 'caw_admin=9999999999.abc' })).text(), /Sign out/);
  assert.equal((await setup({ full: true }).send(`/admin/${KEY}`, { user: 'crow', password: 'nest' })).status, 429);
});

test('signed in, the list and the CSV are complete and safe', async () => {
  const { store, send } = setup();
  await store.join({ email: '<img src=x>@evil.com', name: 'Eve' });
  await store.join({ email: '=cmd@evil.com', payment: 'pay_1' });
  const cookie = await signIn(send);
  const html = await (await send(`/admin/${KEY}`, null, { cookie })).text();
  assert.match(html, /&#60;img src=x&#62;@evil.com/);
  assert.match(html, /Paid \$14 \(pay_1\)/);
  assert.doesNotMatch(html, /<img src=x>/);
  assert.match(await (await send(`/admin/${KEY}?csv`, null, { cookie })).text(), /"'=cmd@evil.com","CAW-\w{5}-\w{5}","[^"]+Z","","","","Paid \$14 \(pay_1\)","","","","",""/);
});

test('only someone signed in can read, show or hide comments', async () => {
  const { store, send } = setup();
  await store.join({ email: 'sam@evil.com' });
  await store.comment({ name: '<b>Sam</b>', email: 'sam@evil.com', comment: '=1+1 "hi"', shown: false, place: 'Pune, IN' });
  const shown = async () => (await store.comments())[0].shown;
  const press = { id: (await store.comments())[0].id, show: '1' };
  assert.equal((await send(`/admin/${KEY}?comments`, press)).status, 401);
  for (const path of ['?comments', '?comments&csv']) assert.doesNotMatch(await (await send(`/admin/${KEY}${path}`)).text(), /evil/);
  assert.equal(await shown(), false);
  const cookie = await signIn(send);
  assert.equal((await send(`/admin/${KEY}?comments`, press, { cookie })).status, 303);
  assert.equal(await shown(), true);
  assert.equal((await send(`/admin/${KEY}?comments`, { ...press, id: 'x' }, { cookie })).status, 400);
  const html = await (await send(`/admin/${KEY}?comments`, null, { cookie })).text();
  assert.match(html, /&#60;b&#62;Sam/);
  assert.doesNotMatch(html, /<b>Sam/);
  assert.match(await (await send(`/admin/${KEY}?comments&csv`, null, { cookie })).text(), /"<b>Sam<\/b>","sam@evil.com","'=1\+1 ""hi""","[^"]+Z","yes","yes","Pune, IN","","","",""/);
});

const visit = { id: '0b9a4c1e-1111-4222-8333-123456789abc', seconds: '75', depth: '3', source: 'https://www.news.example/a' };
const browser = { 'user-agent': 'Mozilla/5.0 (Macintosh) Chrome/140', 'cf-connecting-ip': '1.2.3.4' };

test('counts a visit once, without its IP address, and leaves out bots, nonsense and floods', async () => {
  const { store, send } = setup();
  for (const seconds of ['0', '75', '20']) assert.equal((await send('/api/visit', { ...visit, seconds }, browser)).status, 200);
  const [saved, ...others] = await store.visits();
  assert.deepEqual([saved.seconds, saved.depth, others.length], [75, 3, 0]);
  assert.match(saved.visitor, SCRAMBLED);
  assert.doesNotMatch(JSON.stringify(saved), /1\.2\.3\.4/);
  await send('/api/visit', { ...visit, seconds: '999999', depth: '9' }, browser);
  assert.deepEqual((await store.visits()).map(({ seconds, depth }) => [seconds, depth]), [[1800, 5]]);
  assert.equal((await send('/api/visit', { ...visit, id: visit.id.replace('0b', '0c') }, { 'user-agent': 'Googlebot/2.1' })).status, 200);
  assert.equal((await send('/api/visit', { ...visit, id: 'x' }, browser)).status, 400);
  assert.equal((await send('/api/visit', null, browser)).status, 405);
  assert.equal((await store.visits()).length, 1);
  assert.equal((await setup({ full: true }).send('/api/visit', visit, browser)).status, 429);
});

test('only someone signed in sees the visits, and they are safe to show', async () => {
  const { store, send } = setup();
  await store.visit({ id: '1', visitor: 'abcdef123456', seconds: 75, depth: 3, place: '<img src=x>', device: browser['user-agent'], source: '=1 ?utm_source=<b>x' });
  for (const path of ['?visits', '?visits&csv']) assert.doesNotMatch(await (await send(`/admin/${KEY}${path}`)).text(), /abcdef/);
  const cookie = await signIn(send);
  for (const unit of ['', '=week', '=month', '=constructor']) {
    const html = await (await send(`/admin/${KEY}?visits${unit}`, null, { cookie })).text();
    assert.match(html, /1m 15s/); assert.match(html, /Chrome on Mac/); assert.match(html, /&#60;img src=x&#62;/);
    assert.doesNotMatch(html, /<img src=x>|<b>x/);
  }
  assert.match(await (await send(`/admin/${KEY}?visits&csv`, null, { cookie })).text(), /"abcdef123456","75","Your voice stays home"/);
});

test('adds up days, weeks and months by the clock of whoever looks', async () => {
  const seen = (created_at, visitor, seconds = 0) => ({ created_at, visitor, seconds, depth: 1, language: 'en-US,en' });
  // 2026-12-30 is a Wednesday. 20:00 UTC on the 29th is already the 30th in India.
  const rows = [seen('2026-12-29T20:00:00Z', 'a', 60), seen('2026-12-29T10:00:00Z', 'a'), seen('2026-12-28T10:00:00Z', 'b', 20), seen('2026-12-27T10:00:00Z', 'c'), seen('2026-11-30T10:00:00Z', 'd')];
  const store = { visits: async () => rows, people: async () => [{ created_at: '2026-12-28T10:00:00Z' }], comments: async () => [] };
  const read = (unit, zone) => readVisits(store, unit, zone, new Date('2026-12-30T06:00:00Z'));
  const [totals, days] = await read('day', 'Asia/Kolkata');
  assert.deepEqual(totals.map(({ views, visitors, again, seconds, reserved }) => [views, visitors, again, seconds, reserved]), [[1, 1, 0, 60, 0], [4, 3, 1, 40, 1], [4, 3, 1, 40, 1], [5, 4, 1, 40, 1]]);
  assert.deepEqual([days.length, days.at(-1).at, days.at(-1).views, days.at(-2).views], [30, '2026-12-30', 1, 1]);
  assert.equal((await read('day', 'UTC'))[1].at(-1).views, 0);
  const [, weeks, groups] = await read('week', 'UTC');
  assert.deepEqual([weeks.length, ...weeks.slice(-2).map(({ at, views }) => [at, views])], [12, ['2026-12-21', 1], ['2026-12-28', 3]]);
  assert.deepEqual(groups.find((group) => group.kind === 'language'), { kind: 'language', name: 'en-US', views: 5 });
  const [, months] = await read('month', 'UTC');
  assert.deepEqual([months[0].at, ...months.slice(-2).map(({ at, views }) => [at, views])], ['2026-01-01', ['2026-11-01', 1], ['2026-12-01', 4]]);
});

test('an expired sign-in stops working', async (t) => {
  const { store, send } = setup();
  await store.join({ email: 'sam@evil.com' });
  const cookie = await signIn(send);
  t.mock.timers.enable({ apis: ['Date'], now: Date.now() + 8 * 24 * 60 * 60 * 1000 });
  assert.doesNotMatch(await (await send(`/admin/${KEY}`, null, { cookie })).text(), /evil/);
});

const hmac = (secret, message) => createHmac('sha256', secret).update(message).digest('hex');
const proof = { order_id: 'order_1', payment_id: 'pay_1', signature: hmac('quiet', 'order_1|pay_1') };

test('opens an order for $14, whatever the page asks for, and never charges twice', async (t) => {
  let asked;
  t.mock.method(globalThis, 'fetch', async (url, init) => { asked = { url, ...init, body: JSON.parse(init.body) }; return Response.json({ id: 'order_1' }); });
  const { env, store, send } = setup();
  assert.deepEqual(await (await send('/api/pay', { email: 'Sam@example.com', amount: '1' })).json(), { order: 'order_1', key: 'rzp_test_1', amount: 1400, currency: 'USD' });
  assert.equal(asked.url, 'https://api.razorpay.com/v1/orders');
  assert.equal(asked.headers.Authorization, `Basic ${btoa('rzp_test_1:quiet')}`);
  assert.deepEqual([asked.body.amount, asked.body.currency, asked.body.receipt.length <= 40], [1400, 'USD', true]);
  assert.equal((await store.person('sam@example.com')).payment, undefined);
  assert.equal((await send('/api/paid', proof)).status, 200);
  assert.equal((await store.person('sam@example.com')).payment, 'pay_1');
  assert.equal((await send('/api/pay', { email: 'sam@example.com' })).status, 409);
  assert.deepEqual(await (await send('/api/pay', { email: 'a@b.co', website: 'x' })).json(), { ok: true }); // a bot gets no order
  t.mock.method(globalThis, 'fetch', async () => Response.json({ error: { description: 'no' } }, { status: 401 }));
  assert.equal((await send('/api/pay', { email: 'a@b.co' })).status, 502);
  delete env.RAZORPAY_KEY_ID;
  assert.equal((await send('/api/pay', { email: 'c@b.co' })).status, 503); // no keys yet
});

test('sells 100 places and not one more', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => Response.json({ id: 'order_1' }));
  const { store, send } = setup();
  for (let i = 0; i < 99; i += 1) await store.join({ email: `${i}@b.co`, payment: `pay_${i}` });
  assert.equal((await send('/api/pay', { email: 'sam@example.com' })).status, 200);
  await store.join({ email: '99@b.co', payment: 'pay_99' });
  const full = await send('/api/pay', { email: 'late@example.com' });
  assert.equal(full.status, 409);
  assert.match((await full.json()).error, /All 100 places are taken/);
});

test('believes a payment only with a right signature', async () => {
  const { env, store, sent, send } = setup();
  await store.order({ id: 'order_1', email: 'sam@example.com' });
  for (const signature of ['', 'zz', hmac('wrong', 'order_1|pay_1'), hmac('quiet', 'order_1|pay_2')]) assert.equal((await send('/api/paid', { ...proof, signature })).status, 400);
  const message = (event, order = 'order_1') => JSON.stringify({ event, payload: { order: { entity: { id: order } }, payment: { entity: { id: 'pay_1' } } } });
  const told = (secret, body) => worker.fetch(new Request('https://getcaw.com/api/razorpay', { method: 'POST', body, headers: { 'x-razorpay-signature': hmac(secret, body) } }), env);
  assert.equal((await told('quiet', message('order.paid'))).status, 400);
  assert.equal((await told('louder', message('payment.failed'))).status, 200);
  assert.equal((await told('louder', message('order.paid', 'order_from_elsewhere'))).status, 200);
  assert.deepEqual([await store.people(), sent], [[], []]);
  assert.equal((await told('louder', message('order.paid'))).status, 200);
  assert.equal((await store.person('sam@example.com')).payment, 'pay_1');
  delete env.RAZORPAY_WEBHOOK_SECRET;
  assert.equal((await told('undefined', message('order.paid'))).status, 400);
});

test('tells the owners and thanks a payer once, and tries again when the email failed', async () => {
  const { env, store, sent, send } = setup();
  await store.join({ email: 'sam@example.com', name: 'Sam', country: 'India', phone: '+91 98765 43210' });
  await store.order({ id: 'order_1', email: 'sam@example.com' });
  const { mail } = env;
  env.mail = async () => { throw new Error('no post today'); };
  assert.equal((await send('/api/paid', proof)).status, 500);
  assert.equal((await store.person('sam@example.com')).payment, 'pay_1'); // the payment itself is safe
  env.mail = mail;
  for (let i = 0; i < 2; i += 1) assert.equal((await send('/api/paid', proof)).status, 200);
  assert.deepEqual(sent.map(([to]) => to), ['a@tarkova.test,b@tarkova.test', 'sam@example.com']);
  assert.match(sent[0][1].text, /Name: Sam[^]*sam@example\.com[^]*India[^]*98765[^]*pay_1/);
  assert.match(sent[1][1].text, /Hi Sam,[^]*\$14[^]*pay_1[^]*Mohit Rohilla[^]*help@tarkova\.test/);
  assert.match(sent[1][1].html, /mailto:help/);
});

test('thanks for a first comment only, and a lost email never loses the comment', async () => {
  const { store, sent, say } = setup();
  const { take } = store;
  await say();
  store.take = (id, most, seconds) => (seconds === 3600 ? true : take(id, most, seconds)); // an hour later
  await say();
  assert.deepEqual([sent.map(([to]) => to), (await store.comments()).length], [['sam@example.com'], 2]);
  const other = setup();
  other.env.mail = async () => { throw new Error('no post today'); };
  assert.equal((await other.say()).status, 200);
  assert.equal((await other.store.comments()).length, 1);
});

test('both emails invite to the Discord test', () => {
  const discord = 'https://discord.gg/example';
  for (const letter of [commented({ discord }), bought({ payment: 'pay_1', discord })]) {
    assert.match(letter.text, /https:\/\/discord\.gg\/example/);
    assert.match(letter.html, /<a href="https:\/\/discord\.gg\/example"/);
  }
  assert.match(commented({}).text, /We'll email you the invite/);
});

test('an email repeats a plain name and nothing else a stranger typed', () => {
  assert.match(commented({ name: 'Zoë O\'Neil' }).text, /^Hi Zoë O'Neil,/);
  for (const name of ['win at evil.com', '<b>Sam</b>', 'http://x', undefined]) for (const letter of [commented({ name }), bought({ name, payment: 'pay_1' })]) assert.match(letter.text, /^Hi,/);
});

test('the emails read like a person wrote them: no dashes, no emoji', () => {
  for (const discord of [undefined, 'https://discord.gg/example']) for (const { subject, text } of [commented({ name: 'Sam', discord }), bought({ name: 'Sam', payment: 'pay_1', discord })]) {
    assert.doesNotMatch(subject + text, /[—–]|--|\s-\s|\p{Extended_Pictographic}/u);
  }
});

test('a model writes the personal part, never the facts, and nothing odd it writes is sent', async () => {
  const good = 'Closing forty tabs one by one is a sad way to end the day.\n\nDo you want them gone for good, or kept somewhere?';
  let answer = good, asked;
  const model = { send: async ({ input }) => { asked = JSON.stringify(input); if (!answer) throw new Error('blocked'); return { output: { message: { content: [{ text: answer }] } } }; } };
  assert.equal(createWriter({}), undefined); // off until MAIL_MODEL is set
  const write = createWriter({ MAIL_MODEL: 'any' }, model);
  const { env, store, sent, send, say } = setup();
  env.write = write;
  await say();
  assert.match(sent[0][1].text, /^Hi Sam Lee,\n\nClosing forty tabs[^]*kept somewhere\?[^]*I read every email myself[^]*Mohit Rohilla\nFounder of Caw\nhelp@tarkova\.test/);
  assert.match(asked, /Close all my tabs/);
  assert.doesNotMatch(asked, /sam@example\.com|Sam Lee/i); // who they are stays with us
  await store.order({ id: 'order_1', email: 'sam@example.com' });
  await send('/api/paid', proof);
  assert.match(sent.at(-1)[1].text, /Closing forty tabs[^]*\$14[^]*pay_1/);
  assert.doesNotMatch(sent.at(-1)[1].text, /refund/i); // that is in the terms and on the pay card
  for (answer of ['', 'Short.', `${good} See evil.com`, `${good} Write to a@b.co`, `${good} \u2014 soon`, `${good} Pay $50 more`, `${good} Call 98765 43210`, `${good} <b>now</b>`, good.repeat(9)]) assert.equal(await write('comment', 'x'), null, answer);
});
