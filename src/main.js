import { playCaw } from './sound.js';

const $ = (selector) => document.querySelector(selector);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

// ---- The live crow.
let crow;
let pointer = { x: innerWidth * 0.75, y: innerHeight * 0.3 };

if (!calm) document.documentElement.classList.add('live');

function caw() {
  playCaw();
  crow?.caw();
}

let last = 0;
let open = calm;
let landed = false;
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  if (open && crow && !landed) { landed = true; crow.speak(); }
  // Whoever writes their email has the crow's full attention.
  const field = document.activeElement?.matches('.join input') && document.activeElement.getBoundingClientRect();
  // The page's yellow melts into white between the hero and what comes after it.
  if (!calm) document.body.style.backgroundColor = `color-mix(in srgb, #fff ${100 * Math.min(1, Math.max(0, scrollY / innerHeight - 0.35) * 2)}%, #ffd628)`;
  crow?.frame(dt, field ? { x: field.left + field.width / 2, y: field.top + 30 } : pointer);
  requestAnimationFrame(frame);
}

addEventListener('pointermove', (event) => { pointer = { x: event.clientX, y: event.clientY, mouse: event.pointerType === 'mouse' }; }, { passive: true });

const poke = $('.poke');
poke.addEventListener('click', caw);
// Space works here as it does in the app: the crow calls for as long as it is held.
addEventListener('keydown', (event) => {
  if (event.target !== document.body || scrollY > innerHeight * 0.1 || event.metaKey || event.ctrlKey || event.altKey) return;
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

// The opening shot plays once through, and never keeps anyone longer than five seconds. A click or a key cuts it short.
const wait = (ms) => new Promise((done) => { setTimeout(done, ms); });
const skip = new Promise((done) => { for (const type of ['pointerdown', 'keydown']) addEventListener(type, done, { once: true }); });
Promise.race([Promise.all([bird, document.fonts.ready, Promise.race([wait(calm ? 0 : 2500), skip])]), wait(5000)]).then(async () => {
  // The cut to the live camera hides in a blink.
  document.documentElement.classList.add('blink');
  await wait(calm ? 0 : 120);
  open = true;
  document.documentElement.classList.add('open');
});

// ---- Early access.
for (const form of document.querySelectorAll('.join')) {
  const { email } = form.elements;
  const button = form.querySelector('button');
  const note = form.querySelector('.join-note');
  const label = button.textContent;
  const [entry, ticket] = form.querySelectorAll('.row');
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
      const response = await fetch(form.action, { method: 'POST', body });
      if (!response.ok) {
        const { error } = await response.json().catch(() => ({}));
        throw new Error(error ?? 'Something went wrong. Please try again.');
      }
      const { code } = await response.json();
      if (code) {
        const copy = ticket.querySelector('button');
        ticket.querySelector('output').textContent = code;
        copy.addEventListener('click', async () => {
          try { await navigator.clipboard.writeText(code); copy.textContent = 'Copied'; } catch { copy.textContent = 'Select it'; }
          setTimeout(() => { copy.textContent = 'Copy code'; }, 1800);
        });
        entry.hidden = true;
        ticket.hidden = false;
        copy.focus({ preventScroll: true });
        say('Reserved. This code is yours alone: 50% off, one use. We email you when Caw is ready.', 'good');
      } else {
        button.textContent = 'Reserved';
        say('This email already has a code. We email you when Caw is ready.', 'good');
      }
      caw();
    } catch (error) {
      button.disabled = email.disabled = false;
      button.textContent = label;
      say(error instanceof TypeError ? 'No connection. Check your internet and try again.' : error.message, 'bad');
      email.focus();
    }
  });
}
