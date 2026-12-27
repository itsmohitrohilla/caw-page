import { createFilm } from './film.js';
import { createScore, playCaw } from './sound.js';

const $ = (selector) => document.querySelector(selector);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

// ---- The live crow.
let crow;
let pointer = { x: innerWidth * 0.75, y: innerHeight * 0.3 };

if (!calm) document.documentElement.classList.add('live', 'filming', 'locked');

// ---- The film before the page. Whoever wants less motion starts on the page.
const hero = $('.hero');
const score = createScore();
const film = calm ? null : createFilm($('.film'), $('#main'), score.at);
$('.film__sound').addEventListener('click', (event) => {
  const on = score.toggle();
  event.currentTarget.setAttribute('aria-pressed', on);
  event.currentTarget.textContent = on ? 'Turn sound off' : 'Turn sound on';
});
function skip() {
  film?.skip();
  document.documentElement.classList.remove('filming');
  scrollTo({ top: $('#main').offsetTop, behavior: 'instant' });
  $('.brand').focus({ preventScroll: true });
}
for (const link of document.querySelectorAll('.film__skip, .skip')) link.addEventListener('click', (event) => { event.preventDefault(); skip(); });
// A link to a part of the page goes there, without the film.
if (film && location.hash) { film.skip(); document.documentElement.classList.remove('filming', 'locked'); $(`[id="${CSS.escape(location.hash.slice(1))}"]`)?.scrollIntoView({ behavior: 'instant' }); }

function caw() {
  playCaw();
  crow?.caw();
}

let last = 0;
let ready = false;
let open = calm;
let landed = false;
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  const covered = !film || film.frame(dt);
  document.documentElement.classList.toggle('filming', !covered);
  // The crow bursts in when the film is over, not behind it.
  const top = hero.getBoundingClientRect().top;
  if (!open && ready && covered) {
    open = true;
    document.documentElement.classList.add('open');
    // The rest of the page follows once the crow has said its line and the hand has rested for a moment (or after six
    // seconds), so a scroll left over from the film cannot fly past it.
    const since = now;
    let moved = now;
    const move = () => { moved = performance.now(); };
    addEventListener('wheel', move, { passive: true });
    addEventListener('touchmove', move, { passive: true });
    const wait = setInterval(() => {
      const t = performance.now();
      if (t - since < 2600 || (t - moved < 250 && t - since < 6000)) return;
      clearInterval(wait);
      removeEventListener('wheel', move);
      removeEventListener('touchmove', move);
      document.documentElement.classList.remove('locked');
    }, 100);
  }
  if (open && crow && !landed) { landed = true; crow.speak(); }
  // Whoever writes their email has the crow's full attention.
  const field = document.activeElement?.matches('.join input') && document.activeElement.getBoundingClientRect();
  // The page's yellow melts into white between the hero and what comes after it.
  if (!calm) document.body.style.backgroundColor = `color-mix(in srgb, #fff ${100 * Math.min(1, Math.max(0, -top / innerHeight - 0.35) * 2)}%, #ffd628)`;
  ride(dt);
  crow?.frame(dt, field ? { x: field.left + field.width / 2, y: field.top + 30 } : pointer);
  requestAnimationFrame(frame);
}

addEventListener('pointermove', (event) => { pointer = { x: event.clientX, y: event.clientY, mouse: event.pointerType === 'mouse' }; }, { passive: true });

const poke = $('.poke');
poke.addEventListener('click', caw);
// Space works here as it does in the app: the crow calls for as long as it is held.
addEventListener('keydown', (event) => {
  if (event.target !== document.body || Math.abs(hero.getBoundingClientRect().top) > innerHeight * 0.1 || event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.code !== 'Space') { if (!event.repeat) crow?.type(event.key); return; }
  event.preventDefault();
  if (!event.repeat) { caw(); crow?.hold(true); }
});
addEventListener('keyup', (event) => { if (event.code === 'Space') crow?.hold(false); });
addEventListener('blur', () => crow?.hold(false));

requestAnimationFrame(frame);
const bird = import('./stage.js').then(({ createStage }) => createStage($('canvas.crow'), poke, calm)).then((stage) => {
  crow = stage;
  document.documentElement.classList.add('crowed');
}, (error) => console.warn('The 3D crow could not start, keeping the flat one.', error));

// The curtain goes up with the first picture. The crow bursts in once it is loaded, and never keeps anyone longer than five seconds.
const wait = (ms) => new Promise((done) => { setTimeout(done, ms); });
Promise.race([Promise.all([film?.first ?? bird, document.fonts.ready]), wait(5000)]).then(() => document.documentElement.classList.add('ready'));
Promise.race([Promise.all([bird, document.fonts.ready]), wait(5000)]).then(() => { ready = true; });

// ---- Counts the visit for the admin page: once when it opens, then the time spent and how far they got, whenever the page is left.
const source = [document.referrer, location.search].filter(Boolean).join(' ');
const visit = crypto.randomUUID();
let spent = 0;
let since = null;
let depth = 1;
function report() {
  const body = new FormData();
  for (const [name, value] of Object.entries({ id: visit, seconds: Math.round(spent / 1000), depth, source })) body.set(name, value);
  navigator.sendBeacon('/api/visit', body);
}
function look() {
  if (!document.hidden) { if (since === null && !spent) report(); since ??= performance.now(); return; }
  if (since === null) return;
  spent += performance.now() - since;
  since = null;
  report();
}
document.addEventListener('visibilitychange', look);
look();
const parts = ['.hero', '.more', '.paper', '.wall', '.foot'].map($);
const reached = new IntersectionObserver((seen) => {
  for (const { isIntersecting, target } of seen) if (isIntersecting) depth = Math.max(depth, parts.indexOf(target) + 1);
}, { rootMargin: '-50% 0px' });
for (const el of parts) reached.observe(el);

/** Sends a form and gives back the answer, or throws words a person can read. */
async function send(form, body) {
  let response;
  body.set('source', source);
  try { response = await fetch(form.action, { method: 'POST', body }); } catch { throw new Error('No connection. Check your internet and try again.'); }
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(answer.error ?? 'Something went wrong. Please try again.');
  return answer;
}

// ---- Early access.
for (const form of document.querySelectorAll('.join')) {
  const { email } = form.elements;
  const button = form.querySelector('button');
  const note = form.querySelector('.join-note');
  const label = button.textContent;
  const say = (text, kind) => {
    note.textContent = text;
    note.className = `join-note ${kind}`;
    email.setAttribute('aria-invalid', kind === 'bad');
  };
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!email.checkValidity()) {
      say('That email looks off. Try it like you@example.com.', 'bad');
      email.focus();
      return;
    }
    const body = new FormData(form);
    button.disabled = email.disabled = true;
    button.textContent = 'Reserving';
    say('Reserving your copy.', '');
    try {
      await send(form, body);
      button.textContent = 'Reserved';
      say('Reserved. We email you when Caw is ready.', 'good');
      caw();
      await wait(calm ? 0 : 900); // the crow's caw is seen first
      words.elements.email.value = email.value;
      words.elements.email.parentNode.hidden = true;
      if (!posted) $('#talk-title').textContent = 'Your copy is reserved.';
      talk.showModal();
    } catch (error) {
      button.disabled = email.disabled = false;
      button.textContent = label;
      say(error.message, 'bad');
      email.focus();
    }
  });
}

// ---- The comment wall.
const lanes = $('.wall__lanes');
let tone = 0;
/** One crow for the wire. Without a comment it just sits there. */
const perch = (said) => {
  const item = document.createElement('li');
  item.className = !said ? 'bubble quiet' : said.comment.length > 70 ? 'bubble long' : 'bubble';
  item.dataset.tone = tone++ % 5;
  item.innerHTML = '<svg aria-hidden="true"><use href="/icons.svg#crow"/></svg>';
  if (!said) { item.setAttribute('aria-hidden', 'true'); return item; }
  const words = document.createElement('p');
  const who = document.createElement('strong');
  who.textContent = said.name;
  words.append(said.comment, who);
  item.prepend(words);
  return item;
};
const WIRES = 3;
let wires = [];
let near = false;
function build(comments) {
  tone = 0;
  if (calm) {
    const all = document.createElement('ul');
    all.className = 'still';
    all.append(...comments.map(perch));
    lanes.replaceChildren(all);
    return;
  }
  wires = Array.from({ length: WIRES }, (_, i) => {
    const el = document.createElement('ul');
    el.className = 'wire';
    const talking = comments.filter((_, n) => n % WIRES === i);
    // Quiet crows keep a wire with few comments full.
    const quiet = Math.ceil(Math.max(0, 9 - talking.length * 2) / (talking.length || 1));
    for (const said of talking.length ? talking : [null]) {
      if (said) el.append(perch(said));
      for (let q = 0; q < quiet; q++) el.append(perch());
    }
    const birds = [...el.children];
    el.insertAdjacentHTML('afterbegin', '<svg aria-hidden="true"><path/></svg>');
    return { el, birds, path: el.querySelector('path'), speed: 17 + i * 4, time: i * 2.1 };
  });
  lanes.replaceChildren(...wires.map(({ el }) => el));
  string();
}
/** Spreads the crows along each wire. A wire is longer than the screen, so a crow leaves before it comes round again. */
function string() {
  for (const wire of wires) {
    const boxes = wire.birds.map((bird) => [bird.offsetWidth, bird.offsetHeight]);
    wire.widest = Math.max(...boxes.map(([w]) => w));
    wire.high = Math.min(44, Math.max(16, innerWidth * 0.032));
    wire.waves = 0.7 + innerWidth / 1500;
    // The newest comment starts out in view.
    wire.shift ??= wire.widest + innerWidth * (0.12 + 0.2 * wires.indexOf(wire));
    const taken = boxes.reduce((sum, [w]) => sum + w, 0);
    wire.length = Math.max(taken + boxes.length * 30, innerWidth + wire.widest);
    const gap = (wire.length - taken) / boxes.length;
    let at = 0;
    wire.spots = boxes.map(([w, h]) => { const spot = { at, h }; at += w + gap; return spot; });
    wire.top = Math.max(...boxes.map(([, h]) => h));
    wire.el.style.height = `${wire.top + wire.high * 2 + 8}px`;
    wire.path.parentNode.style.top = `${wire.top + wire.high}px`;
  }
}
/** Sends waves along the wires, with the crows riding up and down on them. Pointing at them or a tap holds the crows, the wires keep swaying. */
function ride(dt) {
  if (!near) return;
  const held = lanes.matches(':hover, .paused');
  for (const wire of wires) {
    if (!held) wire.shift += wire.speed * dt;
    wire.time += dt;
    const turn = (x) => (x / innerWidth) * wire.waves * 2 * Math.PI + wire.time * 0.25;
    let line = '';
    for (let x = -24; x < innerWidth + 48; x += 24) line += `${line ? 'L' : 'M'}${x} ${(wire.high * Math.sin(turn(x))).toFixed(1)}`;
    wire.path.setAttribute('d', line);
    wire.birds.forEach((bird, i) => {
      const { at, h } = wire.spots[i];
      const x = ((at + wire.shift) % wire.length) - wire.widest;
      const at24 = turn(x + 24);
      bird.style.transform = `translate(${x}px, ${wire.top - h + wire.high * (1 + Math.sin(at24))}px) rotate(${4.5 * Math.cos(at24)}deg)`;
    });
  }
}
addEventListener('resize', string);
lanes.addEventListener('click', () => lanes.classList.toggle('paused'));
async function load(cache) {
  let comments = [];
  let total = 0;
  try {
    const response = await fetch('/api/comments', { cache });
    if (!response.ok) throw new Error(response.status);
    ({ total, comments } = await response.json());
  } catch (error) { console.warn('The comments did not load, only quiet crows today.', error); }
  build(comments);
  tally(total);
}
/** The counter over the wires: black tiles whose yellow digits roll up to how many people left a comment. */
function tally(total) {
  const title = $('#wall-title');
  if (!total) { title.className = 'hidden'; title.textContent = 'Comments'; return; }
  const number = total.toLocaleString('en');
  const tiles = document.createElement('span');
  const spoken = document.createElement('span');
  tiles.className = 'count__tiles';
  tiles.setAttribute('aria-hidden', 'true');
  spoken.className = 'hidden';
  spoken.textContent = number;
  tiles.append(...[...number].map((digit, i) => {
    if (digit === ',') return digit;
    const tile = document.createElement('b');
    const strip = document.createElement('span');
    strip.textContent = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].join('\n');
    strip.style.setProperty('--digit', digit);
    strip.style.transitionDelay = `${i * 0.12}s`;
    tile.append(strip);
    return tile;
  }));
  title.classList.replace('hidden', 'count') || title.classList.add('count');
  title.replaceChildren(spoken, tiles, total === 1 ? ' person said Caw' : ' people said Caw');
  // Watching it afresh rolls the digits even when it is already on screen.
  counter.unobserve(title);
  counter.observe(title);
}
const counter = new IntersectionObserver(([title]) => {
  if (title.isIntersecting && title.target.matches('.count')) title.target.classList.add('seen');
});
// They load just before the wall comes into view, and rest while it is out of sight.
new IntersectionObserver(([wall]) => {
  if (wall.isIntersecting && !lanes.firstChild) load('default');
  near = wall.isIntersecting;
}, { rootMargin: '60% 0px' }).observe($('.wall'));

// ---- The comment form, which opens once a copy is reserved.
const talk = $('.talk');
const words = $('.say');
const leave = talk.querySelector('.talk__close');
let posted = false;
$('.add').addEventListener('click', () => talk.showModal());
leave.addEventListener('click', () => {
  talk.close();
  if (posted) $('.wall').scrollIntoView();
});
words.addEventListener('submit', async (event) => {
  event.preventDefault();
  const { email, name, comment } = words.elements;
  const fields = [email, name, comment];
  const button = words.querySelector('button');
  const note = words.querySelector('.join-note');
  const say = (text, kind) => { note.textContent = text; note.className = `join-note ${kind}`; };
  const wrong = fields.find((field) => !field.value.trim() || !field.checkValidity());
  for (const field of fields) field.setAttribute('aria-invalid', field === wrong);
  if (wrong) {
    say({ email: 'That email looks off. Try it like you@example.com.', name: 'Add your name.', comment: 'Write your comment first.' }[wrong.name], 'bad');
    wrong.focus();
    return;
  }
  const body = new FormData(words);
  for (const el of [...fields, button]) el.disabled = true;
  button.textContent = 'Posting';
  say('Posting your comment.', '');
  try {
    await send(words, body);
    const mine = words.querySelector('.say__mine');
    mine.append(perch({ name: name.value.trim(), comment: comment.value.trim() }));
    mine.lastChild.dataset.tone = 4; // black: a yellow one would vanish on the yellow dialog
    mine.hidden = false;
    words.querySelector('.say__box').hidden = words.querySelector('.talk__ask').hidden = true;
    $('#talk-title').textContent = 'Thank you.';
    say('Your comment is on the wall.', 'good');
    posted = true;
    leave.textContent = 'See it on the wall';
    leave.focus();
    load('reload');
    caw();
  } catch (error) {
    for (const el of [...fields, button]) el.disabled = false;
    button.textContent = 'Post comment';
    say(error.message, 'bad');
    button.focus();
  }
});

// ---- "Click me": now and then the email field or the plus button gives a small pop, until it has been used once.
if (!calm) {
  const pops = new Set([$('.hero .row'), $('.add')]);
  for (const el of pops) for (const used of ['focusin', 'click']) el.addEventListener(used, () => pops.delete(el));
  const again = () => setTimeout(() => {
    const el = [...pops].find((one) => {
      const { top, bottom, height } = one.getBoundingClientRect();
      return height && top > 0 && bottom < innerHeight && !one.matches(':hover');
    });
    if (el && open && !document.hidden && !talk.open) {
      el.classList.add('pop');
      el.animate({ transform: ['none', 'scale(1.07) rotate(-1.2deg)', 'scale(.97) rotate(1deg)', 'scale(1.03) rotate(-.4deg)', 'none'] }, { duration: 620, easing: 'ease-out' });
      setTimeout(() => el.classList.remove('pop'), 1600);
    }
    if (pops.size) again();
  }, 2500 + Math.random() * 4000);
  again();
}
