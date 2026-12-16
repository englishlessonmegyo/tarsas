package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestGoEngineAndHTTP(t *testing.T) {
	eng, err := newGoGameEngine("imi123")
	if err != nil {
		t.Fatalf("newGoGameEngine: %v", err)
	}
	if len(eng.questions) < 160 {
		t.Fatalf("expected >= 160 questions, got %d", len(eng.questions))
	}

	// 7 students -> teams of 3, 3, 1
	var students []*Student
	for i := 1; i <= 7; i++ {
		st, errMsg := eng.JoinStudent("Player "+string(rune('A'+i-1)), "XMAS", "")
		if errMsg != "" || st == nil {
			t.Fatalf("join error: %s", errMsg)
		}
		students = append(students, st)
	}
	if len(eng.teams) != 3 || len(eng.teams[0].MemberIDs) != 3 || len(eng.teams[1].MemberIDs) != 3 || len(eng.teams[2].MemberIDs) != 1 {
		t.Fatalf("unexpected team sizes")
	}

	// Start game
	ok, msg := eng.TeacherControl("start_game", map[string]any{})
	if !ok {
		t.Fatalf("start_game failed: %s", msg)
	}

	// Test wrong answer -3 -> snake slide (tile 18 -> 15 -> 5)
	team0 := eng.teams[0]
	team0.Position = 18
	q := eng.drawQuestionLocked()
	eng.pendingQuestion = &PendingQuestion{
		ID:         "pq1",
		QuestionID: q.ID,
		Category:   q.Category,
		Level:      q.Level,
		Question:   q.Question,
		Options:    q.Options,
		TeamID:     team0.ID,
		TeamName:   team0.Name,
		TeamIcon:   team0.Icon,
		Tile:       18,
		DrawnBy:    students[0].Name,
	}
	wrongIdx := (q.CorrectIdx + 1) % 4
	res, errMsg := eng.AnswerQuestion(students[0].ID, wrongIdx)
	if errMsg != "" {
		t.Fatalf("AnswerQuestion failed: %s", errMsg)
	}
	if res.RawPos != 15 || res.MoveType != "snake" || team0.Position != 5 {
		t.Fatalf("expected 18 -> 15 -> snake 5, got raw=%d type=%s pos=%d", res.RawPos, res.MoveType, team0.Position)
	}

	// Multi-team finish: team0 finishes -> still playing; team1 finishes -> finished!
	eng.pendingQuestion = nil
	team0.Position = 47
	eng.currentTeamIndex = 0
	if _, errMsg := eng.RollDice(students[0].ID); errMsg != "" {
		t.Fatalf("roll0: %s", errMsg)
	}
	if team0.Position != 48 || eng.phase != "playing" {
		t.Fatalf("expected team0 finished and phase still playing, got pos=%d phase=%s", team0.Position, eng.phase)
	}

	eng.pendingQuestion = nil
	eng.teams[1].Position = 47
	eng.currentTeamIndex = 1
	if _, errMsg := eng.RollDice(students[3].ID); errMsg != "" {
		t.Fatalf("roll1: %s", errMsg)
	}
	if eng.phase != "finished" || eng.winnerTeamID != team0.ID {
		t.Fatalf("expected finished with winner team0, got phase=%s winner=%s", eng.phase, eng.winnerTeamID)
	}

	// HTTP routes check via httptest
	handler := buildGameHandler(eng)
	for _, route := range []string{"/", "/tanar", "/kivetito", "/health", "/static/sfx.js"} {
		req := httptest.NewRequest(http.MethodGet, route, nil)
		rec := httptest.NewRecorder()
		handler.ServeHTTP(rec, req)
		if rec.Code != http.StatusOK {
			t.Fatalf("route %s returned %d", route, rec.Code)
		}
	}

	// Teacher auth check
	loginBody, _ := json.Marshal(map[string]string{"pin": "imi123"})
	req := httptest.NewRequest(http.MethodPost, "/api/teacher/login", bytes.NewReader(loginBody))
	rec := httptest.NewRecorder()
	handler.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("teacher login returned %d", rec.Code)
	}
}
