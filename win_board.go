package main

const TotalTiles = 48

type TilePoint struct {
	Index int `json:"index"`
	X     int `json:"x"`
	Y     int `json:"y"`
}

type LadderDef struct {
	From  int    `json:"from"`
	To    int    `json:"to"`
	Color string `json:"color"`
}

type SnakeDef struct {
	From  int    `json:"from"`
	To    int    `json:"to"`
	Color string `json:"color"`
	Belly string `json:"belly"`
}

type TeamPreset struct {
	Name  string
	Icon  string
	Color string
}

type BoardPayload struct {
	TotalTiles int         `json:"totalTiles"`
	Tiles      []TilePoint `json:"tiles"`
	CardTiles  []int       `json:"cardTiles"`
	Ladders    []LadderDef `json:"ladders"`
	Snakes     []SnakeDef  `json:"snakes"`
}

var boardTiles = func() []TilePoint {
	raw := [][2]int{
		{890, 565}, {805, 570}, {720, 572}, {635, 570}, {550, 565},
		{465, 560}, {380, 562}, {295, 568}, {210, 572}, {130, 558},
		{82, 505},
		{135, 452}, {225, 444}, {315, 440}, {405, 444}, {495, 450},
		{585, 452}, {675, 448}, {765, 442}, {855, 434},
		{912, 382},
		{855, 330}, {765, 322}, {675, 320}, {585, 326}, {495, 332},
		{405, 332}, {315, 326}, {225, 320}, {140, 312},
		{85, 258},
		{145, 208}, {240, 200}, {335, 198}, {430, 204}, {525, 210},
		{620, 210}, {715, 204}, {810, 195},
		{895, 142},
		{830, 88}, {745, 80}, {660, 78}, {575, 80}, {490, 82},
		{405, 84}, {320, 84}, {235, 84}, {150, 88},
	}
	out := make([]TilePoint, len(raw))
	for i, p := range raw {
		out[i] = TilePoint{Index: i, X: p[0], Y: p[1]}
	}
	return out
}()

var cardTilesList = []int{
	1, 3, 6, 7, 9, 10, 11, 13, 17, 18, 20, 21, 22, 24, 26,
	30, 31, 34, 38, 39, 40, 41, 44, 45, 46,
}

var cardTilesSet = func() map[int]bool {
	m := make(map[int]bool, len(cardTilesList))
	for _, t := range cardTilesList {
		m[t] = true
	}
	return m
}()

var boardLadders = []LadderDef{
	{From: 2, To: 19, Color: "#c0392b"},
	{From: 4, To: 16, Color: "#2980b9"},
	{From: 8, To: 29, Color: "#8e44ad"},
	{From: 12, To: 28, Color: "#e67e22"},
	{From: 25, To: 35, Color: "#f1c40f"},
	{From: 37, To: 42, Color: "#0288d1"},
}

var boardSnakes = []SnakeDef{
	{From: 15, To: 5, Color: "#d81b60", Belly: "#f48fb1"},
	{From: 27, To: 14, Color: "#ef6c00", Belly: "#ffcc80"},
	{From: 36, To: 23, Color: "#b71c1c", Belly: "#ef9a9a"},
	{From: 43, To: 33, Color: "#f9a825", Belly: "#fff59d"},
	{From: 47, To: 32, Color: "#6a1b9a", Belly: "#ce93d8"},
}

var ladderMap = func() map[int]int {
	m := make(map[int]int, len(boardLadders))
	for _, l := range boardLadders {
		m[l.From] = l.To
	}
	return m
}()

var snakeMap = func() map[int]int {
	m := make(map[int]int, len(boardSnakes))
	for _, s := range boardSnakes {
		m[s.From] = s.To
	}
	return m
}()

var teamPresets = []TeamPreset{
	{Name: "Team Santa", Icon: "🎅", Color: "#ff2e4c"},
	{Name: "Team Reindeer", Icon: "🦌", Color: "#8d6e63"},
	{Name: "Team Snowman", Icon: "⛄", Color: "#0288d1"},
	{Name: "Team Evergreen", Icon: "🎄", Color: "#16a34a"},
	{Name: "Team North Star", Icon: "⭐", Color: "#f59e0b"},
	{Name: "Team Gingerbread", Icon: "🍪", Color: "#ea580c"},
	{Name: "Team Penguin", Icon: "🐧", Color: "#334155"},
	{Name: "Team Jingle Bell", Icon: "🔔", Color: "#db2777"},
	{Name: "Team Snowy Owl", Icon: "🦉", Color: "#7c3aed"},
	{Name: "Team Snowflake", Icon: "❄️", Color: "#0891b2"},
	{Name: "Team Gift Box", Icon: "🎁", Color: "#be123c"},
	{Name: "Team Arctic Fox", Icon: "🦊", Color: "#d97706"},
}

func getBoardPayload() BoardPayload {
	return BoardPayload{
		TotalTiles: TotalTiles,
		Tiles:      boardTiles,
		CardTiles:  cardTilesList,
		Ladders:    boardLadders,
		Snakes:     boardSnakes,
	}
}
