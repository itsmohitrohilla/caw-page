// The one live crow. The big one ducks out of the page as it scrolls, then pops up small on every element marked data-crow.
// It never crosses the page: black on black words cannot be read.
import { PerspectiveCamera, Scene, Vector3, WebGLRenderer } from 'three';
import { createCrow, lightCrow, shadow } from './crow.js';
import { createFlock } from './flock.js';
import { createLetters } from './letters.js';

const FOV = 24;
const clamp = (x, low = 0, high = 1) => Math.min(high, Math.max(low, x));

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

  // The opening, in seconds: it comes up from below the page, then it says the headline.
  const RISE = 0.6, CALL = 0.35, END = 1.7;
  let film = -1, up = calm;
  const point = new Vector3();
  const heading = document.querySelector('.more h2');
  let stop = stops[0], grown = 1, growth = 0;
  const now = { x: vw / 2, y: vh * 0.4, height: 200 };
  let pose = '';
  const setPose = (name) => { if (name !== pose) { pose = name; crow.setPose(name); if (calm) for (let i = 0; i < 120; i++) crow.update(1 / 60); } };

  // Drawn once out of sight, so the first real appearance does not stutter.
  renderer.render(scene, camera);
  renderer.clear();

  return {
    caw() { crow.caw(); flock?.caw(); letters.wave(now.x); },
    type(letter) { letters.type(letter); },
    /** The page has opened: come up and say it. */
    speak() { if (!calm) { film = 0; up = true; } },
    hold(on) { crow.beak(on ? 1.15 : null); letters.shake(on); },
    frame(dt, pointer) {
      // It is out of the page before the next heading comes in at the bottom.
      const down = -pitch.offsetParent.getBoundingClientRect().top;
      const duck = clamp(down / (heading.getBoundingClientRect().top + down - vh));
      const next = duck < 1 ? stops[0] : stops.slice(1).find((one) => { const { y } = place(one); return y > 0 && y < vh * 0.88; }) ?? stop;
      if (next !== stop) { stop = next; grown = stop === stops[0] || calm ? 1 : 0; growth = 0; }
      const hero = stop === stops[0];
      Object.assign(now, place(stop));
      // How far down it is: 1 is out of the page. It comes up a little too high and settles.
      const late = film < 0 ? +!up : Math.min(film / RISE, 1) - 1;
      const low = film < 0 ? late : -late * late * (3 * late + 2);
      if (hero) now.y += duck * duck * (down + now.height * 0.8) + low * now.height * 0.8;
      else if (!calm) {
        const full = now.y < vh * 0.88 ? 1 : 0;
        // Small steps keep the spring steady when a frame is late.
        for (let left = dt; left > 1e-6; left -= 1 / 120) {
          const step = Math.min(left, 1 / 120);
          growth += ((full - grown) * 260 - growth * 17) * step;
          grown = Math.max(0, grown + growth * step);
        }
        now.height *= grown;
      }

      if (film >= 0) {
        const at = (moment) => film < moment && film + dt >= moment;
        if (at(CALL)) crow.beak(1.2);
        if (at(CALL + 0.1)) { crow.object.updateMatrixWorld(true); letters.speak(crow.mouth(point)); }
        if (at(END)) crow.beak(null);
        film = film + dt > END ? -1 : film + dt;
      }

      flock?.frame(dt, pointer, footSize(), vw, vh, calm);
      const walking = stop.name === 'foot' && flock;
      if (!walking) crow.walk(0);
      setPose(stop.pose);

      const { object } = crow;
      object.scale.setScalar(Math.max(now.height, 0.01));
      // Its tail reaches further back than its beak does forward.
      object.position.set(now.x - vw / 2 + now.height * 0.12, vh / 2 - now.y, 0);
      object.rotation.set(0, walking ? flock.lead.turn : stop.turn, hero ? (duck + low) * 0.3 : 0);
      // It only throws a shadow where it stands on something.
      shade.material.opacity += ((stop.name === 'foot' ? 1 : 0) - shade.material.opacity) * (1 - Math.exp(-dt * 10));
      shade.position.set(object.position.x, object.position.y, -now.height);
      shade.scale.set(now.height * 1.15, now.height * 0.3, 1);

      const eyeY = now.y - now.height * 0.7;
      if (!calm) crow.look(clamp((pointer.x - now.x) / (vw * 0.4), -1, 1), clamp((eyeY - pointer.y) / (vh * 0.4), hero ? -0.3 : -1, hero ? 0.35 : 1));
      if (!calm) crow.update(dt);

      const visible = now.height > 1 && now.y > -now.height && now.y - now.height * 1.3 < vh;
      const wordsSeen = letters.frame(dt, pointer, vw, vh);
      canvas.style.visibility = visible || wordsSeen ? '' : 'hidden';
      poke.hidden = !visible;
      poke.style.transform = `translate(${now.x}px, ${now.y - now.height * 0.45}px) scale(${now.height / 125})`;
      if (visible || wordsSeen) renderer.render(scene, camera);
    },
  };
}
