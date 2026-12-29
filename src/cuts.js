// How one scene of the film becomes the next. a and b are the two finished pictures, p goes from 0 (all a) to 1 (all b),
// so scrolling back plays every change backwards. Each one covers the whole canvas at every moment: never a black gap.
const clamp = (x) => Math.min(1, Math.max(0, x));
const mix = (a, b, t) => a + (b - a) * t;
const soft = (t) => t * t * (3 - 2 * t);
const out = (t) => 1 - (1 - t) ** 3;
const WHITE = '244 244 240';
const SAMPLES = 12; // moments laid over each other, the blur of a real shutter

/** Draws the change as a camera would: several moments of it at once. scene(q) must fill the canvas. */
function shutter(paper, p, length, scene) {
  for (let i = 0; i < SAMPLES; i++) {
    paper.globalAlpha = 1 / (i + 1);
    scene(clamp(p + (i / (SAMPLES - 1) - 0.5) * length * Math.min(1, 6 * p, 6 * (1 - p))));
  }
  paper.globalAlpha = 1;
}
/** The picture enlarged around a point that stays where it is. */
function zoomed(paper, picture, w, h, [x, y], by) {
  paper.drawImage(picture, x * w * (1 - by), y * h * (1 - by), w * by, h * by);
}
/** The camera swings away: a leaves to one side while b comes from the other. */
const swing = (dx, dy) => (paper, a, b, p, w, h) => shutter(paper, p, 0.09, (q) => {
  const e = q < 0.5 ? 8 * q ** 4 : 1 - 8 * (1 - q) ** 4;
  paper.drawImage(a, -dx * w * e, -dy * h * e);
  paper.drawImage(b, dx * w * (1 - e), dy * h * (1 - e));
});

const CUTS = {
  /** Into the flame, through its light, and out of the lit door at the end of the hall. */
  light(paper, a, b, p, w, h, { from, to }) {
    shutter(paper, p, 0.07, (q) => (q < 0.5 ? zoomed(paper, a, w, h, from, 1 + 5 * (2 * q) ** 3) : zoomed(paper, b, w, h, to, 1 + 1.6 * (2 - 2 * q) ** 3)));
    const near = 0.9 * soft(1 - Math.abs(2 * p - 1)) ** 2, [x, y] = p < 0.5 ? from : to;
    const glow = paper.createRadialGradient(x * w, y * h, 0, x * w, y * h, Math.hypot(w, h) * (0.15 + near));
    glow.addColorStop(0, `rgb(${WHITE} / ${near})`);
    glow.addColorStop(0.55, `rgb(${WHITE} / ${near ** 2})`);
    glow.addColorStop(1, `rgb(${WHITE} / ${near ** 4})`);
    paper.fillStyle = glow;
    paper.fillRect(0, 0, w, h);
  },
  /** An old screen switched on: a bright line, and the picture opens out of it. */
  line(paper, a, b, p, w, h) {
    zoomed(paper, a, w, h, [0.5, 0.45], 1 + 0.12 * soft(p));
    const wide = out(clamp(p / 0.35)) * w, tall = soft(clamp((p - 0.3) / 0.7)) ** 1.5 * h, y = h * 0.45, top = y * (1 - tall / h), bottom = top + tall;
    if (tall > 0) paper.drawImage(b, 0, top, w, tall, 0, top, w, tall);
    const lit = Math.min(1, 8 * p) * (1 - clamp((p - 0.6) / 0.4)), size = h * 0.05;
    for (const [edge, away] of [[top, -size], [bottom, size]]) {
      const glow = paper.createLinearGradient(0, edge, 0, edge + away);
      glow.addColorStop(0, `rgb(${WHITE} / ${0.55 * lit})`);
      glow.addColorStop(1, `rgb(${WHITE} / 0)`);
      paper.fillStyle = glow;
      paper.fillRect((w - wide) / 2, Math.min(edge, edge + away), wide, size);
      paper.fillStyle = `rgb(${WHITE} / ${lit})`;
      paper.fillRect((w - wide) / 2, edge - h * 0.002, wide, h * 0.004);
    }
  },
  aside: swing(1, 0),
  up: swing(0, -1),
  /** One click, and window after window pops open until they are the next scene. */
  windows(paper, a, b, p, w, h) {
    paper.drawImage(a, 0, 0);
    const across = w > h ? 5 : 3, down = w > h ? 3 : 5, count = across * down, bar = Math.min(w, h) * 0.022;
    for (let i = 0; i < count; i++) {
      const cell = (i * 7) % count, t = clamp((p - (i / count) * 0.6) / 0.4);
      if (!t) continue;
      const grown = 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2; // a little too large, then back
      const cw = (w / across) * grown, ch = (h / down) * grown;
      const x = ((cell % across) + 0.5) * (w / across) - cw / 2, y = (Math.floor(cell / across) + 0.5) * (h / down) - ch / 2;
      const left = Math.max(0, Math.floor(x)), top = Math.max(0, Math.floor(y)), right = Math.min(w, Math.ceil(x + cw)), bottom = Math.min(h, Math.ceil(y + ch));
      if (right <= left || bottom <= top) continue;
      paper.drawImage(b, left, top, right - left, bottom - top, left, top, right - left, bottom - top);
      const frame = 1 - soft(clamp((p - 0.75) / 0.25));
      paper.fillStyle = `rgb(${WHITE} / ${0.55 * frame})`;
      paper.fillRect(x, y, cw, bar);
      paper.strokeStyle = `rgb(${WHITE} / ${0.4 * frame})`;
      paper.lineWidth = Math.max(1, bar / 8);
      paper.strokeRect(x, y, cw, ch);
    }
  },
  /** Back out of the room, until it is one lit window in a whole city. */
  window(paper, a, b, p, w, h, { pane }) {
    const [x, y, pw, ph] = pane, whole = Math.max(w / pw, h / ph), e = soft(p), by = whole ** (1 - e);
    const fx = (w / 2 - (x + pw / 2) * whole) / (1 - whole), fy = (h / 2 - (y + ph / 2) * whole) / (1 - whole); // the point that stays
    paper.drawImage(b, fx * (1 - by), fy * (1 - by), w * by, h * by);
    const left = fx + (x - fx) * by, top = fy + (y - fy) * by, wide = pw * by, tall = ph * by, fit = Math.max(wide / w, tall / h);
    paper.save();
    paper.beginPath();
    paper.rect(left, top, wide, tall);
    paper.clip();
    paper.globalAlpha = 1 - soft(clamp((p - 0.7) / 0.3));
    paper.drawImage(a, left + (wide - w * fit) / 2, top + (tall - h * fit) / 2, w * fit, h * fit);
    paper.restore();
  },
  /** Turned over like the hourglass it becomes. */
  turn(paper, a, b, p, w, h) {
    shutter(paper, p, 0.06, (q) => {
      const angle = Math.PI * (q < 0.5 ? 4 * q ** 3 : 4 * (q - 1) ** 3), fill = Math.cos(angle) + Math.abs(Math.sin(angle)) * Math.max(w / h, h / w);
      paper.save();
      paper.translate(w / 2, h / 2);
      paper.rotate(angle);
      paper.scale(fill, fill);
      paper.drawImage(q < 0.5 ? a : b, -w / 2, -h / 2);
      paper.restore();
    });
  },
  /** A voice: its bars grow until they are the picture. */
  voice(paper, a, b, p, w, h) {
    paper.drawImage(a, 0, 0);
    const count = w > h ? 45 : 21, step = w / count, white = 1 - soft(clamp((p - 0.25) / 0.45));
    for (let i = 0; i < count; i++) {
      const off = Math.abs(i / (count - 1) - 0.5) * 2, loud = (0.35 + 0.65 * Math.abs(Math.sin(i * 1.9) * Math.cos(i * 0.7))) * (1 - 0.75 * off);
      const small = 0.42 * loud * out(clamp(p / 0.3 - off * 0.5)), all = soft(clamp((p - 0.3 - 0.25 * off) / 0.45));
      const tall = Math.min(h, mix(small, 1, all) * h), wide = mix(0.5, 1, all) * step;
      if (tall < 1) continue;
      const x = Math.floor(i * step + (step - wide) / 2), size = Math.min(w - x, Math.ceil(wide) + 1), y = (h - tall) / 2;
      paper.drawImage(b, x, y, size, tall, x, y, size, tall);
      if (white) { paper.fillStyle = `rgb(${WHITE} / ${white})`; paper.fillRect(x, y, size, tall); }
    }
  },
  /** The quiet one, before the end: a slow push while one melts into the other. */
  melt(paper, a, b, p, w, h) {
    zoomed(paper, a, w, h, [0.5, 0.45], 1 + 0.2 * p * p);
    paper.globalAlpha = soft(p);
    zoomed(paper, b, w, h, [0.5, 0.45], 1 + 0.12 * (1 - p) ** 2);
    paper.globalAlpha = 1;
  },
};
export default CUTS;
