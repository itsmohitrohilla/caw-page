import Lenis from 'lenis';
import { createFilm } from './film.js';
import { createScore, playCaw } from './sound.js';

const $ = (selector) => document.querySelector(selector);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

// ---- The live crow.
let crow;
let pointer = { x: innerWidth * 0.75, y: innerHeight * 0.3 };

if (!calm) document.documentElement.classList.add('live', 'filming', 'locked');

// A mouse wheel moves the page in jumps. This glides between them; fingers keep the phone's own scrolling.
const glide = calm ? null : new Lenis({ lerp: 0.1, prevent: (el) => el.closest('dialog') });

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
  glide?.stop(); // or a glide still under way would pull back
  scrollTo({ top: $('#main').offsetTop, behavior: 'instant' });
  glide?.start();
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
  glide?.raf(now);
  const covered = !film || film.frame(dt);
  document.documentElement.classList.toggle('filming', !covered);
  // The crow bursts in when the film is over, not behind it.
  const top = hero.getBoundingClientRect().top;
  if (!open && ready && covered) {
    open = true;
    document.documentElement.classList.add('open');
    // The rest of the page follows once the crow has said its line, so a scroll left over from the film cannot fly past it.
    // Never longer, however much someone scrolls: the owner found the page stuck here.
    setTimeout(() => { document.documentElement.classList.remove('locked'); glide?.resize(); }, 1500);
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
async function send(url, body) {
  let response;
  body.set('source', source);
  try { response = await fetch(url, { method: 'POST', body }); } catch { throw new Error('No connection. Check your internet and try again.'); }
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(answer.error ?? 'Something went wrong. Please try again.');
  return answer;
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

// ---- The dialog. Early access: who you are and a comment, then $14, then the green thank you. The plus opens only the comment.
const talk = $('.talk');
const seat = $('.seat');
const words = $('.words');
const pay = $('.pay');
const done = $('.done');
const buy = pay.querySelector('button');
const leave = talk.querySelector('.talk__close');
let joined = null; // name, email and phone, once they are saved
let paid = false;
let posted = false;
function show(step, title, away = 'Not now') {
  for (const part of [seat, words, pay, done]) part.hidden = part !== step;
  talk.classList.toggle('paying', step === pay);
  talk.classList.toggle('paid', step === done);
  $('#talk-title').textContent = title;
  leave.textContent = away;
  if (!talk.open) talk.showModal();
  talk.scrollTop = 0;
  [...(step?.querySelectorAll('input:not(.trap, [type=hidden]), textarea') ?? [])].find((field) => field.offsetParent && !field.value)?.focus();
}
const showWords = () => show(words, posted ? 'Thank you.' : 'Leave a comment.', posted ? 'See it on the wall' : undefined);
const showPay = () => show(pay, 'Get Caw one month early.');
function early() {
  if (paid) show(done, 'Payment done.', 'Close');
  else if (joined) showPay();
  else show(seat, 'Get early access.');
}
for (const button of document.querySelectorAll('[data-early]')) button.addEventListener('click', early);
$('.join').addEventListener('submit', (event) => {
  event.preventDefault();
  if (!joined) seat.elements.email.value = event.target.elements.email.value.trim();
  early();
  caw();
});
$('.add').addEventListener('click', showWords);
leave.addEventListener('click', () => {
  const wall = leave.textContent === 'See it on the wall';
  talk.close();
  if (wall) $('.wall').scrollIntoView();
});

/** One form of the dialog: checks it, sends it, and says how it went. problem() gives back the field that is wrong and what to say. */
function handle(form, busy, problem, after, post = (body) => send(form.action, body)) {
  const button = form.querySelector('button');
  const note = form.querySelector('.join-note');
  const label = button.textContent;
  const fields = [...form.querySelectorAll('input:not(.trap, [type=hidden]), textarea, select')];
  const say = (text, kind) => { note.textContent = text; note.className = `join-note ${kind}`; };
  const lock = (on) => { for (const el of [...fields, button]) el.disabled = on; };
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const [wrong, why] = problem(form.elements) ?? [];
    for (const field of fields) field.setAttribute('aria-invalid', field === wrong);
    if (wrong) { say(why, 'bad'); wrong.focus(); return; }
    const body = new FormData(form);
    lock(true);
    button.textContent = busy;
    say('One moment.', '');
    try {
      await post(body);
      say('', '');
      after(form.elements, say);
    } catch (error) {
      lock(false);
      button.textContent = label;
      say(error.message, 'bad');
      button.focus();
    }
  });
}
const badEmail = (email) => (!email.value.trim() || !email.checkValidity()) && [email, 'That email looks off. Try it like you@example.com.'];

// Every country by its two letters; the browser knows the names.
const COUNTRIES = 'AFAXALDZASADAOAIAQAGARAMAWAUATAZBSBHBDBBBYBEBZBJBMBTBOBQBABWBVBRIOBNBGBFBICVKHCMCAKYCFTDCLCNCXCCCOKMCGCDCKCRCIHRCUCWCYCZDKDJDMDOECEGSVGQEREESZETFKFOFJFIFRGFPFTFGAGMGEDEGHGIGRGLGDGPGUGTGGGNGWGYHTHMVAHNHKHUISINIDIRIQIEIMILITJMJPJEJOKZKEKIKPKRXKKWKGLALVLBLSLRLYLILTLUMOMGMWMYMVMLMTMHMQMRMUYTMXFMMDMCMNMEMSMAMZMMNANRNPNLNCNZNINENGNUNFMKMPNOOMPKPWPSPAPGPYPEPHPNPLPTPRQARERORURWBLSHKNLCMFPMVCWSSMSTSASNRSSCSLSGSXSKSISBSOZAGSSSESLKSDSRSJSECHSYTWTJTZTHTLTGTKTOTTTNTRTMTCTVUGUAAEGBUSUMUYUZVUVEVNVGVIWFEHYEZMZW';
const called = new Intl.DisplayNames('en', { type: 'region' });
seat.elements.country.append(...COUNTRIES.match(/../g).map((code) => new Option(called.of(code), code)).sort((a, b) => a.text.localeCompare(b.text, 'en')));

handle(seat, 'Saving', ({ name, email, country, phone }) => (!name.value.trim() && [name, 'Add your name.'])
  || badEmail(email) || (!country.value && [country, 'Choose your country.'])
  || (phone.value.trim() && !/^\+?[\d\s().-]{6,24}$/.test(phone.value.trim()) && [phone, 'That number looks off. You can also leave it empty.'])
  || null, ({ name, email, phone }) => {
  joined = { name: name.value.trim(), email: email.value.trim(), contact: phone.value.replace(/[^+\d]/g, '') };
  words.elements.email.value = joined.email;
  words.elements.email.parentNode.hidden = true;
  words.elements.name.value ||= joined.name;
  showPay();
  caw();
}, async (body) => {
  await send(seat.action, body);
  if (posted || !body.get('comment').trim()) return;
  // A refused comment must never stand between someone and paying. Their words wait in the form of the plus.
  try { await send(words.action, body); } catch (error) {
    console.warn('The comment was not posted.', error);
    words.elements.comment.value = body.get('comment').trim();
    return;
  }
  wrote(body.get('name').trim(), body.get('comment').trim());
});

/** Their comment is saved: it shows in the dialog of the plus and on the wall. */
function wrote(name, comment) {
  const mine = words.querySelector('.say__mine');
  mine.append(perch({ name, comment }));
  mine.lastChild.dataset.tone = 4; // black: a yellow one would vanish on the yellow dialog
  mine.hidden = false;
  words.querySelector('.say__box').hidden = words.querySelector('.talk__ask').hidden = true;
  const note = words.querySelector('.join-note');
  note.textContent = 'Your comment is on the wall.';
  note.className = 'join-note good';
  posted = true;
  load('reload');
}

handle(words, 'Posting', ({ email, name, comment }) => badEmail(email)
  || (!name.value.trim() && [name, 'Add your name.']) || (!comment.value.trim() && [comment, 'Write your comment first.']) || null, ({ name, comment }) => {
  wrote(name.value.trim(), comment.value.trim());
  showWords();
  leave.focus();
  caw();
});

// ---- Paying, in Razorpay's own window. Its script is fetched only when someone presses the button.
const checkout = () => window.Razorpay ? Promise.resolve() : new Promise((ready, fail) => {
  const script = document.createElement('script');
  script.src = 'https://checkout.razorpay.com/v1/checkout.js';
  script.onload = ready;
  script.onerror = () => { script.remove(); fail(new Error('The payment window did not load. Turn off your ad blocker for this page and try again.')); };
  document.head.append(script);
});
buy.addEventListener('click', async () => {
  const note = pay.querySelector('.join-note');
  const say = (text, kind) => { note.textContent = text; note.className = `join-note ${kind}`; };
  const back = () => { buy.disabled = false; buy.textContent = 'Pay now'; };
  buy.disabled = true;
  buy.textContent = 'Opening payment';
  say('', '');
  try {
    const body = new FormData();
    body.set('email', joined.email);
    const { order, key, amount, currency } = await send('/api/pay', body);
    await checkout();
    const { name, email, contact } = joined;
    let outcome = ['No payment was made. Your place on the list is saved.', ''];
    const till = new window.Razorpay({
      key, amount, currency, order_id: order, name: 'Caw', description: 'Early access, for life',
      prefill: { name, email, ...(contact.startsWith('+') && { contact }) },
      theme: { color: '#060607' },
      modal: { ondismiss: () => { if (paid) return; back(); showPay(); say(...outcome); } },
      handler: async (result) => {
        paid = true;
        done.querySelector('.done__number').textContent = result.razorpay_payment_id;
        show(done, 'Payment done.', 'Close');
        caw();
        const proof = new FormData();
        for (const field of ['order_id', 'payment_id', 'signature']) proof.set(field, result[`razorpay_${field}`]);
        // Razorpay also tells the server itself, so a lost connection here loses nothing.
        await send('/api/paid', proof).catch((error) => console.warn('The payment is confirmed later.', error));
      },
    });
    // Razorpay's window explains it too and offers another try; this is for whoever closes it after that.
    till.on('payment.failed', ({ error }) => { outcome = [`The payment did not go through. ${error?.description ?? ''} You can try again.`, 'bad']; });
    talk.close(); // an open dialog would lie over the payment window
    till.open();
  } catch (error) {
    back();
    say(error.message, 'bad');
    if (!talk.open) showPay();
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
