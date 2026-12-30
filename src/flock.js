// The footer's crows, all one size. The black one strolls or walks to the pointer; its four friends each go their own way.
import { createCrow, shadow } from './crow.js';

const { abs, atan2, exp, hypot, min, max, PI, random, sin } = Math;
// Body and line colour, and where it starts, in crow heights from the black one: across, toward the viewer.
const FRIENDS = [
  { body: '#8a4dff', line: '#ffd628', at: [-2.1, -0.35] },
  { body: '#3fb4ff', line: '#22252a', at: [2, -0.3] },
  { body: '#ff6fb5', line: '#22252a', at: [-1.15, 0.7] },
  { body: '#ffd628', line: '#22252a', at: [1.2, 0.8] },
];

/** One walker on the ground. x and y are pixels inside the yard, y runs toward the viewer. */
function step(w, dt, tx, ty, top) {
  const dx = tx - w.x, dy = ty - w.y, far = hypot(dx, dy * 2);
  const wish = far < w.stop ? 0 : min(1, (far - w.stop) / 60 + 0.25) * top;
  w.speed += (wish - w.speed) * (1 - exp(-dt * 5));
  if (far > 1) { w.x += (dx / far) * w.speed * dt; w.y += (dy / far) * w.speed * dt; }
  // Mostly from the side, so it always reads as the logo; standing still it turns its face to the viewer.
  let heading = wish > 8 ? atan2(-max(dy * 0.6, abs(dx) * -0.3), dx) : -PI / 2 + w.face;
  if (heading > PI / 2) heading -= 2 * PI; // it always turns round by way of the front, never showing only its back
  w.turn += (heading - w.turn) * (1 - exp(-dt * (wish > 8 ? 7 : 3)));
}

export async function createFlock(yard, scene, first) {
  const friends = await Promise.all(FRIENDS.map(async ({ at, ...colours }, i) => {
    const crow = await createCrow(colours);
    const w = { crow, at, shade: shadow(), x: 0, y: 0, tx: 0, ty: 0, rest: 0.4 + i * 0.9, speed: 0, turn: -PI / 2, face: i % 2 ? -0.75 : 0.75, stop: 10, hop: 1, wait: 0 };
    scene.add(crow.object, w.shade);
    return w;
  }));
  const lead = { x: 0, y: 0, speed: 0, turn: -PI / 2, face: 0.75, stop: 14 };
  const goal = { x: 0, y: 0, wait: 3 };
  let placed = 0;

  return {
    lead,
    caw() { friends.forEach((w, i) => { w.wait = 0.25 + i * 0.13; }); },
    frame(dt, pointer, size, vw, vh, calm) {
      const box = yard.getBoundingClientRect();
      const seen = box.top < vh && box.bottom > 0;
      for (const w of friends) w.crow.object.visible = w.shade.visible = seen;
      if (!seen) { lead.top = box.top + lead.y; return; } // so the big crow leaves with its yard
      const low = size * 1.05, deep = box.height - 8;
      const side = size * 0.7;
      const inside = (w, x, y) => { w.tx = min(box.width - side, max(side, x)); w.ty = min(deep, max(low, y)); };
      if (placed !== box.width) {
        placed = box.width;
        lead.x = goal.x = box.width * 0.5; lead.y = goal.y = box.height * 0.6;
        for (const w of friends) { inside(w, lead.x + w.at[0] * size, lead.y + w.at[1] * size); w.x = w.tx; w.y = w.ty; }
      }
      const px = pointer.x - box.left, py = pointer.y - box.top;
      const called = pointer.mouse && px > 0 && py > 0 && px < box.width && py < box.height;
      if (called) { goal.x = px; goal.y = py + size * 0.3; goal.wait = 2; }
      else if ((goal.wait -= dt) < 0) { goal.x = random() * box.width; goal.y = random() * box.height; goal.wait = 5 + random() * 4; }
      goal.x = min(box.width - side, max(side, goal.x));
      goal.y = min(deep, max(low, goal.y));
      if (!calm) step(lead, dt, goal.x, goal.y, size * 0.9);
      first.walk(calm ? 0 : lead.speed / (size * 0.9));

      friends.forEach((w, i) => {
        // Rest a little, then off to the emptiest of a few spots.
        if (hypot(w.tx - w.x, w.ty - w.y) < 24 && (w.rest -= dt) < 0) {
          w.rest = 0.6 + random() * 2.4;
          const others = [lead, ...friends].filter((o) => o !== w);
          const room = (x, y) => min(...others.map((o) => hypot(x - (o.tx ?? o.x), (y - (o.ty ?? o.y)) * 1.6)));
          let best = -1;
          for (let k = 0; k < 9; k++) {
            const x = box.width * random(), y = low + (deep - low) * random();
            if (abs(x - w.x) > size && room(x, y) > best) { best = room(x, y); inside(w, x, y); }
          }
        }
        let { tx, ty } = w;
        for (const o of [lead, ...friends]) {
          if (o === w) continue;
          const dx = w.x - o.x, dy = (w.y - o.y) * 1.8, gap = hypot(dx, dy) || 1, room = size * 1.5;
          if (gap < room) { tx += (dx / gap) * (room - gap) * 4; ty += (dy / gap) * (room - gap) * 2; }
        }
        if (!calm) step(w, dt, min(box.width - side, max(side, tx)), min(deep, max(low, ty)), size * (0.55 + i * 0.09));
        if (w.wait > 0 && (w.wait -= dt) <= 0) { w.hop = 0; w.crow.caw(); }
        w.hop = calm ? 1 : min(1, w.hop + dt / 0.45);
        const x = box.left + w.x - vw / 2, y = vh / 2 - (box.top + w.y), z = (w.y - lead.y) * 1.2;
        const { object } = w.crow;
        object.scale.setScalar(size);
        object.position.set(x, y + sin(PI * w.hop) * size * 0.35, z);
        object.rotation.y = w.turn;
        w.shade.position.set(x, y, z - size);
        w.shade.scale.set(size * 1.15, size * 0.3, 1);
        w.crow.walk(calm ? 0 : min(1, w.speed / (size * 0.9)) * 1.1);
        w.crow.look(called ? max(-1, min(1, (px - w.x) / 300)) : 0, 0);
        w.crow.update(calm ? 1 / 60 : dt);
      });
      lead.left = box.left + lead.x; lead.top = box.top + lead.y;
    },
  };
}
