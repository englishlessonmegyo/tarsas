// Festive Christmas Sound Effects (Sleigh bells, celesta chimes, ladder fanfare, descending snow slide)

window.SFX = (function () {
  let ctx = null;
  let enabled = true;
  let onStatusChange = null;

  function ensureContext() {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      ctx = new AC();
    }
    return ctx;
  }

  function notify() {
    if (onStatusChange) {
      onStatusChange({ enabled, unlocked: Boolean(ctx && ctx.state === "running") });
    }
  }

  // Must be called synchronously inside a user click/tap handler for Safari/Chrome!
  function unlock() {
    const c = ensureContext();
    if (!c) return false;
    try {
      if (c.state === "suspended") {
        c.resume().then(notify).catch(() => {});
      }
      const buf = c.createBuffer(1, 1, 22050);
      const src = c.createBufferSource();
      src.buffer = buf;
      src.connect(c.destination);
      src.start(0);
      notify();
      return true;
    } catch (_) {
      return false;
    }
  }

  function setEnabled(val) {
    enabled = Boolean(val);
    if (enabled) unlock();
    notify();
  }

  function isEnabled() {
    return enabled;
  }

  function isReady() {
    return Boolean(ctx && ctx.state === "running");
  }

  function bindStatus(cb) {
    onStatusChange = cb;
    notify();
  }

  function tone(freq, startOffset, duration, type = "sine", gainPeak = 0.2, endFreq = null) {
    if (!enabled) return;
    const c = ensureContext();
    if (!c || c.state !== "running") return;
    const t0 = c.currentTime + startOffset;
    const osc = c.createOscillator();
    const g = c.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, t0);
    if (endFreq !== null) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, endFreq), t0 + duration);
    }
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.linearRampToValueAtTime(gainPeak, t0 + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0008, t0 + duration);
    osc.connect(g);
    g.connect(c.destination);
    osc.start(t0);
    osc.stop(t0 + duration + 0.02);
  }

  // Bright metallic sleigh-bell jingle shimmer
  function sleighJingle(startOffset = 0, dur = 0.14, gainPeak = 0.08) {
    if (!enabled) return;
    const c = ensureContext();
    if (!c || c.state !== "running") return;
    const freqs = [2637, 3520, 4186]; // E7, A7, C8 bell overtones
    freqs.forEach((f, idx) => {
      tone(f, startOffset + idx * 0.008, dur, "sine", gainPeak / (idx + 1));
    });
  }

  function playDice() {
    // Festive sleigh-bell shake + landing celesta bell
    const offsets = [0, 0.07, 0.14, 0.22, 0.31, 0.42];
    offsets.forEach((off, i) => {
      sleighJingle(off, 0.11, 0.09);
      tone(440 + (i % 3) * 80, off, 0.05, "triangle", 0.12);
    });
    tone(659.25, 0.54, 0.22, "sine", 0.22); // E5 landing chime
    tone(1318.5, 0.54, 0.18, "sine", 0.08);
  }

  function playStep(stepIdx = 0) {
    // Jingle-bell + celesta step notes (plays a bright festive phrase as pawn hops!)
    const scale = [659.25, 659.25, 783.99, 523.25, 587.33, 659.25]; // E5 E5 G5 C5 D5 E5!
    const f = scale[stepIdx % scale.length];
    tone(f, 0, 0.20, "sine", 0.22);
    tone(f * 2, 0, 0.14, "triangle", 0.07);
    sleighJingle(0.005, 0.09, 0.07);
  }

  function playLadder() {
    // Joyful ascending Christmas glockenspiel fanfare
    const notes = [523.25, 659.25, 783.99, 1046.5, 1318.5];
    notes.forEach((f, i) => {
      tone(f, i * 0.085, 0.28, "sine", 0.22);
      sleighJingle(i * 0.085, 0.12, 0.07);
    });
  }

  function playSnake() {
    // Festive descending snow-slide chime + minor sleigh drop
    const notes = [783.99, 698.46, 587.33, 493.88, 392.00];
    notes.forEach((f, i) => {
      tone(f, i * 0.09, 0.24, "triangle", 0.18);
    });
    tone(520, 0.05, 0.55, "sine", 0.14, 165);
    sleighJingle(0.02, 0.18, 0.06);
  }

  function playCard() {
    // Sparkling Christmas gift-box chime
    tone(783.99, 0, 0.18, "sine", 0.20);
    tone(1046.5, 0.09, 0.30, "sine", 0.24);
    sleighJingle(0.08, 0.16, 0.09);
  }

  function playCorrect() {
    // Cheerful Christmas bell chord (C5-E5-G5-C6)
    [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => {
      tone(f, i * 0.07, 0.28, "sine", 0.20);
    });
    sleighJingle(0.18, 0.22, 0.09);
  }

  function playWrong() {
    // Soft descending winter-bell drop
    tone(392.0, 0, 0.20, "triangle", 0.18);
    tone(349.23, 0.14, 0.22, "triangle", 0.18);
    tone(293.66, 0.28, 0.34, "triangle", 0.20);
    sleighJingle(0.0, 0.10, 0.05);
  }

  return {
    unlock,
    setEnabled,
    isEnabled,
    isReady,
    bindStatus,
    playDice,
    playStep,
    playLadder,
    playSnake,
    playCard,
    playCorrect,
    playWrong,
  };
})();
