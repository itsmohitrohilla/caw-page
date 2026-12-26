import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { clone } from 'three/addons/utils/SkeletonUtils.js';

const { sin, cos, max, min, PI } = Math;
const rad = PI / 180;
const LEG = 167 / 795; // hip to ankle, same as blender/crow3d.py
const SOLE = 11.5 / 795;
const HINGE = new THREE.Vector3(cos(18.9 * rad), sin(18.9 * rad), 0); // top edge of the wing
const Z = new THREE.Vector3(0, 0, 1);

// Degrees. Zero body pitch is the logo itself. y is the hip height; null keeps the feet planted.
// legR/legL swing forward from straight down, footR/footL are measured against the ground,
// spread turns the toes from flat on the ground to facing the viewer,
// apart slides the far leg down inside the belly, which is how the logo shows both.
const POSES = {
  stand: { y: null, pitch: -26, head: 10, beak: 0.2, legR: -8, legL: -8, footR: 0, footL: 0, spread: 0, apart: 0, wing: 0, shut: 0 },
  logo: { y: 0.343, pitch: 0, head: 0, beak: 1, legR: 73, legL: 73, footR: -13, footL: -16, spread: 80, apart: 1, wing: 0, shut: 0 },
  call: { y: 0.343, pitch: -12, head: -6, beak: 0.5, legR: 73, legL: 73, footR: -13, footL: -16, spread: 80, apart: 1, wing: 0, shut: 0 },
  fly: { y: 0.42, pitch: -40, head: 22, beak: 0.45, legR: -48, legL: -34, footR: -85, footL: -70, spread: 0, apart: 0, wing: 1, shut: 0 },
  peek: { y: null, pitch: -52, head: -8, beak: 0.12, legR: 4, legL: 4, footR: 0, footL: 0, spread: 0, apart: 0, wing: 0.12, shut: 0 },
  peck: { y: null, pitch: -74, head: -34, beak: 0, legR: 6, legL: 6, footR: 0, footL: 0, spread: 0, apart: 0, wing: 0.2, shut: 0 },
  sleep: { y: 0.245, pitch: -12, head: -26, beak: 0, legR: 82, legL: 70, footR: 40, footL: 30, spread: 10, apart: 0, wing: 0, shut: 1 },
};

let model;

/** Every crow is the logo's: black, smooth, yellow eye. */
export async function createCrow({ body = '#010102', line = '#ffd628' } = {}) {
  model ??= new GLTFLoader().loadAsync('/world/crow.glb?v=5').then(({ scene }) => {
    scene.traverse((o) => o.geometry?.computeVertexNormals()); // left out of the file to save 100 KB
    return scene;
  });
  const object = clone(await model);
  const paint = {
    ink: new THREE.MeshPhysicalMaterial({ color: body, roughness: 0.5, specularIntensity: 0.55 }),
    // Half of it is its own light, so it keeps its colour in the sun.
    yolk: new THREE.MeshStandardMaterial({ color: new THREE.Color(line).multiplyScalar(0.3), emissive: line, emissiveIntensity: 0.6, roughness: 0.6 }),
    light: new THREE.MeshBasicMaterial({ color: line }),
  };
  const n = {};
  object.traverse((o) => {
    n[o.name] = o;
    if (!o.isMesh) return;
    o.material = /^eye/.test(o.name) ? paint.light : paint[o.material.name];
    o.frustumCulled = false; // the skin's bounds do not follow its bones
  });
  n.wingL.scale.set(1, 1, -1);
  for (const f of [n.footR, n.footL]) f.rotation.order = 'ZXY';

  // Both eyes are one mesh: this is the middle of the near one.
  const eyeSpot = new THREE.Vector3();
  const dots = n.eyeOpen.geometry.attributes.position;
  for (let i = 0; i < dots.count; i++) if (dots.getZ(i) > 0) eyeSpot.x += dots.getX(i) * 2 / dots.count, eyeSpot.y += dots.getY(i) * 2 / dots.count, eyeSpot.z += dots.getZ(i) * 2 / dots.count;

  let pose = POSES.stand;
  let flapping = false, kicking = false, beakAmount = null;
  let stride = 0, walking = 0;
  let time = 0, cawTime = 1, shutLeft = 0, nextBlink = 2, nextTilt = 3;
  const aim = { yaw: 0, nod: 0, tilt: 0 };
  const springs = {};
  const spring = (key, target, dt, stiffness = 110, damping = 0.62) => {
    const s = (springs[key] ??= { x: target, v: 0 });
    s.v += ((target - s.x) * stiffness - s.v * 2 * damping * stiffness ** 0.5) * dt;
    return (s.x += s.v * dt);
  };
  const euler = new THREE.Euler(0, 0, 0, 'YXZ');
  const unpitch = new THREE.Quaternion();
  const levelWing = new THREE.Quaternion();

  function step(dt) {
    time += dt;
    cawTime += dt;
    const p = {};
    for (const key in pose) p[key] = spring(key, pose[key] ?? LEG * cos(pose.legR * rad) + SOLE, dt);
    const asleep = pose.shut;

    if ((nextTilt -= dt) < 0) {
      aim.tilt = asleep || aim.tilt ? 0 : (Math.random() - 0.5) * 26;
      nextTilt = 1 + Math.random() * 3;
    }
    if ((nextBlink -= dt) < 0) api.blink();
    shutLeft -= dt;
    const shut = p.shut > 0.5 || shutLeft > 0;
    n.eyeShut.visible = shut;
    n.eyeOpen.visible = !shut;

    const beat = [0, 0.36].map((t) => (cawTime - t) / 0.26).find((u) => u >= 0 && u < 1);
    const shout = beat === undefined ? 0 : sin(PI * beat) ** 0.6;
    const cawing = cawTime < 0.62;
    const open = cawing ? 0.1 + 1.05 * shout : spring('mouth', beakAmount ?? pose.beak, dt, 260);
    n.beakTop.rotation.z = -24 * rad * (1 - open);
    n.beakBottom.rotation.z = 24 * rad * (1 - open);

    const flap = spring('flap', flapping || pose.wing === 1 ? 1 : 0, dt);
    // The downstroke is quicker than the upstroke; body, head and legs answer it a little later.
    const stroke = time * 21;
    const beatWing = sin(stroke + 0.45 * sin(stroke));
    const answer = flap * sin(stroke - 1.1);
    const drift = flap * sin(time * 1.7);
    const squash = (asleep ? 0.03 * sin(time * 1.6) : 0.012 * sin(time * 2.6)) + 0.09 * (cawing ? sin(PI * 2 * ((cawTime % 0.36) / 0.36)) : 0);
    const yaw = spring('yaw', asleep ? 0 : aim.yaw, dt, 90, 0.75);
    const nod = spring('nod', asleep ? 0 : aim.nod, dt, 90, 0.75);
    const tilt = spring('tilt', asleep ? 0 : aim.tilt, dt, 60);

    const walk = spring('walk', walking, dt);
    stride += dt * 13 * max(walk, 0);
    n.crow.position.y = p.y + walk * 0.035 * Math.abs(sin(stride)) + (pose.wing === 1 ? 0.045 : 0.012) * answer + 0.03 * drift + (pose.y ? 0 : 0.05 * shout);
    n.body.quaternion.setFromEuler(euler.set((drift * 7 + walk * 7 * sin(stride)) * rad, yaw * 9 * rad, (p.pitch + answer * 3 + shout * 7) * rad));
    n.body.scale.set(1 + squash / 2, 1 - squash, 1 + squash / 2);
    // Yaw and tilt the head in the world's axes, whatever the body pitch is.
    const pitch = p.pitch + p.head + nod * 14 + shout * 12 - answer * 2;
    n.head.quaternion.setFromEuler(euler.set(tilt * rad, yaw * 28 * rad, pitch * rad))
      .premultiply(unpitch.setFromAxisAngle(Z, -p.pitch * rad));

    const lift = (p.wing * (1 - flap) * 90 + flap * (96 + 60 * beatWing) + shout * (1 - flap) * 30) * rad;
    levelWing.setFromAxisAngle(Z, flap * 20 * rad);
    n.wingR.quaternion.setFromAxisAngle(HINGE, -lift).premultiply(levelWing);
    n.wingL.quaternion.setFromAxisAngle(HINGE, lift).premultiply(levelWing);
    const span = 1 + 0.5 * min(flap, 1);
    n.wingR.scale.set(span, span, span);
    n.wingL.scale.set(span, span, -span);

    n.legL.position.x = (-118 / 795) * p.apart;
    n.legL.position.y = (-100 / 795) * p.apart;
    const kick = spring('kick', kicking ? 1 : 0, dt);
    for (const [side, phase] of [['R', 0], ['L', 2.4]]) {
      const leg = p['leg' + side] + kick * 20 * sin(time * 11 + phase) + answer * 9 * (side === 'R' ? 1 : 0.6)
        + walk * 34 * sin(stride + (side === 'R' ? 0 : PI));
      n['leg' + side].rotation.z = leg * rad;
      n['foot' + side].rotation.set(p.spread * rad, 0, (p['foot' + side] - leg + kick * 16 * sin(time * 11 + phase + 1)) * rad);
    }
  }

  const api = {
    object,
    /** The middle of its eye, in the scene. */
    eye(at) { return n.eyeOpen.localToWorld(at.copy(eyeSpot)); },
    /** Where its voice comes from, in the scene. */
    mouth: (at) => n.beakTop.getWorldPosition(at),
    update(dt) {
      // Springs need small steps; a returning background tab must not catch up for minutes.
      for (let left = min(dt, 0.25); left > 1e-6; left -= 1 / 60) step(min(left, 1 / 60));
    },
    /** -1..1 each: x toward the right of a viewer in front of the crow, y up. */
    look(x, y) {
      aim.yaw = max(-1, min(1, x));
      aim.nod = max(-1, min(1, y));
    },
    /** 0 shut, 1 as wide as the logo, null gives the beak back to the pose. */
    beak(amount) { beakAmount = amount; },
    caw() { cawTime = 0; },
    blink() {
      shutLeft = 0.13;
      nextBlink = 2 + Math.random() * 3.5;
    },
    flap(on) { flapping = on; },
    kick(on) { kicking = on; },
    /** 0 stands, 1 walks briskly. */
    walk(amount) { walking = amount; },
    setPose(name) {
      if (!POSES[name]) throw new Error(`Unknown crow pose: ${name}`);
      pose = POSES[name];
    },
  };
  step(0);
  return api;
}

/** Open sky: one big soft light above, a little ground below. Black shows its shape only by what it reflects. */
export function lightCrow(scene, renderer) {
  const sky = new THREE.Scene();
  const dome = new THREE.Mesh(new THREE.SphereGeometry(10, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide,
    vertexShader: 'varying vec3 d; void main() { d = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `varying vec3 d; void main() {
      vec3 n = normalize(d);
      float up = smoothstep(.1, 1., n.y), window = smoothstep(.72, .97, dot(n, normalize(vec3(-.55, .75, .5))));
      gl_FragColor = vec4(vec3(.08) + up * .4 + window * 4., 1.); }`,
  }));
  sky.add(dome);
  const maker = new THREE.PMREMGenerator(renderer);
  scene.environment = maker.fromScene(sky, 0.03).texture;
  maker.dispose();
  const sun = new THREE.DirectionalLight('#ffffff', 2);
  sun.position.set(-2, 5, 4);
  scene.add(sun);
}

let blot;
/** A soft round shadow for the ground under a crow, one unit wide. */
export function shadow() {
  if (!blot) {
    const canvas = Object.assign(document.createElement('canvas'), { width: 128, height: 128 });
    const c = canvas.getContext('2d');
    const fade = c.createRadialGradient(64, 64, 0, 64, 64, 64);
    fade.addColorStop(0, 'rgb(20 24 40 / .34)');
    fade.addColorStop(0.45, 'rgb(20 24 40 / .16)');
    fade.addColorStop(1, 'rgb(20 24 40 / 0)');
    c.fillStyle = fade;
    c.fillRect(0, 0, 128, 128);
    blot = new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(canvas), transparent: true, depthWrite: false });
    blot.map.colorSpace = THREE.SRGBColorSpace;
  }
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), blot.clone());
  mesh.renderOrder = -1;
  return mesh;
}
