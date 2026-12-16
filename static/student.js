// Student phone client: Dice Roll + Team Card + Christmas Question Modal (auto-closes 3s after answer)

(function () {
  const STORAGE_KEY = "xmas_snakes_student_id";
  let studentId = localStorage.getItem(STORAGE_KEY) || null;
  let lastState = null;
  let sse = null;
  let sseReconnectTimer = null;
  let dismissedResultId = null;
  let scheduledAutoCloseForId = null;
  let lastSoundedCardId = null;
  let lastSoundedResultId = null;
  let autoCloseTimer = null;
  let autoCloseCountdownTimer = null;
  let localViolationMessage = null;
  let lastVersion = 0;
  let timerInterval = null;
  let isRolling = false;
  let isAnimatingMove = false;
  let lastAnimatedRollId = null;
  let focusCooldownUntil = 0;

  const $ = (id) => document.getElementById(id);

  function setConn(text, cls) {
    const p = $("conn-pill");
    p.textContent = text;
    p.className = `pill ${cls}`;
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Network error");
    return data;
  }

  function sendFocus(reason = "heartbeat", useBeacon = false) {
    if (!studentId) return;
    const payload = JSON.stringify({
      studentId,
      fullscreen: true,
      focused: !document.hidden && document.hasFocus(),
      reason,
    });
    if (useBeacon && navigator.sendBeacon) {
      navigator.sendBeacon("/api/focus", new Blob([payload], { type: "application/json" }));
      return;
    }
    fetch("/api/focus", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payload,
      keepalive: true,
    }).catch(() => {});
  }

  function triggerViolation(reason, msg) {
    if (!studentId || !lastState) return;
    if (lastState.phase !== "playing" || !lastState.settings?.strictFocusLock) return;
    const now = Date.now();
    if (now < focusCooldownUntil) return;
    focusCooldownUntil = now + 900;
    localViolationMessage = msg;
    sendFocus(reason);
    renderLockOverlay();
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      triggerViolation("tab_switch", "You switched to another tab or app! Your teacher was alerted immediately.");
    }
  });

  window.addEventListener("blur", () => {
    triggerViolation("window_blur", "You left the game window! Do not open other apps or websites.");
  });

  window.addEventListener("beforeunload", () => {
    sendFocus("tab_switch", true);
  });

  document.addEventListener("contextmenu", (e) => {
    if (lastState && lastState.phase === "playing" && lastState.settings?.strictFocusLock) {
      e.preventDefault();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (!studentId || !lastState || lastState.phase !== "playing" || !lastState.settings?.strictFocusLock) return;
    const k = e.key.toLowerCase();
    const ctrlOrCmd = e.ctrlKey || e.metaKey;
    const blocked =
      e.key === "F12" ||
      (ctrlOrCmd && ["t", "n", "w", "l", "u"].includes(k)) ||
      (ctrlOrCmd && e.shiftKey && ["i", "j", "c"].includes(k));
    if (blocked) {
      e.preventDefault();
      e.stopPropagation();
      triggerViolation("shortcut_attempt", "Blocked keyboard shortcut detected (new tab / dev tools)!");
    }
  });

  function applyState(data) {
    if (!data) return;
    if (lastState && data.version && data.version < lastVersion) return;
    if (studentId && !data.me) {
      studentId = null;
      localStorage.removeItem(STORAGE_KEY);
    }
    lastState = data;
    lastVersion = data.version;

    const lr = data.lastRoll;
    const isFreshRoll = lr && lr.id !== lastAnimatedRollId && (Date.now() / 1000 - (lr.ts || 0)) < 12;
    if (isFreshRoll && studentId && data.me && !isAnimatingMove) {
      lastAnimatedRollId = lr.id;
      isAnimatingMove = true;
      render();
      BoardRenderer.animateRoll(
        null,
        data.board,
        () => (lastState ? lastState.teams : []),
        data.me.teamId,
        lr,
        (stepMsg) => {
          $("roll-feedback").textContent = stepMsg;
        },
        () => {
          isAnimatingMove = false;
          render();
        }
      );
    } else {
      if (lr && !lastAnimatedRollId) lastAnimatedRollId = lr.id;
      render();
    }
  }

  async function refreshState() {
    try {
      const qs = studentId ? `?studentId=${encodeURIComponent(studentId)}` : "";
      const data = await api(`/api/state${qs}`, { cache: "no-store" });
      applyState(data);
    } catch (e) {
      setConn("Disconnected", "danger");
    }
  }

  function applyPublicFromSSE(pub) {
    if (!pub) return;
    if (!studentId || !lastState || !lastState.me) {
      applyState(pub);
      return;
    }
    let foundTeam = null;
    let foundMember = null;
    for (const t of pub.teams || []) {
      const m = (t.members || []).find((x) => x.id === studentId);
      if (m) {
        foundTeam = t;
        foundMember = m;
        break;
      }
    }
    if (!foundMember) {
      refreshState();
      return;
    }
    const wasLocked = Boolean(lastState.me.lockedByTeacher || lastState.me.lockedByViolation);
    if (Boolean(foundMember.locked) !== wasLocked) {
      refreshState();
      return;
    }
    const mergedMe = {
      ...lastState.me,
      teamId: foundTeam.id,
      online: foundMember.online,
      focusStatus: foundMember.focusStatus,
    };
    applyState({ ...pub, me: mergedMe });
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
    sse.onopen = () => setConn("Live", "ok");
    sse.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.state) {
          applyPublicFromSSE(msg.state);
        } else if (msg.version && msg.version !== lastVersion) {
          refreshState();
        }
      } catch (_) {}
    };
    sse.onerror = () => {
      setConn("Reconnecting...", "warn");
      if (sse && sse.readyState === EventSource.CLOSED) {
        scheduleSSEReconnect();
      }
    };
  }

  function renderLockOverlay() {
    const overlay = $("lock-overlay");
    if (!studentId || !lastState || !lastState.me) {
      overlay.classList.add("hidden");
      document.body.classList.remove("locked-body");
      return;
    }

    const me = lastState.me;
    const strict = Boolean(lastState.settings?.strictFocusLock);
    const playing = lastState.phase === "playing";
    const hardLocked = Boolean(me.lockedByViolation || me.lockedByTeacher);

    if (hardLocked) {
      overlay.classList.remove("hidden");
      document.body.classList.add("locked-body");
      $("lock-title").textContent = me.lockedByTeacher ? "🔒 Locked by Teacher" : "⛔ Too Many Focus Violations!";
      $("lock-reason").textContent = me.lockedByTeacher
        ? "Your teacher has temporarily locked your account."
        : "You reached the maximum allowed focus warnings.";
      $("lock-strikes").textContent = `Warnings: ${me.violations} / ${lastState.settings.autoLockStrikes}`;
      $("btn-resume-fs").classList.add("hidden");
      $("lock-teacher-wait").classList.remove("hidden");
      return;
    }

    if (strict && playing && localViolationMessage) {
      overlay.classList.remove("hidden");
      document.body.classList.add("locked-body");
      $("lock-title").textContent = "⛔ GAME LOCKED!";
      $("lock-reason").textContent = localViolationMessage;
      $("lock-strikes").textContent = `Warnings: ${me.violations} / ${lastState.settings.autoLockStrikes}`;
      $("btn-resume-fs").classList.remove("hidden");
      $("lock-teacher-wait").classList.add("hidden");
      return;
    }

    overlay.classList.add("hidden");
    document.body.classList.remove("locked-body");
  }

  function updateQuestionTimer(expiresAt) {
    if (timerInterval) clearInterval(timerInterval);
    const badge = $("q-timer");
    if (!expiresAt) {
      badge.textContent = "⏱️ No limit";
      badge.className = "pill neutral";
      return;
    }
    const tick = () => {
      const left = Math.max(0, Math.ceil(expiresAt - Date.now() / 1000));
      badge.textContent = left > 0 ? `⏱️ ${left}s` : "⏱️ Time's up — answer now!";
      badge.className = left <= 10 ? "pill danger" : "pill warn";
    };
    tick();
    timerInterval = setInterval(tick, 500);
  }

  function clearAutoCloseTimers() {
    if (autoCloseTimer) {
      clearTimeout(autoCloseTimer);
      autoCloseTimer = null;
    }
    if (autoCloseCountdownTimer) {
      clearInterval(autoCloseCountdownTimer);
      autoCloseCountdownTimer = null;
    }
  }

  function renderQuestionModal() {
    const modal = $("question-modal");
    if (isAnimatingMove) {
      modal.classList.add("hidden");
      return;
    }

    const pq = lastState.pendingQuestion;
    const res = lastState.lastQuestionResult;
    const me = lastState.me;

    if (pq) {
      if (pq.id !== lastSoundedCardId) {
        lastSoundedCardId = pq.id;
        if (window.SFX) window.SFX.playCard();
      }
      clearAutoCloseTimers();
      scheduledAutoCloseForId = null;
      modal.classList.remove("hidden");
      $("q-badge").textContent = `🎁 ${pq.category} (${pq.level})`;
      $("q-team-info").textContent = `${pq.teamIcon} ${pq.teamName} drew a card on tile ${pq.tile} (${pq.drawnBy})`;
      $("q-text").textContent = pq.question;
      $("q-result-box").classList.add("hidden");
      $("q-auto-close").classList.add("hidden");
      updateQuestionTimer(pq.expiresAt);

      const isMyTeam = me && me.teamId === pq.teamId;
      const optWrap = $("q-options");
      optWrap.innerHTML = "";
      pq.options.forEach((optText, idx) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "option-btn";
        b.disabled = !isMyTeam;
        const letter = String.fromCharCode(65 + idx);
        b.innerHTML = `<span style="font-weight:900; color:#00994c;">${letter}.</span> <span></span>`;
        b.querySelector("span:last-child").textContent = optText;
        if (isMyTeam) {
          b.onclick = async () => {
            if (window.SFX) window.SFX.unlock();
            try {
              optWrap.querySelectorAll("button").forEach((x) => (x.disabled = true));
              await api("/api/answer", {
                method: "POST",
                body: JSON.stringify({ studentId, optionIndex: idx }),
              });
              await refreshState();
            } catch (err) {
              alert(err.message);
              await refreshState();
            }
          };
        }
        optWrap.appendChild(b);
      });

      if (!isMyTeam) {
        const note = document.createElement("div");
        note.style.cssText = "margin-top:10px; font-weight:800; color:#7c2d12; text-align:center;";
        note.textContent = `⏳ ${pq.teamIcon} ${pq.teamName} is answering...`;
        optWrap.appendChild(note);
      }
      return;
    }

    const isRecentResult = res && (Date.now() / 1000 - (res.ts || 0)) < 15;
    if (res && isRecentResult && res.id !== dismissedResultId) {
      modal.classList.remove("hidden");
      if (timerInterval) clearInterval(timerInterval);
      $("q-badge").textContent = res.isCorrect
        ? "✅ Correct Answer!"
        : res.moveType === "snake"
        ? "🐍 Wrong + Snake Slide!"
        : "❌ Wrong Answer!";
      $("q-timer").textContent = res.isCorrect
        ? `+${lastState.settings.bonusStepsOnCorrect} step`
        : res.moveType === "snake"
        ? `-${lastState.settings.penaltyStepsOnWrong} → Snake → tile ${res.newPos}!`
        : `-${lastState.settings.penaltyStepsOnWrong} steps`;
      $("q-timer").className = res.isCorrect ? "pill ok" : "pill danger";
      $("q-team-info").textContent = `${res.teamIcon} ${res.teamName} • Answered by ${res.answeredBy}`;
      $("q-text").textContent = res.question;

      const optWrap = $("q-options");
      optWrap.innerHTML = "";
      res.options.forEach((optText, idx) => {
        const b = document.createElement("button");
        b.type = "button";
        b.disabled = true;
        b.className = "option-btn";
        if (idx === res.correctIndex) b.classList.add("correct");
        else if (idx === res.chosenIndex && !res.isCorrect) b.classList.add("wrong");
        const letter = String.fromCharCode(65 + idx);
        b.innerHTML = `<span style="font-weight:900;">${letter}.</span> <span></span>`;
        b.querySelector("span:last-child").textContent = optText;
        optWrap.appendChild(b);
      });

      const rbox = $("q-result-box");
      rbox.classList.remove("hidden");
      rbox.style.background = res.isCorrect ? "#ecfdf5" : "#fef2f2";
      rbox.style.border = res.isCorrect ? "2px solid #86efac" : "2px solid #fecaca";
      rbox.innerHTML = `
        <div style="font-weight:900; margin-bottom:4px;">💡 Fun Fact:</div>
        <div></div>
      `;
      rbox.querySelector("div:nth-child(2)").textContent = res.explanation;

      const autoEl = $("q-auto-close");
      autoEl.classList.remove("hidden");
      if (res.id !== lastSoundedResultId) {
        lastSoundedResultId = res.id;
        if (window.SFX) {
          if (res.isCorrect) window.SFX.playCorrect();
          else window.SFX.playWrong();
        }
      }
      if (scheduledAutoCloseForId !== res.id) {
        scheduledAutoCloseForId = res.id;
        clearAutoCloseTimers();
        let secs = 3;
        autoEl.textContent = `Closing automatically in ${secs}s...`;
        autoCloseCountdownTimer = setInterval(() => {
          secs = Math.max(0, secs - 1);
          if (secs > 0) autoEl.textContent = `Closing automatically in ${secs}s...`;
        }, 1000);
        autoCloseTimer = setTimeout(() => {
          clearAutoCloseTimers();
          dismissedResultId = res.id;
          modal.classList.add("hidden");
        }, 3000);
      }
      return;
    }

    clearAutoCloseTimers();
    if (timerInterval) clearInterval(timerInterval);
    modal.classList.add("hidden");
  }

  function render() {
    if (!lastState) return;
    $("round-pill").textContent = `Round ${lastState.roundNumber}`;

    if (!studentId || !lastState.me) {
      $("join-screen").classList.remove("hidden");
      $("game-screen").classList.add("hidden");
      $("focus-pill").classList.add("hidden");
      renderLockOverlay();
      return;
    }

    $("join-screen").classList.add("hidden");
    $("game-screen").classList.remove("hidden");
    $("focus-pill").classList.remove("hidden");

    const me = lastState.me;
    const myTeam = (lastState.teams || []).find((t) => t.id === me.teamId);

    const fp = $("focus-pill");
    if (!document.hidden && document.hasFocus()) {
      fp.textContent = "🟢 Focus Active";
      fp.className = "pill ok";
    } else {
      fp.textContent = "🔴 Tab Left";
      fp.className = "pill danger";
    }

    const pTitle = $("phase-title");
    const pSub = $("phase-subtitle");
    if (lastState.phase === "lobby") {
      pTitle.textContent = "⏳ Waiting for teacher to start...";
      pSub.textContent = "📺 Follow the board on the classroom projector!";
    } else if (lastState.phase === "paused") {
      pTitle.textContent = "⏸️ Game Paused by Teacher";
      pSub.textContent = "Eyes on your teacher or the projector!";
    } else if (lastState.phase === "finished") {
      const winner = (lastState.teams || []).find((t) => t.id === lastState.winnerTeamId);
      pTitle.textContent = winner ? `🏆 Winner: ${winner.icon} ${winner.name}!` : "🏆 Round Complete!";
      pSub.textContent = "Get ready for the next round!";
    } else if (myTeam && myTeam.finishedRank && lastState.phase === "playing") {
      pTitle.textContent = `🏅 Your team finished #${myTeam.finishedRank}!`;
      pSub.textContent = "📺 Watch the remaining teams race to Finish on the projector!";
    } else if (isAnimatingMove) {
      pTitle.textContent = "🐾 Moving pawn on the projector...";
      pSub.textContent = "📺 Watch where it lands!";
    } else {
      const act = (lastState.teams || []).find((t) => t.id === lastState.activeTeamId);
      pTitle.textContent = act ? `🎯 Active Turn: ${act.icon} ${act.name}` : "🎲 Game in Progress";
      pSub.textContent = "📺 Follow all moves & standings on the projector!";
    }

    if (myTeam) {
      $("my-team-badge").textContent = `${myTeam.icon} ${myTeam.name} • Tile ${myTeam.position}/48`;
      $("my-score-val").textContent = String(myTeam.points);
    }

    const isMyTurn =
      !isAnimatingMove &&
      lastState.phase === "playing" &&
      myTeam &&
      lastState.activeTeamId === myTeam.id &&
      !lastState.pendingQuestion;

    $("your-turn-callout").classList.toggle("hidden", !isMyTurn);
    const rollBtn = $("btn-roll");
    rollBtn.disabled = !isMyTurn || isRolling;
    rollBtn.classList.toggle("roll-pulse", isMyTurn && !isRolling);

    if (isAnimatingMove) {
      $("turn-label").textContent = "🐾 Stepping on the board...";
      $("roller-hint").textContent = "Watch the projector screen!";
    } else if (isMyTurn) {
      $("turn-label").textContent = "🔥 ROLL THE DICE!";
      const rec = myTeam.recommendedRollerName;
      $("roller-hint").textContent = rec
        ? `Recommended roller: ${rec} (any teammate can press Roll!)`
        : "Press the red button to roll!";
    } else if (lastState.phase === "playing") {
      const act = (lastState.teams || []).find((t) => t.id === lastState.activeTeamId);
      $("turn-label").textContent = act ? `⏳ ${act.icon} ${act.name}'s turn` : "Waiting...";
      $("roller-hint").textContent = lastState.pendingQuestion
        ? "Waiting for card answer..."
        : "Watch the projector—your turn is coming!";
    } else {
      $("turn-label").textContent = "Waiting for teacher...";
      $("roller-hint").textContent = "";
    }

    if (lastState.lastRoll && !isRolling && !isAnimatingMove) {
      const lr = lastState.lastRoll;
      $("dice-face").textContent = String(lr.roll);
      let msg = `${lr.teamIcon} ${lr.teamName} (${lr.studentName}) rolled ${lr.roll} → tile ${lr.finalPos}`;
      if (lr.moveType === "ladder") msg = `🪜 LADDER! ${lr.teamName} climbed up to tile ${lr.finalPos}!`;
      if (lr.moveType === "snake") msg = `🐍 SNAKE! ${lr.teamName} slid down to tile ${lr.finalPos}!`;
      $("roll-feedback").textContent = msg;
    }

    const myBox = $("my-team-box");
    if (myTeam) {
      const pct = Math.min(100, Math.round((myTeam.position / 48) * 100));
      myBox.innerHTML = `
        <div style="font-weight:900; font-size:1.08rem; margin-bottom:6px;">
          ${myTeam.icon} ${escapeHtml(myTeam.name)}
        </div>
        <div style="font-size:0.86rem; font-weight:700; color:#7c2d12; margin-bottom:6px;">
          Progress: Tile <strong>${myTeam.position} / 48</strong> (${pct}%)
        </div>
        <div class="peppermint-track" style="margin-bottom:10px;">
          <div class="peppermint-fill" style="width:${Math.max(4, pct)}%;">
            <span class="peppermint-thumb"></span>
          </div>
        </div>
        <div>
          ${myTeam.members
            .map((m) => {
              const dotCls = !m.online ? "offline" : m.focusStatus === "ok" ? "ok" : m.focusStatus === "tab_away" ? "danger" : "warn";
              return `<span class="member-chip"><span class="dot ${dotCls}"></span>${m.id === me.id ? "<strong>" + escapeHtml(m.name) + " (You)</strong>" : escapeHtml(m.name)}</span>`;
            })
            .join("")}
        </div>
      `;
    } else {
      myBox.innerHTML = "";
    }

    renderQuestionModal();
    renderLockOverlay();
  }

  function escapeHtml(str) {
    return String(str || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  $("join-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (window.SFX) window.SFX.unlock();
    $("join-error").textContent = "";
    const name = $("input-name").value.trim();
    const roomCode = $("input-room").value.trim();
    try {
      const data = await api("/api/join", {
        method: "POST",
        body: JSON.stringify({ name, roomCode, clientId: studentId }),
      });
      studentId = data.student.id;
      localStorage.setItem(STORAGE_KEY, studentId);
      sendFocus("heartbeat");
      await refreshState();
    } catch (err) {
      $("join-error").textContent = err.message;
    }
  });

  $("btn-roll").addEventListener("click", async () => {
    if (!studentId || isRolling || isAnimatingMove) return;
    if (window.SFX) {
      window.SFX.unlock();
      window.SFX.playDice();
    }
    isRolling = true;
    $("btn-roll").disabled = true;
    const face = $("dice-face");
    face.classList.add("rolling");
    const animTimer = setInterval(() => {
      face.textContent = String(Math.floor(Math.random() * 6) + 1);
    }, 85);
    try {
      const res = await api("/api/roll", {
        method: "POST",
        body: JSON.stringify({ studentId }),
      });
      setTimeout(async () => {
        clearInterval(animTimer);
        face.classList.remove("rolling");
        face.textContent = String(res.roll.roll);
        isRolling = false;
        await refreshState();
      }, 300);
    } catch (err) {
      clearInterval(animTimer);
      face.classList.remove("rolling");
      isRolling = false;
      alert(err.message);
      await refreshState();
    }
  });

  $("btn-resume-fs").addEventListener("click", () => {
    localViolationMessage = null;
    sendFocus("heartbeat");
    renderLockOverlay();
  });

  setInterval(() => {
    if (studentId) sendFocus("heartbeat");
  }, 5000);

  setInterval(() => {
    if (!sse || sse.readyState === EventSource.CLOSED) {
      scheduleSSEReconnect();
    }
    if (!sse || sse.readyState !== EventSource.OPEN) {
      refreshState();
    }
  }, 900);

  setInterval(() => {
    refreshState();
  }, 4000);

  connectSSE();
  refreshState();
})();
