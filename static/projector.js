// Classroom Projector / Whiteboard Live View with step-by-step pawn hop simulation

(function () {
  const $ = (id) => document.getElementById(id);
  let lastState = null;
  let sse = null;
  let sseReconnectTimer = null;
  let refreshInFlight = false;
  let refreshQueued = false;
  let lastVersion = 0;
  let timerInterval = null;
  let isAnimatingRoll = false;
  let isAnimatingBonus = false;
  let lastAnimatedRollId = null;
  let lastAnimatedBonusId = null;
  let lastSoundedCardId = null;
  let lastSoundedResultId = null;

  function escapeHtml(str) {
    return String(str || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function applyState(data) {
    if (!data) return;
    if (lastState && data.version && data.version < lastVersion) return;
    lastState = data;
    lastVersion = data.version;

    const lr = data.lastRoll;
    const qr = data.lastQuestionResult;
    const qm = qr && qr.move ? qr.move : null;

    const isFreshRoll = lr && lr.id !== lastAnimatedRollId && (Date.now() / 1000 - (lr.ts || 0)) < 12;
    const isFreshBonus = qm && qm.id !== lastAnimatedBonusId && (Date.now() / 1000 - (qm.ts || 0)) < 12;

    if (isFreshRoll && !isAnimatingRoll && !isAnimatingBonus) {
      lastAnimatedRollId = lr.id;
      isAnimatingRoll = true;
      $("proj-dice").textContent = String(lr.roll);
      if (window.SFX) window.SFX.playDice();
      render();
      BoardRenderer.animateRoll(
        $("projector-board"),
        data.board,
        () => (lastState ? lastState.teams : []),
        null,
        lr,
        (stepMsg) => {
          $("proj-roll-text").textContent = stepMsg;
        },
        () => {
          isAnimatingRoll = false;
          render();
        }
      );
    } else if (isFreshBonus && !isAnimatingRoll && !isAnimatingBonus) {
      lastAnimatedBonusId = qm.id;
      isAnimatingBonus = true;
      render();
      setTimeout(() => {
        BoardRenderer.animateRoll(
          $("projector-board"),
          data.board,
          () => (lastState ? lastState.teams : []),
          null,
          qm,
          (stepMsg) => {
            $("proj-roll-text").textContent = stepMsg;
          },
          () => {
            isAnimatingBonus = false;
            render();
          }
        );
      }, 200);
    } else {
      if (lr && !lastAnimatedRollId) lastAnimatedRollId = lr.id;
      if (qm && !lastAnimatedBonusId) lastAnimatedBonusId = qm.id;
      render();
    }
  }

  async function refresh() {
    if (refreshInFlight) {
      refreshQueued = true;
      return;
    }
    refreshInFlight = true;
    try {
      const res = await fetch("/api/state", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      applyState(data);
    } catch (_) {
    } finally {
      refreshInFlight = false;
      if (refreshQueued) {
        refreshQueued = false;
        refresh();
      }
    }
  }

  function scheduleSSEReconnect() {
    if (sseReconnectTimer) return;
    sseReconnectTimer = setTimeout(() => {
      sseReconnectTimer = null;
      connectSSE();
    }, 1800);
  }

  function connectSSE() {
    if (sseReconnectTimer) {
      clearTimeout(sseReconnectTimer);
      sseReconnectTimer = null;
    }
    if (sse) {
      try { sse.close(); } catch (_) {}
    }
    sse = new EventSource("/api/events");
    sse.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.state) {
          applyState(msg.state);
        } else if (msg.version && msg.version !== lastVersion) {
          refresh();
        }
      } catch (_) {}
    };
    sse.onerror = () => {
      if (sse && sse.readyState === EventSource.CLOSED) {
        scheduleSSEReconnect();
      }
    };
  }

  function render() {
    if (!lastState) return;
    $("proj-round").textContent = `Round ${lastState.roundNumber}`;
    const joinAddr = lastState.publicUrl || window.location.origin;
    $("proj-join-url").textContent = `Join: ${joinAddr}`;
    $("proj-room-code").textContent = `Code: ${lastState.roomCode}`;
    $("proj-q-count").textContent = `Cards: ${lastState.questionStats.used} / ${lastState.questionStats.total}`;

    const isAnimatingMove = isAnimatingRoll || isAnimatingBonus;
    if (!isAnimatingMove) {
      BoardRenderer.render($("projector-board"), lastState.board, lastState.teams, null);
    }

    // Phase & Turn banner
    const phaseEl = $("proj-phase");
    const activeTeam = (lastState.teams || []).find((t) => t.id === lastState.activeTeamId);
    if (lastState.phase === "lobby") {
      phaseEl.textContent = "🎄 Waiting for players to join...";
    } else if (lastState.phase === "paused") {
      phaseEl.textContent = "⏸️ Game Paused by Teacher";
    } else if (lastState.phase === "finished") {
      const w = (lastState.teams || []).find((t) => t.id === lastState.winnerTeamId);
      phaseEl.textContent = w ? `🏆 WINNER: ${w.icon} ${w.name}!` : "🏆 Round Complete!";
    } else if (isAnimatingRoll && lastState.lastRoll) {
      phaseEl.textContent = `🐾 ${lastState.lastRoll.teamIcon} ${lastState.lastRoll.teamName} is stepping...`;
    } else if (isAnimatingBonus && lastState.lastQuestionResult) {
      phaseEl.textContent = `🐾 ${lastState.lastQuestionResult.teamIcon} ${lastState.lastQuestionResult.teamName} moving after card...`;
    } else if (activeTeam) {
      phaseEl.textContent = lastState.pendingQuestion
        ? `🎁 ${activeTeam.icon} ${activeTeam.name} — Answer the Card!`
        : `🎯 ROLL NOW: ${activeTeam.icon} ${activeTeam.name}!`;
    }

    if (lastState.lastRoll && !isAnimatingMove) {
      const r = lastState.lastRoll;
      $("proj-dice").textContent = String(r.roll);
      let txt = `${r.teamIcon} ${r.teamName} (${r.studentName}) rolled ${r.roll} → tile ${r.finalPos}`;
      if (r.moveType === "ladder") txt = `🪜 ${r.teamName}: ${r.rawPos} → climbed up to tile ${r.finalPos}!`;
      if (r.moveType === "snake") txt = `🐍 ${r.teamName}: ${r.rawPos} → slid down to tile ${r.finalPos}!`;
      $("proj-roll-text").textContent = txt;
    }

    // Active Question or Last Result (delayed until pawn finishes stepping!)
    const cardBox = $("proj-card-box");
    const pq = lastState.pendingQuestion;
    const res = lastState.lastQuestionResult;
    if (timerInterval) clearInterval(timerInterval);

    if (isAnimatingRoll) {
      cardBox.classList.add("hidden");
    } else if (pq) {
      if (pq.id !== lastSoundedCardId) {
        lastSoundedCardId = pq.id;
        if (window.SFX) window.SFX.playCard();
      }
      cardBox.classList.remove("hidden");
      $("proj-card-badge").textContent = `🎁 ${pq.category} (${pq.level})`;
      $("proj-card-team").textContent = `${pq.teamIcon} ${pq.teamName} drew on tile ${pq.tile}`;
      $("proj-card-q").textContent = pq.question;
      $("proj-card-exp").classList.add("hidden");
      $("proj-card-opts").innerHTML = pq.options
        .map((o, i) => `<div style="padding:7px 10px; border:2px solid #e2d1bf; border-radius:10px; background:#fff; font-weight:700;"><strong>${String.fromCharCode(65 + i)}.</strong> ${escapeHtml(o)}</div>`)
        .join("");

      const tEl = $("proj-card-timer");
      if (pq.expiresAt) {
        const tick = () => {
          const left = Math.max(0, Math.ceil(pq.expiresAt - Date.now() / 1000));
          tEl.textContent = `⏱️ ${left}s`;
          tEl.className = left <= 10 ? "pill danger" : "pill warn";
        };
        tick();
        timerInterval = setInterval(tick, 500);
      } else {
        tEl.textContent = "⏱️ ∞";
        tEl.className = "pill neutral";
      }
    } else if (res) {
      if (res.id !== lastSoundedResultId) {
        lastSoundedResultId = res.id;
        if (window.SFX) {
          if (res.isCorrect) window.SFX.playCorrect();
          else window.SFX.playWrong();
        }
      }
      cardBox.classList.remove("hidden");
      $("proj-card-badge").textContent = res.isCorrect ? "✅ Correct!" : "❌ Missed!";
      $("proj-card-timer").textContent = res.isCorrect
        ? `+${lastState.settings.bonusStepsOnCorrect} step`
        : `-${lastState.settings.penaltyStepsOnWrong} steps`;
      $("proj-card-timer").className = res.isCorrect ? "pill ok" : "pill danger";
      $("proj-card-team").textContent = `${res.teamIcon} ${res.teamName} (${res.answeredBy})`;
      $("proj-card-q").textContent = res.question;
      $("proj-card-opts").innerHTML = res.options
        .map((o, i) => {
          let bg = "#fff";
          let bd = "#e2d1bf";
          if (i === res.correctIndex) {
            bg = "#dcfce7";
            bd = "#16a34a";
          } else if (i === res.chosenIndex && !res.isCorrect) {
            bg = "#fee2e2";
            bd = "#dc2626";
          }
          return `<div style="padding:7px 10px; border:2px solid ${bd}; border-radius:10px; background:${bg}; font-weight:700;"><strong>${String.fromCharCode(65 + i)}.</strong> ${escapeHtml(o)}</div>`;
        })
        .join("");
      const exp = $("proj-card-exp");
      exp.classList.remove("hidden");
      exp.style.background = "#fef3c7";
      exp.innerHTML = `<strong>💡</strong> ${escapeHtml(res.explanation)}`;
    } else {
      cardBox.classList.add("hidden");
    }

    // Teams (sorted by finishedRank first, then position, then points)
    const sorted = [...(lastState.teams || [])].sort((a, b) => {
      if (a.finishedRank && b.finishedRank) return a.finishedRank - b.finishedRank;
      if (a.finishedRank) return -1;
      if (b.finishedRank) return 1;
      return b.position - a.position || b.points - a.points;
    });
    const medals = { 1: "🥇 #1", 2: "🥈 #2", 3: "🥉 #3" };
    $("proj-teams").innerHTML = sorted
      .map(
        (t) => `
      <div class="team-item ${t.isActive && !isAnimatingMove ? "active" : ""}">
        <div>
          <div style="font-weight:800; font-size:0.98rem;">
            ${t.icon} ${escapeHtml(t.name)}
            ${t.finishedRank ? `<span class="pill ok" style="font-size:0.72rem; padding:2px 8px; margin-left:4px;">${medals[t.finishedRank] || "🏅 #" + t.finishedRank}</span>` : ""}
          </div>
          <div style="font-size:0.78rem; color:#7c2d12;">${t.members.map((m) => escapeHtml(m.name)).join(" • ")}</div>
        </div>
        <div style="text-align:right;">
          <div style="font-weight:900; font-size:1.05rem; color:#00994c;">${t.position}/48</div>
          <div style="font-size:0.78rem; color:#7c2d12;">${t.points} pts</div>
        </div>
      </div>
    `
      )
      .join("");

    // Events
    $("proj-events").innerHTML = (lastState.events || [])
      .map((ev) => `<div class="event-row"><span style="color:#7c2d12; font-weight:700;">${ev.time}</span> ${escapeHtml(ev.text)}</div>`)
      .join("");
  }

  // Sound effects setup (dice roll, pawn hops, ladders, snakes, cards)
  const sfxBtn = $("btn-sfx");
  if (window.SFX && sfxBtn) {
    SFX.bindStatus(({ enabled, unlocked }) => {
      if (!enabled) {
        sfxBtn.textContent = "🔇 Sound: OFF";
        sfxBtn.className = "btn btn-sm btn-ghost";
      } else if (!unlocked) {
        sfxBtn.textContent = "🔊 Click to Enable Sounds!";
        sfxBtn.className = "btn btn-sm btn-gold roll-pulse";
      } else {
        sfxBtn.textContent = "🔊 Sound: ON";
        sfxBtn.className = "btn btn-sm btn-primary";
      }
    });

    sfxBtn.addEventListener("click", () => {
      if (!SFX.isReady()) {
        SFX.setEnabled(true);
        SFX.unlock();
        SFX.playCorrect(); // audible confirmation chime!
      } else {
        SFX.setEnabled(!SFX.isEnabled());
      }
    });

    document.addEventListener(
      "pointerdown",
      () => {
        if (SFX.isEnabled() && !SFX.isReady()) SFX.unlock();
      },
      { once: true }
    );
  }

  connectSSE();
  refresh();
  setInterval(() => {
    if (!sse || sse.readyState === EventSource.CLOSED) {
      scheduleSSEReconnect();
    }
    if (!sse || sse.readyState !== EventSource.OPEN) {
      refresh();
    }
  }, 900);
  setInterval(refresh, 4000);
})();
