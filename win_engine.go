package main

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"fmt"
	mrand "math/rand"
	"strings"
	"sync"
	"time"
)

type Question struct {
	ID          string   `json:"id"`
	Category    string   `json:"category"`
	Level       string   `json:"level"`
	Question    string   `json:"question"`
	Options     []string `json:"options"`
	CorrectIdx  int      `json:"correctIndex"`
	Explanation string   `json:"explanation"`
	Custom      bool     `json:"custom,omitempty"`
}

type TeacherQuestionView struct {
	Question
	Used     bool `json:"used"`
	Disabled bool `json:"disabled"`
}

type Student struct {
	ID                string  `json:"id"`
	Name              string  `json:"name"`
	TeamID            string  `json:"teamId"`
	Online            bool    `json:"online"`
	LastSeen          float64 `json:"lastSeen"`
	JoinedAt          float64 `json:"joinedAt"`
	Fullscreen        bool    `json:"fullscreen"`
	Focused           bool    `json:"focused"`
	FocusStatus       string  `json:"focusStatus"`
	Violations        int     `json:"violations"`
	AwaySince         *float64 `json:"awaySince"`
	AwaySeconds       float64 `json:"awaySeconds"`
	LockedByViolation bool    `json:"lockedByViolation"`
	LockedByTeacher   bool    `json:"lockedByTeacher"`
}

type Team struct {
	ID           string   `json:"id"`
	Name         string   `json:"name"`
	Icon         string   `json:"icon"`
	Color        string   `json:"color"`
	MemberIDs    []string `json:"memberIds"`
	Position     int      `json:"position"`
	Points       int      `json:"points"`
	CorrectCount int      `json:"correctCount"`
	WrongCount   int      `json:"wrongCount"`
	RollerCursor int      `json:"rollerCursor"`
}

type TeamMemberView struct {
	ID          string `json:"id"`
	Name        string `json:"name"`
	Online      bool   `json:"online"`
	FocusStatus string `json:"focusStatus"`
	Locked      bool   `json:"locked"`
}

type TeamView struct {
	ID                    string           `json:"id"`
	Name                  string           `json:"name"`
	Icon                  string           `json:"icon"`
	Color                 string           `json:"color"`
	Position              int              `json:"position"`
	Points                int              `json:"points"`
	CorrectCount          int              `json:"correctCount"`
	WrongCount            int              `json:"wrongCount"`
	Members               []TeamMemberView `json:"members"`
	FinishedRank          *int             `json:"finishedRank"`
	IsActive              bool             `json:"isActive"`
	RecommendedRollerID   string           `json:"recommendedRollerId,omitempty"`
	RecommendedRollerName string           `json:"recommendedRollerName,omitempty"`
}

type PendingQuestion struct {
	ID          string   `json:"id"`
	QuestionID  string   `json:"questionId"`
	Category    string   `json:"category"`
	Level       string   `json:"level"`
	Question    string   `json:"question"`
	Options     []string `json:"options"`
	TeamID      string   `json:"teamId"`
	TeamName    string   `json:"teamName"`
	TeamIcon    string   `json:"teamIcon"`
	Tile        int      `json:"tile"`
	DrawnBy     string   `json:"drawnBy"`
	DrawnAt     float64  `json:"drawnAt"`
	ExpiresAt   *float64 `json:"expiresAt"`
	CorrectIdx  *int     `json:"correctIndex,omitempty"`
	Explanation string   `json:"explanation,omitempty"`
}

type RollInfo struct {
	ID          string  `json:"id"`
	TeamID      string  `json:"teamId"`
	TeamName    string  `json:"teamName"`
	TeamIcon    string  `json:"teamIcon"`
	StudentName string  `json:"studentName,omitempty"`
	Roll        int     `json:"roll,omitempty"`
	FromPos     int     `json:"fromPos"`
	RawPos      int     `json:"rawPos"`
	FinalPos    int     `json:"finalPos"`
	MoveType    string  `json:"moveType"`
	TS          float64 `json:"ts"`
}

type QuestionResult struct {
	ID          string    `json:"id"`
	QuestionID  string    `json:"questionId"`
	Question    string    `json:"question"`
	Options     []string  `json:"options"`
	TeamID      string    `json:"teamId"`
	TeamName    string    `json:"teamName"`
	TeamIcon    string    `json:"teamIcon"`
	AnsweredBy  string    `json:"answeredBy"`
	ChosenIdx   int       `json:"chosenIndex"`
	CorrectIdx  int       `json:"correctIndex"`
	IsCorrect   bool      `json:"isCorrect"`
	Explanation string    `json:"explanation"`
	OldPos      int       `json:"oldPos"`
	RawPos      int       `json:"rawPos"`
	NewPos      int       `json:"newPos"`
	MoveType    string    `json:"moveType"`
	Move        *RollInfo `json:"move,omitempty"`
	TS          float64   `json:"ts"`
}

type PublicEvent struct {
	ID   string `json:"id"`
	Time string `json:"time"`
	Text string `json:"text"`
	Kind string `json:"kind"`
}

type AlertItem struct {
	ID          string  `json:"id"`
	TS          float64 `json:"ts"`
	Time        string  `json:"time"`
	StudentID   string  `json:"studentId"`
	StudentName string  `json:"studentName"`
	TeamName    string  `json:"teamName"`
	Type        string  `json:"type"`
	Detail      string  `json:"detail"`
}

type GameSettings struct {
	StrictFocusLock      bool `json:"strictFocusLock"`
	AutoLockStrikes      int  `json:"autoLockStrikes"`
	QuestionTimerSeconds int  `json:"questionTimerSeconds"`
	BonusStepsOnCorrect  int  `json:"bonusStepsOnCorrect"`
	PenaltyStepsOnWrong  int  `json:"penaltyStepsOnWrong"`
	TeamSize             int  `json:"teamSize"`
}

type GoGameEngine struct {
	mu           sync.Mutex
	teacherPIN   string
	teacherTokens map[string]bool
	sseListeners []chan int
	rng          *mrand.Rand

	questions   []Question
	questionMap map[string]Question

	roomCode            string
	phase               string
	roundNumber         int
	students            map[string]*Student
	studentOrder        []string
	teams               []*Team
	currentTeamIndex    int
	usedQuestionIDs     []string
	disabledQuestionIDs []string
	pendingQuestion     *PendingQuestion
	lastRoll            *RollInfo
	lastQuestionResult  *QuestionResult
	finishedOrder       []string
	winnerTeamID        string
	events              []PublicEvent
	alerts              []AlertItem
	settings            GameSettings
	version             int
	publicURL           string
}

func randHex(nBytes int) string {
	b := make([]byte, nBytes)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

func nowSec() float64 {
	return float64(time.Now().UnixNano()) / 1e9
}

func formatHHMMSS(ts float64) string {
	sec := int64(ts)
	return time.Unix(sec, 0).Format("15:04:05")
}

func newGoGameEngine(teacherPIN string) (*GoGameEngine, error) {
	raw, err := embeddedAssets.ReadFile("data/questions.json")
	if err != nil {
		return nil, err
	}
	var qs []Question
	if err := json.Unmarshal(raw, &qs); err != nil {
		return nil, err
	}
	qMap := make(map[string]Question, len(qs))
	for _, q := range qs {
		qMap[q.ID] = q
	}
	eng := &GoGameEngine{
		teacherPIN:    teacherPIN,
		teacherTokens: make(map[string]bool),
		rng:           mrand.New(mrand.NewSource(time.Now().UnixNano())),
		questions:     qs,
		questionMap:   qMap,
	}
	eng.resetAllLocked(true)
	return eng, nil
}

func (e *GoGameEngine) resetAllLocked(resetSettings bool) {
	e.roomCode = "XMAS"
	e.phase = "lobby"
	e.roundNumber = 1
	e.students = make(map[string]*Student)
	e.studentOrder = nil
	e.teams = nil
	e.currentTeamIndex = 0
	e.usedQuestionIDs = nil
	e.disabledQuestionIDs = nil
	e.pendingQuestion = nil
	e.lastRoll = nil
	e.lastQuestionResult = nil
	e.finishedOrder = nil
	e.winnerTeamID = ""
	e.events = nil
	e.alerts = nil
	e.version++
	if resetSettings {
		e.settings = GameSettings{
			StrictFocusLock:      true,
			AutoLockStrikes:      10,
			QuestionTimerSeconds: 45,
			BonusStepsOnCorrect:  1,
			PenaltyStepsOnWrong:  3,
			TeamSize:             3,
		}
	}
}

func (e *GoGameEngine) SetPublicURL(url string) {
	e.mu.Lock()
	e.publicURL = strings.TrimSpace(url)
	e.bumpAndNotifyLocked()
	e.mu.Unlock()
}

func (e *GoGameEngine) bumpAndNotifyLocked() {
	e.version++
	for _, ch := range e.sseListeners {
		select {
		case ch <- e.version:
		default:
		}
	}
}

func (e *GoGameEngine) SubscribeSSE() (chan int, int) {
	ch := make(chan int, 32)
	e.mu.Lock()
	e.sseListeners = append(e.sseListeners, ch)
	v := e.version
	e.mu.Unlock()
	return ch, v
}

func (e *GoGameEngine) UnsubscribeSSE(ch chan int) {
	e.mu.Lock()
	for i, c := range e.sseListeners {
		if c == ch {
			e.sseListeners = append(e.sseListeners[:i], e.sseListeners[i+1:]...)
			break
		}
	}
	e.mu.Unlock()
}

func (e *GoGameEngine) addPublicEventLocked(text, kind string) {
	ev := PublicEvent{
		ID:   randHex(4),
		Time: formatHHMMSS(nowSec()),
		Text: text,
		Kind: kind,
	}
	e.events = append([]PublicEvent{ev}, e.events...)
	if len(e.events) > 30 {
		e.events = e.events[:30]
	}
}

func (e *GoGameEngine) addAlertLocked(st *Student, alertType, detail string) {
	t := e.getTeamLocked(st.TeamID)
	tName := "Nincs csapat"
	if t != nil {
		tName = t.Name
	}
	al := AlertItem{
		ID:          randHex(4),
		TS:          nowSec(),
		Time:        formatHHMMSS(nowSec()),
		StudentID:   st.ID,
		StudentName: st.Name,
		TeamName:    tName,
		Type:        alertType,
		Detail:      detail,
	}
	e.alerts = append([]AlertItem{al}, e.alerts...)
	if len(e.alerts) > 150 {
		e.alerts = e.alerts[:150]
	}
}

func (e *GoGameEngine) getTeamLocked(id string) *Team {
	for _, t := range e.teams {
		if t.ID == id {
			return t
		}
	}
	return nil
}

func (e *GoGameEngine) createTeamLocked() *Team {
	idx := len(e.teams)
	preset := teamPresets[idx%len(teamPresets)]
	suffix := ""
	if idx >= len(teamPresets) {
		suffix = fmt.Sprintf(" %d", idx/len(teamPresets)+1)
	}
	t := &Team{
		ID:    "team_" + randHex(3),
		Name:  preset.Name + suffix,
		Icon:  preset.Icon,
		Color: preset.Color,
	}
	e.teams = append(e.teams, t)
	return t
}

func (e *GoGameEngine) assignToTeamLocked(studentID string) *Team {
	teamSize := e.settings.TeamSize
	if teamSize < 1 {
		teamSize = 3
	}
	for _, t := range e.teams {
		if len(t.MemberIDs) < teamSize {
			found := false
			for _, mid := range t.MemberIDs {
				if mid == studentID {
					found = true
					break
				}
			}
			if !found {
				t.MemberIDs = append(t.MemberIDs, studentID)
			}
			return t
		}
	}
	t := e.createTeamLocked()
	t.MemberIDs = append(t.MemberIDs, studentID)
	return t
}

func (e *GoGameEngine) JoinStudent(name, roomCode, clientID string) (*Student, string) {
	clean := strings.Join(strings.Fields(strings.TrimSpace(name)), " ")
	if len([]rune(clean)) > 28 {
		r := []rune(clean)
		clean = string(r[:28])
	}
	if len([]rune(clean)) < 2 {
		return nil, "Please enter a name with at least 2 letters!"
	}
	code := strings.ToUpper(strings.TrimSpace(roomCode))

	e.mu.Lock()
	defer e.mu.Unlock()

	if code != "" && code != e.roomCode {
		return nil, fmt.Sprintf("Invalid room code! Active code: %s", e.roomCode)
	}
	if clientID != "" {
		if st, ok := e.students[clientID]; ok {
			st.Name = clean
			st.Online = true
			st.LastSeen = nowSec()
			if e.getTeamLocked(st.TeamID) == nil {
				t := e.assignToTeamLocked(st.ID)
				st.TeamID = t.ID
			}
			e.bumpAndNotifyLocked()
			cp := *st
			return &cp, ""
		}
	}
	for _, st := range e.students {
		if strings.EqualFold(st.Name, clean) && !st.Online {
			st.Online = true
			st.LastSeen = nowSec()
			e.bumpAndNotifyLocked()
			cp := *st
			return &cp, ""
		}
	}

	sid := clientID
	if sid == "" {
		sid = "stu_" + randHex(4)
	}
	t := e.assignToTeamLocked(sid)
	now := nowSec()
	st := &Student{
		ID:          sid,
		Name:        clean,
		TeamID:      t.ID,
		Online:      true,
		LastSeen:    now,
		JoinedAt:    now,
		Fullscreen:  false,
		Focused:     true,
		FocusStatus: "ok",
	}
	e.students[sid] = st
	e.studentOrder = append(e.studentOrder, sid)
	e.addPublicEventLocked(fmt.Sprintf("%s %s joined %s.", t.Icon, clean, t.Name), "join")
	e.bumpAndNotifyLocked()
	cp := *st
	return &cp, ""
}

func (e *GoGameEngine) ReportFocus(studentID string, fullscreen, focused bool, reason string) (*Student, string) {
	e.mu.Lock()
	defer e.mu.Unlock()

	st, ok := e.students[studentID]
	if !ok {
		return nil, "Unknown player."
	}
	now := nowSec()
	wasOnline := st.Online
	oldStatus := st.FocusStatus
	wasAway := oldStatus == "tab_away"
	st.Online = true
	st.LastSeen = now
	st.Fullscreen = fullscreen
	st.Focused = focused

	newStatus := "ok"
	if !focused {
		newStatus = "tab_away"
	}

	if st.AwaySince != nil && newStatus == "ok" {
		diff := now - *st.AwaySince
		if diff < 0 {
			diff = 0
		}
		st.AwaySeconds = float64(int((st.AwaySeconds+diff)*10+0.5)) / 10
		st.AwaySince = nil
	} else if newStatus != "ok" && st.AwaySince == nil && e.phase == "playing" {
		st.AwaySince = &now
	}

	isViolation := false
	if e.settings.StrictFocusLock && e.phase == "playing" {
		if reason == "tab_switch" || reason == "window_blur" || reason == "shortcut_attempt" {
			isViolation = true
		} else if !focused && !wasAway {
			isViolation = true
		}
	}

	if isViolation {
		st.Violations++
		detail := "Elhagyta a játékot!"
		switch reason {
		case "tab_switch":
			detail = "Másik böngészőfülre vagy alkalmazásra váltott!"
		case "window_blur":
			detail = "Elhagyta a játékablak fókuszát (Alt+Tab / másik app)!"
		case "shortcut_attempt":
			detail = "Tiltott billentyűparancsot próbált!"
		}
		strikes := e.settings.AutoLockStrikes
		if strikes > 0 && st.Violations >= strikes {
			st.LockedByViolation = true
			detail += fmt.Sprintf(" (%d. szabálysértés -> ZÁROLVA tanári feloldásig!)", st.Violations)
		} else {
			detail += fmt.Sprintf(" (%d. figyelmeztetés)", st.Violations)
		}
		e.addAlertLocked(st, reason, detail)
	}

	st.FocusStatus = newStatus
	if isViolation || !wasOnline || newStatus != oldStatus {
		e.bumpAndNotifyLocked()
	}
	cp := *st
	return &cp, ""
}

func (e *GoGameEngine) activeTeamLocked() *Team {
	if len(e.teams) == 0 {
		return nil
	}
	return e.teams[e.currentTeamIndex%len(e.teams)]
}

func (e *GoGameEngine) advanceTurnLocked() {
	if len(e.teams) == 0 {
		return
	}
	cur := e.activeTeamLocked()
	if cur != nil && len(cur.MemberIDs) > 0 {
		cur.RollerCursor = (cur.RollerCursor + 1) % len(cur.MemberIDs)
	}
	e.currentTeamIndex = (e.currentTeamIndex + 1) % len(e.teams)
	for range e.teams {
		t := e.activeTeamLocked()
		if t != nil && len(t.MemberIDs) > 0 && t.Position < TotalTiles {
			break
		}
		e.currentTeamIndex = (e.currentTeamIndex + 1) % len(e.teams)
	}
}

func (e *GoGameEngine) handleTeamFinishLocked(team *Team) bool {
	team.Position = TotalTiles
	rank := 0
	for i, id := range e.finishedOrder {
		if id == team.ID {
			rank = i + 1
			break
		}
	}
	if rank == 0 {
		e.finishedOrder = append(e.finishedOrder, team.ID)
		rank = len(e.finishedOrder)
		bonuses := []int{25, 15, 10, 5}
		if rank <= len(bonuses) {
			team.Points += bonuses[rank-1]
		} else {
			team.Points += 5
		}
		if rank == 1 {
			e.winnerTeamID = team.ID
		}
	}

	unfinishedCount := 0
	for _, t := range e.teams {
		if len(t.MemberIDs) > 0 && t.Position < TotalTiles {
			unfinishedCount++
		}
	}

	if unfinishedCount <= 1 {
		e.phase = "finished"
		winner := e.getTeamLocked(e.winnerTeamID)
		if winner == nil {
			winner = team
		}
		e.addPublicEventLocked(
			fmt.Sprintf("🏆 %s %s reached FINISH (#%d)! Round %d complete — Winner: %s %s!",
				team.Icon, team.Name, rank, e.roundNumber, winner.Icon, winner.Name),
			"win",
		)
		return true
	}

	medal := "🏅"
	switch rank {
	case 1:
		medal = "🥇"
	case 2:
		medal = "🥈"
	case 3:
		medal = "🥉"
	}
	e.addPublicEventLocked(
		fmt.Sprintf("%s %s %s finished #%d! (%d teams still racing!)", medal, team.Icon, team.Name, rank, unfinishedCount),
		"win",
	)
	return false
}

func (e *GoGameEngine) drawQuestionLocked() Question {
	used := make(map[string]bool, len(e.usedQuestionIDs))
	for _, id := range e.usedQuestionIDs {
		used[id] = true
	}
	disabled := make(map[string]bool, len(e.disabledQuestionIDs))
	for _, id := range e.disabledQuestionIDs {
		disabled[id] = true
	}
	var pool []Question
	for _, q := range e.questions {
		if !used[q.ID] && !disabled[q.ID] {
			pool = append(pool, q)
		}
	}
	if len(pool) == 0 {
		for _, q := range e.questions {
			if !disabled[q.ID] {
				pool = append(pool, q)
			}
		}
		if len(pool) == 0 {
			pool = append(pool, e.questions...)
		}
		e.usedQuestionIDs = nil
	}
	chosen := pool[e.rng.Intn(len(pool))]
	e.usedQuestionIDs = append(e.usedQuestionIDs, chosen.ID)
	return chosen
}

func (e *GoGameEngine) RollDice(studentID string) (*RollInfo, string) {
	e.mu.Lock()
	defer e.mu.Unlock()

	if e.phase != "playing" {
		return nil, "The game is currently paused or waiting to start."
	}
	if e.pendingQuestion != nil {
		return nil, "Answer the drawn Christmas card first!"
	}
	st, ok := e.students[studentID]
	if !ok {
		return nil, "Unknown player."
	}
	if st.LockedByTeacher || st.LockedByViolation {
		return nil, "Your account is locked! Please ask your teacher."
	}
	team := e.activeTeamLocked()
	if team == nil || st.TeamID != team.ID {
		return nil, "It is not your team's turn right now!"
	}

	roll := e.rng.Intn(6) + 1
	fromPos := team.Position
	rawPos := fromPos + roll
	if rawPos > TotalTiles {
		rawPos = TotalTiles
	}
	finalPos := rawPos
	moveType := "normal"

	if dest, ok := ladderMap[rawPos]; ok {
		finalPos = dest
		moveType = "ladder"
	} else if dest, ok := snakeMap[rawPos]; ok {
		finalPos = dest
		moveType = "snake"
	}

	team.Position = finalPos
	e.lastQuestionResult = nil
	e.lastRoll = &RollInfo{
		ID:          randHex(4),
		TeamID:      team.ID,
		TeamName:    team.Name,
		TeamIcon:    team.Icon,
		StudentName: st.Name,
		Roll:        roll,
		FromPos:     fromPos,
		RawPos:      rawPos,
		FinalPos:    finalPos,
		MoveType:    moveType,
		TS:          nowSec(),
	}

	switch moveType {
	case "ladder":
		e.addPublicEventLocked(
			fmt.Sprintf("%s %s (%s) rolled %d → tile %d → 🪜 LADDER UP to tile %d!",
				team.Icon, team.Name, st.Name, roll, rawPos, finalPos),
			"ladder",
		)
	case "snake":
		e.addPublicEventLocked(
			fmt.Sprintf("%s %s (%s) rolled %d → tile %d → 🐍 SNAKE DOWN to tile %d!",
				team.Icon, team.Name, st.Name, roll, rawPos, finalPos),
			"snake",
		)
	default:
		e.addPublicEventLocked(
			fmt.Sprintf("%s %s (%s) rolled %d → tile %d.",
				team.Icon, team.Name, st.Name, roll, finalPos),
			"roll",
		)
	}

	if finalPos >= TotalTiles {
		if !e.handleTeamFinishLocked(team) {
			e.advanceTurnLocked()
		}
		e.bumpAndNotifyLocked()
		cp := *e.lastRoll
		return &cp, ""
	}

	if cardTilesSet[finalPos] {
		q := e.drawQuestionLocked()
		var exp *float64
		if e.settings.QuestionTimerSeconds > 0 {
			v := nowSec() + float64(e.settings.QuestionTimerSeconds)
			exp = &v
		}
		e.pendingQuestion = &PendingQuestion{
			ID:         randHex(4),
			QuestionID: q.ID,
			Category:   q.Category,
			Level:      q.Level,
			Question:   q.Question,
			Options:    q.Options,
			TeamID:     team.ID,
			TeamName:   team.Name,
			TeamIcon:   team.Icon,
			Tile:       finalPos,
			DrawnBy:    st.Name,
			DrawnAt:    nowSec(),
			ExpiresAt:  exp,
		}
		e.addPublicEventLocked(
			fmt.Sprintf("🎁 %s %s drew a Christmas Card on tile %d!", team.Icon, team.Name, finalPos),
			"card",
		)
	} else {
		e.advanceTurnLocked()
	}

	e.bumpAndNotifyLocked()
	cp := *e.lastRoll
	return &cp, ""
}

func (e *GoGameEngine) AnswerQuestion(studentID string, optionIndex int) (*QuestionResult, string) {
	e.mu.Lock()
	defer e.mu.Unlock()

	pq := e.pendingQuestion
	if pq == nil {
		return nil, "No active question card."
	}
	st, ok := e.students[studentID]
	if !ok {
		return nil, "Unknown player."
	}
	if st.TeamID != pq.TeamID {
		return nil, "This card belongs to another team!"
	}
	if st.LockedByTeacher || st.LockedByViolation {
		return nil, "Your account is locked!"
	}
	q, ok := e.questionMap[pq.QuestionID]
	if !ok {
		e.pendingQuestion = nil
		e.advanceTurnLocked()
		e.bumpAndNotifyLocked()
		return nil, "Question not found."
	}
	if optionIndex < 0 || optionIndex >= len(q.Options) {
		return nil, "Invalid option."
	}
	team := e.getTeamLocked(pq.TeamID)
	if team == nil {
		return nil, "Team not found."
	}

	isCorrect := optionIndex == q.CorrectIdx
	bonus := e.settings.BonusStepsOnCorrect
	penalty := e.settings.PenaltyStepsOnWrong
	oldPos := team.Position
	rawPos := oldPos
	finalPos := oldPos
	moveType := "normal"

	if isCorrect {
		team.Points += 10
		team.CorrectCount++
		rawPos = oldPos + bonus
		if rawPos > TotalTiles {
			rawPos = TotalTiles
		}
		finalPos = rawPos
		if dest, ok := ladderMap[rawPos]; ok {
			finalPos = dest
			moveType = "ladder"
		} else if dest, ok := snakeMap[rawPos]; ok {
			finalPos = dest
			moveType = "snake"
		}
		team.Position = finalPos
		if moveType == "ladder" {
			e.addPublicEventLocked(
				fmt.Sprintf("✅ %s %s (%s) answered CORRECTLY! (+%d → tile %d → 🪜 LADDER UP to %d!)",
					team.Icon, team.Name, st.Name, bonus, rawPos, finalPos),
				"correct",
			)
		} else {
			e.addPublicEventLocked(
				fmt.Sprintf("✅ %s %s (%s) answered CORRECTLY! (+%d bonus step → tile %d)",
					team.Icon, team.Name, st.Name, bonus, finalPos),
				"correct",
			)
		}
	} else {
		team.WrongCount++
		rawPos = oldPos - penalty
		if rawPos < 0 {
			rawPos = 0
		}
		finalPos = rawPos
		if dest, ok := snakeMap[rawPos]; ok {
			finalPos = dest
			moveType = "snake"
		} else if dest, ok := ladderMap[rawPos]; ok {
			finalPos = dest
			moveType = "ladder"
		}
		team.Position = finalPos
		if moveType == "snake" {
			e.addPublicEventLocked(
				fmt.Sprintf("❌ %s %s (%s) missed it (−%d → tile %d → 🐍 SNAKE DOWN to tile %d!)",
					team.Icon, team.Name, st.Name, penalty, rawPos, finalPos),
				"snake",
			)
		} else {
			e.addPublicEventLocked(
				fmt.Sprintf("❌ %s %s (%s) missed it (−%d steps → tile %d)",
					team.Icon, team.Name, st.Name, penalty, finalPos),
				"wrong",
			)
		}
	}

	now := nowSec()
	res := &QuestionResult{
		ID:          randHex(4),
		QuestionID:  q.ID,
		Question:    q.Question,
		Options:     q.Options,
		TeamID:      team.ID,
		TeamName:    team.Name,
		TeamIcon:    team.Icon,
		AnsweredBy:  st.Name,
		ChosenIdx:   optionIndex,
		CorrectIdx:  q.CorrectIdx,
		IsCorrect:   isCorrect,
		Explanation: q.Explanation,
		OldPos:      oldPos,
		RawPos:      rawPos,
		NewPos:      team.Position,
		MoveType:    moveType,
		Move: &RollInfo{
			ID:       "qm_" + randHex(4),
			TeamID:   team.ID,
			TeamName: team.Name,
			TeamIcon: team.Icon,
			FromPos:  oldPos,
			RawPos:   rawPos,
			FinalPos: team.Position,
			MoveType: moveType,
			TS:       now,
		},
		TS: now,
	}
	e.lastQuestionResult = res
	e.pendingQuestion = nil

	if team.Position >= TotalTiles {
		if !e.handleTeamFinishLocked(team) {
			e.advanceTurnLocked()
		}
	} else {
		e.advanceTurnLocked()
	}

	e.bumpAndNotifyLocked()
	cp := *res
	return &cp, ""
}

func (e *GoGameEngine) LoginTeacher(pin string) string {
	if strings.TrimSpace(pin) == e.teacherPIN {
		tok := randHex(16)
		e.mu.Lock()
		e.teacherTokens[tok] = true
		e.mu.Unlock()
		return tok
	}
	return ""
}

func (e *GoGameEngine) IsValidTeacher(tok string) bool {
	if tok == "" {
		return false
	}
	e.mu.Lock()
	ok := e.teacherTokens[tok]
	e.mu.Unlock()
	return ok
}

func (e *GoGameEngine) TeacherControl(action string, payload map[string]any) (bool, string) {
	e.mu.Lock()
	defer e.mu.Unlock()

	getStr := func(k string) string {
		if v, ok := payload[k]; ok {
			if s, ok := v.(string); ok {
				return s
			}
		}
		return ""
	}

	switch action {
	case "start_game":
		if len(e.teams) == 0 {
			return false, "Még nincs csatlakozott csapat!"
		}
		e.phase = "playing"
		e.winnerTeamID = ""
		e.addPublicEventLocked(fmt.Sprintf("🎄 Teacher started Round %d!", e.roundNumber), "system")
	case "pause_game":
		e.phase = "paused"
		e.addPublicEventLocked("⏸️ Teacher paused the game.", "system")
	case "resume_game":
		if e.phase == "finished" {
			return false, "Ez a kör már véget ért — indíts új kört!"
		}
		e.phase = "playing"
		e.addPublicEventLocked("▶️ Game resumed!", "system")
	case "next_round":
		for _, t := range e.teams {
			t.Position = 0
			t.RollerCursor = 0
		}
		e.roundNumber++
		e.phase = "playing"
		e.finishedOrder = nil
		e.winnerTeamID = ""
		e.pendingQuestion = nil
		e.lastRoll = nil
		e.lastQuestionResult = nil
		e.currentTeamIndex = 0
		e.addPublicEventLocked(
			fmt.Sprintf("🔄 Round %d started — fresh questions with zero repeats!", e.roundNumber),
			"system",
		)
	case "reset_deck":
		e.usedQuestionIDs = nil
		e.addPublicEventLocked("🃏 Question deck reshuffled.", "system")
	case "full_reset":
		e.resetAllLocked(false)
	case "rebalance_teams":
		ids := make([]string, 0, len(e.students))
		for id := range e.students {
			ids = append(ids, id)
		}
		e.rng.Shuffle(len(ids), func(i, j int) { ids[i], ids[j] = ids[j], ids[i] })
		e.teams = nil
		for _, sid := range ids {
			t := e.assignToTeamLocked(sid)
			e.students[sid].TeamID = t.ID
		}
		e.currentTeamIndex = 0
		e.pendingQuestion = nil
		e.addPublicEventLocked("🎲 Teacher reshuffled the 3-player teams.", "system")
	case "move_student":
		sid := getStr("studentId")
		targetTID := getStr("teamId")
		st, ok := e.students[sid]
		if !ok {
			return false, "Diák nem található."
		}
		var targetTeam *Team
		if targetTID == "__NEW__" {
			targetTeam = e.createTeamLocked()
		} else {
			targetTeam = e.getTeamLocked(targetTID)
		}
		if targetTeam == nil {
			return false, "Célcsapat nem található."
		}
		if oldTeam := e.getTeamLocked(st.TeamID); oldTeam != nil {
			filtered := oldTeam.MemberIDs[:0]
			for _, mid := range oldTeam.MemberIDs {
				if mid != sid {
					filtered = append(filtered, mid)
				}
			}
			oldTeam.MemberIDs = filtered
		}
		found := false
		for _, mid := range targetTeam.MemberIDs {
			if mid == sid {
				found = true
				break
			}
		}
		if !found {
			targetTeam.MemberIDs = append(targetTeam.MemberIDs, sid)
		}
		st.TeamID = targetTeam.ID
		var nonEmpty []*Team
		for _, t := range e.teams {
			if len(t.MemberIDs) > 0 {
				nonEmpty = append(nonEmpty, t)
			}
		}
		e.teams = nonEmpty
		if len(e.teams) > 0 {
			e.currentTeamIndex %= len(e.teams)
		}
	case "unlock_student":
		sid := getStr("studentId")
		st, ok := e.students[sid]
		if !ok {
			return false, "Diák nem található."
		}
		st.LockedByViolation = false
		st.LockedByTeacher = false
		st.Violations = 0
		e.addAlertLocked(st, "teacher_unlock", "A tanár feloldotta a zárolást.")
	case "lock_student":
		sid := getStr("studentId")
		st, ok := e.students[sid]
		if !ok {
			return false, "Diák nem található."
		}
		st.LockedByTeacher = true
		e.addAlertLocked(st, "teacher_lock", "A tanár zárolta a diákot.")
	case "kick_student":
		sid := getStr("studentId")
		if _, ok := e.students[sid]; !ok {
			return false, "Diák nem található."
		}
		delete(e.students, sid)
		for _, t := range e.teams {
			filtered := t.MemberIDs[:0]
			for _, mid := range t.MemberIDs {
				if mid != sid {
					filtered = append(filtered, mid)
				}
			}
			t.MemberIDs = filtered
		}
		var nonEmpty []*Team
		for _, t := range e.teams {
			if len(t.MemberIDs) > 0 {
				nonEmpty = append(nonEmpty, t)
			}
		}
		e.teams = nonEmpty
		if len(e.teams) > 0 {
			e.currentTeamIndex %= len(e.teams)
		}
	case "skip_turn":
		e.pendingQuestion = nil
		e.advanceTurnLocked()
		e.addPublicEventLocked("⏭️ Teacher skipped to the next team.", "system")
	case "clear_alerts":
		e.alerts = nil
	case "update_settings":
		if v, ok := payload["strictFocusLock"].(bool); ok {
			e.settings.StrictFocusLock = v
		}
		if v, ok := payload["autoLockStrikes"].(float64); ok {
			e.settings.AutoLockStrikes = int(v)
		}
		if v, ok := payload["questionTimerSeconds"].(float64); ok {
			e.settings.QuestionTimerSeconds = int(v)
		}
		if v, ok := payload["bonusStepsOnCorrect"].(float64); ok {
			e.settings.BonusStepsOnCorrect = int(v)
		}
		if v, ok := payload["penaltyStepsOnWrong"].(float64); ok {
			e.settings.PenaltyStepsOnWrong = int(v)
		}
	case "toggle_question":
		qid := getStr("questionId")
		if _, ok := e.questionMap[qid]; !ok {
			return false, "Ismeretlen kérdés."
		}
		removed := false
		out := e.disabledQuestionIDs[:0]
		for _, id := range e.disabledQuestionIDs {
			if id == qid {
				removed = true
			} else {
				out = append(out, id)
			}
		}
		if !removed {
			out = append(out, qid)
		}
		e.disabledQuestionIDs = out
	case "add_question":
		qText := strings.TrimSpace(getStr("question"))
		rawOpts, _ := payload["options"].([]any)
		var opts []string
		for _, ro := range rawOpts {
			if s, ok := ro.(string); ok && strings.TrimSpace(s) != "" {
				opts = append(opts, strings.TrimSpace(s))
			}
		}
		if qText == "" || len(opts) != 4 {
			return false, "Add meg a kérdést és mind a 4 válaszlehetőséget!"
		}
		corrF, _ := payload["correctIndex"].(float64)
		corr := int(corrF)
		if corr < 0 || corr >= 4 {
			return false, "A helyes válasz 0 és 3 között legyen."
		}
		cat := strings.TrimSpace(getStr("category"))
		if cat == "" {
			cat = "Teacher Custom"
		}
		lvl := strings.TrimSpace(getStr("level"))
		if lvl == "" {
			lvl = "B1"
		}
		newQ := Question{
			ID:          "custom_" + randHex(3),
			Category:    cat,
			Level:       lvl,
			Question:    qText,
			Options:     opts,
			CorrectIdx:  corr,
			Explanation: strings.TrimSpace(getStr("explanation")),
			Custom:      true,
		}
		e.questions = append(e.questions, newQ)
		e.questionMap[newQ.ID] = newQ
	default:
		return false, "Ismeretlen művelet: " + action
	}

	e.bumpAndNotifyLocked()
	return true, "OK"
}

func (e *GoGameEngine) refreshOnlineLocked() {
	now := nowSec()
	for _, st := range e.students {
		if st.Online && (now-st.LastSeen > 15) {
			st.Online = false
			st.FocusStatus = "offline"
		}
	}
}

func (e *GoGameEngine) serializeTeamsLocked() []TeamView {
	activeTeam := e.activeTeamLocked()
	out := make([]TeamView, 0, len(e.teams))
	for _, t := range e.teams {
		members := make([]TeamMemberView, 0, len(t.MemberIDs))
		for _, sid := range t.MemberIDs {
			if st, ok := e.students[sid]; ok {
				members = append(members, TeamMemberView{
					ID:          st.ID,
					Name:        st.Name,
					Online:      st.Online,
					FocusStatus: st.FocusStatus,
					Locked:      st.LockedByViolation || st.LockedByTeacher,
				})
			}
		}
		var rollerID, rollerName string
		if len(t.MemberIDs) > 0 {
			rc := t.RollerCursor % len(t.MemberIDs)
			rollerID = t.MemberIDs[rc]
			if st, ok := e.students[rollerID]; ok {
				rollerName = st.Name
			}
		}
		var finRank *int
		for i, fid := range e.finishedOrder {
			if fid == t.ID {
				r := i + 1
				finRank = &r
				break
			}
		}
		isActive := activeTeam != nil && activeTeam.ID == t.ID && e.phase == "playing" && t.Position < TotalTiles
		out = append(out, TeamView{
			ID:                    t.ID,
			Name:                  t.Name,
			Icon:                  t.Icon,
			Color:                 t.Color,
			Position:              t.Position,
			Points:                t.Points,
			CorrectCount:          t.CorrectCount,
			WrongCount:            t.WrongCount,
			Members:               members,
			FinishedRank:          finRank,
			IsActive:              isActive,
			RecommendedRollerID:   rollerID,
			RecommendedRollerName: rollerName,
		})
	}
	return out
}

func (e *GoGameEngine) GetPublicState(studentID string) map[string]any {
	e.mu.Lock()
	defer e.mu.Unlock()
	e.refreshOnlineLocked()

	activeTeam := e.activeTeamLocked()
	var activeTeamID any
	if activeTeam != nil {
		activeTeamID = activeTeam.ID
	}
	var winnerID any
	if e.winnerTeamID != "" {
		winnerID = e.winnerTeamID
	}
	var me any
	if st, ok := e.students[studentID]; ok {
		cp := *st
		me = cp
	}
	events := e.events
	if len(events) > 20 {
		events = events[:20]
	}
	if events == nil {
		events = []PublicEvent{}
	}
	var pubURL any
	if e.publicURL != "" {
		pubURL = e.publicURL
	}
	return map[string]any{
		"version":            e.version,
		"roomCode":           e.roomCode,
		"publicUrl":          pubURL,
		"phase":              e.phase,
		"roundNumber":        e.roundNumber,
		"board":              getBoardPayload(),
		"teams":              e.serializeTeamsLocked(),
		"activeTeamId":       activeTeamID,
		"pendingQuestion":    e.pendingQuestion,
		"lastRoll":           e.lastRoll,
		"lastQuestionResult": e.lastQuestionResult,
		"winnerTeamId":       winnerID,
		"events":             events,
		"settings": map[string]any{
			"strictFocusLock":      e.settings.StrictFocusLock,
			"autoLockStrikes":      e.settings.AutoLockStrikes,
			"questionTimerSeconds": e.settings.QuestionTimerSeconds,
			"bonusStepsOnCorrect":  e.settings.BonusStepsOnCorrect,
			"penaltyStepsOnWrong":  e.settings.PenaltyStepsOnWrong,
		},
		"questionStats": map[string]any{
			"total": len(e.questions) - len(e.disabledQuestionIDs),
			"used":  len(e.usedQuestionIDs),
		},
		"me": me,
	}
}

func (e *GoGameEngine) GetTeacherState() map[string]any {
	e.mu.Lock()
	defer e.mu.Unlock()
	e.refreshOnlineLocked()

	usedSet := make(map[string]bool, len(e.usedQuestionIDs))
	for _, id := range e.usedQuestionIDs {
		usedSet[id] = true
	}
	disabledSet := make(map[string]bool, len(e.disabledQuestionIDs))
	for _, id := range e.disabledQuestionIDs {
		disabledSet[id] = true
	}

	studentsList := make([]Student, 0, len(e.students))
	for _, sid := range e.studentOrder {
		if st, ok := e.students[sid]; ok {
			studentsList = append(studentsList, *st)
		}
	}

	qViews := make([]TeacherQuestionView, 0, len(e.questions))
	rem := 0
	for _, q := range e.questions {
		u := usedSet[q.ID]
		d := disabledSet[q.ID]
		if !u && !d {
			rem++
		}
		qViews = append(qViews, TeacherQuestionView{
			Question: q,
			Used:     u,
			Disabled: d,
		})
	}

	var pendingFull *PendingQuestion
	if e.pendingQuestion != nil {
		cp := *e.pendingQuestion
		if q, ok := e.questionMap[cp.QuestionID]; ok {
			ci := q.CorrectIdx
			cp.CorrectIdx = &ci
			cp.Explanation = q.Explanation
		}
		pendingFull = &cp
	}

	var winnerID any
	if e.winnerTeamID != "" {
		winnerID = e.winnerTeamID
	}
	var pubURL any
	if e.publicURL != "" {
		pubURL = e.publicURL
	}
	alerts := e.alerts
	if alerts == nil {
		alerts = []AlertItem{}
	}
	events := e.events
	if events == nil {
		events = []PublicEvent{}
	}

	return map[string]any{
		"version":            e.version,
		"roomCode":           e.roomCode,
		"publicUrl":          pubURL,
		"phase":              e.phase,
		"roundNumber":        e.roundNumber,
		"board":              getBoardPayload(),
		"teams":              e.serializeTeamsLocked(),
		"students":           studentsList,
		"alerts":             alerts,
		"events":             events,
		"pendingQuestion":    pendingFull,
		"lastRoll":           e.lastRoll,
		"lastQuestionResult": e.lastQuestionResult,
		"winnerTeamId":       winnerID,
		"settings":           e.settings,
		"questions":          qViews,
		"questionStats": map[string]any{
			"total":     len(e.questions),
			"enabled":   len(e.questions) - len(disabledSet),
			"used":      len(usedSet),
			"remaining": rem,
		},
	}
}
