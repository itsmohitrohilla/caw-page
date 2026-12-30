// The Visits page of the admin: how many people look at the page, for how long, and where they come from.
import { device, escape, shell, stamp } from './admin.js';

export const UNITS = { day: 30, week: 12, month: 12 };
const PARTS = ['The headline', 'The features', 'Your voice stays home', 'The comments', 'The very end'];
export const part = (depth) => PARTS[depth - 1];

export const spent = (seconds) => (seconds == null ? 'Not known' : seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`);

/** "google.com" from the address and the link tags a visitor came with. */
export function cameFrom(source) {
  if (!source) return 'Typed it in, or not known';
  const [first] = source.split(' ');
  const tag = new URLSearchParams(source.slice(source.indexOf('?'))).get('utm_source');
  const host = URL.canParse(first) ? new URL(first).hostname.replace(/^www\./, '') : '';
  return tag || host || 'Typed it in, or not known';
}

const count = (rows, name) => rows.reduce((sums, row) => sums.set(name(row), (sums.get(name(row)) ?? 0) + 1), new Map());
const numbers = (visits) => {
  const times = visits.map((visit) => visit.seconds).filter(Boolean);
  const people = count(visits, (visit) => visit.visitor);
  return {
    views: visits.length, visitors: people.size, again: [...people.values()].filter((times) => times > 1).length,
    seconds: times.length ? Math.round(times.reduce((sum, time) => sum + time, 0) / times.length) : null,
  };
};

/** Everything the page shows. Days, weeks and months follow the clock of whoever is looking. */
export async function readVisits(store, unit, zone, now = new Date()) {
  // shortcut: counts straight from the visits; keep daily totals in a table past a few hundred thousand.
  const [visits, people, comments] = await Promise.all([store.visits(), store.people(), store.comments()]);
  const clock = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' });
  const back = (day, days) => { const date = new Date(`${day}T00:00Z`); date.setUTCDate(date.getUTCDate() - days); return date.toISOString().slice(0, 10); };
  const start = (day) => (unit === 'day' ? day : unit === 'month' ? `${day.slice(0, 7)}-01` : back(day, (new Date(`${day}T00:00Z`).getUTCDay() + 6) % 7)); // weeks begin on Monday
  const today = clock.format(now);
  for (const row of [...visits, ...people, ...comments]) row.day = clock.format(new Date(row.created_at));

  const totals = [1, 7, 30, 99999].map((days) => {
    const since = (rows) => rows.filter((row) => row.day >= back(today, days - 1));
    return { days, ...numbers(since(visits)), reserved: since(people).length, comments: since(comments).length };
  });
  const starts = [start(today)];
  while (starts.length < UNITS[unit]) starts.unshift(start(back(starts[0], 1)));
  const periods = starts.map((at) => {
    const during = (rows) => rows.filter((row) => start(row.day) === at);
    return { at, ...numbers(during(visits)), reserved: during(people).length, comments: during(comments).length };
  });
  const recent = visits.filter((visit) => visit.day >= starts[0]);
  const groups = Object.entries({ place: (v) => v.place, source: (v) => v.source, device: (v) => v.device, language: (v) => v.language?.split(',')[0], depth: (v) => v.depth })
    .flatMap(([kind, name]) => [...count(recent, name)].map(([value, views]) => ({ kind, name: value, views })));
  return [totals, periods, groups, visits.slice(0, 200)];
}

/** One small column chart. The table under the charts holds the same numbers. */
function chart(title, periods, value, show) {
  const top = Math.max(1, ...periods.map((period) => value(period) ?? 0));
  return `<figure><figcaption>${title}</figcaption>
    <div class="chart" aria-hidden="true"><span class="top">${show(top)}</span>
      <ol>${periods.map((period) => `<li><i data-size="${(value(period) ?? 0) / top}"></i><b>${show(value(period))}<small data-at="${period.at}"></small></b></li>`).join('')}</ol>
      <p><span data-at="${periods[0].at}"></span><span data-at="${periods.at(-1).at}"></span></p>
    </div></figure>`;
}

/** The most common values of one thing, as bars. */
function common(title, rows, name, order) {
  const sums = new Map();
  for (const row of rows) sums.set(name(row.name), (sums.get(name(row.name)) ?? 0) + row.views);
  const best = [...sums].sort(order ?? ((a, b) => b[1] - a[1])).slice(0, 8);
  const top = Math.max(1, ...best.map(([, views]) => views));
  return `<section><h2>${title}</h2><ul class="bars">${best.map(([label, views]) => `<li><span>${escape(label)}</span><b>${views.toLocaleString('en')}</b><i data-size="${views / top}"></i></li>`).join('') || '<li>Nothing yet</li>'}</ul></section>`;
}

export function visitsPage([totals, periods, groups, latest], unit, zone) {
  const number = (value) => (value ?? 0).toLocaleString('en');
  const line = (name, field, show = number) => `<tr><th scope="row">${name}</th>${totals.map((total) => `<td>${show(total[field])}</td>`).join('')}</tr>`;
  const about = (kind) => groups.filter((group) => group.kind === kind);
  const known = (name) => name || 'Not known';
  return shell('visits', `<h1>Visits</h1>
  <table class="figures">
    <thead><tr><td></td><th scope="col">Today</th><th scope="col">7 days</th><th scope="col">30 days</th><th scope="col">All time</th></tr></thead>
    <tbody>${line('Views', 'views')}${line('Visitors', 'visitors')}${line('Came back', 'again')}${line('Average time', 'seconds', spent)}${line('Reserved', 'reserved')}${line('Comments', 'comments')}</tbody>
  </table>
  <nav class="units" aria-label="Group by">${Object.entries({ day: 'Daily', week: 'Weekly', month: 'Monthly' }).map(([key, label]) => `<a href="?visits=${key}"${key === unit ? ' aria-current="page"' : ''}>${label}</a>`).join('')}
    <p>The last ${UNITS[unit]} ${unit}s, ${escape(zone)} time</p></nav>
  <div class="charts">
    ${chart('Views', periods, (period) => period.views, number)}
    ${chart('Visitors', periods, (period) => period.visitors, number)}
    ${chart('Average time', periods, (period) => period.seconds, spent)}
  </div>
  <details><summary>Show the numbers</summary><table class="figures">
    <thead><tr><th scope="col">${unit === 'day' ? 'Day' : unit === 'week' ? 'Week from' : 'Month'}</th><th scope="col">Views</th><th scope="col">Visitors</th><th scope="col">Average time</th><th scope="col">Reserved</th><th scope="col">Comments</th></tr></thead>
    <tbody>${periods.toReversed().map((period) => `<tr><th scope="row" data-at="${period.at}"></th><td>${number(period.views)}</td><td>${number(period.visitors)}</td><td>${spent(period.seconds)}</td><td>${number(period.reserved)}</td><td>${number(period.comments)}</td></tr>`).join('')}</tbody>
  </table></details>
  <div class="most">
    ${common('Came from', about('source'), cameFrom)}
    ${common('Place', about('place'), known)}
    ${common('Device', about('device'), (agent) => device(agent) || 'Not known')}
    ${common('Language', about('language'), known)}
    ${common('How far they got', about('depth'), part, (a, b) => PARTS.indexOf(a[0]) - PARTS.indexOf(b[0]))}
  </div>
  <div class="tools"><h2>Latest visits</h2><a href="?visits&amp;csv" download>Download all as CSV</a></div>
  ${latest.length ? `<table class="latest">
    <thead><tr>${['When', 'Visitor', 'Time on page', 'Got to', 'Place', 'Device', 'Language', 'Came from'].map((name) => `<th>${name}</th>`).join('')}</tr></thead>
    <tbody>${latest.map((visit) => `<tr><td>${stamp(visit.created_at)}</td>${[
      ['Visitor', visit.visitor.slice(0, 6)], ['Time on page', visit.seconds ? spent(visit.seconds) : 'Not known'], ['Got to', part(visit.depth)],
      ['Place', known(visit.place)], ['Device', device(visit.device) || 'Not known'], ['Language', known(visit.language?.split(',')[0])], ['Came from', cameFrom(visit.source)],
    ].map(([label, value]) => `<td class="about"><span class="only-small">${label}: </span>${escape(value)}</td>`).join('')}</tr>`).join('')}</tbody>
  </table>` : '<p class="none">No visits yet. The first one will show up here.</p>'}`, `
for (const el of document.querySelectorAll('[data-size]')) el.style.setProperty('--size', el.dataset.size);
for (const el of document.querySelectorAll('[data-at]')) el.textContent = new Date(el.dataset.at + 'T12:00').toLocaleDateString([], ${unit === 'month' ? "{ month: 'short', year: 'numeric' }" : "{ day: 'numeric', month: 'short' }"});
for (const el of document.querySelectorAll('time')) el.textContent = new Date(el.dateTime).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });`);
}
