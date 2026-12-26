// The headline as real 3D letters. The h1 stays in the page and lays them out: every letter sits exactly on its own text.
import { ExtrudeGeometry, Group, Mesh, MeshPhysicalMaterial } from 'three';
import { SVGLoader } from 'three/addons/loaders/SVGLoader.js';
import font from './letters.json';

const DEEP = 0.2, ROUND = 0.032; // shares of the font size; rounder than this closes the e

function shapeOf(letter) {
  const { paths } = new SVGLoader().parse(`<svg xmlns="http://www.w3.org/2000/svg"><path d="${font.glyphs[letter]}"/></svg>`);
  const shape = new ExtrudeGeometry(paths.flatMap((path) => path.toShapes()), {
    depth: (DEEP - ROUND * 2) * font.em, curveSegments: 10, bevelThickness: ROUND * font.em, bevelSize: ROUND * font.em, bevelOffset: -ROUND * font.em, bevelSegments: 7,
  });
  shape.scale(1 / font.em, 1 / font.em, 1 / font.em);
  shape.computeBoundingBox();
  const { min, max } = shape.boundingBox;
  const middle = { x: (min.x + max.x) / 2, y: (min.y + max.y) / 2 };
  shape.translate(-middle.x, -middle.y, -DEEP);
  return { shape, middle };
}

export function createLetters(title, calm) {
  const object = new Group();
  const paint = new MeshPhysicalMaterial({ color: '#0a0a0c', roughness: 0.42, specularIntensity: 0.6 });
  const shapes = {};
  const letters = [];
  const words = document.createTreeWalker(title, NodeFilter.SHOW_TEXT);
  while (words.nextNode()) {
    [...words.currentNode.data].forEach((letter, i) => {
      if (!font.glyphs[letter]) return;
      const { shape, middle } = (shapes[letter] ??= shapeOf(letter));
      const range = document.createRange();
      range.setStart(words.currentNode, i);
      range.setEnd(words.currentNode, i + 1);
      const mesh = new Mesh(shape, paint);
      object.add(mesh);
      letters.push({ letter, range, middle, mesh, wait: Infinity, up: 0, rise: 0, side: 0, slide: 0, lean: 0, turn: 0, roll: 0, spin: 0, home: calm });
    });
  }

  let em = 0, shaking = false, loud = 0, time = 0;
  function measure() {
    em = parseFloat(getComputedStyle(title).fontSize);
    const from = title.getBoundingClientRect();
    // Where the h1 is laid out, whatever animation moves it now.
    let left = 0, top = 0;
    for (let el = title; el; el = el.offsetParent) { left += el.offsetLeft; top += el.offsetTop; }
    for (const one of letters) {
      const box = one.range.getBoundingClientRect();
      one.x = left + box.left - from.left + one.middle.x * em;
      one.y = top + box.top - from.top + box.height * font.baseline - one.middle.y * em;
    }
  }
  measure();
  new ResizeObserver(measure).observe(title);
  document.fonts.ready.then(measure);

  const hop = (one, wait, push) => { if (one.home) { one.wait = wait; one.push = push; } };
  return {
    object,
    /** They shoot out of the mouth, one after the other, and settle on the line. */
    speak(from) {
      letters.forEach((one, i) => {
        one.side = from.x + innerWidth / 2 - one.x;
        one.up = from.y - innerHeight / 2 + one.y - scrollY;
        one.far = Math.hypot(one.side, one.up);
        one.roll = (i % 2 ? 1 : -1) * 0.9;
        one.wait = i * 0.035;
        one.push = 0;
      });
    },
    /** While Space is held the words tremble with the voice. */
    shake(on) { shaking = on && !calm; },
    /** A caw at x runs through the line as a wave. */
    wave(x) { if (!calm) for (const one of letters) hop(one, Math.abs(one.x - x) / innerWidth * 0.55, 1); },
    /** The visitor typed a letter that is in the line. */
    type(key) { for (const one of letters) if (one.letter.toLowerCase() === key.toLowerCase()) hop(one, 0, 1); },
    /** Returns whether any of them can be seen. */
    frame(dt, pointer, vw, vh) {
      const seen = letters.at(-1).y - scrollY > -em * 2;
      object.visible = seen;
      if (!seen) return false;
      time += dt;
      loud += ((shaking ? 1 : 0) - loud) * (1 - Math.exp(-dt * 12));
      for (const one of letters) {
        const { mesh } = one;
        if ((one.wait -= dt) <= 0) {
          if (one.push) { one.rise += em * 3.4 * one.push; one.spin += (one.x > vw / 2 ? -1 : 1) * 2.2; }
          one.wait = Infinity;
          one.moving = one.home = true;
        }
        // Small steps keep the springs steady when a frame is late.
        for (let left = one.moving ? dt : 0; left > 1e-6; left -= 1 / 120) {
          const t = Math.min(left, 1 / 120);
          one.rise += (-one.up * 150 - one.rise * 14) * t;
          one.up += one.rise * t;
          one.slide += (-one.side * 150 - one.slide * 14) * t;
          one.side += one.slide * t;
          one.spin += (-one.roll * 120 - one.spin * 13) * t;
          one.roll += one.spin * t;
        }
        // Near the pointer a letter turns to face it and swells a little.
        const y = one.y - scrollY;
        const dx = pointer.x - one.x, dy = pointer.y - y;
        const near = calm || !pointer.mouse ? 0 : Math.exp(-(dx * dx + dy * dy) / (em * em * 2.2));
        const ease = 1 - Math.exp(-dt * 9);
        one.turn += (near * Math.max(-1, Math.min(1, dx / em)) * 0.7 - one.turn) * ease;
        one.lean += (near * Math.max(-1, Math.min(1, dy / em)) * 0.6 - one.lean) * ease;
        one.swell = (one.swell ?? 0) + (near * 0.1 - (one.swell ?? 0)) * ease;
        mesh.visible = one.home;
        // Small in the mouth, full size on the line.
        const grown = one.far ? Math.max(0.12, 1 - Math.hypot(one.side, one.up) / one.far) : 1;
        const buzz = loud * em * 0.028;
        mesh.position.set(one.x - vw / 2 + one.side + buzz * Math.sin(time * 71 + one.x), vh / 2 - y + one.up + buzz * Math.sin(time * 83 + one.x * 2), 0);
        mesh.rotation.set(one.lean, one.turn, one.roll);
        mesh.scale.setScalar(em * (1 + one.swell) * (one.far && one.home ? Math.min(1, grown * 1.15) : 1));
      }
      return true;
    },
  };
}
