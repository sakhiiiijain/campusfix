// Small sounds made on the spot, no audio files. Silent until someone presses the sound button.
const sfx = (() => {
  let air = null;
  let on = false;
  let noise = null;
  const tone = (from, to, time, { type = "sine", gain = 0.16, delay = 0 } = {}) => {
    if (!on) return;
    const at = air.currentTime + delay;
    const wave = air.createOscillator();
    const loud = air.createGain();
    wave.type = type;
    wave.frequency.setValueAtTime(from, at);
    wave.frequency.exponentialRampToValueAtTime(to, at + time);
    loud.gain.setValueAtTime(gain, at);
    loud.gain.exponentialRampToValueAtTime(0.0008, at + time);
    wave.connect(loud).connect(air.destination);
    wave.start(at);
    wave.stop(at + time);
  };
  const hiss = (pitch, time, gain = 0.1) => {
    if (!on) return;
    const source = air.createBufferSource();
    const filter = air.createBiquadFilter();
    const loud = air.createGain();
    source.buffer = noise;
    filter.type = "bandpass";
    filter.frequency.value = pitch;
    loud.gain.setValueAtTime(gain, air.currentTime);
    loud.gain.exponentialRampToValueAtTime(0.0008, air.currentTime + time);
    source.connect(filter).connect(loud).connect(air.destination);
    source.start(0, Math.random());
    source.stop(air.currentTime + time);
  };
  const SCALE = [392, 440, 523, 587, 659, 784];
  let brushed = 0;
  const play = {
    pop: () => tone(320, 780, 0.12),
    knock: (force) => tone(90 + Math.random() * 130, 50, 0.13, { type: "triangle", gain: Math.min(0.3, force / 70) }),
    squeak: () => { tone(900, 1500, 0.09, { type: "square", gain: 0.035 }); tone(1500, 850, 0.11, { type: "square", gain: 0.035, delay: 0.09 }); },
    wrench: () => [0, 0.2, 0.4].forEach((delay) => tone(1300, 700, 0.05, { type: "square", gain: 0.03, delay })),
    fixed: (n = 0) => { tone(SCALE[n % 6], SCALE[n % 6], 0.3); tone(SCALE[n % 6] * 1.5, SCALE[n % 6] * 1.5, 0.4, { delay: 0.1 }); },
    win: () => SCALE.forEach((note, i) => tone(note, note, 0.35, { delay: i * 0.08, type: "triangle" })),
    bark: () => { tone(420, 170, 0.12, { type: "sawtooth", gain: 0.09 }); tone(450, 170, 0.13, { type: "sawtooth", gain: 0.09, delay: 0.2 }); },
    meow: () => { tone(520, 880, 0.2, { type: "triangle" }); tone(880, 430, 0.35, { type: "triangle", delay: 0.2 }); },
    brush: () => { const now = performance.now(); if (now - brushed > 90) { brushed = now; hiss(2600, 0.14, 0.12); } },
    door: () => { tone(120, 45, 0.35, { type: "triangle", gain: 0.3 }); hiss(400, 0.3); },
  };
  const button = document.getElementById("sound");
  button?.addEventListener("click", async () => {
    if (!air) {
      air = new AudioContext();
      noise = air.createBuffer(1, air.sampleRate * 2, air.sampleRate);
      const data = noise.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    }
    await air.resume();
    on = !on;
    button.setAttribute("aria-pressed", on);
    play.fixed(2);
  });
  document.addEventListener("visibilitychange", () => air && (document.hidden ? air.suspend() : air.resume()));
  return play;
})();
window.sfx = sfx;
