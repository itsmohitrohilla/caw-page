// Runs src/worker.js on Vercel. vercel.json sends /api/* and /admin/* here; Vercel serves public/ itself.
import worker, { connect, scramble } from '../src/worker.js';

export default {
  async fetch(request) {
    const { env } = process;
    const headers = new Headers(request.headers);
    // Vercel sets these itself, so a visitor cannot pretend to be someone else.
    headers.set('cf-connecting-ip', headers.get('x-real-ip') ?? 'local');
    const here = new Request(request, { headers });
    const geo = (name) => decodeURIComponent(headers.get(`x-vercel-ip-${name}`) ?? '');
    here.cf = { city: geo('city'), region: geo('country-region'), country: geo('country'), timezone: geo('timezone') || undefined };

    const sql = connect(env);
    const perMinute = (name, most) => ({
      async limit({ key }) {
        const free = await sql`insert into caw_limits as l (key, until) values (${scramble(env, `${name} ${key}`)}, now() + interval '1 minute')
          on conflict (key) do update set hits = case when l.until <= now() then 1 else l.hits + 1 end, until = case when l.until <= now() then excluded.until else l.until end
          where l.until <= now() or l.hits < ${most}::int returning 1`;
        return { success: free.length > 0 };
      },
    });
    try {
      return await worker.fetch(here, { ...env, sql, LIMIT: perMinute('minute', 5), VISITS: perMinute('visits', 60), ASSETS: { fetch: () => new Response('Not found', { status: 404 }) } });
    } catch (error) {
      console.error('request failed', error);
      return Response.json({ error: 'That did not work. Please try again.' }, { status: 500 });
    } finally {
      await sql.end({ timeout: 5 });
    }
  },
};
