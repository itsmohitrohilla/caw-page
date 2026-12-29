// "Caw caw", made in the browser: a falling buzz, roughened, pushed through two throat-like filters.
let audio;
export function playCaw() {
  audio ??= new AudioContext();
  audio.resume();
  for (const [start, pitch] of [[0, 520], [0.36, 480]]) {
    const at = audio.currentTime + 0.02 + start;
    const end = at + 0.27;
    const voice = new OscillatorNode(audio, { type: 'sawtooth', frequency: pitch });
    voice.frequency.setValueAtTime(pitch * 0.8, at);
    voice.frequency.linearRampToValueAtTime(pitch * 1.12, at + 0.05);
    voice.frequency.exponentialRampToValueAtTime(pitch * 0.62, end);
    const rough = new OscillatorNode(audio, { type: 'square', frequency: 78 });
    const depth = new GainNode(audio, { gain: 0.38 });
    const throat = new GainNode(audio, { gain: 0.62 });
    rough.connect(depth).connect(throat.gain);
    const volume = new GainNode(audio, { gain: 0 });
    volume.gain.setValueAtTime(0.0001, at);
    volume.gain.exponentialRampToValueAtTime(0.5, at + 0.025);
    volume.gain.setValueAtTime(0.5, at + 0.12);
    volume.gain.exponentialRampToValueAtTime(0.0001, end);
    for (const [frequency, Q, gain] of [[1150, 3.5, 0.9], [2300, 5, 0.55]]) {
      const filter = new BiquadFilterNode(audio, { type: 'bandpass', frequency, Q });
      throat.connect(filter).connect(new GainNode(audio, { gain })).connect(volume);
    }
    voice.connect(throat);
    volume.connect(audio.destination);
    for (const node of [voice, rough]) { node.start(at); node.stop(end); }
  }
}

// ---- The sound of the film, made in the browser too, so nothing has to be fetched. Off until someone asks for it.
// What every shot sounds like while it is on: noise through a filter (frequency, loudness) and a hum (frequency, loudness).
const ROOMS = [
  [480, 0.06, 41, 0.01], // fire
  [900, 0.05, 55, 0.05], // tape machines
  [420, 0.02, 100, 0.012], // terminal
  [300, 0.015, 60, 0.006], // mouse
  [500, 0.03, 73, 0.03], // windows
  [240, 0.1, 49, 0.02], // city
  [2600, 0.012, 60, 0.004], // hourglass
  [260, 0.03, 60, 0.004], // laptop
  [700, 0.06, 98, 0.008], // flight
  [320, 0.05, 65, 0.07], // the Space key
];
// The moments in blender/film.py that make a noise. A shot runs from 0.16 before its number to 0.16 after the next.
const when = (shot, t) => (shot ? shot - 0.16 + t * 1.32 : t * 1.16);
const CUES = [
  ...[2, 17].flatMap((start) => [...'XXX XXXXXX'].flatMap((key, i) => (key === ' ' ? [] : [[when(2, (start + i + 0.5) / 36), 'key']]))),
  [when(2, 14 / 36), 'no'], [when(2, 29 / 36), 'no'],
  ...[0.3, 0.42, 0.78].map((t) => [when(3, t), 'click']),
  ...Array.from({ length: 28 }, (_, i) => [when(4, 0.02 + 0.8 * (i / 31) ** 0.9), 'pop']),
  ...Array.from({ length: 22 }, (_, i) => [when(6, 0.03 + i * 0.043), 'fall']),
  ...Array.from({ length: 26 }, (_, i) => [when(0, 0.03 + ((i * 0.618) % 1) * 0.94), 'crackle']),
  ...Array.from({ length: 12 }, (_, i) => [when(7, 0.08 + i * 0.075), 'voice']),
  ...Array.from({ length: 7 }, (_, i) => [when(8, 0.1 + i * 0.13), 'wing']),
  [when(8, 0.2), 'caw'], [when(9, 0.35), 'space'],
  // The changes between the scenes (src/cuts.js).
  ...[1, 3, 5, 6, 8].map((cut) => [cut - 0.1, 'rush']), [1.88, 'click'], [3.86, 'click'],
].sort((a, b) => a[0] - b[0]);
// How long a phone buzzes, in milliseconds, and how hard the picture shakes.
const FEEL = { key: [8, 0.12], no: [[60, 40, 60], 1], click: [18, 0.6], pop: [6, 0.1], space: [90, 0.8], caw: [30, 0] };

export function createScore() {
  let on = false, out, air, airFilter, hum, humTone, white;
  let before = 0, shake = 0, told = performance.now();

  function build() {
    audio ??= new AudioContext();
    out = new GainNode(audio, { gain: 0 });
    out.connect(audio.destination);
    const buffer = new AudioBuffer({ length: audio.sampleRate * 2, sampleRate: audio.sampleRate });
    const data = buffer.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    white = buffer;
    const loop = new AudioBufferSourceNode(audio, { buffer, loop: true });
    airFilter = new BiquadFilterNode(audio, { type: 'lowpass', frequency: 400 });
    air = new GainNode(audio, { gain: 0 });
    loop.connect(airFilter).connect(air).connect(out);
    humTone = new OscillatorNode(audio, { type: 'triangle', frequency: 55 });
    hum = new GainNode(audio, { gain: 0 });
    humTone.connect(hum).connect(out);
    document.addEventListener('visibilitychange', () => { if (document.hidden) audio.suspend(); else audio.resume(); });
    loop.start();
    humTone.start();
  }
  /** A short burst: of noise around a frequency, or of a tone gliding to another. */
  function burst(volume, length, { noise, Q = 1, tone, to = tone, type = 'sine', late = 0 }) {
    const at = audio.currentTime + late, gain = new GainNode(audio, { gain: 0 });
    gain.gain.setValueAtTime(volume, at);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + length);
    const source = noise ? new AudioBufferSourceNode(audio, { buffer: white }) : new OscillatorNode(audio, { type, frequency: tone });
    if (noise) source.connect(new BiquadFilterNode(audio, { type: 'bandpass', frequency: noise, Q })).connect(gain);
    else { source.frequency.setValueAtTime(tone, at); source.frequency.exponentialRampToValueAtTime(to, at + length); source.connect(gain); }
    gain.connect(out);
    if (noise) source.start(at, Math.random() * 1.5); else source.start(at);
    source.stop(at + length);
  }
  const PLAY = {
    key() { burst(0.5, 0.05, { noise: 2400 + Math.random() * 900, Q: 1.5 }); burst(0.18, 0.07, { tone: 190, to: 90 }); },
    no() { burst(0.13, 0.32, { tone: 122, to: 118, type: 'square' }); },
    click() { burst(0.9, 0.025, { noise: 3200, Q: 2 }); burst(0.25, 0.05, { tone: 240, to: 120 }); burst(0.6, 0.02, { noise: 4300, Q: 2, late: 0.09 }); },
    pop() { const tone = 420 + Math.random() * 420; burst(0.09, 0.09, { tone, to: tone * 1.6 }); },
    fall() { burst(0.22, 0.05, { noise: 3000 + Math.random() * 3000, Q: 6 }); },
    crackle() { burst(0.2 + Math.random() * 0.5, 0.02 + Math.random() * 0.03, { noise: 1200 + Math.random() * 3000, Q: 1 }); },
    voice() { const tone = 130 + Math.random() * 60; burst(0.12, 0.2, { tone, to: tone * 0.86, type: 'triangle' }); burst(0.05, 0.18, { noise: 700 + Math.random() * 900, Q: 5 }); },
    wing() { burst(0.5, 0.26, { noise: 380, Q: 0.8 }); },
    rush() {
      const at = audio.currentTime, gain = new GainNode(audio, { gain: 0 }), filter = new BiquadFilterNode(audio, { type: 'bandpass', frequency: 250, Q: 0.9 }), source = new AudioBufferSourceNode(audio, { buffer: white });
      gain.gain.linearRampToValueAtTime(0.5, at + 0.38);
      gain.gain.linearRampToValueAtTime(0, at + 0.95);
      filter.frequency.exponentialRampToValueAtTime(1900, at + 0.4);
      filter.frequency.exponentialRampToValueAtTime(300, at + 0.95);
      source.connect(filter).connect(gain).connect(out);
      source.start(at, Math.random());
      source.stop(at + 1);
    },
    space() { burst(0.8, 0.5, { tone: 95, to: 38 }); burst(0.4, 0.05, { noise: 1500 }); },
    caw: playCaw,
  };
  return {
    toggle() {
      on = !on;
      if (on && !out) build();
      if (on) audio.resume();
      out.gain.setTargetAtTime(on ? 0.8 : 0, audio.currentTime, 0.12);
      return on;
    },
    /** Where the film is, in shots, and how far the yellow has opened. Gives back how hard the picture shakes. */
    at(whole, open) {
      const now = performance.now(), dt = (now - told) / 1000;
      told = now;
      shake = Math.max(0, shake - dt * 5);
      // Only going forward, and not for a jump over half the film.
      if (whole > before && whole - before < 0.5 && open < 1) {
        for (const [moment, kind] of CUES) {
          if (moment <= before || moment > whole) continue;
          const [buzz, push] = FEEL[kind] ?? [0, 0];
          shake = Math.max(shake, push);
          if (!on) continue;
          PLAY[kind]();
          if (buzz) navigator.vibrate?.(buzz);
        }
      }
      before = whole;
      if (out) {
        const [cut, noise, tone, level] = ROOMS[Math.min(ROOMS.length - 1, Math.floor(whole))], quiet = open < 1 && !document.hidden ? 1 - open : 0;
        airFilter.frequency.setTargetAtTime(cut, audio.currentTime, 0.4);
        air.gain.setTargetAtTime(noise * quiet, audio.currentTime, 0.4);
        humTone.frequency.setTargetAtTime(tone, audio.currentTime, 0.3);
        hum.gain.setTargetAtTime(level * quiet, audio.currentTime, 0.4);
      }
      return shake > 0.02 ? shake : 0;
    },
  };
}
