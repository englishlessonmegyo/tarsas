"""Comprehensive verification tests for Karácsonyi Kígyós-Létrás."""

from __future__ import annotations

import json
import os
import threading
import unittest
import urllib.request
import urllib.error

import board
from game_engine import GameEngine
from server import AppHandler, ReusableThreadingHTTPServer
import server as srv_module


class TestBoardAndQuestions(unittest.TestCase):
    def test_board_geometry_and_non_overlap(self):
        self.assertEqual(len(board.TILES), board.TOTAL_TILES + 1)
        # Card tiles placed densely across the board (at least 20 cards, gaps 1-4)
        sorted_cards = sorted(board.CARD_TILES)
        self.assertGreaterEqual(len(sorted_cards), 20)
        for a, b in zip(sorted_cards, sorted_cards[1:]):
            self.assertIn(b - a, (1, 2, 3, 4), f"Unexpected card gap between {a} and {b}")

        ladder_starts = {l["from"] for l in board.LADDERS}
        ladder_ends = {l["to"] for l in board.LADDERS}
        snake_starts = {s["from"] for s in board.SNAKES}
        snake_ends = {s["to"] for s in board.SNAKES}

        # No overlap between cards, ladders, snakes
        all_special = (
            list(board.CARD_TILES)
            + list(ladder_starts)
            + list(ladder_ends)
            + list(snake_starts)
            + list(snake_ends)
        )
        self.assertEqual(len(all_special), len(set(all_special)), "Special tiles overlap!")

        # Ladders strictly climb visually up (y_to < y_from), snakes strictly slide down (y_to > y_from)
        for l in board.LADDERS:
            self.assertLess(l["from"], l["to"])
            self.assertLess(board.TILES[l["to"]]["y"], board.TILES[l["from"]]["y"])
        for s in board.SNAKES:
            self.assertGreater(s["from"], s["to"])
            self.assertGreater(board.TILES[s["to"]]["y"], board.TILES[s["from"]]["y"])

    def test_question_bank_quality(self):
        q_path = os.path.join(os.path.dirname(__file__), "data", "questions.json")
        with open(q_path, "r", encoding="utf-8") as f:
            questions = json.load(f)

        self.assertGreaterEqual(len(questions), 160)
        ids = set()
        texts = set()
        longest_correct = 0
        for q in questions:
            self.assertNotIn(q["id"], ids)
            self.assertNotIn(q["question"], texts)
            ids.add(q["id"])
            texts.add(q["question"])
            self.assertNotIn("Thinking", q["category"])
            self.assertNotIn("Values", q["category"])
            if "Riddle" in q["category"]:
                self.assertFalse(any("(" in o for o in q["options"]), f"Spoiler in {q['id']}")
            self.assertIn(q["level"], ("A2", "B1"))
            self.assertEqual(len(q["options"]), 4)
            self.assertTrue(all(isinstance(o, str) and o.strip() for o in q["options"]))
            self.assertIn(q["correctIndex"], (0, 1, 2, 3))
            self.assertTrue(q["explanation"].strip())
            if len(q["options"][q["correctIndex"]]) == max(len(o) for o in q["options"]):
                longest_correct += 1
        self.assertLess(longest_correct, len(questions) * 0.45, "Too many correct answers are the longest option!")


class TestGameEngine(unittest.TestCase):
    def setUp(self):
        self.engine = GameEngine(persist=False)

    def test_three_person_team_assignment(self):
        for i in range(1, 8):
            st, err = self.engine.join_student(f"Diák {i}", "XMAS")
            self.assertIsNone(err)
            self.assertIsNotNone(st)

        sizes = [len(t["memberIds"]) for t in self.engine.state["teams"]]
        self.assertEqual(sizes, [3, 3, 1])
        self.assertTrue(self.engine.state["teams"][0]["name"].startswith("Team "))

    def test_non_repeating_questions_across_rounds(self):
        for i in range(1, 7):
            self.engine.join_student(f"Tanuló {i}", "XMAS")
        ok, _ = self.engine.teacher_control("start_game", {})
        self.assertTrue(ok)

        drawn_ids = []
        for _ in range(100):
            q = self.engine._draw_question()
            drawn_ids.append(q["id"])
        self.assertEqual(len(drawn_ids), len(set(drawn_ids)), "Questions repeated within 100 draws!")

        # Start next round — usedQuestionIds must be preserved
        ok, _ = self.engine.teacher_control("next_round", {})
        self.assertTrue(ok)
        self.assertEqual(self.engine.state["roundNumber"], 2)
        self.assertEqual(len(self.engine.state["usedQuestionIds"]), 100)

        for _ in range(50):
            q = self.engine._draw_question()
            self.assertNotIn(q["id"], drawn_ids)
            drawn_ids.append(q["id"])
        self.assertEqual(len(drawn_ids), 150)

    def test_roll_card_answer_and_answer_hiding(self):
        s1, _ = self.engine.join_student("Anna", "XMAS")
        s2, _ = self.engine.join_student("Bence", "XMAS")
        s3, _ = self.engine.join_student("Csaba", "XMAS")
        self.engine.join_student("Dóra", "XMAS")
        self.engine.teacher_control("start_game", {})

        # Student on mobile without fullscreen can still play normally
        self.engine.report_focus(s1["id"], fullscreen=False, focused=True, reason="heartbeat")
        self.assertEqual(self.engine.state["students"][s1["id"]]["focusStatus"], "ok")

        # Force team 0 to land on card tile 3 by placing at 0 and rolling or simulating draw
        team0 = self.engine.state["teams"][0]
        team0["position"] = 0
        # Trigger normal roll
        roll, err = self.engine.roll_dice(s1["id"])
        self.assertIsNone(err)
        self.assertIn(roll["roll"], range(1, 7))

        # Test explicit card draw & public vs teacher answer key visibility
        self.engine.state["pendingQuestion"] = None
        self.engine.state["currentTeamIndex"] = 0
        q = self.engine._draw_question()
        self.engine.state["pendingQuestion"] = {
            "id": "pq1",
            "questionId": q["id"],
            "category": q["category"],
            "level": q["level"],
            "question": q["question"],
            "options": q["options"],
            "teamId": team0["id"],
            "teamName": team0["name"],
            "teamIcon": team0["icon"],
            "tile": 3,
            "drawnBy": s1["name"],
            "drawnAt": 1000.0,
            "expiresAt": None,
        }
        pub = self.engine.get_public_state(s1["id"])
        self.assertNotIn("correctIndex", pub["pendingQuestion"])
        teach = self.engine.get_teacher_state()
        self.assertEqual(teach["pendingQuestion"]["correctIndex"], q["correctIndex"])

        team0["position"] = 3
        res, err = self.engine.answer_question(s2["id"], q["correctIndex"])
        self.assertIsNone(err)
        self.assertTrue(res["isCorrect"])
        # +1 bonus from tile 3 lands on tile 4 (Ladder 4 -> 16)
        self.assertEqual(res["rawPos"], 4)
        self.assertEqual(team0["position"], 16)

        # Wrong answer steps back 3 tiles from 18 -> 15 (Snake 15 -> 5!)
        q2 = self.engine._draw_question()
        team1 = self.engine.state["teams"][1]
        team1["position"] = 18
        self.engine.state["pendingQuestion"] = {
            "id": "pq2",
            "questionId": q2["id"],
            "category": q2["category"],
            "level": q2["level"],
            "question": q2["question"],
            "options": q2["options"],
            "teamId": team1["id"],
            "teamName": team1["name"],
            "teamIcon": team1["icon"],
            "tile": 18,
            "drawnBy": "Dóra",
            "drawnAt": 1000.0,
            "expiresAt": None,
        }
        wrong_idx = (q2["correctIndex"] + 1) % 4
        dora_id = team1["memberIds"][0]
        res2, err2 = self.engine.answer_question(dora_id, wrong_idx)
        self.assertIsNone(err2)
        self.assertFalse(res2["isCorrect"])
        self.assertEqual(res2["rawPos"], 15)
        self.assertEqual(res2["moveType"], "snake")
        self.assertEqual(team1["position"], 5)

    def test_multi_team_finish_waits_until_one_team_remains(self):
        # Create 3 teams (7 students: 3, 3, 1)
        students = []
        for i in range(1, 8):
            st, _ = self.engine.join_student(f"Player {i}", "XMAS")
            students.append(st)
        self.engine.teacher_control("start_game", {})

        teams = self.engine.state["teams"]
        self.assertEqual(len(teams), 3)

        # Team 0 finishes at 48 -> game MUST continue because 2 teams remain!
        teams[0]["position"] = 47
        self.engine.state["currentTeamIndex"] = 0
        roll, err = self.engine.roll_dice(students[0]["id"])
        self.assertIsNone(err)
        self.assertEqual(teams[0]["position"], 48)
        self.assertEqual(self.engine.state["phase"], "playing")
        self.assertEqual(self.engine.state["finishedOrder"], [teams[0]["id"]])

        # Team 1 finishes at 48 -> now only 1 team (Team 2) remains -> game ENDS!
        teams[1]["position"] = 47
        self.engine.state["pendingQuestion"] = None
        self.engine.state["currentTeamIndex"] = 1
        roll2, err2 = self.engine.roll_dice(students[3]["id"])
        self.assertIsNone(err2)
        self.assertEqual(teams[1]["position"], 48)
        self.assertEqual(self.engine.state["phase"], "finished")
        self.assertEqual(self.engine.state["winnerTeamId"], teams[0]["id"])
        self.assertEqual(self.engine.state["finishedOrder"], [teams[0]["id"], teams[1]["id"]])

    def test_focus_violations_auto_lock_and_teacher_unlock(self):
        s1, _ = self.engine.join_student("Eszter", "XMAS")
        self.engine.teacher_control("start_game", {})
        self.engine.report_focus(s1["id"], fullscreen=False, focused=True, reason="heartbeat")

        for _ in range(9):
            self.engine.report_focus(s1["id"], fullscreen=False, focused=False, reason="tab_switch")

        st = self.engine.state["students"][s1["id"]]
        self.assertEqual(st["violations"], 9)
        self.assertFalse(st["lockedByViolation"])

        # 10th violation triggers auto-lock
        self.engine.report_focus(s1["id"], fullscreen=False, focused=False, reason="tab_switch")
        self.assertEqual(st["violations"], 10)
        self.assertTrue(st["lockedByViolation"])
        self.assertGreaterEqual(len(self.engine.state["alerts"]), 10)

        # Locked student cannot roll
        _, err = self.engine.roll_dice(s1["id"])
        self.assertIsNotNone(err)

        # Teacher unlocks
        ok, _ = self.engine.teacher_control("unlock_student", {"studentId": s1["id"]})
        self.assertTrue(ok)
        self.assertFalse(st["lockedByViolation"])
        self.assertEqual(st["violations"], 0)


class TestHTTPServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        srv_module.ENGINE = GameEngine(persist=False)
        cls.httpd = ReusableThreadingHTTPServer(("127.0.0.1", 0), AppHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _req(self, path, method="GET", body=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def test_pages_and_api_flow(self):
        for route in ("/", "/tanar", "/kivetito", "/health"):
            status, _ = self._req(route)
            self.assertEqual(status, 200)

        # Student join
        status, raw = self._req("/api/join", "POST", {"name": "Peti", "roomCode": "XMAS"})
        self.assertEqual(status, 200)
        stu = json.loads(raw)["student"]

        # Teacher unauthorized check
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req("/api/teacher/state")
        self.assertEqual(ctx.exception.code, 401)

        # Teacher login & state
        _, raw_tok = self._req("/api/teacher/login", "POST", {"pin": "imi123"})
        token = json.loads(raw_tok)["token"]
        status, raw_ts = self._req("/api/teacher/state", headers={"X-Teacher-Token": token})
        self.assertEqual(status, 200)
        tstate = json.loads(raw_ts)
        self.assertEqual(len(tstate["questions"]), 160)
        self.assertEqual(tstate["students"][0]["id"], stu["id"])


if __name__ == "__main__":
    unittest.main()
