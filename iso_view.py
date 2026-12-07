"""iso_view.py - the night-time isometric city.

How it works (simple version):
  * World coordinates (x, y) are the same flat numbers the simulation uses.
  * project() turns them into screen positions with the classic 2:1 isometric
    formula:  screen_x = (x - y) * a      screen_y = (x + y) * a / 2 - z * a
  * Everything that never moves (ground, roads, neon lines) is painted ONCE
    per zoom level. Buildings and trees are pre-drawn into small sprites.
  * Each frame we blit the ground, then draw sprites and agents sorted by
    depth (x + y) so things in front cover things behind.
"""
import math
import random

import pygame

import config as cfg
from locations import ROAD_Y, ROAD_HALF
from ui_kit import make_font, pill

LEVELS = (0.74, 1.04, 1.45)          # isometric scale 'a' for each zoom level
BASE_A = LEVELS[0]

CYAN = (60, 230, 255)
MAGENTA = (255, 86, 190)
AMBER = (255, 208, 120)
LIME = (130, 222, 96)
TEAL = (60, 220, 200)

PROF_COLOR = {
    cfg.FARMER: (120, 230, 120), cfg.WORKER: (255, 172, 64), cfg.TRADER: (204, 134, 255),
    cfg.RESEARCHER: (112, 192, 255), cfg.LEADER: (255, 110, 142),
}
OUTFIT = {
    cfg.FARMER: (84, 170, 92), cfg.WORKER: (70, 124, 214), cfg.TRADER: (154, 96, 192),
    cfg.RESEARCHER: (232, 236, 246), cfg.LEADER: (214, 70, 96),
}
ACTION_STYLE = {
    cfg.EAT: ("Eating", (234, 108, 78)), cfg.REST: ("Zzz...", (110, 120, 230)),
    cfg.WORK: ("Working", (226, 156, 10)), cfg.FARM: ("Farming", (56, 166, 84)),
    cfg.SELL: ("Selling", (30, 180, 160)), cfg.BUY: ("Buying", (30, 180, 160)),
    cfg.FORAGE: ("Foraging", (132, 190, 40)), cfg.TRADE: ("Trading", (168, 108, 230)),
    cfg.RESEARCH: ("Researching", (70, 140, 230)), cfg.LEAD: ("Organising", (230, 90, 120)),
    cfg.SOCIALIZE: ("Chatting", (226, 96, 160)),
}
HOUSE_PALETTE = [  # (wall, roof)
    ((104, 74, 80), (176, 64, 80)), ((64, 92, 124), (66, 126, 184)),
    ((118, 100, 62), (204, 140, 54)), ((92, 72, 122), (140, 90, 184)),
    ((64, 108, 80), (74, 160, 98)),
]
TREE_PALETTE = [  # (dark, light)
    ((74, 52, 44), (122, 82, 54)), ((28, 78, 66), (44, 120, 92)),
    ((88, 60, 44), (150, 104, 56)), ((24, 62, 74), (40, 104, 112)),
]


def mul(color, f):
    return tuple(max(0, min(255, int(c * f))) for c in color)


def screen_delta_to_world(dx, dy, a):
    """Convert a screen-space movement into a world-space movement."""
    u, v = dx / a, 2 * dy / a
    return (u + v) / 2, (v - u) / 2


# ===================================================================== sprite
class Sprite:
    """A small transparent picture of one object, with an 'anchor' so we know
    where its world origin (x=0, y=0, z=0) sits inside the picture."""

    def __init__(self, a, w, d, h_total, front=30):
        self.a = a
        minx = -(d + front) * a - 30
        maxx = (w + front) * a + 30
        miny = -(h_total + 50) * a - 30
        maxy = (w + d + front) * 0.5 * a + 30
        self.surf = pygame.Surface((int(maxx - minx), int(maxy - miny)), pygame.SRCALPHA)
        self.ax, self.ay = -minx, -miny

    def pt(self, x, y, z=0.0):
        return (self.ax + (x - y) * self.a, self.ay + (x + y) * self.a * 0.5 - z * self.a)

    def poly(self, color, pts3):
        pygame.draw.polygon(self.surf, color, [self.pt(*p) for p in pts3])

    def line(self, color, p, q, width=1):
        pygame.draw.line(self.surf, color, self.pt(*p), self.pt(*q), max(1, int(width)))

    def glow(self, p3, radius, color, alpha):
        r = int(radius * self.a) + 2
        tmp = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        for k in (1.0, 0.66, 0.33):
            pygame.draw.circle(tmp, (*color, int(alpha * (1.1 - k))), (r, r), max(1, int(r * k)))
        px, py = self.pt(*p3)
        self.surf.blit(tmp, (px - r, py - r))


def draw_box(sp, x0, y0, z0, w, d, h, left, right, top):
    sp.poly(left, [(x0, y0 + d, z0), (x0 + w, y0 + d, z0), (x0 + w, y0 + d, z0 + h), (x0, y0 + d, z0 + h)])
    sp.poly(right, [(x0 + w, y0, z0), (x0 + w, y0 + d, z0), (x0 + w, y0 + d, z0 + h), (x0 + w, y0, z0 + h)])
    sp.poly(top, [(x0, y0, z0 + h), (x0 + w, y0, z0 + h), (x0 + w, y0 + d, z0 + h), (x0, y0 + d, z0 + h)])


def windows(sp, face, length, const, h, cols, rows, rng, lit_p, dim=1.0, z0=12, z1=None, mx=10):
    z1 = z1 if z1 is not None else h - 10
    cw = (length - 2 * mx) / cols
    rh = (z1 - z0) / rows
    for c in range(cols):
        for r in range(rows):
            u0, u1 = mx + c * cw + cw * 0.2, mx + (c + 1) * cw - cw * 0.2
            v0, v1 = z0 + r * rh + rh * 0.2, z0 + (r + 1) * rh - rh * 0.25
            lit = rng.random() < lit_p
            col = mul((255, 214, 130), dim) if lit else mul((34, 54, 86), dim)
            if face == "L":
                pts = [(u0, const, v0), (u1, const, v0), (u1, const, v1), (u0, const, v1)]
            else:
                pts = [(const, u0, v0), (const, u1, v0), (const, u1, v1), (const, u0, v1)]
            sp.poly(col, pts)


def neon_edges(sp, color, edges, width=2):
    for w, al in ((width * 4, 40), (width * 2, 90), (width, 235)):
        for p, q in edges:
            sp.line((*color, al), p, q, w)


def top_rim(w, d, h):
    return [((0, 0, h), (w, 0, h)), ((w, 0, h), (w, d, h)), ((w, d, h), (0, d, h)), ((0, d, h), (0, 0, h))]


# ====================================================================== level
class Level:
    """Everything that depends on the zoom level: the pre-painted ground and
    the pre-drawn sprites."""

    def __init__(self, places, trees, idx):
        self.places = places
        self.a = LEVELS[idx]
        a = self.a
        self.k = a / BASE_A
        self.ox = cfg.WORLD_H * a + 60
        self.oy = 120 * a + 40
        self.W = int((cfg.WORLD_W + cfg.WORLD_H) * a + 120)
        self.H = int((cfg.WORLD_W + cfg.WORLD_H) * a * 0.5 + self.oy + 40 * a + 60)
        self.items = []
        self.sprites = {}
        self._build_ground()
        self._build_items(trees)

    def P(self, x, y, z=0.0):
        return (self.ox + (x - y) * self.a, self.oy + (x + y) * self.a * 0.5 - z * self.a)

    # ---------------------------------------------------------------- ground
    def _neon(self, pts, color, closed=False, strength=1.0):
        for w, al in ((9, 24), (5, 55), (2, 210)):
            pygame.draw.lines(self.neon, (*color, int(al * strength)), closed, pts, max(1, int(w * self.k)))

    def _zone(self, rect, fill, neon=None, strength=1.0):
        x, y, w, h = rect
        pts = [self.P(x, y), self.P(x + w, y), self.P(x + w, y + h), self.P(x, y + h)]
        pygame.draw.polygon(self.ground, fill, pts)
        if neon:
            self._neon(pts, neon, True, strength)

    def _circle(self, cx, cy, rx, ry=None, n=72):
        ry = ry if ry is not None else rx
        return [self.P(cx + rx * math.cos(i * 6.2832 / n), cy + ry * math.sin(i * 6.2832 / n)) for i in range(n)]

    def _build_ground(self):
        a, k = self.a, self.k
        g = self.ground = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self.neon = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        P = self.P
        c = [P(0, 0), P(cfg.WORLD_W, 0), P(cfg.WORLD_W, cfg.WORLD_H), P(0, cfg.WORLD_H)]
        th = 18 * a
        pygame.draw.polygon(g, (7, 11, 22), [c[3], c[2], (c[2][0], c[2][1] + th), (c[3][0], c[3][1] + th)])
        pygame.draw.polygon(g, (5, 8, 16), [c[1], c[2], (c[2][0], c[2][1] + th), (c[1][0], c[1][1] + th)])
        pygame.draw.polygon(g, (13, 21, 38), c)
        for gx in range(0, cfg.WORLD_W + 1, 43):
            pygame.draw.line(g, (21, 35, 60), P(gx, 0), P(gx, cfg.WORLD_H))
        for gy in range(0, cfg.WORLD_H + 1, 40):
            pygame.draw.line(g, (21, 35, 60), P(0, gy), P(cfg.WORLD_W, gy))

        # pond
        pygame.draw.polygon(g, (14, 44, 92), self._circle(130, 70, 50, 30))
        self._neon(self._circle(130, 70, 50, 30), (80, 160, 255), True, 0.6)
        self._neon(self._circle(122, 66, 24, 12), (60, 120, 200), True, 0.3)

        # building pads
        for p in self.places.values():
            x, y, w, h = p.rect
            if p.kind == "house":
                self._zone((x - 6, y - 6, w + 12, h + 12), (22, 31, 50), (70, 110, 160), 0.35)
            elif p.kind == "work":
                self._zone((x - 10, y - 10, w + 20, h + 20), (22, 34, 56), CYAN, 0.6)
            elif p.kind == "market":
                self._zone((x - 10, y - 10, w + 20, h + 20), (34, 26, 48), MAGENTA, 0.6)

        # farm
        fx, fy, fw, fh = self.places["farm"].rect
        self._zone((fx, fy, fw, fh), (36, 28, 22), LIME, 0.7)
        for r in range(7):
            ry = fy + 70 + r * 22
            self._zone((fx + 14, ry, fw - 28, 8), (24, 18, 14))
            for cx in range(fx + 22, fx + fw - 20, 16):
                px, py = P(cx, ry + 4)
                pygame.draw.ellipse(g, (62, 160, 78), (px - 4 * k, py - 3 * k, 8 * k, 6 * k))
                pygame.draw.ellipse(g, (112, 210, 110), (px - 2 * k, py - 4 * k, 4 * k, 3 * k))

        # park + plaza
        px0, py0, pw, ph = self.places["park"].rect
        self._zone((px0, py0, pw, ph), (13, 40, 48), TEAL, 0.7)
        cx, cy = px0 + pw // 2, py0 + 148
        self._zone((px0 + 14, cy - 7, pw - 28, 14), (30, 62, 74))
        self._zone((cx - 7, py0 + 8, 14, ph - 16), (30, 62, 74))
        pygame.draw.polygon(g, (20, 62, 84), self._circle(cx, cy, 40))
        for r, s in ((46, 0.85), (76, 0.5), (104, 0.35)):
            self._neon(self._circle(cx, cy, r), CYAN, True, s)

        # roads + sidewalks
        top, bot = ROAD_Y - ROAD_HALF, ROAD_Y + ROAD_HALF
        self._zone((0, top - 10, cfg.WORLD_W, 10), (36, 45, 66))
        self._zone((0, bot, cfg.WORLD_W, 10), (36, 45, 66))
        self._zone((0, top, cfg.WORLD_W, 2 * ROAD_HALF), (24, 30, 46))
        for p in self.places.values():
            ex, ey = p.entrance
            if p.kind in ("house", "work", "market"):
                self._zone((ex - 14, ey - 24, 28, 24 + 8), (36, 45, 66))
            else:
                self._zone((ex - 12, bot + 10, 24, p.rect[1] - bot - 10), (46, 56, 78))
        self._neon([P(0, top), P(cfg.WORLD_W, top)], CYAN)
        self._neon([P(0, bot), P(cfg.WORLD_W, bot)], CYAN)
        for x in range(8, cfg.WORLD_W, 44):
            self._neon([P(x, ROAD_Y), P(x + 22, ROAD_Y)], (50, 140, 180), False, 0.6)

        # lamp posts along the road
        for x in range(40, cfg.WORLD_W, 88):
            for yy in (top - 8, bot + 8):
                px, py = P(x, yy)
                for r, al in ((10, 30), (6, 70), (3, 230)):
                    pygame.draw.circle(self.neon, (*AMBER, al), (int(px), int(py - 6 * a)), max(1, int(r * k)))

        self._neon(c, CYAN, True, 0.9)
        g.blit(self.neon, (0, 0))

    # --------------------------------------------------------------- sprites
    def _build_items(self, trees):
        for p in self.places.values():
            x, y, w, d = p.rect
            if p.kind == "house":
                i = int(p.key.split("_")[1])
                self._add(f"house{i}", self._house(i), x, y, x + w / 2 + y + d / 2)
            elif p.kind == "work":
                self._add("work", self._work(), x, y, x + w / 2 + y + d / 2)
            elif p.kind == "market":
                self._add("market", self._market(), x, y, x + w / 2 + y + d / 2)
            elif p.kind == "farm":
                self._add("barn", self._barn(), x + 14, y + 10, x + 14 + 38 + y + 10 + 30)
                self._add("mill", self._mill(), x + w - 40, y + 14, x + w - 40 + 9 + y + 14 + 9)
            elif p.kind == "park":
                self._add("tower", self._tower(), x + w // 2 - 8, y + 140, x + w // 2 + y + 148)
        for tx, ty, var in trees:
            self._add(f"tree{var}", self._tree(var), tx, ty, tx + ty)
        self.items.sort(key=lambda it: it[0])

    def _add(self, name, sprite, x, y, depth):
        self.sprites[name] = sprite
        self.items.append((depth, name, x, y))

    def _house(self, i):
        a = self.a
        w, d, h, r = 76, 72, 40, 24
        sp = Sprite(a, w, d, h + r + 30)
        wall, roof = HOUSE_PALETTE[i % 5]
        rng = random.Random(100 + i)
        draw_box(sp, 0, 0, 0, w, d, h, wall, mul(wall, 0.72), mul(wall, 0.9))
        windows(sp, "L", w, d, h, 2, 1, rng, 0.8, 1.0, z0=16, z1=34, mx=8)
        windows(sp, "R", d, w, h, 2, 1, rng, 0.6, 0.72, z0=16, z1=34, mx=10)
        sp.poly((255, 196, 108), [(w / 2 - 8, d, 0), (w / 2 + 8, d, 0), (w / 2 + 8, d, 26), (w / 2 - 8, d, 26)])
        sp.poly(mul(wall, 0.72), [(w, 0, h), (w, d, h), (w, d / 2, h + r)])
        sp.poly(roof, [(-4, d + 6, h - 2), (w + 4, d + 6, h - 2), (w + 4, d / 2, h + r), (-4, d / 2, h + r)])
        sp.poly(mul(roof, 0.8), [(w + 4, d + 6, h - 2), (w + 4, d / 2, h + r), (w + 4, d / 2 - 5, h + r - 3), (w + 4, d + 1, h - 5)])
        sp.line(mul(roof, 1.4), (-4, d / 2, h + r), (w + 4, d / 2, h + r), 2)
        draw_box(sp, w - 24, 14, h + 6, 9, 9, 24, (130, 70, 60), (96, 52, 46), (150, 84, 70))
        sp.glow((w / 2, d + 2, 24), 24, (255, 200, 110), 95)
        return sp

    def _work(self):
        a = self.a
        w, d, h = 150, 118, 96
        sp = Sprite(a, w, d, h + 60)
        rng = random.Random(7)
        left, right, top = (58, 80, 116), (40, 56, 88), (74, 100, 146)
        draw_box(sp, 0, 0, 0, w, d, h, left, right, top)
        windows(sp, "L", w, d, h, 6, 6, rng, 0.7, 1.0, z0=12, z1=h - 8, mx=10)
        windows(sp, "R", d, w, h, 5, 6, rng, 0.6, 0.72, z0=12, z1=h - 8, mx=10)
        sp.poly((255, 196, 108), [(w / 2 - 11, d, 0), (w / 2 + 11, d, 0), (w / 2 + 11, d, 26), (w / 2 - 11, d, 26)])
        neon_edges(sp, CYAN, top_rim(w, d, h))
        cx, cy = sp.pt(w * 0.3, d * 0.5, h + 4)
        pygame.draw.circle(sp.surf, (150, 196, 250), (int(cx), int(cy - 10 * a)), int(16 * a))
        pygame.draw.circle(sp.surf, (214, 236, 255), (int(cx - 5 * a), int(cy - 15 * a)), int(6 * a))
        sp.line((200, 204, 224), (w * 0.8, d * 0.3, h), (w * 0.8, d * 0.3, h + 40), 2)
        sp.glow((w * 0.8, d * 0.3, h + 42), 12, (255, 70, 90), 220)
        return sp

    def _market(self):
        a = self.a
        w, d, h = 164, 108, 54
        sp = Sprite(a, w, d, h + 40, front=40)
        left, right, top = (124, 94, 78), (92, 68, 58), (104, 80, 72)
        draw_box(sp, 0, 0, 0, w, d, h, left, right, top)
        sp.poly((44, 30, 30), [(14, d, 0), (w - 14, d, 0), (w - 14, d, 32), (14, d, 32)])
        sp.poly((255, 190, 100), [(14, d, 26), (w - 14, d, 26), (w - 14, d, 32), (14, d, 32)])
        n = 8
        for i in range(n):
            col = (214, 70, 90) if i % 2 == 0 else (248, 238, 228)
            x0, x1 = i * w / n, (i + 1) * w / n
            sp.poly(col, [(x0, d, h - 2), (x1, d, h - 2), (x1, d + 18, h - 18), (x0, d + 18, h - 18)])
        neon_edges(sp, MAGENTA, [((0, d + 18, h - 18), (w, d + 18, h - 18))], 2)
        for bx, col in ((22, (220, 70, 60)), (48, (130, 200, 70)), (124, (240, 184, 52))):
            draw_box(sp, bx, d + 4, 0, 16, 12, 10, (150, 108, 70), (110, 78, 50), (170, 124, 80))
            sp.glow((bx + 8, d + 10, 12), 8, col, 200)
        sp.glow((w / 2, d + 2, 20), 40, (255, 150, 200), 60)
        return sp

    def _barn(self):
        a = self.a
        w, d, h, r = 76, 60, 30, 18
        sp = Sprite(a, w, d, h + r + 20)
        draw_box(sp, 0, 0, 0, w, d, h, (150, 50, 56), (108, 34, 42), (130, 44, 50))
        sp.poly((108, 34, 42), [(w, 0, h), (w, d, h), (w, d / 2, h + r)])
        sp.poly((176, 66, 70), [(-4, d + 5, h - 2), (w + 4, d + 5, h - 2), (w + 4, d / 2, h + r), (-4, d / 2, h + r)])
        sp.poly((60, 22, 28), [(w / 2 - 12, d, 0), (w / 2 + 12, d, 0), (w / 2 + 12, d, 22), (w / 2 - 12, d, 22)])
        for p, q in (((w / 2 - 12, d, 0), (w / 2 + 12, d, 22)), ((w / 2 + 12, d, 0), (w / 2 - 12, d, 22))):
            sp.line((240, 230, 220), p, q, 2)
        return sp

    def _mill(self):
        a = self.a
        sp = Sprite(a, 18, 18, 80)
        draw_box(sp, 0, 0, 0, 18, 18, 52, (96, 106, 140), (66, 74, 104), (120, 132, 170))
        sp.poly((200, 70, 80), [(-2, 18, 52), (20, 18, 52), (20, 0, 52), (9, 9, 66)])
        return sp

    def _tower(self):
        a = self.a
        sp = Sprite(a, 16, 16, 150, front=30)
        draw_box(sp, -12, -12, 0, 40, 40, 5, (40, 70, 96), (28, 52, 76), (54, 90, 120))
        draw_box(sp, 0, 0, 5, 16, 16, 120, (24, 66, 92), (16, 48, 70), (60, 230, 255))
        for z in range(18, 120, 18):
            sp.poly((*CYAN,), [(0, 16, z), (16, 16, z), (16, 16, z + 3), (0, 16, z + 3)])
            sp.poly(mul(CYAN, 0.6), [(16, 0, z), (16, 16, z), (16, 16, z + 3), (16, 0, z + 3)])
        sp.glow((8, 8, 128), 30, CYAN, 120)
        return sp

    def _tree(self, var):
        a = self.a
        dark, light = TREE_PALETTE[var % 4]
        sp = Sprite(a, 1, 1, 60, front=26)
        sp.line((70, 52, 44), (0, 0, 0), (0, 0, 14), 4 * self.k)
        cx, cy = sp.pt(0, 0, 25)
        r = 13 * a
        pygame.draw.circle(sp.surf, dark, (int(cx), int(cy + r * 0.25)), int(r * 1.05))
        pygame.draw.circle(sp.surf, mul(dark, 1.25), (int(cx - r * 0.45), int(cy - r * 0.05)), int(r * 0.8))
        pygame.draw.circle(sp.surf, light, (int(cx + r * 0.3), int(cy - r * 0.35)), int(r * 0.7))
        if var % 2 == 0:
            for dx, dy in ((-0.4, 0.2), (0.35, -0.1), (0.05, 0.5)):
                pygame.draw.circle(sp.surf, AMBER, (int(cx + dx * r), int(cy + dy * r)), max(1, int(1.6 * self.k)))
        return sp


# =================================================================== the view
class IsoView:
    def __init__(self, places):
        self.places = places
        self.levels = {}
        self.level_idx = 0
        self.cam = [cfg.WORLD_W / 2, cfg.WORLD_H / 2]
        self.f_name = make_font(11, True)
        self.f_label = make_font(12, True)
        self.f_bubble = make_font(11, True)
        self.f_tag = make_font(14, True)
        self.trees = self._tree_spots()
        self.bg = self._make_bg()
        self.fx = pygame.Surface((cfg.WINDOW_W, cfg.WINDOW_H), pygame.SRCALPHA)
        self.screen_pos = {}
        self.labels = self._place_labels()
        self.level            # build the first level now

    # --------------------------------------------------------------- setup
    @property
    def level(self):
        if self.level_idx not in self.levels:
            self.levels[self.level_idx] = Level(self.places, self.trees, self.level_idx)
        return self.levels[self.level_idx]

    def prebuild(self):
        cur = self.level_idx
        for i in range(len(LEVELS)):
            self.level_idx = i
            self.level
        self.level_idx = cur

    def _tree_spots(self):
        rng = random.Random(11)
        spots = []
        for x in range(30, cfg.WORLD_W, 46):
            y = rng.randint(28, 105)
            if ((x - 130) / 70.0) ** 2 + ((y - 70) / 44.0) ** 2 < 1.0:
                continue
            spots.append((x + rng.randint(-8, 8), y, rng.randrange(4)))
        for y in range(385, 600, 50):
            spots.append((440, y + rng.randint(-8, 8), rng.randrange(4)))
        for y in range(390, 620, 62):
            spots.append((851, y, rng.randrange(4)))
            spots.append((8, y + 10, rng.randrange(4)))
        for x in range(60, 850, 76):
            spots.append((x, 623, rng.randrange(4)))
        for y in (160, 200, 238):
            spots.append((656, y, rng.randrange(4)))
        return spots

    def _make_bg(self):
        bg = pygame.Surface((cfg.WINDOW_W, cfg.WINDOW_H))
        for y in range(cfg.WINDOW_H):
            t = y / cfg.WINDOW_H
            pygame.draw.line(bg, (int(8 + 6 * t), int(12 + 10 * t), int(28 + 14 * t)), (0, y), (cfg.WINDOW_W, y))
        rng = random.Random(5)
        for _ in range(140):
            c = rng.randint(70, 170)
            bg.set_at((rng.randrange(cfg.WINDOW_W), rng.randrange(cfg.WINDOW_H)), (c, c, min(255, c + 40)))
        return bg

    def _place_labels(self):
        labels = []
        for p in self.places.values():
            x, y, w, d = p.rect
            if p.kind == "work":
                labels.append(("WORKPLACE & LAB", x + w / 2, y + d / 2, 96 + 38, CYAN))
            elif p.kind == "market":
                labels.append(("MARKET", x + w / 2, y + d / 2, 54 + 40, MAGENTA))
            elif p.kind == "farm":
                labels.append(("FARM", x + w - 64, y + 40, 6, LIME))
            elif p.kind == "park":
                labels.append(("COMMUNITY PARK", x + w / 2, y + d - 20, 6, TEAL))
        return labels

    # -------------------------------------------------------------- camera
    def zoom(self, delta):
        self.level_idx = max(0, min(len(LEVELS) - 1, self.level_idx + delta))

    def pan_screen(self, dx, dy):
        wx, wy = screen_delta_to_world(dx, dy, self.level.a)
        self.set_cam(self.cam[0] + wx, self.cam[1] + wy)

    def set_cam(self, x, y):
        self.cam[0] = max(0, min(cfg.WORLD_W, x))
        self.cam[1] = max(0, min(cfg.WORLD_H, y))

    def reset_view(self):
        self.level_idx = 0
        self.cam = [cfg.WORLD_W / 2, cfg.WORLD_H / 2]

    def _offset(self, lvl):
        cx, cy = lvl.P(self.cam[0], self.cam[1])
        return cfg.WINDOW_W / 2 - cx, cfg.WINDOW_H / 2 + 14 - cy

    def to_screen(self, x, y, z=0.0):
        lvl = self.level
        ox, oy = self._offset(lvl)
        px, py = lvl.P(x, y, z)
        return px + ox, py + oy

    def pick(self, mx, my):
        best, best_d = None, 30.0
        k = self.level.k
        for aid, (px, py) in self.screen_pos.items():
            d = math.hypot(px - mx, (py - 14 * k) - my)
            if d < best_d:
                best, best_d = aid, d
        return best

    # ---------------------------------------------------------------- draw
    def draw(self, screen, society, selected_id, paused, t, tags):
        lvl = self.level
        offx, offy = self._offset(lvl)
        screen.blit(self.bg, (0, 0))
        screen.blit(lvl.ground, (offx, offy))
        self._ground_fx(screen, lvl, offx, offy, society, selected_id, t)

        drawables = [(d, "sprite", (name, x, y)) for d, name, x, y in lvl.items]
        for a in society.agents.values():
            drawables.append((a.x + a.y + 0.5, "agent", a))
        for p in self.places.values():
            if p.kind == "farm":
                x, y, w, h = p.rect
                drawables.append((x + w - 40 + 9 + y + 14 + 9 + 0.2, "blades", (x + w - 31, y + 23, 52, t)))
            elif p.kind == "park":
                x, y, w, h = p.rect
                drawables.append((x + w // 2 + y + 148 + 0.2, "beacon", (x + w // 2, y + 148, 130, t)))
        drawables.sort(key=lambda it: it[0])

        self.screen_pos = {}
        for _, kind, payload in drawables:
            if kind == "sprite":
                name, x, y = payload
                sp = lvl.sprites[name]
                px, py = lvl.P(x, y)
                screen.blit(sp.surf, (px + offx - sp.ax, py + offy - sp.ay))
            elif kind == "agent":
                self._draw_agent(screen, lvl, payload, offx, offy, t)
            elif kind == "blades":
                self._draw_blades(screen, lvl, payload, offx, offy)
            else:
                self._draw_beacon(screen, lvl, payload, offx, offy)

        self._draw_labels(screen, lvl, society, selected_id, offx, offy, tags, t)

    def _glow(self, surf, pos, r, color, alpha):
        for k, f in ((1.0, 0.1), (0.62, 0.45), (0.3, 0.9)):
            pygame.draw.circle(surf, (*color, int(alpha * f)), (int(pos[0]), int(pos[1])), max(1, int(r * k)))

    def _ground_fx(self, screen, lvl, offx, offy, society, selected_id, t):
        fx = self.fx
        fx.fill((0, 0, 0, 0))
        top, bot = ROAD_Y - ROAD_HALF, ROAD_Y + ROAD_HALF
        n = 7
        for i in range(n):
            x = (t * 70 + i * cfg.WORLD_W / n) % cfg.WORLD_W
            px, py = lvl.P(x, top)
            self._glow(fx, (px + offx, py + offy), 6 * lvl.k, CYAN, 220)
            x2 = cfg.WORLD_W - ((t * 50 + i * cfg.WORLD_W / n) % cfg.WORLD_W)
            px, py = lvl.P(x2, bot)
            self._glow(fx, (px + offx, py + offy), 6 * lvl.k, MAGENTA, 200)
        park = self.places["park"].rect
        cx, cy = park[0] + park[2] // 2, park[1] + 148
        for i in range(2):
            r = (t * 26 + i * 55) % 110
            pts = [(lvl.P(cx + r * math.cos(j * 0.0873), cy + r * math.sin(j * 0.0873))) for j in range(72)]
            pts = [(x + offx, y + offy) for x, y in pts]
            pygame.draw.lines(fx, (*CYAN, int(190 * (1 - r / 110))), True, pts, max(1, int(2 * lvl.k)))
        sel = society.agents.get(selected_id)
        if sel:
            pts = []
            for j in range(40):
                ang = j * 6.2832 / 40
                x, y = lvl.P(sel.x + 13 * math.cos(ang), sel.y + 13 * math.sin(ang))
                pts.append((x + offx, y + offy))
            pygame.draw.lines(fx, (*AMBER, 255), True, pts, max(2, int(3 * lvl.k)))
        screen.blit(fx, (0, 0))

    def _draw_blades(self, screen, lvl, payload, offx, offy):
        x, y, z, t = payload
        px, py = lvl.P(x, y, z)
        px, py = px + offx, py + offy
        r = 30 * lvl.a
        for i in range(4):
            ang = t * 1.4 + i * math.pi / 2
            ex, ey = px + r * math.cos(ang), py + r * math.sin(ang) * 0.9
            pygame.draw.line(screen, (210, 220, 240), (px, py), (ex, ey), max(2, int(3 * lvl.k)))
        pygame.draw.circle(screen, (255, 90, 110), (int(px), int(py)), max(2, int(3 * lvl.k)))

    def _draw_beacon(self, screen, lvl, payload, offx, offy):
        x, y, z, t = payload
        px, py = lvl.P(x, y, z)
        pulse = 0.75 + 0.25 * math.sin(t * 3)
        size = int(70 * lvl.k * pulse)
        tmp = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
        self._glow(tmp, (size, size), size, CYAN, 150)
        screen.blit(tmp, (px + offx - size, py + offy - size))

    # --------------------------------------------------------------- agents
    def _agent_surface(self, a, t):
        surf = pygame.Surface((64, 84), pygame.SRCALPHA)
        cx, cy = 32, 74
        col = PROF_COLOR[a.profession]
        pygame.draw.ellipse(surf, (*col, 60), (cx - 20, cy - 8, 40, 16))
        pygame.draw.ellipse(surf, (*col, 130), (cx - 12, cy - 5, 24, 10))
        walking = a.state == cfg.WALKING
        bob = int(abs(math.sin(t * 11 + a.walk_phase)) * 2) if walking else 0
        outfit = OUTFIT[a.profession]
        leg = 3 if walking and int(t * 8 + a.walk_phase) % 2 else 0
        x, y = cx, cy - bob
        pygame.draw.rect(surf, (44, 52, 78), (x - 5, y - 6, 4, 6 + leg))
        pygame.draw.rect(surf, (44, 52, 78), (x + 1, y - 6, 4, 6 + (3 - leg if walking else 0)))
        body = pygame.Rect(x - 7, y - 20, 14, 15)
        pygame.draw.rect(surf, outfit, body, border_radius=5)
        pygame.draw.rect(surf, mul(outfit, 0.6), body, 1, border_radius=5)
        head = (x, y - 26)
        pygame.draw.circle(surf, a.skin, head, 7)
        pygame.draw.circle(surf, a.hair, head, 7, draw_top_left=True, draw_top_right=True)
        ex = a.facing
        pygame.draw.circle(surf, (30, 30, 40), (x - 2 + ex, y - 26), 1)
        pygame.draw.circle(surf, (30, 30, 40), (x + 2 + ex, y - 26), 1)
        self._accessory(surf, a, x, y)
        return surf

    def _accessory(self, s, a, x, y):
        p = a.profession
        if p == cfg.FARMER:
            pygame.draw.rect(s, (238, 206, 100), (x - 10, y - 32, 20, 3), border_radius=2)
            pygame.draw.rect(s, (222, 186, 80), (x - 5, y - 38, 10, 7), border_radius=3)
        elif p == cfg.WORKER:
            pygame.draw.circle(s, (250, 160, 30), (x, y - 28), 7, draw_top_left=True, draw_top_right=True)
            pygame.draw.rect(s, (250, 160, 30), (x - 8, y - 29, 16, 3))
        elif p == cfg.TRADER:
            pygame.draw.rect(s, (60, 40, 30), (x + 7, y - 14, 9, 7), border_radius=2)
            pygame.draw.rect(s, (230, 200, 90), (x + 10, y - 14, 3, 2))
            pygame.draw.rect(s, (60, 46, 90), (x - 7, y - 33, 14, 4), border_radius=2)
        elif p == cfg.RESEARCHER:
            pygame.draw.circle(s, (30, 30, 40), (x - 3, y - 26), 3, 1)
            pygame.draw.circle(s, (30, 30, 40), (x + 3, y - 26), 3, 1)
            pygame.draw.line(s, (30, 30, 40), (x - 1, y - 26), (x + 1, y - 26))
            pygame.draw.rect(s, (96, 140, 226), (x - 5, y - 12, 4, 6))
        else:
            pygame.draw.line(s, (250, 200, 60), (x - 7, y - 19), (x + 7, y - 7), 3)
            for dx in (-5, 0, 5):
                pygame.draw.polygon(s, (250, 200, 60), [(x + dx - 3, y - 33), (x + dx, y - 39), (x + dx + 3, y - 33)])

    def _draw_agent(self, screen, lvl, a, offx, offy, t):
        px, py = lvl.P(a.x, a.y)
        px, py = px + offx, py + offy
        k = 0.78 * lvl.k
        surf = self._agent_surface(a, t)
        if abs(k - 1) > 0.02:
            surf = pygame.transform.smoothscale(surf, (int(64 * k), int(84 * k)))
        screen.blit(surf, (px - 32 * k, py - 74 * k))
        self.screen_pos[a.id] = (px, py)

    # --------------------------------------------------------------- labels
    def _draw_labels(self, screen, lvl, society, selected_id, offx, offy, tags, t):
        for text, x, y, z, color in self.labels:
            px, py = lvl.P(x, y, z)
            pill(screen, text, (px + offx, py + offy), self.f_label, border=color, fg=mul(color, 1.05) if False else (240, 250, 255))
        for p in self.places.values():
            if p.kind != "house":
                continue
            owner = next((a for a in society.agents.values() if a.home_key == p.key), None)
            if owner:
                x, y, w, d = p.rect
                px, py = lvl.P(x + w / 2, y + d / 2, 40 + 24 + 22)
                pill(screen, owner.name, (px + offx, py + offy), self.f_name, dot=PROF_COLOR[owner.profession], alpha=170)

        k = lvl.k
        for a in sorted(society.agents.values(), key=lambda ag: ag.x + ag.y):
            px, py = self.screen_pos[a.id]
            sel = a.id == selected_id
            col = PROF_COLOR[a.profession]
            pill(screen, a.name, (px, py + 12), self.f_name, dot=col, alpha=230 if sel else 190,
                 border=AMBER if sel else None)
            self._mini_bar(screen, px - 15, py + 22, 30, a.hunger / 100, (240, 96, 90))
            self._mini_bar(screen, px - 15, py + 26, 30, a.energy / 100, (90, 200, 240))
            top = py - 60 * 0.78 * k - 4
            if a.task is not None:
                if a.state == cfg.WALKING:
                    if sel:
                        dest = self.places[a.task.place].name if a.task.place in self.places else "..."
                        self._bubble(screen, f"> {dest}", (px, top), (60, 80, 120), a.id)
                else:
                    label, color = ACTION_STYLE[a.task.action]
                    if a.task.priority >= cfg.INTERRUPT_PRIORITY:
                        color = (200, 60, 60)
                    self._bubble(screen, label, (px, top), color, a.id)

        for aid, text, color, age in tags:
            if aid in self.screen_pos:
                px, py = self.screen_pos[aid]
                img = self.f_tag.render(text, True, color)
                img.set_alpha(int(255 * max(0.0, 1 - age / 1.6)))
                screen.blit(img, img.get_rect(midbottom=(px + 22, py - 52 * 0.78 * k - age * 26)))

    def _mini_bar(self, screen, x, y, w, frac, color):
        pygame.draw.rect(screen, (8, 12, 24), (x, y, w, 3))
        pygame.draw.rect(screen, color, (x, y, int(w * max(0, min(1, frac))), 3))

    def _bubble(self, screen, label, anchor, color, aid):
        img = self.f_bubble.render(label, True, (255, 255, 255))
        r = img.get_rect(midbottom=(int(anchor[0]), int(anchor[1]))).inflate(14, 6)
        pygame.draw.rect(screen, color, r, border_radius=9)
        pygame.draw.polygon(screen, color, [(r.centerx - 4, r.bottom - 1), (r.centerx + 4, r.bottom - 1),
                                            (r.centerx, r.bottom + 5)])
        screen.blit(img, img.get_rect(center=r.center))
