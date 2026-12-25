const reply = (status, error) => Response.json(error ? { error } : { ok: true }, { status });

export default {
  async fetch(request, env) {
    if (new URL(request.url).pathname !== '/api/early-access') return env.ASSETS.fetch(request);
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
      await env.DB.prepare('INSERT OR IGNORE INTO early_access (email) VALUES (?)').bind(email).run();
    } catch (error) {
      console.error('early access insert failed', error);
      return reply(500, 'We could not save your email. Please try again.');
    }
    return reply(200);
  },
};
