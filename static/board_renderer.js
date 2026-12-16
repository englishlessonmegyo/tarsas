// Shared SVG Snakes & Ladders board renderer (Student + Projector views)

window.BoardRenderer = (function () {
  const SVG_NS = "http://www.w3.org/2000/svg";

  function el(tag, attrs = {}, text = null) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, String(v));
    }
    if (text !== null) node.textContent = text;
    return node;
  }

  function catmullRomPath(points) {
    if (points.length < 2) return "";
    let d = `M ${points[0].x} ${points[0].y}`;
    for (let i = 0; i < points.length - 1; i++) {
      const p0 = points[Math.max(0, i - 1)];
      const p1 = points[i];
      const p2 = points[i + 1];
      const p3 = points[Math.min(points.length - 1, i + 2)];
      const cp1x = p1.x + (p2.x - p0.x) / 6;
      const cp1y = p1.y + (p2.y - p0.y) / 6;
      const cp2x = p2.x - (p3.x - p1.x) / 6;
      const cp2y = p2.y - (p3.y - p1.y) / 6;
      d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2.x} ${p2.y}`;
    }
    return d;
  }

  function drawLadder(parent, pFrom, pTo, color) {
    const dx = pTo.x - pFrom.x;
    const dy = pTo.y - pFrom.y;
    const len = Math.hypot(dx, dy) || 1;
    const nx = (-dy / len) * 14;
    const ny = (dx / len) * 14;

    const g = el("g", { opacity: "0.94" });
    // Shadow
    g.appendChild(
      el("line", {
        x1: pFrom.x + nx + 2,
        y1: pFrom.y + ny + 3,
        x2: pTo.x + nx + 2,
        y2: pTo.y + ny + 3,
        stroke: "rgba(0,0,0,0.2)",
        "stroke-width": 6,
        "stroke-linecap": "round",
      })
    );
    g.appendChild(
      el("line", {
        x1: pFrom.x - nx + 2,
        y1: pFrom.y - ny + 3,
        x2: pTo.x - nx + 2,
        y2: pTo.y - ny + 3,
        stroke: "rgba(0,0,0,0.2)",
        "stroke-width": 6,
        "stroke-linecap": "round",
      })
    );

    // Rungs
    const steps = Math.max(4, Math.floor(len / 24));
    for (let i = 1; i < steps; i++) {
      const t = i / steps;
      const cx = pFrom.x + dx * t;
      const cy = pFrom.y + dy * t;
      g.appendChild(
        el("line", {
          x1: cx - nx,
          y1: cy - ny,
          x2: cx + nx,
          y2: cy + ny,
          stroke: color,
          "stroke-width": 5,
          "stroke-linecap": "round",
        })
      );
    }

    // Side rails
    g.appendChild(
      el("line", {
        x1: pFrom.x + nx,
        y1: pFrom.y + ny,
        x2: pTo.x + nx,
        y2: pTo.y + ny,
        stroke: color,
        "stroke-width": 6,
        "stroke-linecap": "round",
      })
    );
    g.appendChild(
      el("line", {
        x1: pFrom.x - nx,
        y1: pFrom.y - ny,
        x2: pTo.x - nx,
        y2: pTo.y - ny,
        stroke: color,
        "stroke-width": 6,
        "stroke-linecap": "round",
      })
    );
    parent.appendChild(g);
  }

  function drawSnake(parent, pHead, pTail, color, belly) {
    const dx = pTail.x - pHead.x;
    const dy = pTail.y - pHead.y;
    const len = Math.hypot(dx, dy) || 1;
    const nx = (-dy / len);
    const ny = (dx / len);
    const amp = Math.min(48, Math.max(24, len * 0.22));

    const c1x = pHead.x + dx * 0.33 + nx * amp;
    const c1y = pHead.y + dy * 0.33 + ny * amp;
    const c2x = pHead.x + dx * 0.66 - nx * amp;
    const c2y = pHead.y + dy * 0.66 - ny * amp;
    const pathD = `M ${pHead.x} ${pHead.y} C ${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${pTail.x} ${pTail.y}`;

    const g = el("g", { opacity: "0.94" });
    // Shadow
    g.appendChild(
      el("path", {
        d: pathD,
        fill: "none",
        stroke: "rgba(0,0,0,0.18)",
        "stroke-width": 18,
        "stroke-linecap": "round",
        transform: "translate(2,4)",
      })
    );
    // Body
    g.appendChild(
      el("path", {
        d: pathD,
        fill: "none",
        stroke: color,
        "stroke-width": 16,
        "stroke-linecap": "round",
      })
    );
    // Dotted belly pattern
    g.appendChild(
      el("path", {
        d: pathD,
        fill: "none",
        stroke: belly,
        "stroke-width": 6,
        "stroke-dasharray": "4 12",
        "stroke-linecap": "round",
      })
    );

    // Tongue at head
    g.appendChild(
      el("path", {
        d: `M ${pHead.x} ${pHead.y - 12} L ${pHead.x - 4} ${pHead.y - 23} M ${pHead.x} ${pHead.y - 12} L ${pHead.x + 5} ${pHead.y - 22}`,
        stroke: "#ef4444",
        "stroke-width": 2.2,
        "stroke-linecap": "round",
      })
    );
    // Head
    g.appendChild(
      el("ellipse", {
        cx: pHead.x,
        cy: pHead.y - 2,
        rx: 13,
        ry: 11,
        fill: color,
        stroke: "#fff",
        "stroke-width": 1.5,
      })
    );
    g.appendChild(el("circle", { cx: pHead.x - 4.5, cy: pHead.y - 5, r: 2.8, fill: "#fde047" }));
    g.appendChild(el("circle", { cx: pHead.x + 4.5, cy: pHead.y - 5, r: 2.8, fill: "#fde047" }));
    g.appendChild(el("circle", { cx: pHead.x - 4.5, cy: pHead.y - 5, r: 1.2, fill: "#111" }));
    g.appendChild(el("circle", { cx: pHead.x + 4.5, cy: pHead.y - 5, r: 1.2, fill: "#111" }));

    parent.appendChild(g);
  }

  function drawFinishSnakeHead(parent, pFinish) {
    const g = el("g");
    // Forked red tongue
    g.appendChild(
      el("path", {
        d: `M ${pFinish.x - 24} ${pFinish.y + 16} L ${pFinish.x - 40} ${pFinish.y + 28} L ${pFinish.x - 47} ${pFinish.y + 24} M ${pFinish.x - 40} ${pFinish.y + 28} L ${pFinish.x - 36} ${pFinish.y + 37}`,
        fill: "none",
        stroke: "#d32f2f",
        "stroke-width": 3.2,
        "stroke-linecap": "round",
      })
    );
    // Big friendly green head
    g.appendChild(
      el("ellipse", {
        cx: pFinish.x - 8,
        cy: pFinish.y - 2,
        rx: 42,
        ry: 31,
        fill: "#7cb342",
        stroke: "#558b2f",
        "stroke-width": 3,
      })
    );
    // Cute yellow eyes
    g.appendChild(el("circle", { cx: pFinish.x - 16, cy: pFinish.y - 22, r: 12, fill: "#ffeb3b", stroke: "#558b2f", "stroke-width": 2 }));
    g.appendChild(el("circle", { cx: pFinish.x + 6, cy: pFinish.y - 24, r: 12, fill: "#ffeb3b", stroke: "#558b2f", "stroke-width": 2 }));
    g.appendChild(el("circle", { cx: pFinish.x - 16, cy: pFinish.y - 22, r: 5.5, fill: "#111" }));
    g.appendChild(el("circle", { cx: pFinish.x + 6, cy: pFinish.y - 24, r: 5.5, fill: "#111" }));
    g.appendChild(el("circle", { cx: pFinish.x - 18, cy: pFinish.y - 24, r: 2, fill: "#fff" }));
    g.appendChild(el("circle", { cx: pFinish.x + 4, cy: pFinish.y - 26, r: 2, fill: "#fff" }));
    // Smile + CÉL badge
    g.appendChild(
      el("path", {
        d: `M ${pFinish.x - 32} ${pFinish.y + 6} Q ${pFinish.x - 10} ${pFinish.y + 20} ${pFinish.x + 14} ${pFinish.y + 5}`,
        fill: "none",
        stroke: "#33691e",
        "stroke-width": 2.8,
        "stroke-linecap": "round",
      })
    );
    g.appendChild(
      el(
        "text",
        {
          x: pFinish.x - 8,
          y: pFinish.y + 4,
          "text-anchor": "middle",
          "font-size": "13",
          "font-weight": "900",
          fill: "#fff",
          stroke: "#1b5e20",
          "stroke-width": "0.6",
        },
        "FINISH 48"
      )
    );
    parent.appendChild(g);
  }

  function render(svgEl, board, teams, myTeamId, posOverrides = null, slidingTeamId = null) {
    if (!svgEl || !board || !board.tiles) return;
    const tiles = board.tiles;
    const cardSet = new Set(board.cardTiles || []);

    // Build static board layer once per board signature
    const sig = `${tiles.length}-${board.ladders.length}-${board.snakes.length}`;
    if (svgEl.dataset.boardSig !== sig) {
      svgEl.innerHTML = "";
      svgEl.dataset.boardSig = sig;
      svgEl.setAttribute("viewBox", "0 0 1000 650");

      const bgLayer = el("g", { id: "layer-bg" });
      const pathLayer = el("g", { id: "layer-path" });
      const propsLayer = el("g", { id: "layer-props" });
      const tilesLayer = el("g", { id: "layer-tiles" });
      const pawnsLayer = el("g", { id: "layer-pawns" });

      // Subtle festive winter background snowflakes
      const flakes = [
        [60, 45], [945, 50], [500, 30], [950, 290], [45, 340],
        [490, 625], [260, 145], [730, 505], [170, 385], [820, 260],
      ];
      for (const [fx, fy] of flakes) {
        bgLayer.appendChild(
          el("text", { x: fx, y: fy, "font-size": "20", opacity: "0.28", fill: "#60a5fa" }, "❄️")
        );
      }

      // Main winding green snake-path
      const pathD = catmullRomPath(tiles);
      pathLayer.appendChild(
        el("path", {
          d: pathD,
          fill: "none",
          stroke: "#558b2f",
          "stroke-width": "68",
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
        })
      );
      pathLayer.appendChild(
        el("path", {
          d: pathD,
          fill: "none",
          stroke: "#8bc34a",
          "stroke-width": "60",
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
        })
      );

      // White perpendicular segment ticks between tiles
      for (let i = 0; i < tiles.length - 1; i++) {
        const a = tiles[i];
        const b = tiles[i + 1];
        const mx = (a.x + b.x) / 2;
        const my = (a.y + b.y) / 2;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const len = Math.hypot(dx, dy) || 1;
        const nx = (-dy / len) * 29;
        const ny = (dx / len) * 29;
        pathLayer.appendChild(
          el("line", {
            x1: mx - nx,
            y1: my - ny,
            x2: mx + nx,
            y2: my + ny,
            stroke: "rgba(255,255,255,0.72)",
            "stroke-width": "2.4",
          })
        );
      }

      // Ladders & Snakes behind tile badges / pawns
      for (const l of board.ladders) {
        drawLadder(propsLayer, tiles[l.from], tiles[l.to], l.color);
      }
      for (const s of board.snakes) {
        drawSnake(propsLayer, tiles[s.from], tiles[s.to], s.color, s.belly);
      }

      // Tile markers (START, numbers, Card gifts, FINISH snake head)
      for (const t of tiles) {
        if (t.index === 0) {
          tilesLayer.appendChild(
            el("rect", {
              x: t.x - 36,
              y: t.y - 18,
              width: 72,
              height: 36,
              rx: 12,
              fill: "#fdd835",
              stroke: "#b45309",
              "stroke-width": 2.5,
            })
          );
          tilesLayer.appendChild(
            el(
              "text",
              {
                x: t.x,
                y: t.y + 6,
                "text-anchor": "middle",
                "font-size": "16",
                "font-weight": "900",
                fill: "#111827",
              },
              "START"
            )
          );
        } else if (t.index === board.totalTiles) {
          drawFinishSnakeHead(tilesLayer, t);
        } else {
          const isCard = cardSet.has(t.index);
          if (isCard) {
            tilesLayer.appendChild(
              el("circle", {
                cx: t.x,
                cy: t.y,
                r: 19,
                fill: "#fef3c7",
                stroke: "#f59e0b",
                "stroke-width": 2.5,
              })
            );
            tilesLayer.appendChild(
              el(
                "text",
                {
                  x: t.x,
                  y: t.y + 1,
                  "text-anchor": "middle",
                  "font-size": "15",
                },
                "🎁"
              )
            );
            tilesLayer.appendChild(
              el(
                "text",
                {
                  x: t.x,
                  y: t.y + 15,
                  "text-anchor": "middle",
                  "font-size": "10",
                  "font-weight": "800",
                  fill: "#92400e",
                },
                String(t.index)
              )
            );
          } else {
            tilesLayer.appendChild(
              el(
                "text",
                {
                  x: t.x,
                  y: t.y + 5,
                  "text-anchor": "middle",
                  "font-size": "13.5",
                  "font-weight": "800",
                  fill: "#ffffff",
                  stroke: "#33691e",
                  "stroke-width": "0.5",
                },
                String(t.index)
              )
            );
          }
        }
      }

      svgEl.appendChild(bgLayer);
      svgEl.appendChild(pathLayer);
      svgEl.appendChild(propsLayer);
      svgEl.appendChild(tilesLayer);
      svgEl.appendChild(pawnsLayer);
    }

    // Update pawns layer smoothly
    const pawnsLayer = svgEl.querySelector("#layer-pawns");
    if (!pawnsLayer) return;

    // Group teams by tile to offset overlapping pawns cleanly
    const byTile = new Map();
    for (const tm of teams || []) {
      const rawPos = posOverrides && Object.prototype.hasOwnProperty.call(posOverrides, tm.id)
        ? posOverrides[tm.id]
        : tm.position;
      const pos = Math.max(0, Math.min(board.totalTiles, rawPos || 0));
      if (!byTile.has(pos)) byTile.set(pos, []);
      byTile.get(pos).push(tm);
    }

    const existingIds = new Set();
    for (const [pos, group] of byTile.entries()) {
      const base = tiles[pos] || tiles[0];
      group.forEach((tm, idx) => {
        existingIds.add(tm.id);
        let offX = 0;
        let offY = 0;
        if (group.length > 1) {
          const angle = (idx / group.length) * Math.PI * 2;
          const r = group.length === 2 ? 15 : 19;
          offX = Math.cos(angle) * r;
          offY = Math.sin(angle) * r;
        }
        const tx = (base.x + offX).toFixed(1);
        const ty = (base.y + offY).toFixed(1);

        let g = pawnsLayer.querySelector(`[data-team-id="${tm.id}"]`);
        if (!g) {
          g = el("g", {
            class: "pawn-group",
            "data-team-id": tm.id,
          });
          pawnsLayer.appendChild(g);
        }
        g.classList.toggle("sliding", slidingTeamId === tm.id);
        g.style.transform = `translate(${tx}px, ${ty}px)`;

        // Rebuild pawn appearance cleanly
        g.innerHTML = "";
        if (tm.isActive) {
          g.appendChild(
            el("circle", {
              cx: 0,
              cy: 0,
              r: 23,
              fill: "none",
              stroke: "#fbbf24",
              "stroke-width": 4,
              class: "pawn-active-ring",
            })
          );
        }
        const isMine = myTeamId && tm.id === myTeamId;
        g.appendChild(
          el("circle", {
            cx: 0,
            cy: 0,
            r: 17,
            fill: tm.color || "#2e7d32",
            stroke: isMine ? "#fef08a" : "#ffffff",
            "stroke-width": isMine ? 3.5 : 2.5,
          })
        );
        g.appendChild(
          el(
            "text",
            {
              x: 0,
              y: 6,
              "text-anchor": "middle",
              "font-size": "18",
            },
            tm.icon || "🎅"
          )
        );
      });
    }

    // Remove pawns of teams that no longer exist
    for (const child of Array.from(pawnsLayer.children)) {
      if (!existingIds.has(child.getAttribute("data-team-id"))) {
        child.remove();
      }
    }
  }

  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  async function animateRoll(svgEl, board, getTeams, myTeamId, rollInfo, onStepText, onComplete, prePauseMs = null) {
    if (!rollInfo || !board) {
      if (onComplete) onComplete();
      return;
    }
    try {
      const maxTile = Number(board.totalTiles || 48);
      const clamp = (v) => Math.max(0, Math.min(maxTile, Number(v) || 0));
      const fromPos = clamp(rollInfo.fromPos);
      const rawPos = clamp(rollInfo.rawPos);
      const finalPos = clamp(rollInfo.finalPos);

      const tid = rollInfo.teamId;
      const overrides = { [tid]: fromPos };
      if (svgEl) render(svgEl, board, getTeams(), myTeamId, overrides, null);
      const waitMs = prePauseMs !== null ? prePauseMs : (rollInfo.roll ? 950 : 350);
      if (rollInfo.roll && onStepText) {
        onStepText(`🎲 ${rollInfo.teamIcon} ${rollInfo.teamName} rolled a ${rollInfo.roll}!`);
      }
      await sleep(waitMs);

      const dir = rawPos >= fromPos ? 1 : -1;
      let stepIdx = 0;
      for (
        let step = fromPos + dir;
        dir > 0 ? step <= rawPos : step >= rawPos;
        step += dir
      ) {
        overrides[tid] = step;
        if (svgEl) render(svgEl, board, getTeams(), myTeamId, overrides, null);
        if (window.SFX) {
          if (dir > 0) window.SFX.playStep(stepIdx++);
          else window.SFX.playStep(Math.max(0, 5 - stepIdx++));
        }
        if (onStepText) {
          onStepText(
            dir > 0
              ? `${rollInfo.teamIcon} ${rollInfo.teamName} stepping → tile ${step}...`
              : `${rollInfo.teamIcon} ${rollInfo.teamName} stepping back → tile ${step}...`
          );
        }
        await sleep(600);
      }

      if (rollInfo.moveType === "ladder") {
        if (onStepText) onStepText(`🪜 LADDER! Climbing up to tile ${finalPos}!`);
        await sleep(550);
        overrides[tid] = finalPos;
        if (svgEl) render(svgEl, board, getTeams(), myTeamId, overrides, tid);
        if (window.SFX) window.SFX.playLadder();
        await sleep(1250);
      } else if (rollInfo.moveType === "snake") {
        if (onStepText) onStepText(`🐍 SNAKE! Sliding down to tile ${finalPos}!`);
        await sleep(550);
        overrides[tid] = finalPos;
        if (svgEl) render(svgEl, board, getTeams(), myTeamId, overrides, tid);
        if (window.SFX) window.SFX.playSnake();
        await sleep(1250);
      } else {
        await sleep(350);
      }
    } finally {
      if (onComplete) onComplete();
    }
  }

  return { render, animateRoll };
})();
