"""Board geometry and game definitions for the Christmas Snakes & Ladders game.

Matches the winding S-curve layout from bottom-right START to top-left Snake Head FINISH
in a 1000x650 SVG coordinate system.
"""

from __future__ import annotations

TOTAL_TILES = 48  # 0 = START, 1..47 = path tiles, 48 = FINISH (Snake Head)


def _build_path_points() -> list[dict]:
    """Generate 49 evenly spaced smooth tile coordinates along 5 horizontal passes."""
    # Passes:
    # Pass 0 (bottom): y=565, x from 890 down to 130 (right -> left)
    # Curve 0->1 on left
    # Pass 1: y=445, x from 140 up to 860 (left -> right)
    # Curve 1->2 on right
    # Pass 2: y=325, x from 850 down to 150 (right -> left)
    # Curve 2->3 on left
    # Pass 3: y=205, x from 160 up to 840 (left -> right)
    # Curve 3->4 on right
    # Pass 4 (top): y=85, x from 820 down to 170 (right -> left, finishing at snake head)
    raw_waypoints = [
        # Pass 0 (bottom, right -> left): 0..9
        (890, 565), (805, 570), (720, 572), (635, 570), (550, 565),
        (465, 560), (380, 562), (295, 568), (210, 572), (130, 558),
        # Left curve 0->1: 10
        (82, 505),
        # Pass 1 (left -> right): 11..19
        (135, 452), (225, 444), (315, 440), (405, 444), (495, 450),
        (585, 452), (675, 448), (765, 442), (855, 434),
        # Right curve 1->2: 20
        (912, 382),
        # Pass 2 (right -> left): 21..29
        (855, 330), (765, 322), (675, 320), (585, 326), (495, 332),
        (405, 332), (315, 326), (225, 320), (140, 312),
        # Left curve 2->3: 30
        (85, 258),
        # Pass 3 (left -> right): 31..38
        (145, 208), (240, 200), (335, 198), (430, 204), (525, 210),
        (620, 210), (715, 204), (810, 195),
        # Right curve 3->4: 39
        (895, 142),
        # Pass 4 (top, right -> left): 40..48
        (830, 88), (745, 80), (660, 78), (575, 80), (490, 82),
        (405, 84), (320, 84), (235, 84), (150, 88),
    ]
    tiles = []
    for idx, (x, y) in enumerate(raw_waypoints):
        tiles.append({"index": idx, "x": x, "y": y})
    return tiles


TILES = _build_path_points()

# High-density Mystery Christmas Question Cards on all non-ladder/snake tiles!
CARD_TILES = {
    1, 3, 6, 7, 9, 10, 11, 13, 17, 18, 20, 21, 22, 24, 26,
    30, 31, 34, 38, 39, 40, 41, 44, 45, 46,
}

# Ladders climb strictly UP visually (y[to] < y[from]), no overlap with CARD_TILES
LADDERS = [
    {"from": 2, "to": 19, "color": "#c0392b"},    # red ladder (bottom-right -> pass 1)
    {"from": 4, "to": 16, "color": "#2980b9"},    # blue ladder (bottom-center -> pass 1)
    {"from": 8, "to": 29, "color": "#8e44ad"},    # tall purple ladder (bottom-left -> pass 2)
    {"from": 12, "to": 28, "color": "#e67e22"},   # orange ladder (pass 1 -> pass 2)
    {"from": 25, "to": 35, "color": "#f1c40f"},   # yellow ladder (pass 2 -> pass 3)
    {"from": 37, "to": 42, "color": "#0288d1"},   # sky blue ladder (pass 3 -> pass 4)
]

# Snakes slide strictly DOWN visually (y[to] > y[from]), no overlap with CARD_TILES or LADDERS
SNAKES = [
    {"from": 15, "to": 5, "color": "#d81b60", "belly": "#f48fb1"},    # magenta snake (3 steps behind card 18!)
    {"from": 27, "to": 14, "color": "#ef6c00", "belly": "#ffcc80"},   # orange snake (3 steps behind card 30!)
    {"from": 36, "to": 23, "color": "#b71c1c", "belly": "#ef9a9a"},   # crimson snake (3 steps behind card 39!)
    {"from": 43, "to": 33, "color": "#f9a825", "belly": "#fff59d"},   # amber snake (3 steps behind card 46!)
    {"from": 47, "to": 32, "color": "#6a1b9a", "belly": "#ce93d8"},   # purple snake near finish!
]

LADDER_MAP = {item["from"]: item["to"] for item in LADDERS}
SNAKE_MAP = {item["from"]: item["to"] for item in SNAKES}

TEAM_PRESETS = [
    {"name": "Team Santa", "icon": "🎅", "color": "#ff2e4c"},
    {"name": "Team Reindeer", "icon": "🦌", "color": "#8d6e63"},
    {"name": "Team Snowman", "icon": "⛄", "color": "#0288d1"},
    {"name": "Team Evergreen", "icon": "🎄", "color": "#16a34a"},
    {"name": "Team North Star", "icon": "⭐", "color": "#f59e0b"},
    {"name": "Team Gingerbread", "icon": "🍪", "color": "#ea580c"},
    {"name": "Team Penguin", "icon": "🐧", "color": "#334155"},
    {"name": "Team Jingle Bell", "icon": "🔔", "color": "#db2777"},
    {"name": "Team Snowy Owl", "icon": "🦉", "color": "#7c3aed"},
    {"name": "Team Snowflake", "icon": "❄️", "color": "#0891b2"},
    {"name": "Team Gift Box", "icon": "🎁", "color": "#be123c"},
    {"name": "Team Arctic Fox", "icon": "🦊", "color": "#d97706"},
]


def get_board_payload() -> dict:
    return {
        "totalTiles": TOTAL_TILES,
        "tiles": TILES,
        "cardTiles": sorted(CARD_TILES),
        "ladders": LADDERS,
        "snakes": SNAKES,
    }
