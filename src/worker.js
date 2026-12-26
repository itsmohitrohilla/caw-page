import { createHmac } from 'node:crypto';
import postgres from 'postgres';
import { admin } from './admin.js';

const reply = (status, error) => Response.json(error ? { error } : { ok: true }, { status });

// One connection for each request. Supabase's transaction pooler has no prepared statements.
export const connect = (env) => postgres(env.SUPABASE_DB_URL, { max: 1, prepare: false, fetch_types: false, connect_timeout: 10 });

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
export const scramble = (env, text) => createHmac('sha256', env.ADMIN_KEY).update(text).digest('hex');
/** Where a request comes from. One home or phone owns a whole IPv6 block, so only its first half counts. */
const origin = (request) => {
  const ip = request.headers.get('cf-connecting-ip') ?? 'local';
  return ip.includes(':') ? ip.split(':').slice(0, 4).join(':') : ip;
};

/** The checks both forms share. Gives back the form, its email and who sent it, or the answer to send instead. */
async function receive(request, env, kind) {
  if (request.method !== 'POST') return { answer: reply(405, 'Use POST.') };

  const { success } = await env.LIMIT.limit({ key: kind + origin(request) });
  if (!success) return { answer: reply(429, 'Too many tries. Wait a minute, then try again.') };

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
async function visit(request, env, sql) {
  if (request.method !== 'POST') return reply(405, 'Use POST.');
  const agent = request.headers.get('user-agent') ?? '';
  if (!agent || BOTS.test(agent)) return reply(200);
  const { success } = await env.VISITS.limit({ key: origin(request) });
  if (!success) return reply(429, 'Too many visits.');
  if (Number(request.headers.get('content-length')) > 10_000) return reply(413, 'That is too long.');
  const form = await request.formData().catch(() => null);
  const id = String(form?.get('id'));
  if (!/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(id)) return reply(400, 'Bad visit.');
  const whole = (field, low, high) => Math.min(high, Math.max(low, Math.round(Number(form.get(field))) || low));
  const from = about(request, form);
  try {
    // Half an hour at most, so a forgotten tab does not spoil the average.
    await sql`insert into caw_visits (id, visitor, seconds, depth, place, timezone, device, language, source)
      values (${id}, ${scramble(env, `visitor ${origin(request)} ${agent}`)}, ${whole('seconds', 0, 1800)}, ${whole('depth', 1, 5)}, ${from.place}, ${from.timezone}, ${from.device}, ${from.language}, ${from.source})
      on conflict (id) do update set seconds = greatest(caw_visits.seconds, excluded.seconds), depth = greatest(caw_visits.depth, excluded.depth)`;
    return reply(200);
  } catch (error) {
    console.error('visit insert failed', error);
    return reply(500, 'Not counted.');
  }
}

async function join(request, env, sql) {
  const { answer, email, from } = await receive(request, env, '');
  if (answer) return answer;

  try {
    // Five an hour from one connection: enough for a home or an office, useless for a script. An email is only ever saved once.
    const [{ allowed }] = await sql`with slot as (
        insert into caw_limits as l (key) values (${scramble(env, `reserve ${origin(request)}`)})
        on conflict (key) do update set hits = case when l.until <= now() then 1 else l.hits + 1 end, until = case when l.until <= now() then excluded.until else l.until end
        where l.until <= now() or l.hits < 5 returning key
      ), added as (
        insert into caw_early_access (email, place, timezone, device, language, source)
        select ${email}, ${from.place}, ${from.timezone}, ${from.device}, ${from.language}, ${from.source} from slot on conflict do nothing
      ) select count(*)::int as allowed from slot`;
    // The same answer for a new and a known email, so nobody can find out who is on the list. The code waits in the admin list.
    return allowed ? reply(200) : reply(429, 'Too many copies reserved from here. Please try again in an hour.');
  } catch (error) {
    console.error('early access insert failed', error);
    return reply(500, 'We could not save your email. Please try again.');
  }
}

async function comments(request, env, sql) {
  if (request.method === 'GET') {
    try {
      // Only what everyone may see: never the email, never a comment that was hidden.
      // The 40 newest, then 40 others from a random place in the ids, so older ones get a turn too however many there are.
      // shortcut: read from the database per visitor; cache it when the wall gets busy.
      const rows = await sql`select name, comment, (select count(distinct email)::int from caw_comments where shown) as total from (
        (select id, name, comment, created_at from caw_comments where shown order by created_at desc limit 40)
        union
        (select id, name, comment, created_at from caw_comments where shown and id >= (select gen_random_uuid()) order by id limit 40)
      ) wall order by created_at desc`;
      return Response.json({ total: rows[0]?.total ?? 0, comments: rows.map(({ name, comment }) => ({ name, comment })) }, { headers: { 'Cache-Control': 'public, max-age=60' } });
    } catch (error) {
      console.error('comments read failed', error);
      return reply(500, 'The comments did not load.');
    }
  }

  const { answer, form, email, from } = await receive(request, env, 'comment ');
  if (answer) return answer;
  const line = (field) => String(form.get(field) ?? '').replace(/[\s\p{Cc}]+/gu, ' ').trim();
  const name = line('name');
  const comment = line('comment');
  if (!name || name.length > 40) return reply(400, 'Add your name, up to 40 characters.');
  if (!comment || comment.length > 200) return reply(400, 'Write a comment, up to 200 characters.');

  try {
    // One comment an hour for each email and for each connection. One statement, so two sent at the same moment cannot both pass.
    const added = await sql`with slots as (
        insert into caw_limits as l (key) values (${scramble(env, `comment ${email}`)}), (${scramble(env, `comment from ${origin(request)}`)})
        on conflict (key) do update set until = excluded.until where l.until <= now() returning key
      ) insert into caw_comments (email, name, comment, place, timezone, device, language, source)
      select ${email}, ${name}, ${comment}, ${from.place}, ${from.timezone}, ${from.device}, ${from.language}, ${from.source}
      where (select count(*) from slots) = 2 returning id`;
    if (added.length) await sql`delete from caw_limits where until <= now()`;
    return added.length ? reply(200) : reply(429, 'One comment an hour. Please come back a little later.');
  } catch (error) {
    console.error('comment insert failed', error);
    return reply(500, 'We could not save your comment. Please try again.');
  }
}

const ROUTES = { '/api/early-access': join, '/api/comments': comments, '/api/visit': visit };

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    const handler = ROUTES[pathname] ?? (pathname.startsWith('/admin/') ? admin : null);
    if (!handler) return env.ASSETS.fetch(request);
    const sql = env.sql ?? connect(env);
    try {
      return await handler(request, env, sql);
    } finally {
      if (!env.sql) ctx.waitUntil(sql.end({ timeout: 5 }));
    }
  },
};
