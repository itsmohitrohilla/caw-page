import { createHmac, timingSafeEqual } from 'node:crypto';
import { admin } from './admin.js';
import { bought, commented, sold } from './mails.js';

const reply = (status, error) => Response.json(error ? { error } : { ok: true }, { status });

const MINUTE = 60;
const HOUR = 60 * MINUTE;

/** What the visitor's connection and browser say about them. The privacy page lists these: keep the two in step. */
function about(request, form) {
  const { city, region, country, timezone } = request.cf ?? {};
  const short = (value) => String(value ?? '').replace(/[\s\p{Cc}]+/gu, ' ').trim().slice(0, 400) || null;
  return {
    place: short([city, region, country].filter(Boolean).join(', ')),
    timezone: short(timezone),
    device: short(request.headers.get('user-agent')),
    language: short(request.headers.get('accept-language')),
    source: short(form.get('source')),
  };
}

/** What limits and visitors are counted by. Scrambled, so no table holds an email or IP address for it. */
const scramble = (env, text) => createHmac('sha256', env.ADMIN_KEY).update(text).digest('hex');
/** Where a request comes from. One home or phone owns a whole IPv6 block, so only its first half counts. */
const origin = (request) => {
  const ip = request.headers.get('cf-connecting-ip') ?? 'local';
  return ip.includes(':') ? ip.split(':').slice(0, 4).join(':') : ip;
};

/** The checks both forms share. Gives back the form, its email and who sent it, or the answer to send instead. */
async function receive(request, env, kind) {
  if (request.method !== 'POST') return { answer: reply(405, 'Use POST.') };

  // Offices and phone networks share one connection, so only a script gets this far.
  if (!(await env.store.take(scramble(env, `minute ${kind}${origin(request)}`), 30, MINUTE))) return { answer: reply(429, 'Too many tries. Wait a minute, then try again.') };

  if (Number(request.headers.get('content-length')) > 10_000) return { answer: reply(413, 'That is too long.') };
  const form = await request.formData().catch(() => null);
  const email = String(form?.get('email') ?? '').trim().toLowerCase();
  if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return { answer: reply(400, 'That email does not look right. Check it and try again.') };
  }
  // "website" is hidden from people, so only bots fill it in.
  if (form.get('website')) return { answer: reply(200) };
  return { form, email, from: about(request, form) };
}

const BOTS = /bot|crawl|spider|slurp|preview|headless|lighthouse|monitor|curl|wget|python/i;
/** Counts a visit. The page sends it when it opens, and again with the time spent whenever it is left. */
async function visit(request, env) {
  if (request.method !== 'POST') return reply(405, 'Use POST.');
  const agent = request.headers.get('user-agent') ?? '';
  if (!agent || BOTS.test(agent)) return reply(200);
  if (!(await env.store.take(scramble(env, `visits ${origin(request)}`), 60, MINUTE))) return reply(429, 'Too many visits.');
  if (Number(request.headers.get('content-length')) > 10_000) return reply(413, 'That is too long.');
  const form = await request.formData().catch(() => null);
  const id = String(form?.get('id'));
  if (!/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(id)) return reply(400, 'Bad visit.');
  const whole = (field, low, high) => Math.min(high, Math.max(low, Math.round(Number(form.get(field))) || low));
  const from = about(request, form);
  try {
    // Half an hour at most, so a forgotten tab does not spoil the average.
    await env.store.visit({ id, visitor: scramble(env, `visitor ${origin(request)} ${agent}`), seconds: whole('seconds', 0, 1800), depth: whole('depth', 1, 5), ...from });
    return reply(200);
  } catch (error) {
    console.error('visit insert failed', error);
    return reply(500, 'Not counted.');
  }
}

const tidy = (form, field) => String(form.get(field) ?? '').replace(/[\s\p{Cc}]+/gu, ' ').trim();

const COUNTRY = new Intl.DisplayNames('en', { type: 'region', fallback: 'none' });

async function join(request, env) {
  const { answer, form, email, from } = await receive(request, env, '');
  if (answer) return answer;
  const name = tidy(form, 'name');
  const phone = tidy(form, 'phone') || null;
  const code = tidy(form, 'country');
  const country = /^[A-Z]{2}$/.test(code) && COUNTRY.of(code);
  if (!name || name.length > 60) return reply(400, 'Add your name, up to 60 characters.');
  if (!country) return reply(400, 'Choose your country.');
  if (phone && !/^\+?[\d ().-]{6,24}$/.test(phone)) return reply(400, 'That number does not look right. You can also leave it empty.');

  try {
    // An email is only ever saved once, and a later form only fills what was empty.
    await env.store.join({ email, name, country, phone, ...from });
    // The same answer for a new and a known email, so nobody can find out who is on the list.
    return reply(200);
  } catch (error) {
    console.error('early access insert failed', error);
    return reply(500, 'We could not save your email. Please try again.');
  }
}

async function comments(request, env) {
  if (request.method === 'GET') {
    try {
      // Only what everyone may see: never the email, never a comment that was hidden.
      // The 40 newest, then 40 others by chance, so older ones get a turn too however many there are.
      const all = (await env.store.comments()).filter((item) => item.shown);
      const others = all.slice(40).map((item) => [Math.random(), item]).sort(([a], [b]) => a - b).slice(0, 40).map(([, item]) => item);
      return Response.json({ total: new Set(all.map((item) => item.email)).size, comments: [...all.slice(0, 40), ...others].map(({ name, comment }) => ({ name, comment })) }, { headers: { 'Cache-Control': 'public, max-age=60' } });
    } catch (error) {
      console.error('comments read failed', error);
      return reply(500, 'The comments did not load.');
    }
  }

  const { answer, form, email, from } = await receive(request, env, 'comment ');
  if (answer) return answer;
  const name = tidy(form, 'name');
  const comment = tidy(form, 'comment');
  if (!name || name.length > 40) return reply(400, 'Add your name, up to 40 characters.');
  if (!comment || comment.length > 200) return reply(400, 'Write a comment, up to 200 characters.');

  try {
    // One comment an hour for each connection and for each email.
    for (const who of [`comment from ${origin(request)}`, `comment ${email}`]) {
      if (!(await env.store.take(scramble(env, who), 1, HOUR))) return reply(429, 'One comment an hour. Please come back a little later.');
    }
    await env.store.comment({ email, name, comment, ...from });
    // One thank you for each email, ever, so nobody can use the form to flood someone else. A lost one never loses the comment.
    if (env.mail && await env.store.take(scramble(env, `thanked ${email}`), 1, 10 * 365 * 24 * HOUR)) {
      await env.mail(email, commented({ name, support: env.MAIL_USER, discord: env.DISCORD_URL, written: await env.write?.('comment', comment) })).catch((error) => console.error('comment email failed', error));
    }
    return reply(200);
  } catch (error) {
    console.error('comment insert failed', error);
    return reply(500, 'We could not save your comment. Please try again.');
  }
}

// ---- Early access for $14, through Razorpay. The price lives here; the page only shows it.
const PRICE = { amount: 1400, currency: 'USD' }; // cents
const PLACES = 100; // the page promises this number
const signed = (secret, message, signature) => {
  const right = createHmac('sha256', secret).update(message).digest();
  const given = Buffer.from(String(signature ?? ''), 'hex');
  return given.length === right.length && timingSafeEqual(given, right);
};

/** Opens an order at Razorpay, for the payment window to charge. */
async function pay(request, env) {
  const { answer, email } = await receive(request, env, 'pay ');
  if (answer) return answer;
  const { RAZORPAY_KEY_ID: key, RAZORPAY_KEY_SECRET: secret } = env;
  if (!key || !secret) return reply(503, 'You cannot pay yet. Your place is saved and we will email you.');
  try {
    if ((await env.store.person(email))?.payment) return reply(409, 'This email already has early access. Nothing more to pay.');
    // shortcut: people who are paying at the same moment can go a few over; hold a place per order if that ever happens.
    if ((await env.store.people()).filter((item) => item.payment).length >= PLACES) return reply(409, 'All 100 places are taken. You are on the list, and we email you at launch.');
    const response = await fetch('https://api.razorpay.com/v1/orders', {
      method: 'POST',
      headers: { Authorization: `Basic ${btoa(`${key}:${secret}`)}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...PRICE, receipt: crypto.randomUUID(), notes: { product: 'Caw early access, lifetime' } }),
      signal: AbortSignal.timeout(10_000),
    });
    const order = await response.json().catch(() => ({}));
    if (!response.ok || !order.id) throw new Error(`Razorpay ${response.status}: ${order.error?.description ?? 'no order'}`);
    // Whoever pays is on the list too, whatever happened before.
    await env.store.join({ email });
    await env.store.order({ id: order.id, email, ...PRICE });
    return Response.json({ order: order.id, key, ...PRICE });
  } catch (error) {
    console.error('order failed', error);
    return reply(502, 'The payment could not start. You were not charged. Please try again.');
  }
}

/** Marks an order as paid and tells the owners and the buyer by email, once. The page and Razorpay both report a payment; if the email fails, Razorpay's next message tries again. */
async function settle(env, id, payment) {
  const order = await env.store.pay(id, payment);
  if (!order) { console.error('paid order is not in the database', id, payment); return; }
  if (!env.mail || !(await env.store.thank(id))) return;
  try {
    const { name, country, phone } = await env.store.person(order.email);
    const sale = { name, country, phone, email: order.email, payment: order.payment, support: env.MAIL_USER, discord: env.DISCORD_URL };
    // The owners first: if the buyer's email then fails, a second notice to the owners does no harm.
    await env.mail(env.PAID_EMAILS || env.MAIL_USER, sold(sale));
    const said = env.write && (await env.store.comments()).find((item) => item.email === order.email)?.comment;
    await env.mail(order.email, bought({ ...sale, written: await env.write?.('paid', said) }));
  } catch (error) {
    await env.store.again(id);
    throw error;
  }
}

async function paid(request, env) {
  if (request.method !== 'POST') return reply(405, 'Use POST.');
  const form = await request.formData().catch(() => null);
  const [order, payment, signature] = ['order_id', 'payment_id', 'signature'].map((field) => String(form?.get(field) ?? '').slice(0, 200));
  if (!env.RAZORPAY_KEY_SECRET || !signed(env.RAZORPAY_KEY_SECRET, `${order}|${payment}`, signature)) return reply(400, 'That payment could not be checked.');
  try { await settle(env, order, payment); } catch (error) { console.error('payment not saved', error); return reply(500, 'Not saved yet.'); }
  return reply(200);
}

/** Razorpay's own message for a paid order. It repeats the message until it gets a 200. */
async function hook(request, env) {
  if (request.method !== 'POST') return reply(405, 'Use POST.');
  const raw = await request.text();
  if (!env.RAZORPAY_WEBHOOK_SECRET || !signed(env.RAZORPAY_WEBHOOK_SECRET, raw, request.headers.get('x-razorpay-signature'))) return reply(400, 'Bad signature.');
  const { event, payload } = JSON.parse(raw);
  if (event !== 'order.paid') return reply(200);
  try { await settle(env, payload.order.entity.id, payload.payment.entity.id); } catch (error) { console.error('payment not saved', error); return reply(500, 'Not saved yet.'); }
  return reply(200);
}

const ROUTES = { '/api/early-access': join, '/api/comments': comments, '/api/visit': visit, '/api/pay': pay, '/api/paid': paid, '/api/razorpay': hook };

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    const handler = ROUTES[pathname] ?? (pathname.startsWith('/admin/') ? admin : null);
    return handler ? handler(request, env) : new Response('Not found', { status: 404 });
  },
};
