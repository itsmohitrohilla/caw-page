// The private list of early access emails at /admin/<ADMIN_KEY>. Any other address looks like a page that does not exist.
const WEEK = 7 * 24 * 60 * 60;
const text = new TextEncoder();
const hex = (buffer) => [...new Uint8Array(buffer)].map((byte) => byte.toString(16).padStart(2, '0')).join('');

async function sign(env, message) {
  const secret = text.encode(`${env.ADMIN_KEY}:${env.ADMIN_USER}:${env.ADMIN_PASSWORD}`);
  const key = await crypto.subtle.importKey('raw', secret, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return hex(await crypto.subtle.sign('HMAC', key, text.encode(message)));
}
// Comparing signatures instead of the values gives nothing away through timing.
const same = async (env, a, b) => (await sign(env, String(a))) === (await sign(env, String(b)));

const escape = (value) => String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

const HEADERS = {
  'Cache-Control': 'no-store',
  'Referrer-Policy': 'no-referrer',
  'X-Robots-Tag': 'noindex, nofollow',
  'X-Frame-Options': 'DENY',
  'X-Content-Type-Options': 'nosniff',
};

function page(body, { status = 200, script = '' } = {}) {
  const nonce = crypto.randomUUID();
  const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Caw early access</title><link rel="icon" href="/logo.svg"><link rel="stylesheet" href="/admin.css"></head>
<body>${body}${script && `<script nonce="${nonce}">${script}</script>`}</body></html>`;
  return new Response(html, {
    status,
    headers: {
      ...HEADERS,
      'Content-Type': 'text/html; charset=utf-8',
      'Content-Security-Policy': `default-src 'none'; img-src 'self'; style-src 'self'; font-src 'self'; script-src 'nonce-${nonce}'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'`,
    },
  });
}

const signIn = (error, status) => page(`<main class="door">
  <img src="/logo.svg" alt="" width="72" height="72">
  <h1>Who goes there?</h1>
  <form method="post">
    <label>Username<input name="user" autocomplete="username" autocapitalize="none" required autofocus></label>
    <label>Password<input name="password" type="password" autocomplete="current-password" required></label>
    <p role="alert">${error}</p>
    <button>Sign in</button>
  </form>
</main>`, { status });

const list = (rows) => page(`<header>
  <img src="/caw.svg" alt="Caw" width="126" height="44">
  <form method="post"><button class="quiet" name="leave" value="1">Sign out</button></form>
</header>
<main>
  <h1>Early access</h1>
  <dl>
    <div><dt>Everyone</dt><dd>${rows.length}</dd></div>
    <div><dt>Last 7 days</dt><dd data-days="7"></dd></div>
    <div><dt>Today</dt><dd data-days="1"></dd></div>
  </dl>
  ${rows.length ? `<div class="tools">
    <label class="find"><span>Search</span><input type="search" placeholder="Search emails and codes" autocomplete="off"></label>
    <button type="button" class="copy">Copy emails</button>
    <a href="?csv" download="caw-early-access.csv">Download CSV</a>
  </div>
  <table>
    <thead><tr><th>Email</th><th>Code</th><th>Joined</th></tr></thead>
    <tbody>${rows.map(({ email, code, created_at }) => {
      const when = new Date(created_at).toISOString();
      return `<tr><td>${escape(email)}</td><td>${escape(code)}</td><td><time datetime="${when}">${when.slice(0, 10)}</time></td></tr>`;
    }).join('')}</tbody>
  </table>
  <p class="none" hidden>No email matches that.</p>` : '<p class="none">Nobody yet. The first email will show up here.</p>'}
</main>`, { script: `
const rows = [...document.querySelectorAll('tbody tr')];
const midnight = new Date().setHours(0, 0, 0, 0);
const times = rows.map((row) => new Date(row.querySelector('time').dateTime));
for (const el of document.querySelectorAll('[data-days]')) {
  const from = new Date(midnight); from.setDate(from.getDate() - el.dataset.days + 1);
  el.textContent = times.filter((time) => time >= from).length;
}
rows.forEach((row, i) => { row.querySelector('time').textContent = times[i].toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }); });
const search = document.querySelector('[type=search]');
const copy = document.querySelector('.copy');
search?.addEventListener('input', () => {
  const wanted = search.value.trim().toLowerCase();
  for (const row of rows) row.hidden = !(row.cells[0].textContent + ' ' + row.cells[1].textContent.toLowerCase()).includes(wanted);
  document.querySelector('.none').hidden = rows.some((row) => !row.hidden);
});
copy?.addEventListener('click', async () => {
  const shown = rows.filter((row) => !row.hidden).map((row) => row.cells[0].textContent);
  try { await navigator.clipboard.writeText(shown.join('\\n')); copy.textContent = 'Copied ' + shown.length; } catch { copy.textContent = 'Copy failed'; }
  setTimeout(() => { copy.textContent = 'Copy emails'; }, 1800);
});` });

// A cell that starts with = + - or @ would run as a formula in Excel.
const cell = (value) => `"${String(value).replace(/^[=+\-@]/, "'$&").replaceAll('"', '""')}"`;

export async function admin(request, env, sql) {
  const { pathname, search } = new URL(request.url);
  const { ADMIN_KEY, ADMIN_USER, ADMIN_PASSWORD } = env;
  if (!ADMIN_KEY || !ADMIN_USER || !ADMIN_PASSWORD || !(await same(env, pathname, `/admin/${ADMIN_KEY}`))) {
    return new Response('Not found', { status: 404 });
  }
  const cookie = (value, age) => new Response(null, {
    status: 303,
    headers: { ...HEADERS, Location: pathname, 'Set-Cookie': `caw_admin=${value}; Path=/admin; Max-Age=${age}; HttpOnly; Secure; SameSite=Strict` },
  });

  if (request.method === 'POST') {
    const form = await request.formData().catch(() => new FormData());
    if (form.get('leave')) return cookie('', 0);
    const { success } = await env.LIMIT.limit({ key: `admin ${request.headers.get('cf-connecting-ip') ?? 'local'}` });
    if (!success) return signIn('Too many tries. Wait a minute, then try again.', 429);
    const known = await same(env, form.get('user'), ADMIN_USER);
    if (!(await same(env, form.get('password'), ADMIN_PASSWORD)) || !known) return signIn('That username or password is not right.', 401);
    const until = Math.floor(Date.now() / 1000) + WEEK;
    return cookie(`${until}.${await sign(env, `pass ${until}`)}`, WEEK);
  }

  const [until, signature] = (request.headers.get('cookie')?.match(/(?:^|; )caw_admin=([^;]+)/)?.[1] ?? '').split('.');
  if (!(until > Date.now() / 1000) || !(await same(env, signature, await sign(env, `pass ${until}`)))) return signIn('', 200);

  let rows;
  try {
    rows = await sql`select email, code, created_at from caw_early_access order by created_at desc`;
  } catch (error) {
    console.error('admin list failed', error);
    return page('<main class="door"><h1>The list did not load.</h1><p>The database did not answer. Reload to try again.</p></main>', { status: 500 });
  }
  if (search === '?csv') {
    const lines = rows.map(({ email, code, created_at }) => `${cell(email)},${cell(code)},${cell(new Date(created_at).toISOString())}`);
    return new Response(['email,code,joined', ...lines, ''].join('\r\n'), {
      headers: { ...HEADERS, 'Content-Type': 'text/csv; charset=utf-8', 'Content-Disposition': 'attachment; filename="caw-early-access.csv"' },
    });
  }
  return list(rows);
}
