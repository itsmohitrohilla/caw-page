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
