const calm = matchMedia('(prefers-reduced-motion: reduce)');
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// The app's own crow call (playCaw in Cerevia's Chime.swift): two short, rough, falling caws made in code.
let audio;
function playCaw() {
  audio ??= new AudioContext();
  audio.resume();
  const rate = audio.sampleRate;
  const buffer = audio.createBuffer(1, rate * 0.7, rate);
  const out = buffer.getChannelData(0);
  const length = 0.26;
  const partials = [[1, 0.5], [2, 1], [3, 0.85], [4, 0.55], [5, 0.35], [6, 0.2], [8, 0.1]];
  [0, 0.36].forEach((start, second) => {
    let phase = 0;
    for (let i = 0; i < length * rate; i++) {
      const u = i / rate;
      phase += (2 * Math.PI * (640 - 170 * (u / length) - second * 40)) / rate;
      const tone = partials.reduce((sum, [k, weight]) => sum + weight * Math.sin(k * phase), 0);
      const hiss = (Math.random() - 0.5) * 0.6;
      const flutter = 0.65 + 0.35 * Math.sin(2 * Math.PI * 72 * u);
      const envelope = Math.min(u / 0.018, 1) * (1 - u / length) ** 0.7;
      out[Math.floor(start * rate) + i] = 0.09 * envelope * flutter * (tone + hiss);
    }
  });
  const source = audio.createBufferSource();
  source.buffer = buffer;
  source.connect(audio.destination);
  source.start();
}

document.querySelector('.shout').addEventListener('click', playCaw);

// The space bar: each press runs one command the app understands.
const commands = [
  ['Remind me to call Sam at 5', 'Reminder set for 5:00 PM'],
  ['Connect my headphones', 'Headphones connected'],
  ['Open Chrome and go to github.com', 'Opened github.com in Chrome'],
  ['Take a screenshot', 'Screenshot saved to the Desktop'],
  ['Chrome left, Notes right', 'Chrome on the left, Notes on the right'],
];
const perch = document.querySelector('.perch');
const said = perch.querySelector('.said');
const did = perch.querySelector('.did');
const key = perch.querySelector('.space');
const keyLabel = key.querySelector('span');
let next = 0;

key.addEventListener('click', async () => {
  if (perch.classList.contains('listening')) return;
  const [words, result] = commands[next++ % commands.length];
  perch.classList.add('listening');
  keyLabel.textContent = 'Listening';
  did.textContent = 'Listening';
  said.replaceChildren(...`“${words}”`.split(' ').flatMap((word) => {
    const span = document.createElement('span');
    span.textContent = word;
    return [span, ' '];
  }));
  for (const span of said.children) {
    await wait(calm.matches ? 0 : 170);
    span.classList.add('on');
  }
  await wait(450);
  perch.classList.remove('listening');
  did.textContent = result;
  keyLabel.textContent = 'Press again';
});

// The film: 200 frames rendered in Blender (film/crow.py), played by the scroll position.
const FRAMES = 200;
const film = document.querySelector('.film');
if (!calm.matches) {
  film.classList.add('playing');
  const canvas = film.querySelector('canvas');
  const pen = canvas.getContext('2d');
  const beats = [...film.querySelectorAll('.beat')];
  const soundKey = film.querySelector('.sound');
  const tall = matchMedia('(max-aspect-ratio: 4/5)');
  let frames;
  let at = 0;
  let drawn = '';
  let running = false;
  let sound = false;

  const progress = () => Math.min(1, Math.max(0, -film.getBoundingClientRect().top / (film.offsetHeight - innerHeight)));

  // Every 16th frame first, then the ones between, so a fast scroll always has something close to show.
  async function load() {
    const mine = (frames = []);
    const cut = tall.matches ? 'tall' : 'wide';
    const order = [];
    for (const step of [16, 8, 4, 2, 1]) {
      for (let i = 0; i < FRAMES; i += step) if (!order.includes(i)) order.push(i);
    }
    const worker = async () => {
      while (order.length && mine === frames) {
        const i = order.shift();
        const image = new Image();
        image.src = `/film/${cut}/${String(i + 1).padStart(3, '0')}.webp`;
        try { await image.decode(); } catch { continue; }
        mine[i] = image;
        if (mine === frames) wake();
      }
    };
    for (let n = 0; n < 6; n++) worker();
  }

  function nearest(i) {
    for (let d = 0; d < FRAMES; d++) {
      if (frames[i - d]) return i - d;
      if (frames[i + d]) return i + d;
    }
    return -1;
  }

  function draw() {
    const i = nearest(Math.round(at * (FRAMES - 1)));
    const { width, height } = canvas;
    if (i < 0 || drawn === `${i} ${width} ${height}`) return;
    drawn = `${i} ${width} ${height}`;
    const image = frames[i];
    const scale = Math.max(width / image.width, height / image.height);
    const w = image.width * scale;
    const h = image.height * scale;
    pen.drawImage(image, (width - w) / 2, (height - h) / 2, w, h);
  }

  function step() {
    const goal = progress();
    const before = at;
    at += (goal - at) * 0.16;
    if (Math.abs(goal - at) < 0.0004) at = goal;
    // The beak opens at frame 43.
    if (sound && before < 0.212 && at >= 0.212) playCaw();
    draw();
    for (const beat of beats) {
      const on = at >= Number(beat.dataset.from) && at < Number(beat.dataset.to);
      beat.classList.toggle('on', on);
      if (beat.querySelector('form')) beat.inert = !on;
    }
    film.style.setProperty('--dark', Math.min(1, Math.max(0, (at - 0.955) / 0.04)));
    running = at !== goal;
    if (running) requestAnimationFrame(step);
  }
  function wake() {
    if (running) return;
    running = true;
    requestAnimationFrame(step);
  }

  function size() {
    const sharp = Math.min(devicePixelRatio, 2);
    canvas.width = canvas.clientWidth * sharp;
    canvas.height = canvas.clientHeight * sharp;
    drawn = '';
    wake();
  }

  soundKey.addEventListener('click', () => {
    sound = !sound;
    soundKey.setAttribute('aria-pressed', sound);
    soundKey.textContent = sound ? 'Turn sound off' : 'Turn sound on';
    if (sound) playCaw();
  });
  tall.addEventListener('change', load);
  addEventListener('scroll', wake, { passive: true });
  addEventListener('resize', size);
  load();
  size();
}

// Early access.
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
      say('Enter your email, like you@example.com.', 'bad');
      email.focus();
      return;
    }
    const body = new FormData(form);
    button.disabled = email.disabled = true;
    button.textContent = 'Saving';
    try {
      const response = await fetch(form.action, { method: 'POST', body });
      if (!response.ok) {
        const { error } = await response.json().catch(() => ({}));
        throw new Error(error ?? 'Something went wrong. Please try again.');
      }
      say(`You are on the list. We will write to ${email.value} when Caw is ready, with your 50% off.`, 'good');
      button.textContent = 'Saved';
    } catch (error) {
      button.disabled = email.disabled = false;
      button.textContent = label;
      say(error instanceof TypeError ? 'No connection. Check your internet and try again.' : error.message, 'bad');
      email.focus();
    }
  });
}
