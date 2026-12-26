// The private lists of early access emails, comments and visits at /admin/<ADMIN_KEY>. Any other address looks like a page that does not exist.
import { cameFrom, part, readVisits, UNITS, visitsPage } from './visits.js';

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

export const escape = (value) => String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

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

const iso = (value) => new Date(value).toISOString();
export const stamp = (value) => {
  const when = iso(value);
  return `<time datetime="${when}">${when.slice(0, 10)}</time>`;
};

/** "Chrome on Mac" from the long line a browser sends. The CSV keeps the long line. */
export const device = (agent) => {
  if (!agent) return '';
  const find = (names) => names.find(([, sign]) => agent.includes(sign))?.[0] ?? 'Other';
  const browser = find([['Edge', 'Edg'], ['Opera', 'OPR'], ['Samsung Internet', 'SamsungBrowser'], ['Firefox', 'Firefox'], ['Firefox', 'FxiOS'], ['Chrome', 'CriOS'], ['Chrome', 'Chrome'], ['Safari', 'Safari']]);
  const system = find([['iPhone', 'iPhone'], ['iPad', 'iPad'], ['Android', 'Android'], ['Mac', 'Macintosh'], ['Windows', 'Windows'], ['Linux', 'Linux']]);
  return `${browser} on ${system}`;
};
const ABOUT = ['Place', 'Device', 'Language', 'Came from'];
const aboutCells = (item) => [
  [item.place, item.timezone], [device(item.device)], [item.language?.split(',')[0]], [item.source],
].map((lines, i) => `<td class="find-me about"><span class="only-small">${ABOUT[i]}: </span>${lines.filter(Boolean).map(escape).join('<br>') || 'Not known'}</td>`).join('');
const ABOUT_CSV = ['place', 'time zone', 'device', 'language', 'came from'];
const aboutLine = (item) => [item.place, item.timezone, item.device, item.language, item.source].map((value) => value ?? '');

/** The frame every signed-in page shares. */
export const shell = (view, body, script) => page(`<header>
  <img src="/caw.svg" alt="Caw" width="126" height="44">
  <nav aria-label="Lists">
    <a href="?"${view ? '' : ' aria-current="page"'}>Early access</a>
    <a href="?comments"${view === 'comments' ? ' aria-current="page"' : ''}>Comments</a>
    <a href="?visits"${view === 'visits' ? ' aria-current="page"' : ''}>Visits</a>
  </nav>
  <form method="post"><button class="quiet" name="leave" value="1">Sign out</button></form>
</header>
<main>
  ${body}
</main>`, { script });

/** One of the two lists: its rows, with totals, search, Copy emails and a CSV of everything. */
const list = ({ title, view, rows, head, row, search, empty }) => shell(view, `<h1>${title}</h1>
  <dl>
    <div><dt>All</dt><dd>${rows.length}</dd></div>
    <div><dt>Last 7 days</dt><dd data-days="7"></dd></div>
    <div><dt>Today</dt><dd data-days="1"></dd></div>
  </dl>
  ${rows.length ? `<div class="tools">
    <label class="find"><span>Search</span><input type="search" placeholder="${search}" autocomplete="off"></label>
    <button type="button" class="copy">Copy emails</button>
    <a href="?${view ? 'comments&amp;' : ''}csv" download>Download CSV</a>
  </div>
  <table class="${view}">
    <thead><tr>${head.map((name) => `<th>${name}</th>`).join('')}</tr></thead>
    <tbody>${rows.map((item) => `<tr>${row(item)}</tr>`).join('')}</tbody>
  </table>
  <p class="none" hidden>Nothing matches that.</p>` : `<p class="none">${empty}</p>`}`, `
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
  for (const row of rows) row.hidden = ![...row.querySelectorAll('.find-me')].some((cell) => cell.textContent.toLowerCase().includes(wanted));
  document.querySelector('.none').hidden = rows.some((row) => !row.hidden);
});
copy?.addEventListener('click', async () => {
  const shown = new Set(rows.filter((row) => !row.hidden).map((row) => row.querySelector('.email').textContent));
  try { await navigator.clipboard.writeText([...shown].join('\\n')); copy.textContent = 'Copied ' + shown.size; } catch { copy.textContent = 'Copy failed'; }
  setTimeout(() => { copy.textContent = 'Copy emails'; }, 1800);
});`);

const peopleList = (rows) => list({
  title: 'Early access', view: '', rows,
  head: ['Email', 'Code', 'Joined', ...ABOUT],
  row: (item) => `<td class="find-me email">${escape(item.email)}</td><td class="find-me">${escape(item.code)}</td><td>${stamp(item.created_at)}</td>${aboutCells(item)}`,
  search: 'Search anything',
  empty: 'Nobody yet. The first email will show up here.',
});

const commentList = (rows) => list({
  title: 'Comments', view: 'comments', rows,
  head: ['Name', 'Comment', 'Email', 'Early access', 'Sent', ...ABOUT, 'On the wall'],
  row: ({ id, name, email, comment, shown, reserved, created_at, ...item }) => `<td class="find-me">${escape(name)}</td>
    <td class="find-me">${escape(comment)}</td><td class="find-me email">${escape(email)}</td>
    <td><span class="only-small">Early access: </span>${reserved ? 'Reserved' : 'Not yet'}</td><td>${stamp(created_at)}</td>${aboutCells(item)}
    <td><form method="post" action="?comments"><input type="hidden" name="id" value="${escape(id)}">
      <button name="show" value="${shown ? 0 : 1}"${shown ? ' class="quiet"' : ''} aria-label="${shown ? 'Hide' : 'Show'} the comment from ${escape(name)}">${shown ? 'Hide' : 'Show'}</button></form></td>`,
  search: 'Search anything',
  empty: 'No comments yet. They go straight onto the wall, and you can hide any of them here.',
});

// A cell that starts with = + - or @ would run as a formula in Excel.
const cell = (value) => `"${String(value).replace(/^[=+\-@]/, "'$&").replaceAll('"', '""')}"`;

const csv = (name, head, lines) => new Response([head.join(','), ...lines.map((line) => line.map(cell).join(',')), ''].join('\r\n'), {
  headers: { ...HEADERS, 'Content-Type': 'text/csv; charset=utf-8', 'Content-Disposition': `attachment; filename="${name}.csv"` },
});
const failed = (error) => {
  console.error('admin failed', error);
  return page('<main class="door"><h1>That did not work.</h1><p>The database did not answer. Reload to try again.</p></main>', { status: 500 });
};

export async function admin(request, env, sql) {
  const { pathname, searchParams } = new URL(request.url);
  const { ADMIN_KEY, ADMIN_USER, ADMIN_PASSWORD } = env;
  if (!ADMIN_KEY || !ADMIN_USER || !ADMIN_PASSWORD || !(await same(env, pathname, `/admin/${ADMIN_KEY}`))) {
    return new Response('Not found', { status: 404 });
  }
  const cookie = (value, age) => new Response(null, {
    status: 303,
    headers: { ...HEADERS, Location: pathname, 'Set-Cookie': `caw_admin=${value}; Path=/admin; Max-Age=${age}; HttpOnly; Secure; SameSite=Strict` },
  });

  const [until, signature] = (request.headers.get('cookie')?.match(/(?:^|; )caw_admin=([^;]+)/)?.[1] ?? '').split('.');
  const signedIn = until > Date.now() / 1000 && await same(env, signature, await sign(env, `pass ${until}`));

  if (request.method === 'POST') {
    const form = await request.formData().catch(() => new FormData());
    if (form.get('leave')) return cookie('', 0);
    if (form.has('show')) {
      if (!signedIn) return signIn('Sign in again to do that.', 401);
      const id = String(form.get('id'));
      if (!/^[0-9a-f-]{36}$/.test(id)) return new Response('Bad request', { status: 400, headers: HEADERS });
      try {
        await sql`update caw_comments set shown = ${form.get('show') === '1'} where id = ${id}`;
      } catch (error) { return failed(error); }
      return new Response(null, { status: 303, headers: { ...HEADERS, Location: `${pathname}?comments` } });
    }
    const { success } = await env.LIMIT.limit({ key: `admin ${request.headers.get('cf-connecting-ip') ?? 'local'}` });
    if (!success) return signIn('Too many tries. Wait a minute, then try again.', 429);
    const known = await same(env, form.get('user'), ADMIN_USER);
    if (!(await same(env, form.get('password'), ADMIN_PASSWORD)) || !known) return signIn('That username or password is not right.', 401);
    const end = Math.floor(Date.now() / 1000) + WEEK;
    return cookie(`${end}.${await sign(env, `pass ${end}`)}`, WEEK);
  }

  if (!signedIn) return signIn('', 200);

  if (searchParams.has('visits')) {
    try {
      if (searchParams.has('csv')) {
        const all = await sql`select visitor, created_at, seconds, depth, place, timezone, device, language, source from caw_visits order by created_at desc`;
        return csv('caw-visits', ['when', 'visitor', 'seconds on page', 'got to', 'came from site', ...ABOUT_CSV], all.map((visit) => [iso(visit.created_at), visit.visitor.slice(0, 12), visit.seconds, part(visit.depth), cameFrom(visit.source), ...aboutLine(visit)]));
      }
      const wanted = searchParams.get('visits');
      const unit = Object.hasOwn(UNITS, wanted) ? wanted : 'day';
      const zone = request.cf?.timezone ?? 'UTC';
      return visitsPage(await readVisits(sql, unit, zone), unit, zone);
    } catch (error) { return failed(error); }
  }

  let people, comments;
  try {
    [people, comments] = await Promise.all([
      sql`select email, code, created_at, place, timezone, device, language, source from caw_early_access order by created_at desc`,
      sql`select c.id, c.name, c.email, c.comment, c.shown, c.created_at, c.place, c.timezone, c.device, c.language, c.source, e.email is not null as reserved
        from caw_comments c left join caw_early_access e on e.email = c.email order by c.created_at desc`,
    ]);
  } catch (error) { return failed(error); }

  if (searchParams.has('comments')) {
    if (!searchParams.has('csv')) return commentList(comments);
    return csv('caw-comments', ['name', 'email', 'comment', 'sent', 'on the wall', 'early access', ...ABOUT_CSV], comments.map((item) => [
      item.name, item.email, item.comment, iso(item.created_at), item.shown ? 'yes' : 'no', item.reserved ? 'yes' : 'no', ...aboutLine(item)]));
  }
  if (searchParams.has('csv')) return csv('caw-early-access', ['email', 'code', 'joined', ...ABOUT_CSV], people.map((item) => [item.email, item.code, iso(item.created_at), ...aboutLine(item)]));
  return peopleList(people);
}
