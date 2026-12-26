// The one live crow. It flies between the elements marked data-crow as the page scrolls.
import { PerspectiveCamera, Scene, Vector3, WebGLRenderer } from 'three';
import { createCrow, lightCrow, shadow } from './crow.js';
import { createFlock } from './flock.js';
import { createLetters } from './letters.js';

const FOV = 24;
const clamp = (x, low = 0, high = 1) => Math.min(high, Math.max(low, x));
const soft = (t) => t * t * (3 - 2 * t);

export async function createStage(canvas, poke, calm) {
  const crow = await createCrow();
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' });
  const scene = new Scene();
  const camera = new PerspectiveCamera(FOV, 1, 10, 9000);
  lightCrow(scene, renderer);
  const shade = shadow();
  const letters = createLetters(document.querySelector('h1'), calm);
  scene.add(crow.object, shade, letters.object);
  const footer = document.querySelector('.yard');
  let flock;
  createFlock(footer, scene, crow).then((made) => { flock = made; }, (error) => console.warn('No crow friends.', error));

  let vw, vh;
  function size() {
    vw = innerWidth;
    vh = innerHeight;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(vw, vh, false);
    camera.aspect = vw / vh;
    // One unit is one CSS pixel at z = 0.
    camera.position.z = vh / 2 / Math.tan((FOV * Math.PI) / 360);
    camera.updateProjectionMatrix();
  }
  size();
  addEventListener('resize', size);

  // size: crow height in px. turn: 0 is the logo's side view. foot: where in the element its feet go.
  const wide = () => vw > vh && (vw > 860 || vh <= 500); // as in style.css
  const small = () => Math.min(vw, vh * 1.1);
  const stops = [
    { name: 'hero', pose: 'call', turn: -0.32, size: () => (wide() ? Math.min(vh * 0.93, (pitch.offsetLeft - vw * 0.22 - 24) / 0.6) : Math.min((pitch.offsetParent.offsetHeight - pitch.offsetTop - pitch.offsetHeight) * 1.3, vw * 1.02)), drop: 0.32 },
    { name: 'more', pose: 'stand', turn: -0.6, size: () => clamp(small() * 0.18, 92, 170), drop: 0.01 },
    { name: 'paper', pose: 'sleep', turn: -0.3, size: (box, el) => Math.max(118, el.parentElement.offsetHeight * 0.62), drop: 0.02 },
    { name: 'foot', pose: 'stand', turn: -0.8, size: () => footSize(), drop: 0 },
  ].map((stop) => ({ ...stop, el: document.querySelector(`[data-crow="${stop.name}"]`) })).filter((stop) => stop.el);

  const pitch = document.querySelector('.pitch');
  const footSize = () => clamp(vw * 0.105, 78, 170);

  const place = (stop) => {
    const box = stop.el.getBoundingClientRect();
    const height = stop.size(box, stop.el);
    if (stop.name === 'foot' && flock?.lead.left) return { x: flock.lead.left, y: flock.lead.top, height };
    return { x: box.left + box.width / 2, y: box.top + height * stop.drop, height };
  };

  // When each stop is held, in scroll pixels: [arrive, leave].
  function holds() {
    const top = (el) => el.getBoundingClientRect().top + scrollY;
    const paper = document.querySelector('.paper');
    const more = document.querySelector('.more');
    const foot = document.querySelector('.foot');
    const end = document.documentElement.scrollHeight - vh;
    return {
      hero: [-1, vh * 0.03],
      more: [top(more) - vh * 0.3, top(more) + vh * 0.25],
      paper: [top(paper) - vh * 0.2, top(paper) + paper.offsetHeight * 0.45],
      foot: [Math.min(end - 4, top(foot) - vh * 0.35), Infinity],
    };
  }

  // The opening film, in seconds: from its eye back to the whole crow, then it says the headline.
  const PULL = 1.7, CALL = 1.45, END = 2.9;
  let film = -1;
  const point = new Vector3();
  /** The camera looks at a small window round the eye, and the window grows until it is the page. */
  function pull() {
    const t = clamp(film / PULL);
    if (t === 1) { camera.clearViewOffset(); return; }
    const s = t * t * t * (t * (6 * t - 15) + 10);
    crow.object.updateMatrixWorld(true);
    camera.clearViewOffset();
    crow.eye(point).project(camera);
    const eye = { x: (point.x + 1) / 2 * vw, y: (1 - point.y) / 2 * vh };
    const zoom = Math.max(1, clamp(vw * 0.4, 220, 510) / (now.height * 0.139)) ** (1 - s);
    const x = vw / 2 + (eye.x - vw / 2) * s, y = vh * 0.43 + (eye.y - vh * 0.43) * s;
    camera.setViewOffset(vw, vh, eye.x - x / zoom, eye.y - y / zoom, vw / zoom, vh / zoom);
  }
  let lastY = scrollY, still = 0, rest = 0;
  const now = { x: vw / 2, y: vh * 0.4, height: 200, turn: -0.35, tilt: 0 };
  let pose = '';
  let first = true;
  const setPose = (name) => { if (name !== pose) { pose = name; crow.setPose(name); if (calm) for (let i = 0; i < 120; i++) crow.update(1 / 60); } };

  return {
    caw() { crow.caw(); flock?.caw(); letters.wave(now.x); },
    type(letter) { letters.type(letter); },
    /** The page has opened: roll the film. */
    speak() { if (!calm) { film = 0; crow.blink(); } },
    hold(on) { crow.beak(on ? 1.15 : null); letters.shake(on); },
    frame(dt, pointer) {
      const hold = holds();
      const y = scrollY;
      let index = 0;
      while (index < stops.length - 1 && y > hold[stops[index].name][1]) index++;
      let to = stops[index];
      let from = stops[Math.max(0, index - 1)];
      const start = index ? hold[from.name][1] : 0;
      let t = index ? clamp((y - start) / Math.max(1, hold[to.name][0] - start)) : 1;
      if (calm) t = t > 0.5 ? 1 : 0;
      const a = place(from);
      const b = place(to);
      const s = soft(t);
      const arc = Math.sin(Math.PI * t);
      let goal = {
        x: a.x + (b.x - a.x) * s + arc * vw * (index % 2 ? 0.2 : -0.2),
        y: a.y + (b.y - a.y) * s - arc * vh * 0.1,
        height: a.height + (b.height - a.height) * s,
        turn: from.turn + (to.turn - from.turn) * s,
      };
      const mix = (one, two, k) => Object.fromEntries(Object.keys(one).map((name) => [name, one[name] + (two[name] - one[name]) * k]));
      // When the scrolling stops half way, it comes down on whichever stop is in view and never hangs in the air.
      still = y === lastY ? still + dt : 0;
      lastY = y;
      const seen = (at) => at.y - at.height * 0.5 > vh * 0.05 && at.y - at.height * 0.5 < vh * 0.95;
      const down = seen(b) && (t > 0.3 || !seen(a)) ? to : seen(a) || t < 0.5 ? from : to;
      const between = t > 0.06 && t < 0.93;
      rest = clamp(rest + (between && still > 0.12 ? dt / 0.6 : -dt / 0.3));
      if (rest) goal = mix(goal, { ...(down === to ? b : a), turn: down.turn }, soft(rest));

      if (film >= 0) {
        const at = (moment) => film < moment && film + dt >= moment;
        if (at(CALL)) crow.beak(1.2);
        if (at(CALL + 0.15)) { crow.object.updateMatrixWorld(true); letters.speak(crow.mouth(point)); }
        if (at(END)) crow.beak(null);
        film = film + dt > END ? -1 : film + dt;
      }

      flock?.frame(dt, pointer, footSize(), vw, vh, calm);
      const walking = to.name === 'foot' && t >= 0.93 && flock;
      if (walking) goal.turn = flock.lead.turn;
      else crow.walk(0);

      // Close to a stop it is glued to the page, in the air it trails a little.
      const grip = first || calm ? 1 : 1 - Math.exp(-dt * (arc < 0.05 ? 40 : 11));
      first = false;
      const before = now.x;
      for (const name of ['x', 'y', 'height', 'turn']) now[name] += (goal[name] - now[name]) * grip;
      const speed = clamp((now.x - before) / Math.max(dt, 0.001) / 900, -1, 1);
      now.tilt += (-speed * 0.5 - now.tilt) * (1 - Math.exp(-dt * 6));

      const flying = between && rest < 0.85;
      const settled = between ? down : t >= 0.93 ? to : from;
      setPose(flying ? 'fly' : settled.pose);

      const { object } = crow;
      object.scale.setScalar(now.height);
      // Its tail reaches further back than its beak does forward.
      object.position.set(now.x - vw / 2 + now.height * 0.12, vh / 2 - now.y, 0);
      object.rotation.set(0, now.turn + (flying && speed < -0.05 ? speed * 1.2 : 0), now.tilt * (flying ? 1 : 0));
      // It only throws a shadow where it stands on something.
      const ground = !flying && settled.name === 'foot';
      shade.material.opacity += ((ground ? 1 : 0) - shade.material.opacity) * (1 - Math.exp(-dt * 10));
      shade.position.set(object.position.x, object.position.y, -now.height);
      shade.scale.set(now.height * 1.15, now.height * 0.3, 1);

      const eyeY = now.y - now.height * 0.7;
      if (!calm) crow.look(clamp((pointer.x - now.x) / (vw * 0.4), -1, 1), clamp((eyeY - pointer.y) / (vh * 0.4), index ? -1 : -0.3, index ? 1 : 0.35));
      if (!calm) crow.update(dt);

      const visible = now.y > -now.height && now.y - now.height * 1.3 < vh;
      const wordsSeen = letters.frame(dt, pointer, vw, vh);
      canvas.style.visibility = visible || wordsSeen ? '' : 'hidden';
      poke.hidden = !visible || flying;
      poke.style.transform = `translate(${now.x}px, ${now.y - now.height * 0.45}px) scale(${now.height / 125})`;
      if (film >= 0) pull();
      if (visible || wordsSeen) renderer.render(scene, camera);
    },
  };
}
