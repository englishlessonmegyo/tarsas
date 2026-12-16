"""Multiplayer game state engine for Christmas Snakes & Ladders."""

from __future__ import annotations

import json
import os
import random
import threading
import time
import uuid

from board import (
    CARD_TILES,
    LADDER_MAP,
    SNAKE_MAP,
    TEAM_PRESETS,
    TOTAL_TILES,
    get_board_payload,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
QUESTIONS_FILE = os.path.join(BASE_DIR, "data", "questions.json")
STATE_FILE = os.path.join(BASE_DIR, "data", "state.json")


def _now() -> float:
    return time.time()


def _format_hhmmss(ts: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(ts))


class GameEngine:
    def __init__(
        self,
        questions_path: str = QUESTIONS_FILE,
        state_path: str = STATE_FILE,
        teacher_pin: str = "imi123",
        persist: bool = True,
    ):
        self.lock = threading.RLock()
        self.questions_path = questions_path
        self.state_path = state_path
        self.teacher_pin = os.environ.get("TEACHER_PIN", teacher_pin)
        self.persist = persist
        self.teacher_tokens: set[str] = set()
        self.sse_listeners: list = []

        self.questions: list[dict] = self._load_questions()
        self.question_map: dict[str, dict] = {q["id"]: q for q in self.questions}

        self.state: dict = self._default_state()
        if self.persist and os.path.exists(self.state_path):
            self._load_state()

    def _load_questions(self) -> list[dict]:
        with open(self.questions_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data

    def _default_state(self) -> dict:
        return {
            "roomCode": "XMAS",
            "phase": "lobby",  # lobby | playing | paused | finished
            "roundNumber": 1,
            "students": {},  # studentId -> dict
            "teams": [],  # list of team dicts
            "currentTeamIndex": 0,
            "usedQuestionIds": [],
            "disabledQuestionIds": [],
            "pendingQuestion": None,
            "lastRoll": None,
            "lastQuestionResult": None,
            "finishedOrder": [],
            "winnerTeamId": None,
            "events": [],  # public game feed (last 30)
            "alerts": [],  # teacher-only focus/cheat alerts (last 150)
            "settings": {
                "strictFocusLock": True,
                "autoLockStrikes": 10,
                "questionTimerSeconds": 45,
                "bonusStepsOnCorrect": 1,
                "penaltyStepsOnWrong": 3,
                "teamSize": 3,
            },
            "version": 1,
        }

    def _load_state(self) -> None:
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict) and "teams" in saved and "students" in saved:
                default = self._default_state()
                default.update(saved)
                # Ensure nested settings keys exist
                s = self._default_state()["settings"]
                s.update(saved.get("settings", {}))
                default["settings"] = s
                # On fresh server boot, mark sockets offline until heartbeat arrives
                for st in default["students"].values():
                    st["online"] = False
                self.state = default
                # Re-sync custom questions if saved
                for cq in saved.get("customQuestions", []):
                    if cq["id"] not in self.question_map:
                        self.questions.append(cq)
                        self.question_map[cq["id"]] = cq
        except Exception:
            pass

    def _save_state(self) -> None:
        if not self.persist:
            return
        try:
            os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
            tmp_path = self.state_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self.state, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp_path, self.state_path)
        except Exception:
            pass

    def _bump_and_notify(self) -> None:
        self.state["version"] += 1
        ver = self.state["version"]
        listeners = list(self.sse_listeners)
        for q in listeners:
            try:
                q.put_nowait(ver)
            except Exception:
                try:
                    q.get_nowait()
                    q.put_nowait(ver)
                except Exception:
                    pass
        self._save_state()

    def _add_public_event(self, text: str, kind: str = "info") -> None:
        self.state["events"].insert(
            0,
            {
                "id": uuid.uuid4().hex[:8],
                "time": _format_hhmmss(_now()),
                "text": text,
                "kind": kind,
            },
        )
        self.state["events"] = self.state["events"][:30]

    def _add_alert(
        self, student: dict, alert_type: str, detail: str
    ) -> None:
        team = self._get_team(student.get("teamId"))
        self.state["alerts"].insert(
            0,
            {
                "id": uuid.uuid4().hex[:8],
                "ts": _now(),
                "time": _format_hhmmss(_now()),
                "studentId": student["id"],
                "studentName": student["name"],
                "teamName": team["name"] if team else "Nincs csapat",
                "type": alert_type,
                "detail": detail,
            },
        )
        self.state["alerts"] = self.state["alerts"][:150]

    def _get_team(self, team_id: str | None) -> dict | None:
        if not team_id:
            return None
        for t in self.state["teams"]:
            if t["id"] == team_id:
                return t
        return None

    def _create_team(self) -> dict:
        idx = len(self.state["teams"])
        preset = TEAM_PRESETS[idx % len(TEAM_PRESETS)]
        suffix = "" if idx < len(TEAM_PRESETS) else f" {idx // len(TEAM_PRESETS) + 1}"
        team = {
            "id": f"team_{uuid.uuid4().hex[:6]}",
            "name": f"{preset['name']}{suffix}",
            "icon": preset["icon"],
            "color": preset["color"],
            "memberIds": [],
            "position": 0,
            "points": 0,
            "correctCount": 0,
            "wrongCount": 0,
            "rollerCursor": 0,
        }
        self.state["teams"].append(team)
        return team

    def _assign_to_team(self, student_id: str) -> dict:
        team_size = max(1, int(self.state["settings"].get("teamSize", 3)))
        # Fill first existing team that has fewer than team_size members
        for team in self.state["teams"]:
            if len(team["memberIds"]) < team_size:
                if student_id not in team["memberIds"]:
                    team["memberIds"].append(student_id)
                return team
        team = self._create_team()
        team["memberIds"].append(student_id)
        return team

    # ---------------- Student Actions ----------------

    def join_student(
        self, name: str, room_code: str = "XMAS", client_id: str | None = None
    ) -> tuple[dict | None, str | None]:
        clean_name = " ".join((name or "").strip().split())[:28]
        if len(clean_name) < 2:
            return None, "Please enter a name with at least 2 letters!"
        code = (room_code or "").strip().upper()
        with self.lock:
            if code and code != self.state["roomCode"]:
                return None, f"Invalid room code! Active code: {self.state['roomCode']}"

            # Reconnect by client_id if already registered
            if client_id and client_id in self.state["students"]:
                st = self.state["students"][client_id]
                st["name"] = clean_name
                st["online"] = True
                st["lastSeen"] = _now()
                if not self._get_team(st.get("teamId")):
                    team = self._assign_to_team(st["id"])
                    st["teamId"] = team["id"]
                self._bump_and_notify()
                return st, None

            # Check duplicate name reconnect if offline
            for st in self.state["students"].values():
                if st["name"].lower() == clean_name.lower() and not st["online"]:
                    st["online"] = True
                    st["lastSeen"] = _now()
                    self._bump_and_notify()
                    return st, None

            student_id = client_id or f"stu_{uuid.uuid4().hex[:8]}"
            team = self._assign_to_team(student_id)
            student = {
                "id": student_id,
                "name": clean_name,
                "teamId": team["id"],
                "online": True,
                "lastSeen": _now(),
                "joinedAt": _now(),
                "fullscreen": False,
                "focused": True,
                "focusStatus": "ok",  # ok | tab_away | offline
                "violations": 0,
                "awaySince": None,
                "awaySeconds": 0.0,
                "lockedByViolation": False,
                "lockedByTeacher": False,
            }
            self.state["students"][student_id] = student
            self._add_public_event(
                f"{team['icon']} {clean_name} joined {team['name']}.", "join"
            )
            self._bump_and_notify()
            return student, None

    def report_focus(
        self,
        student_id: str,
        fullscreen: bool,
        focused: bool,
        reason: str = "heartbeat",
    ) -> tuple[dict | None, str | None]:
        with self.lock:
            st = self.state["students"].get(student_id)
            if not st:
                return None, "Ismeretlen diák."

            now = _now()
            was_online = bool(st.get("online"))
            old_status = st.get("focusStatus")
            was_away = old_status == "tab_away"
            st["online"] = True
            st["lastSeen"] = now
            st["fullscreen"] = bool(fullscreen)
            st["focused"] = bool(focused)

            strict = bool(self.state["settings"].get("strictFocusLock", True))
            active_game = self.state["phase"] == "playing"

            if not focused:
                new_status = "tab_away"
            else:
                new_status = "ok"

            # Accumulate away duration if returning from away
            if st["awaySince"] is not None and new_status == "ok":
                st["awaySeconds"] = round(
                    st["awaySeconds"] + max(0.0, now - st["awaySince"]), 1
                )
                st["awaySince"] = None
            elif new_status != "ok" and st["awaySince"] is None and active_game:
                st["awaySince"] = now

            # Count violation if exiting focus / switching tabs during active play
            is_violation = False
            if strict and active_game:
                if reason in ("tab_switch", "window_blur", "shortcut_attempt"):
                    is_violation = True
                elif not focused and not was_away:
                    is_violation = True

            if is_violation:
                st["violations"] += 1
                strikes = int(self.state["settings"].get("autoLockStrikes", 10))
                msg_map = {
                    "tab_switch": "Másik böngészőfülre vagy alkalmazásra váltott!",
                    "window_blur": "Elhagyta a játékablak fókuszát (Alt+Tab / másik app)!",
                    "shortcut_attempt": "Tiltott billentyűparancsot próbált (új fül / fejlesztői eszközök)!",
                    "heartbeat": "Elhagyta a játékablakot!",
                }
                detail = msg_map.get(reason, "Elhagyta a játékot!")
                if strikes > 0 and st["violations"] >= strikes:
                    st["lockedByViolation"] = True
                    detail += f" ({st['violations']}. szabálysértés -> ZÁROLVA tanári feloldásig!)"
                else:
                    detail += f" ({st['violations']}. figyelmeztetés)"
                self._add_alert(st, reason, detail)

            st["focusStatus"] = new_status
            if is_violation or not was_online or new_status != old_status:
                self._bump_and_notify()
            return st, None

    def _active_team(self) -> dict | None:
        teams = self.state["teams"]
        if not teams:
            return None
        idx = self.state["currentTeamIndex"] % len(teams)
        return teams[idx]

    def _advance_turn(self) -> None:
        teams = self.state["teams"]
        if not teams:
            return
        cur = self._active_team()
        if cur and cur["memberIds"]:
            cur["rollerCursor"] = (cur.get("rollerCursor", 0) + 1) % len(cur["memberIds"])
        self.state["currentTeamIndex"] = (self.state["currentTeamIndex"] + 1) % len(teams)
        # Skip empty teams or teams that already reached FINISH
        for _ in range(len(teams)):
            t = self._active_team()
            if t and t["memberIds"] and t.get("position", 0) < TOTAL_TILES:
                break
            self.state["currentTeamIndex"] = (self.state["currentTeamIndex"] + 1) % len(teams)

    def _handle_team_finish(self, team: dict) -> bool:
        """Record team finishing at tile 48. Returns True if the entire round is now finished."""
        team["position"] = TOTAL_TILES
        order = self.state.setdefault("finishedOrder", [])
        if team["id"] not in order:
            order.append(team["id"])
            rank = len(order)
            bonus_table = [25, 15, 10, 5]
            team["points"] += bonus_table[rank - 1] if rank <= len(bonus_table) else 5
            if rank == 1:
                self.state["winnerTeamId"] = team["id"]
        else:
            rank = order.index(team["id"]) + 1

        active_teams = [t for t in self.state["teams"] if t["memberIds"]]
        unfinished = [t for t in active_teams if t.get("position", 0) < TOTAL_TILES]

        if len(unfinished) <= 1:
            self.state["phase"] = "finished"
            winner = self._get_team(self.state.get("winnerTeamId")) or team
            self._add_public_event(
                f"🏆 {team['icon']} {team['name']} reached FINISH (#{rank})! Round {self.state['roundNumber']} complete — Winner: {winner['icon']} {winner['name']}!",
                "win",
            )
            return True

        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank, "🏅")
        self._add_public_event(
            f"{medal} {team['icon']} {team['name']} finished #{rank}! ({len(unfinished)} teams still racing!)",
            "win",
        )
        return False

    def _draw_question(self) -> dict:
        used = set(self.state["usedQuestionIds"])
        disabled = set(self.state["disabledQuestionIds"])
        pool = [q for q in self.questions if q["id"] not in used and q["id"] not in disabled]
        if not pool:
            # Extremely rare fallback if >160 cards drawn in one session
            pool = [q for q in self.questions if q["id"] not in disabled] or list(self.questions)
            self.state["usedQuestionIds"] = []
        chosen = random.choice(pool)
        self.state["usedQuestionIds"].append(chosen["id"])
        return chosen

    def roll_dice(self, student_id: str) -> tuple[dict | None, str | None]:
        with self.lock:
            if self.state["phase"] != "playing":
                return None, "The game is currently paused or waiting to start."
            if self.state["pendingQuestion"] is not None:
                return None, "Answer the drawn Christmas card first!"

            st = self.state["students"].get(student_id)
            if not st:
                return None, "Unknown player."
            if st.get("lockedByTeacher") or st.get("lockedByViolation"):
                return None, "Your account is locked! Please ask your teacher."

            team = self._active_team()
            if not team or st["teamId"] != team["id"]:
                return None, "It is not your team's turn right now!"

            roll = random.randint(1, 6)
            from_pos = team["position"]
            raw_pos = min(TOTAL_TILES, from_pos + roll)
            final_pos = raw_pos
            move_type = "normal"

            if raw_pos in LADDER_MAP:
                final_pos = LADDER_MAP[raw_pos]
                move_type = "ladder"
            elif raw_pos in SNAKE_MAP:
                final_pos = SNAKE_MAP[raw_pos]
                move_type = "snake"

            team["position"] = final_pos
            self.state["lastQuestionResult"] = None
            self.state["lastRoll"] = {
                "id": uuid.uuid4().hex[:8],
                "teamId": team["id"],
                "teamName": team["name"],
                "teamIcon": team["icon"],
                "studentName": st["name"],
                "roll": roll,
                "fromPos": from_pos,
                "rawPos": raw_pos,
                "finalPos": final_pos,
                "moveType": move_type,
                "ts": _now(),
            }

            if move_type == "ladder":
                self._add_public_event(
                    f"{team['icon']} {team['name']} ({st['name']}) rolled {roll} → tile {raw_pos} → 🪜 LADDER UP to tile {final_pos}!",
                    "ladder",
                )
            elif move_type == "snake":
                self._add_public_event(
                    f"{team['icon']} {team['name']} ({st['name']}) rolled {roll} → tile {raw_pos} → 🐍 SNAKE DOWN to tile {final_pos}!",
                    "snake",
                )
            else:
                self._add_public_event(
                    f"{team['icon']} {team['name']} ({st['name']}) rolled {roll} → tile {final_pos}.",
                    "roll",
                )

            if final_pos >= TOTAL_TILES:
                round_done = self._handle_team_finish(team)
                if not round_done:
                    self._advance_turn()
                self._bump_and_notify()
                return self.state["lastRoll"], None

            if final_pos in CARD_TILES:
                q = self._draw_question()
                timer_sec = int(self.state["settings"].get("questionTimerSeconds", 45))
                self.state["pendingQuestion"] = {
                    "id": uuid.uuid4().hex[:8],
                    "questionId": q["id"],
                    "category": q["category"],
                    "level": q["level"],
                    "question": q["question"],
                    "options": q["options"],
                    "teamId": team["id"],
                    "teamName": team["name"],
                    "teamIcon": team["icon"],
                    "tile": final_pos,
                    "drawnBy": st["name"],
                    "drawnAt": _now(),
                    "expiresAt": _now() + timer_sec if timer_sec > 0 else None,
                }
                self._add_public_event(
                    f"🎁 {team['icon']} {team['name']} drew a Christmas Card on tile {final_pos}!",
                    "card",
                )
            else:
                self._advance_turn()

            self._bump_and_notify()
            return self.state["lastRoll"], None

    def answer_question(
        self, student_id: str, option_index: int
    ) -> tuple[dict | None, str | None]:
        with self.lock:
            pq = self.state.get("pendingQuestion")
            if not pq:
                return None, "No active question card."

            st = self.state["students"].get(student_id)
            if not st:
                return None, "Unknown player."
            if st["teamId"] != pq["teamId"]:
                return None, "This card belongs to another team!"
            if st.get("lockedByTeacher") or st.get("lockedByViolation"):
                return None, "Your account is locked!"

            q = self.question_map.get(pq["questionId"])
            if not q:
                self.state["pendingQuestion"] = None
                self._advance_turn()
                self._bump_and_notify()
                return None, "Question not found."

            if not isinstance(option_index, int) or option_index < 0 or option_index >= len(q["options"]):
                return None, "Invalid option."

            team = self._get_team(pq["teamId"])
            if not team:
                return None, "Team not found."

            is_correct = option_index == q["correctIndex"]
            bonus = int(self.state["settings"].get("bonusStepsOnCorrect", 1))
            penalty = int(self.state["settings"].get("penaltyStepsOnWrong", 3))

            old_pos = team["position"]
            move_type = "normal"
            if is_correct:
                team["points"] += 10
                team["correctCount"] += 1
                raw_pos = min(TOTAL_TILES, old_pos + bonus)
                final_pos = raw_pos
                if raw_pos in LADDER_MAP:
                    final_pos = LADDER_MAP[raw_pos]
                    move_type = "ladder"
                elif raw_pos in SNAKE_MAP:
                    final_pos = SNAKE_MAP[raw_pos]
                    move_type = "snake"
                team["position"] = final_pos
                if move_type == "ladder":
                    self._add_public_event(
                        f"✅ {team['icon']} {team['name']} ({st['name']}) answered CORRECTLY! (+{bonus} → tile {raw_pos} → 🪜 LADDER UP to {final_pos}!)",
                        "correct",
                    )
                else:
                    self._add_public_event(
                        f"✅ {team['icon']} {team['name']} ({st['name']}) answered CORRECTLY! (+{bonus} bonus step → tile {final_pos})",
                        "correct",
                    )
            else:
                team["wrongCount"] += 1
                raw_pos = max(0, old_pos - penalty)
                final_pos = raw_pos
                if raw_pos in SNAKE_MAP:
                    final_pos = SNAKE_MAP[raw_pos]
                    move_type = "snake"
                elif raw_pos in LADDER_MAP:
                    final_pos = LADDER_MAP[raw_pos]
                    move_type = "ladder"
                team["position"] = final_pos
                if move_type == "snake":
                    self._add_public_event(
                        f"❌ {team['icon']} {team['name']} ({st['name']}) missed it (−{penalty} → tile {raw_pos} → 🐍 SNAKE DOWN to tile {final_pos}!)",
                        "snake",
                    )
                else:
                    self._add_public_event(
                        f"❌ {team['icon']} {team['name']} ({st['name']}) missed it (−{penalty} steps → tile {final_pos})",
                        "wrong",
                    )

            result = {
                "id": uuid.uuid4().hex[:8],
                "questionId": q["id"],
                "question": q["question"],
                "options": q["options"],
                "teamId": team["id"],
                "teamName": team["name"],
                "teamIcon": team["icon"],
                "answeredBy": st["name"],
                "chosenIndex": option_index,
                "correctIndex": q["correctIndex"],
                "isCorrect": is_correct,
                "explanation": q["explanation"],
                "oldPos": old_pos,
                "rawPos": raw_pos,
                "newPos": team["position"],
                "moveType": move_type,
                "move": {
                    "id": f"qm_{uuid.uuid4().hex[:8]}",
                    "teamId": team["id"],
                    "teamName": team["name"],
                    "teamIcon": team["icon"],
                    "fromPos": old_pos,
                    "rawPos": raw_pos,
                    "finalPos": team["position"],
                    "moveType": move_type,
                    "ts": _now(),
                },
                "ts": _now(),
            }
            self.state["lastQuestionResult"] = result
            self.state["pendingQuestion"] = None

            if team["position"] >= TOTAL_TILES:
                round_done = self._handle_team_finish(team)
                if not round_done:
                    self._advance_turn()
            else:
                self._advance_turn()

            self._bump_and_notify()
            return result, None

    # ---------------- Teacher Actions ----------------

    def login_teacher(self, pin: str) -> str | None:
        if (pin or "").strip() == self.teacher_pin:
            token = uuid.uuid4().hex
            with self.lock:
                self.teacher_tokens.add(token)
            return token
        return None

    def is_valid_teacher(self, token: str | None) -> bool:
        return bool(token and token in self.teacher_tokens)

    def teacher_control(self, action: str, payload: dict) -> tuple[bool, str]:
        with self.lock:
            if action == "start_game":
                if not self.state["teams"]:
                    return False, "Még nincs csatlakozott csapat!"
                self.state["phase"] = "playing"
                self.state["winnerTeamId"] = None
                self._add_public_event(
                    f"🎄 Teacher started Round {self.state['roundNumber']}!",
                    "system",
                )
            elif action == "pause_game":
                self.state["phase"] = "paused"
                self._add_public_event("⏸️ Teacher paused the game.", "system")
            elif action == "resume_game":
                if self.state["phase"] == "finished":
                    return False, "Ez a kör már véget ért — indíts új kört!"
                self.state["phase"] = "playing"
                self._add_public_event("▶️ Game resumed!", "system")
            elif action == "next_round":
                # Reset positions and start a new round WITHOUT repeating used questions!
                for t in self.state["teams"]:
                    t["position"] = 0
                    t["rollerCursor"] = 0
                self.state["roundNumber"] += 1
                self.state["phase"] = "playing"
                self.state["finishedOrder"] = []
                self.state["winnerTeamId"] = None
                self.state["pendingQuestion"] = None
                self.state["lastRoll"] = None
                self.state["lastQuestionResult"] = None
                self.state["currentTeamIndex"] = 0
                self._add_public_event(
                    f"🔄 Round {self.state['roundNumber']} started — fresh questions with zero repeats!",
                    "system",
                )
            elif action == "reset_deck":
                self.state["usedQuestionIds"] = []
                self._add_public_event("🃏 Question deck reshuffled.", "system")
            elif action == "full_reset":
                settings = dict(self.state["settings"])
                self.state = self._default_state()
                self.state["settings"] = settings
            elif action == "rebalance_teams":
                all_ids = list(self.state["students"].keys())
                random.shuffle(all_ids)
                self.state["teams"] = []
                for sid in all_ids:
                    team = self._assign_to_team(sid)
                    self.state["students"][sid]["teamId"] = team["id"]
                self.state["currentTeamIndex"] = 0
                self.state["pendingQuestion"] = None
                self._add_public_event("🎲 Teacher reshuffled the 3-player teams.", "system")
            elif action == "move_student":
                sid = payload.get("studentId")
                target_tid = payload.get("teamId")
                st = self.state["students"].get(sid)
                if not st:
                    return False, "Diák nem található."
                if target_tid == "__NEW__":
                    target_team = self._create_team()
                else:
                    target_team = self._get_team(target_tid)
                if not target_team:
                    return False, "Célcsapat nem található."
                old_team = self._get_team(st.get("teamId"))
                if old_team and sid in old_team["memberIds"]:
                    old_team["memberIds"].remove(sid)
                if sid not in target_team["memberIds"]:
                    target_team["memberIds"].append(sid)
                st["teamId"] = target_team["id"]
                # Remove empty teams
                self.state["teams"] = [t for t in self.state["teams"] if t["memberIds"]]
                if self.state["teams"]:
                    self.state["currentTeamIndex"] %= len(self.state["teams"])
            elif action == "unlock_student":
                sid = payload.get("studentId")
                st = self.state["students"].get(sid)
                if not st:
                    return False, "Diák nem található."
                st["lockedByViolation"] = False
                st["lockedByTeacher"] = False
                st["violations"] = 0
                self._add_alert(st, "teacher_unlock", "A tanár feloldotta a zárolást.")
            elif action == "lock_student":
                sid = payload.get("studentId")
                st = self.state["students"].get(sid)
                if not st:
                    return False, "Diák nem található."
                st["lockedByTeacher"] = True
                self._add_alert(st, "teacher_lock", "A tanár zárolta a diákot.")
            elif action == "kick_student":
                sid = payload.get("studentId")
                st = self.state["students"].pop(sid, None)
                if not st:
                    return False, "Diák nem található."
                for t in self.state["teams"]:
                    if sid in t["memberIds"]:
                        t["memberIds"].remove(sid)
                self.state["teams"] = [t for t in self.state["teams"] if t["memberIds"]]
                team_ids = {t["id"] for t in self.state["teams"]}
                pq = self.state.get("pendingQuestion")
                if pq and pq.get("teamId") not in team_ids:
                    self.state["pendingQuestion"] = None
                if self.state["teams"]:
                    self.state["currentTeamIndex"] %= len(self.state["teams"])
                else:
                    self.state["currentTeamIndex"] = 0
            elif action == "skip_turn":
                self.state["pendingQuestion"] = None
                self._advance_turn()
                self._add_public_event("⏭️ Teacher skipped to the next team.", "system")
            elif action == "clear_alerts":
                self.state["alerts"] = []
            elif action == "update_settings":
                s = self.state["settings"]
                if "strictFocusLock" in payload:
                    s["strictFocusLock"] = bool(payload["strictFocusLock"])
                int_bounds = {
                    "autoLockStrikes": (0, 50),
                    "questionTimerSeconds": (0, 300),
                    "bonusStepsOnCorrect": (0, 6),
                    "penaltyStepsOnWrong": (0, 6),
                    "teamSize": (1, 10),
                }
                for k, (lo, hi) in int_bounds.items():
                    if k in payload:
                        try:
                            s[k] = max(lo, min(hi, int(payload[k])))
                        except (TypeError, ValueError):
                            pass
            elif action == "toggle_question":
                qid = payload.get("questionId")
                if qid not in self.question_map:
                    return False, "Ismeretlen kérdés."
                disabled = self.state["disabledQuestionIds"]
                if qid in disabled:
                    disabled.remove(qid)
                else:
                    disabled.append(qid)
            elif action == "add_question":
                q_text = (payload.get("question") or "").strip()
                options = [str(o).strip() for o in (payload.get("options") or [])]
                if not q_text or len(options) != 4 or any(not o for o in options):
                    return False, "Add meg a kérdést és mind a 4 válaszlehetőséget!"
                try:
                    correct_idx = int(payload.get("correctIndex", 0))
                except (TypeError, ValueError):
                    return False, "Érvénytelen helyes válasz index."
                if not (0 <= correct_idx < 4):
                    return False, "A helyes válasz 0 és 3 között legyen."
                new_q = {
                    "id": f"custom_{uuid.uuid4().hex[:6]}",
                    "category": (payload.get("category") or "Teacher Custom").strip(),
                    "level": (payload.get("level") or "B1").strip(),
                    "question": q_text,
                    "options": options,
                    "correctIndex": correct_idx,
                    "explanation": (payload.get("explanation") or "").strip(),
                    "discussionPrompt": (payload.get("discussionPrompt") or "").strip(),
                    "custom": True,
                }
                self.questions.append(new_q)
                self.question_map[new_q["id"]] = new_q
                self.state.setdefault("customQuestions", []).append(new_q)
            else:
                return False, f"Ismeretlen művelet: {action}"

            self._bump_and_notify()
            return True, "OK"

    # ---------------- Read Views ----------------

    def _refresh_online_flags(self) -> None:
        now = _now()
        for st in self.state["students"].values():
            if st["online"] and (now - st.get("lastSeen", 0) > 15):
                st["online"] = False
                st["focusStatus"] = "offline"

    def _serialize_teams(self) -> list[dict]:
        teams_out = []
        active_team = self._active_team()
        for t in self.state["teams"]:
            members = []
            for sid in t["memberIds"]:
                st = self.state["students"].get(sid)
                if st:
                    members.append(
                        {
                            "id": st["id"],
                            "name": st["name"],
                            "online": st["online"],
                            "focusStatus": st["focusStatus"],
                            "locked": bool(st["lockedByViolation"] or st["lockedByTeacher"]),
                        }
                    )
            roller_id = None
            roller_name = None
            if t["memberIds"]:
                rc = t.get("rollerCursor", 0) % len(t["memberIds"])
                roller_id = t["memberIds"][rc]
                if roller_id in self.state["students"]:
                    roller_name = self.state["students"][roller_id]["name"]
            finished_order = self.state.get("finishedOrder", [])
            finished_rank = (finished_order.index(t["id"]) + 1) if t["id"] in finished_order else None
            teams_out.append(
                {
                    "id": t["id"],
                    "name": t["name"],
                    "icon": t["icon"],
                    "color": t["color"],
                    "position": t["position"],
                    "points": t["points"],
                    "correctCount": t["correctCount"],
                    "wrongCount": t["wrongCount"],
                    "members": members,
                    "finishedRank": finished_rank,
                    "isActive": bool(active_team and active_team["id"] == t["id"] and self.state["phase"] == "playing" and t["position"] < TOTAL_TILES),
                    "recommendedRollerId": roller_id,
                    "recommendedRollerName": roller_name,
                }
            )
        return teams_out

    def _read_public_url(self) -> str | None:
        tunnel_file = os.path.join(BASE_DIR, "tunnel_url.txt")
        try:
            if os.path.exists(tunnel_file):
                with open(tunnel_file, "r", encoding="utf-8") as f:
                    url = f.read().strip()
                    if url.startswith("http"):
                        return url
        except OSError:
            pass
        return None

    def get_public_state(self, student_id: str | None = None) -> dict:
        with self.lock:
            self._refresh_online_flags()
            active_team = self._active_team()
            me = self.state["students"].get(student_id) if student_id else None
            pq = self.state["pendingQuestion"]
            # Strip answer key from public state (only visible to teacher)
            public_pq = dict(pq) if pq else None

            return {
                "version": self.state["version"],
                "roomCode": self.state["roomCode"],
                "publicUrl": self._read_public_url(),
                "phase": self.state["phase"],
                "roundNumber": self.state["roundNumber"],
                "board": get_board_payload(),
                "teams": self._serialize_teams(),
                "activeTeamId": active_team["id"] if active_team else None,
                "pendingQuestion": public_pq,
                "lastRoll": self.state["lastRoll"],
                "lastQuestionResult": self.state["lastQuestionResult"],
                "winnerTeamId": self.state["winnerTeamId"],
                "events": self.state["events"][:20],
                "settings": {
                    "strictFocusLock": self.state["settings"]["strictFocusLock"],
                    "autoLockStrikes": self.state["settings"]["autoLockStrikes"],
                    "questionTimerSeconds": self.state["settings"]["questionTimerSeconds"],
                    "bonusStepsOnCorrect": self.state["settings"]["bonusStepsOnCorrect"],
                    "penaltyStepsOnWrong": self.state["settings"]["penaltyStepsOnWrong"],
                },
                "questionStats": {
                    "total": len(self.questions) - len(self.state["disabledQuestionIds"]),
                    "used": len(self.state["usedQuestionIds"]),
                },
                "me": me,
            }

    def get_teacher_state(self) -> dict:
        with self.lock:
            self._refresh_online_flags()
            used_set = set(self.state["usedQuestionIds"])
            disabled_set = set(self.state["disabledQuestionIds"])
            students_list = sorted(
                self.state["students"].values(),
                key=lambda s: (s.get("teamId") or "", s.get("joinedAt", 0)),
            )
            questions_out = [
                {
                    **q,
                    "used": q["id"] in used_set,
                    "disabled": q["id"] in disabled_set,
                }
                for q in self.questions
            ]
            # Include correct answer info for active pending question
            pending_full = None
            if self.state["pendingQuestion"]:
                pending_full = dict(self.state["pendingQuestion"])
                q = self.question_map.get(pending_full["questionId"])
                if q:
                    pending_full["correctIndex"] = q["correctIndex"]
                    pending_full["explanation"] = q["explanation"]

            return {
                "version": self.state["version"],
                "roomCode": self.state["roomCode"],
                "publicUrl": self._read_public_url(),
                "phase": self.state["phase"],
                "roundNumber": self.state["roundNumber"],
                "board": get_board_payload(),
                "teams": self._serialize_teams(),
                "students": students_list,
                "alerts": self.state["alerts"],
                "events": self.state["events"],
                "pendingQuestion": pending_full,
                "lastRoll": self.state["lastRoll"],
                "lastQuestionResult": self.state["lastQuestionResult"],
                "winnerTeamId": self.state["winnerTeamId"],
                "settings": self.state["settings"],
                "questions": questions_out,
                "questionStats": {
                    "total": len(self.questions),
                    "enabled": len(self.questions) - len(disabled_set),
                    "used": len(used_set),
                    "remaining": max(
                        0,
                        len([q for q in self.questions if q["id"] not in used_set and q["id"] not in disabled_set]),
                    ),
                },
            }
