// The black and white film before the page. Scrolling moves it, frame by frame. The pictures come from blender/film.py.
import CUTS from './cuts.js';

const FRAMES = 63; // in most shots every second one is rendered and the ones between are worked out (scripts/reel.sh)
const SHOTS = ['fire', 'machines', 'terminal', 'mouse', 'windows', 'city', 'hourglass', 'laptop', 'flight', 'monolith'];
// How each scene becomes the next (src/cuts.js), and the places in the pictures those changes hold on to.
const CHANGES = ['light', 'line', 'aside', 'windows', 'window', 'turn', 'voice', 'up', 'melt'];
const PLACES = {
  l: { flame: [0.45, 0.72], door: [0.5, 0.42], pane: [0.7023, 0.5575, 0.0552, 0.0825] },
  p: { flame: [0.1, 0.8], door: [0.5, 0.36], pane: [0.68, 0.433, 0.097, 0.046] },
};
// Upright screens get their own film, shot upright. These are the parts of the wide one a squarish screen shows, from the start of a shot to its end.
const PAN = [[0.44, 0.76], [0.5, 0.5], [0.42, 0.38], [0.6, 0.62], [0.5, 0.5], [0.66, 0.72], [0.5, 0.5], [0.54, 0.63], [0.6, 0.62], [0.5, 0.5]];
const EYES = { l: { x: 0.516, y: 0.085 }, p: { x: 0.526, y: 0.215 } }; // the crow's eye in the last picture
const SECONDS = 3.8; // the shortest a shot can be on screen
const MELT = 0.16; // how far a shot runs on into the next one
const clamp = (x, low = 0, high = 1) => Math.min(high, Math.max(low, x));

/** score(whole) is told where the film is and gives back how hard the picture shakes, 0 to 1. */
export function createFilm(el, page, score) {
  const canvas = el.querySelector('canvas');
  const paper = canvas.getContext('2d', { alpha: false });
  const layers = [0, 1].map(() => document.createElement('canvas').getContext('2d', { alpha: false })); // the two pictures of a change
  const iris = el.querySelector('.film__iris');
  const lines = [...el.querySelectorAll('[data-from]')];
  const upright = matchMedia('(max-aspect-ratio: 1/1)');
  let size = upright.matches ? 'p' : 'l';
  let reel = SHOTS.map(() => []); // the files
  let ready = SHOTS.map(() => []); // the unpacked pictures, which draw without a hitch
  const KEEP = 8; // every eighth stays unpacked, the rest only near where the film is: all of them would fill the memory

  async function load(shot, i, into = reel) {
    const answer = await fetch(`/reel/${size}/${SHOTS[shot]}-${String(i).padStart(3, '0')}.webp`).catch(() => null);
    if (!answer?.ok) return; // a missing picture is covered by its neighbour
    const file = await answer.blob();
    if (into !== reel) return; // the phone was turned meanwhile
    reel[shot][i] = file;
    if (i % KEEP === 0) await unpack(shot, i);
  }
  async function unpack(shot, i) {
    if (!reel[shot]?.[i] || ready[shot][i] !== undefined) return;
    const into = ready;
    into[shot][i] = null;
    into[shot][i] = await createImageBitmap(reel[shot][i]).catch(() => null);
  }
  function around(shot, i) {
    const here = shot * FRAMES + i;
    for (let n = Math.max(0, here - 18); n <= Math.min(SHOTS.length * FRAMES - 1, here + 18); n++) unpack(Math.floor(n / FRAMES), n % FRAMES);
    ready.forEach((pictures, s) => pictures.forEach((picture, k) => {
      if (picture && k % KEEP && Math.abs(s * FRAMES + k - here) > 40) { picture.close(); delete pictures[k]; }
    }));
  }
  /** Every eighth picture of the whole film first, so a fast scroller never sees a gap, then the ones between. */
  async function fetchAll(first) {
    const into = reel;
    await first;
    const queue = [];
    for (const step of [8, 4, 2, 1]) for (let shot = 0; shot < SHOTS.length; shot++) for (let i = 0; i < FRAMES; i += step) if (step === 8 || i % (step * 2)) queue.push([shot, i]);
    await Promise.all(Array.from({ length: 8 }, async () => { while (queue.length && into === reel) await load(...queue.shift(), into); }));
  }
  const first = load(0, 0);
  fetchAll(first);
  upright.addEventListener('change', () => {
    size = upright.matches ? 'p' : 'l';
    ready.flat().forEach((picture) => picture?.close());
    reel = SHOTS.map(() => []);
    ready = SHOTS.map(() => []);
    drawn = '';
    fetchAll(load(0, 0));
  });
  const nearest = (shot, i) => {
    for (let d = 0; d < FRAMES; d++) { const found = ready[shot][i - d] ?? ready[shot][i + d]; if (found) return found; }
  };

  // Film grain, one small tile thrown somewhere else for every picture.
  const tile = new OffscreenCanvas(256, 256);
  const dots = new ImageData(256, 256);
  for (let i = 0; i < dots.data.length; i += 4) { dots.data.fill(Math.random() * 255, i, i + 3); dots.data[i + 3] = 26; }
  tile.getContext('2d').putImageData(dots, 0, 0);
  const grain = paper.createPattern(tile, 'repeat');

  let at = 0, drawn = '', rest = 0, last = 0, still = 0, pace = 0, seen = false;
  /** Puts one shot on a canvas and gives back where the picture lies. */
  function paint(paper, shot, t) {
    const i = t * (FRAMES - 1), n = Math.floor(i);
    around(shot, n);
    const now = nearest(shot, n);
    if (!now) return null;
    const next = ready[shot][n] && ready[shot][n + 1]; // two pictures far apart would show double
    const big = Math.max(canvas.width / now.width, canvas.height / now.height);
    const width = now.width * big, height = now.height * big;
    const [from, to] = size === 'p' ? [0.5, 0.5] : PAN[shot];
    const x = -clamp((from + (to - from) * t) * width - canvas.width / 2, 0, width - canvas.width);
    const y = (canvas.height - height) * (shot === SHOTS.length - 1 ? 0.2 : 0.5);
    paper.drawImage(now, x, y, width, height);
    if (next) {
      // Letters, windows, a voice, reels and wings move far between two pictures: a short blend there, or they show double.
      const blend = ['city', 'laptop', 'flight', 'machines', 'terminal', 'mouse', 'windows'].includes(SHOTS[shot]) ? clamp((i % 1 - 0.35) / 0.3) : i % 1;
      paper.globalAlpha = blend + (n % 2 - blend) * still; // standing still it settles on a rendered picture
      paper.drawImage(next, x, y, width, height);
      paper.globalAlpha = 1;
    }
    // Shade behind the words where they stand on something bright: town lights, mist.
    if (['city', 'laptop', 'flight'].includes(SHOTS[shot]) && canvas.width > canvas.height) {
      const shade = paper.createLinearGradient(0, 0, canvas.width * 0.55, 0);
      shade.addColorStop(0, 'rgb(6 6 7 / .8)');
      shade.addColorStop(1, 'rgb(6 6 7 / 0)');
      paper.fillStyle = shade;
      paper.fillRect(0, 0, canvas.width, canvas.height);
    }
    if (['machines', 'windows'].includes(SHOTS[shot]) && canvas.width > canvas.height) {
      const shade = paper.createLinearGradient(0, 0, 0, canvas.height * (SHOTS[shot] === 'windows' ? 0.8 : 0.62));
      shade.addColorStop(0, 'rgb(6 6 7 / .92)');
      shade.addColorStop(1, 'rgb(6 6 7 / 0)');
      paper.fillStyle = shade;
      paper.fillRect(0, 0, canvas.width, canvas.height);
    }
    paper.globalAlpha = 1;
    if (size === 'p' && canvas.width <= canvas.height) {
      // Upright, the words stand at the bottom of every picture, on its own dark.
      const shade = paper.createLinearGradient(0, canvas.height * 0.52, 0, canvas.height * 0.8);
      shade.addColorStop(0, 'rgb(6 6 7 / 0)');
      shade.addColorStop(1, 'rgb(6 6 7 / .86)');
      paper.fillStyle = shade;
      paper.fillRect(0, canvas.height * 0.5, canvas.width, canvas.height * 0.5);
      paper.globalAlpha = 1;
    }
    return { x, y, width, height };
  }
  function draw(whole, dt) {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    const scale = Math.min(devicePixelRatio, 1440 / w, 2);
    if (canvas.width !== Math.round(w * scale)) canvas.width = Math.round(w * scale);
    if (canvas.height !== Math.round(h * scale)) canvas.height = Math.round(h * scale);
    const key = `${whole.toFixed(3)} ${still} ${canvas.width} ${canvas.height}`;
    // Standing still, only the grain moves, twelve times a second.
    if (key === drawn && (rest += dt) < 1 / 12) return;
    drawn = key;
    rest = 0;
    // A shot starts before the one in front of it has ended, so nothing ever stops or goes black.
    const time = (shot) => { const from = shot ? shot - MELT : 0; return clamp((whole - from) / ((shot === SHOTS.length - 1 ? shot + 0.94 : shot + 1 + MELT) - from)); };
    const next = Math.round(whole), p = (whole - next + MELT) / (2 * MELT); // the change nearest to here, and how far it is
    let lies;
    if (next > 0 && next < SHOTS.length && p > 0 && p < 1) {
      for (const { canvas: layer } of layers) if (layer.width !== canvas.width || layer.height !== canvas.height) { layer.width = canvas.width; layer.height = canvas.height; }
      const before = paint(layers[0], next - 1, time(next - 1));
      lies = paint(layers[1], next, time(next)) ?? before;
      if (!lies) return;
      const [a, b] = layers.map((layer) => layer.canvas), places = PLACES[size], { width, height } = canvas;
      const on = (at, [x, y]) => [clamp((at.x + x * at.width) / width), clamp((at.y + y * at.height) / height)];
      if (!before || lies === before) paper.drawImage(before ? a : b, 0, 0);
      else {
        const [x, y, wide, tall] = places.pane;
        CUTS[CHANGES[next - 1]](paper, a, b, p, width, height, { from: on(before, places.flame), to: on(lies, places.door), pane: [lies.x + x * lies.width, lies.y + y * lies.height, wide * lies.width, tall * lies.height] });
      }
    } else {
      const shot = Math.min(SHOTS.length - 1, Math.floor(whole));
      lies = paint(paper, shot, time(shot));
    }
    if (!lies) return;
    paper.save();
    paper.globalCompositeOperation = 'overlay';
    paper.translate(-Math.random() * 256, -Math.random() * 256);
    paper.fillStyle = grain;
    paper.fillRect(0, 0, canvas.width + 256, canvas.height + 256);
    paper.restore();
    iris.style.setProperty('--x', `${(lies.x + EYES[size].x * lies.width) / scale}px`);
    iris.style.setProperty('--y', `${(lies.y + EYES[size].y * lies.height) / scale}px`);
  }

  return {
    first,
    skip() { at = 1; pace = 0; },
    /** Gives back whether the yellow covers everything. */
    frame(dt) {
      const goal = clamp((scrollY - el.offsetTop) / (page.offsetTop - el.offsetTop));
      // Scrolling says where the film goes, not how fast: the first time it never runs quicker than a film would,
      // so a hard flick plays the next scenes instead of jumping over them. It starts and stops softly.
      if (seen && goal === 1) at = 1;
      const most = seen ? 1 : 1 / (SHOTS.length * SECONDS);
      pace += (clamp((goal - at) * 5, -1, most) - pace) * (1 - Math.exp(-dt * 7));
      at = Math.abs(goal - at) < 4e-4 ? goal : clamp(at + pace * dt);
      still = at === last ? Math.min(1, still + dt * 5) : 0;
      last = at;
      const whole = at * SHOTS.length;
      const open = clamp((whole - SHOTS.length + 0.32) / 0.32);
      el.classList.toggle('over', open > 0.6);
      if (open < 1) draw(whole, dt);
      const shake = score(whole, open) * 5;
      canvas.style.translate = shake ? `${(Math.random() - 0.5) * shake}px ${(Math.random() - 0.5) * shake}px` : '';
      for (const line of lines) line.classList.toggle('on', whole >= +line.dataset.from && whole < +line.dataset.to);
      iris.style.setProperty('--r', `${open ** 2.2 * 150}vmax`);
      // Once the yellow reaches every corner the film is gone: what shows from here is the page's own yellow, without an edge.
      const covered = open > 0.88;
      seen ||= covered;
      el.classList.toggle('done', covered);
      return covered;
    },
  };
}
