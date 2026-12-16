// Teacher Dashboard Client

(function () {
  const TOKEN_KEY = "xmas_snakes_teacher_token";
  let token = sessionStorage.getItem(TOKEN_KEY) || "";
  let state = null;
  let sse = null;
  let sseReconnectTimer = null;
  let refreshInFlight = false;
  let refreshQueued = false;
  let lastVersion = 0;
  let lastAlertCount = 0;
  let activeTab = "students";
  let settingsSynced = false;

  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function beepAlert() {
    if (!$("chk-sound").checked) return;
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(660, ctx.currentTime);
      osc.frequency.setValueAtTime(520, ctx.currentTime + 0.12);
      gain.gain.setValueAtTime(0.12, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.28);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.3);
    } catch (_) {}
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, {
      headers: {
        "Content-Type": "application/json",
        ...(token ? { "X-Teacher-Token": token } : {}),
        ...(opts.headers || {}),
      },
      ...opts,
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) {
      token = "";
      sessionStorage.removeItem(TOKEN_KEY);
      showLogin();
      throw new Error(data.error || "Belépés szükséges.");
    }
    if (!res.ok) throw new Error(data.error || "Hiba történt.");
    return data;
  }

  async function control(action, payload = {}) {
    try {
      await api("/api/teacher/control", {
        method: "POST",
        body: JSON.stringify({ action, payload }),
      });
      await refresh();
    } catch (e) {
      alert(e.message);
    }
  }

  function showLogin() {
    $("t-login-screen").classList.remove("hidden");
    $("t-dashboard").classList.add("hidden");
  }

  function showDashboard() {
    $("t-login-screen").classList.add("hidden");
    $("t-dashboard").classList.remove("hidden");
  }

  async function refresh() {
    if (!token) return;
    if (refreshInFlight) {
      refreshQueued = true;
      return;
    }
    refreshInFlight = true;
    try {
      const data = await api("/api/teacher/state");
      if (state && (data.alerts || []).length > lastAlertCount) {
        const newest = data.alerts[0];
        if (newest && newest.type !== "teacher_unlock") {
          beepAlert();
        }
      }
      lastAlertCount = (data.alerts || []).length;
      state = data;
      lastVersion = data.version;
      showDashboard();
      render();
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
        if (msg.version && msg.version !== lastVersion) refresh();
      } catch (_) {}
    };
    sse.onerror = () => {
      if (sse && sse.readyState === EventSource.CLOSED) {
        scheduleSSEReconnect();
      }
    };
  }

  function render() {
    if (!state) return;
    $("t-round-pill").textContent = `${state.roundNumber}. kör • ${state.phase.toUpperCase()}`;
    $("t-room-pill").textContent = `Szobakód: ${state.roomCode}`;

    // Control buttons visibility
    $("btn-start").classList.toggle("hidden", state.phase !== "lobby");
    $("btn-pause").classList.toggle("hidden", state.phase !== "playing");
    $("btn-resume").classList.toggle("hidden", state.phase !== "paused");

    // Stats
    const students = state.students || [];
    const onlineCount = students.filter((s) => s.online).length;
    $("stat-students").textContent = `${onlineCount} / ${students.length}`;
    $("stat-teams").textContent = String((state.teams || []).length);
    $("stat-questions").textContent = `${state.questionStats.remaining} / ${state.questionStats.enabled}`;
    $("tab-q-total").textContent = String(state.questionStats.total);
    const awayNow = students.filter((s) => s.focusStatus === "tab_away" || s.lockedByViolation).length;
    $("stat-alerts").textContent = `${(state.alerts || []).length} (most figyelmeztetett: ${awayNow})`;

    // Students table
    const teams = state.teams || [];
    const tbody = $("students-tbody");
    tbody.innerHTML = students.length
      ? students
          .map((s) => {
            let statusBadge = `<span class="pill ok">🟢 Aktív (Játékban)</span>`;
            if (!s.online) statusBadge = `<span class="pill neutral">⚫ Offline</span>`;
            else if (s.lockedByViolation || s.lockedByTeacher) statusBadge = `<span class="pill danger">🔒 ZÁROLVA</span>`;
            else if (s.focusStatus === "tab_away") statusBadge = `<span class="pill danger">🔴 MÁS OLDALON!</span>`;

            const teamOptions = teams
              .map((t) => `<option value="${t.id}" ${t.id === s.teamId ? "selected" : ""}>${escapeHtml(t.icon + " " + t.name)}</option>`)
              .join("") + `<option value="__NEW__">+ Új csapat</option>`;

            return `
          <tr>
            <td data-label="Diák"><strong>${escapeHtml(s.name)}</strong></td>
            <td data-label="Csapat">
              <select class="move-team-sel" data-sid="${s.id}" style="padding:5px 8px; font-size:0.84rem; min-width:140px; max-width:210px;">
                ${teamOptions}
              </select>
            </td>
            <td data-label="Állapot">${statusBadge}</td>
            <td data-label="Elhagyások">
              <span><strong>${s.violations}</strong> db <span style="color:var(--muted); font-size:0.8rem;">(${Math.round(s.awaySeconds || 0)} mp távol)</span></span>
            </td>
            <td data-label="Műveletek" style="white-space:nowrap;">
              ${
                s.lockedByViolation || s.lockedByTeacher
                  ? `<button class="btn btn-sm btn-primary act-unlock" data-sid="${s.id}">🔓 Feloldás</button>`
                  : `<button class="btn btn-sm btn-ghost act-lock" data-sid="${s.id}">🔒 Zárolás</button>`
              }
              <button class="btn btn-sm btn-danger act-kick" data-sid="${s.id}">✕</button>
            </td>
          </tr>
        `;
          })
          .join("")
      : `<tr><td colspan="5" style="color:var(--muted); text-align:center; padding:24px;">Még nincs csatlakozott diák. Oszd meg velük a diák linket!</td></tr>`;

    tbody.querySelectorAll(".move-team-sel").forEach((sel) => {
      sel.onchange = () => control("move_student", { studentId: sel.dataset.sid, teamId: sel.value });
    });
    tbody.querySelectorAll(".act-unlock").forEach((b) => {
      b.onclick = () => control("unlock_student", { studentId: b.dataset.sid });
    });
    tbody.querySelectorAll(".act-lock").forEach((b) => {
      b.onclick = () => control("lock_student", { studentId: b.dataset.sid });
    });
    tbody.querySelectorAll(".act-kick").forEach((b) => {
      b.onclick = () => {
        if (confirm("Biztosan eltávolítod ezt a diákot?")) control("kick_student", { studentId: b.dataset.sid });
      };
    });

    // Alerts list
    const alertsEl = $("alerts-list");
    alertsEl.innerHTML = (state.alerts || []).length
      ? state.alerts
          .map(
            (a) => `
        <div class="alert-item ${a.type === "teacher_unlock" ? "unlock" : ""}">
          <div style="font-weight:800;">${escapeHtml(a.studentName)} <span style="color:var(--muted); font-weight:600;">(${escapeHtml(a.teamName)}) • ${a.time}</span></div>
          <div>${escapeHtml(a.detail)}</div>
        </div>
      `
          )
          .join("")
      : `<div style="color:var(--muted); padding:16px; text-align:center;">Nincs fókusz-riasztás — mindenki a játékban van! ✅</div>`;

    // Questions tab (populate category filter once)
    const cats = [...new Set((state.questions || []).map((q) => q.category))];
    const catSel = $("q-filter-cat");
    if (catSel.options.length <= 1 && cats.length) {
      cats.forEach((c) => {
        const opt = document.createElement("option");
        opt.value = c;
        opt.textContent = c;
        catSel.appendChild(opt);
      });
    }
    renderQuestionBank();

    // Teams & active question
    $("t-teams-list").innerHTML = teams
      .map(
        (t) => `
      <div class="team-item ${t.isActive ? "active" : ""}">
        <div>
          <div style="font-weight:800;">${t.icon} ${escapeHtml(t.name)}</div>
          <div style="font-size:0.82rem; color:var(--muted);">${t.members.map((m) => escapeHtml(m.name)).join(", ")}</div>
        </div>
        <div style="text-align:right;">
          <div style="font-weight:900; color:var(--green);">${t.position}/48</div>
          <div style="font-size:0.8rem; color:var(--muted);">${t.points} pt (✅${t.correctCount} / ❌${t.wrongCount})</div>
        </div>
      </div>
    `
      )
      .join("");

    const pq = state.pendingQuestion;
    $("t-pending-box").innerHTML = pq
      ? `<div style="padding:12px; background:#fffbeb; border:2px solid #f59e0b; border-radius:12px;">
           <div style="font-weight:800; margin-bottom:4px;">🎁 Aktív kérdés: ${escapeHtml(pq.teamIcon + " " + pq.teamName)}</div>
           <div style="font-weight:700; margin-bottom:6px;">${escapeHtml(pq.question)}</div>
           <div style="font-size:0.88rem; color:#15803d;"><strong>Helyes válasz:</strong> ${String.fromCharCode(65 + pq.correctIndex)}. ${escapeHtml(pq.options[pq.correctIndex])}</div>
         </div>`
      : `<div style="color:var(--muted);">Jelenleg nincs nyitott kártyakérdés.</div>`;

    $("t-events").innerHTML = (state.events || [])
      .map((ev) => `<div class="event-row"><span style="color:var(--muted);">${ev.time}</span> ${escapeHtml(ev.text)}</div>`)
      .join("");

    // Sync settings form once or when tab opened
    if (!settingsSynced) {
      $("set-strict").checked = Boolean(state.settings.strictFocusLock);
      $("set-strikes").value = state.settings.autoLockStrikes;
      $("set-timer").value = state.settings.questionTimerSeconds;
      $("set-bonus").value = state.settings.bonusStepsOnCorrect;
      $("set-penalty").value = state.settings.penaltyStepsOnWrong;
      settingsSynced = true;
    }
  }

  function renderQuestionBank() {
    if (!state || activeTab !== "questions") return;
    const search = $("q-search").value.trim().toLowerCase();
    const cat = $("q-filter-cat").value;
    const lvl = $("q-filter-lvl").value;
    const stFilter = $("q-filter-status").value;

    const filtered = (state.questions || []).filter((q) => {
      if (cat && q.category !== cat) return false;
      if (lvl && q.level !== lvl) return false;
      if (stFilter === "unused" && (q.used || q.disabled)) return false;
      if (stFilter === "used" && !q.used) return false;
      if (stFilter === "disabled" && !q.disabled) return false;
      if (search) {
        const hay = `${q.question} ${q.options.join(" ")} ${q.explanation} ${q.category}`.toLowerCase();
        if (!hay.includes(search)) return false;
      }
      return true;
    });

    const container = $("questions-list");
    container.innerHTML = filtered
      .map((q) => {
        const cls = q.disabled ? "disabled" : q.used ? "used" : "";
        return `
        <div class="q-card ${cls}">
          <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:6px;">
            <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
              <span class="pill neutral">${escapeHtml(q.id)}</span>
              <span class="pill" style="background:#e0f2fe; color:#0369a1;">${escapeHtml(q.category)}</span>
              <span class="pill" style="background:#fef3c7; color:#92400e;">${escapeHtml(q.level)}</span>
              ${q.used ? `<span class="pill warn">Már feltéve</span>` : `<span class="pill ok">Elérhető</span>`}
              ${q.disabled ? `<span class="pill danger">Letiltva</span>` : ""}
            </div>
            <button class="btn btn-sm btn-ghost toggle-q-btn" data-qid="${q.id}">
              ${q.disabled ? "Engedélyezés" : "Letiltás"}
            </button>
          </div>
          <div style="font-weight:800; font-size:1rem; margin-bottom:8px;">${escapeHtml(q.question)}</div>
          <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:6px; margin-bottom:8px;">
            ${q.options
              .map(
                (o, i) => `
              <div style="padding:6px 9px; border-radius:8px; font-size:0.88rem; border:1px solid ${
                i === q.correctIndex ? "#16a34a" : "#e2e8f0"
              }; background:${i === q.correctIndex ? "#dcfce7" : "#f8fafc"};">
                <strong>${String.fromCharCode(65 + i)}.</strong> ${escapeHtml(o)} ${i === q.correctIndex ? "✅" : ""}
              </div>
            `
              )
              .join("")}
          </div>
          <div style="font-size:0.86rem; color:#334155;"><strong>💡 Magyarázat:</strong> ${escapeHtml(q.explanation)}</div>
          ${
            q.discussionPrompt
              ? `<div style="font-size:0.84rem; color:#475569; margin-top:3px;"><strong>💬 Beszélgetésindító:</strong> ${escapeHtml(q.discussionPrompt)}</div>`
              : ""
          }
        </div>
      `;
      })
      .join("");

    container.querySelectorAll(".toggle-q-btn").forEach((b) => {
      b.onclick = () => control("toggle_question", { questionId: b.dataset.qid });
    });
  }

  // UI listeners
  $("t-login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("t-login-err").textContent = "";
    try {
      const data = await api("/api/teacher/login", {
        method: "POST",
        body: JSON.stringify({ pin: $("t-pin").value }),
      });
      token = data.token;
      sessionStorage.setItem(TOKEN_KEY, token);
      await refresh();
    } catch (err) {
      $("t-login-err").textContent = err.message;
    }
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeTab = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${activeTab}`));
      if (activeTab === "questions") renderQuestionBank();
    });
  });

  $("btn-copy-link").addEventListener("click", async () => {
    const url = (state && state.publicUrl ? state.publicUrl : window.location.origin) + "/";
    try {
      await navigator.clipboard.writeText(url);
      $("btn-copy-link").textContent = "✅ Link másolva!";
      setTimeout(() => ($("btn-copy-link").textContent = "📋 Diák link"), 2000);
    } catch (_) {
      prompt("Másold ki a diákok linkjét:", url);
    }
  });

  $("btn-start").onclick = () => control("start_game");
  $("btn-pause").onclick = () => control("pause_game");
  $("btn-resume").onclick = () => control("resume_game");
  $("btn-next-round").onclick = () => control("next_round");
  $("btn-rebalance").onclick = () => control("rebalance_teams");
  $("btn-skip").onclick = () => control("skip_turn");
  $("btn-clear-alerts").onclick = () => control("clear_alerts");
  $("btn-reset-deck").onclick = () => {
    if (confirm("Biztosan visszaállítod a felhasznált kérdések listáját?")) control("reset_deck");
  };
  $("btn-full-reset").onclick = () => {
    if (confirm("Minden diákot, csapatot és állást törölsz egy új osztályhoz?")) control("full_reset");
  };

  $("btn-toggle-add-q").onclick = () => $("add-q-form").classList.toggle("hidden");

  $("add-q-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await control("add_question", {
      category: $("nq-cat").value,
      level: $("nq-lvl").value,
      question: $("nq-q").value,
      options: [$("nq-o0").value, $("nq-o1").value, $("nq-o2").value, $("nq-o3").value],
      correctIndex: Number($("nq-correct").value),
      explanation: $("nq-exp").value,
    });
    e.target.reset();
    $("add-q-form").classList.add("hidden");
  });

  $("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await control("update_settings", {
      strictFocusLock: $("set-strict").checked,
      autoLockStrikes: Number($("set-strikes").value),
      questionTimerSeconds: Number($("set-timer").value),
      bonusStepsOnCorrect: Number($("set-bonus").value),
      penaltyStepsOnWrong: Number($("set-penalty").value),
    });
    alert("Beállítások elmentve!");
  });

  ["q-search", "q-filter-cat", "q-filter-lvl", "q-filter-status"].forEach((id) => {
    $(id).addEventListener("input", renderQuestionBank);
    $(id).addEventListener("change", renderQuestionBank);
  });

  connectSSE();
  if (token) {
    refresh();
  } else {
    showLogin();
  }
  setInterval(() => {
    if (!sse || sse.readyState === EventSource.CLOSED) {
      scheduleSSEReconnect();
    }
    if (!sse || sse.readyState !== EventSource.OPEN) {
      refresh();
    }
  }, 1500);
  setInterval(refresh, 5000);
})();
