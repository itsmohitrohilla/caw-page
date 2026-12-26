import postgres from 'postgres';
import { admin } from './admin.js';

const reply = (status, error) => Response.json(error ? { error } : { ok: true }, { status });

// Workers cannot share a connection between requests. Supabase's transaction pooler has no prepared statements.
const connect = (env) => postgres(env.SUPABASE_DB_URL, { max: 1, prepare: false, fetch_types: false, connect_timeout: 10 });

async function join(request, env, sql) {
  if (request.method !== 'POST') return reply(405, 'Use POST.');

  const { success } = await env.LIMIT.limit({ key: request.headers.get('cf-connecting-ip') ?? 'local' });
  if (!success) return reply(429, 'Too many tries. Wait a minute, then try again.');

  const form = await request.formData().catch(() => null);
  const email = String(form?.get('email') ?? '').trim().toLowerCase();
  if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return reply(400, 'That email does not look right. Check it and try again.');
  }
  // "website" is hidden from people, so only bots fill it in.
  if (form.get('website')) return reply(200);

  try {
    const [added] = await sql`insert into caw_early_access (email) values (${email}) on conflict do nothing returning code`;
    // A code is shown once, to the person who just reserved. Anyone else typing that email only learns it has one.
    return Response.json({ ok: true, code: added?.code });
  } catch (error) {
    console.error('early access insert failed', error);
    return reply(500, 'We could not save your email. Please try again.');
  }
}

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    const handler = pathname === '/api/early-access' ? join : pathname.startsWith('/admin/') ? admin : null;
    if (!handler) return env.ASSETS.fetch(request);
    const sql = env.sql ?? connect(env);
    try {
      return await handler(request, env, sql);
    } finally {
      if (!env.sql) ctx.waitUntil(sql.end({ timeout: 5 }));
    }
  },
};
