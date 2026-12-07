"""interface.py - the window: neon city view + floating glass HUD.

Layout (all panels float on top of the full-screen city):
    top      live ticker, then title bar with buttons
    left     society stats + agent roster (click a name to inspect)
    right    agent inspector
    bottom   chat-style event feed, hint box, minimap

The simulation (society.py) knows nothing about Pygame. This file only READS
the society to draw it and sends it a few commands (pause, speed, reset).
"""
import pygame

import config as cfg
from iso_view import IsoView, PROF_COLOR, CYAN, AMBER
from dialogue import SUGGESTIONS, resolve_targets
from society import Society
from ui_kit import Button, bar, fit, glass, make_font, pill, text, wrap

SPEEDS = (1, 2, 4)
KIND_COLORS = {
    "decision": (214, 226, 242), "result": (150, 168, 192), "trade": (90, 235, 210),
    "warn": (255, 200, 90), "alert": (255, 120, 120), "system": (120, 180, 255), "info": (214, 226, 242),
    "user": (255, 214, 120), "reply": (170, 240, 255),
}
MAX_QUESTION = 120
TICKER_H = 28
DRAG_THRESHOLD = 5
PAN_SPEED = 330


class Interface:
    def __init__(self, screen, seed=7):
        self.screen = screen
        self.seed = seed
        self.f_title = make_font(24, True)
        self.f_h = make_font(15, True)
        self.f_b = make_font(14)
        self.f_bb = make_font(14, True)
        self.f_s = make_font(12)
        self.f_sb = make_font(12, True)
        self.f_big = make_font(20, True)
        self.running = True
        self.paused = False
        self.speed = 1
        self.t = 0.0
        self.drag = None            # (start_pos, last_pos, moved)
        self.input_text = ""        # the question being typed
        self.input_active = False   # True while the ask box has the keyboard
        self.chip_rects = []        # clickable suggestion buttons (rect, question)
        self.tags = []              # floating text: [agent_id, text, colour, born]
        self.ticker_x = 0.0
        self.society = Society(seed=seed)
        self.view = IsoView(self.society.places)
        self.view.prebuild()
        self._after_new_society()
        self.buttons = self._make_buttons()
        self.roster_rects = []

    # ----------------------------------------------------------- control
    def _after_new_society(self):
        self.selected_id = next(iter(self.society.agents))
        self.paused = False
        self.log_seen = len(self.society.logs)
        self.tags = []

    def reset(self):
        self.society = Society(seed=self.seed)
        self._after_new_society()

    def toggle_pause(self):
        self.paused = not self.paused

    def set_speed(self, s):
        self.speed = s

    def center_on_selected(self):
        a = self.society.agents.get(self.selected_id)
        if a:
            self.view.set_cam(a.x, a.y)

    def _make_buttons(self):
        right = cfg.WINDOW_W - 16
        y, h = 38, 34
        btns = []
        reset = Button((right - 76, y, 76, h), "Reset", self.reset)
        btns.append(reset)
        x = reset.rect.left - 8
        view = Button((x - 84, y, 84, h), "View", self.view.reset_view)
        btns.append(view)
        x = view.rect.left - 8
        for sp in reversed(SPEEDS):
            x -= 46
            btns.append(Button((x, y, 46, h), f"{sp}x", (lambda s=sp: self.set_speed(s)),
                               (lambda s=sp: self.speed == s)))
            x -= 6
        x -= 100
        btns.append(Button((x, y, 100, h), lambda: "Resume" if self.paused else "Pause",
                           self.toggle_pause, lambda: self.paused))
        return btns

    # --------------------------------------------------------- panel rects
    @property
    def left_rect(self):
        return pygame.Rect(16, 84, 262, 388)

    @property
    def right_rect(self):
        return pygame.Rect(cfg.WINDOW_W - 16 - 288, 84, 288, 372)

    @property
    def chat_rect(self):
        return pygame.Rect(304, 490, 640, 138)

    @property
    def input_rect(self):
        return pygame.Rect(304, 668, 640, 36)

    @property
    def ask_area(self):
        return pygame.Rect(304, 632, 640, 76)

    @property
    def mini_rect(self):
        return pygame.Rect(cfg.WINDOW_W - 16 - 188, 570, 188, 134)

    @property
    def hint_rect(self):
        return pygame.Rect(16, 640, 262, 64)

    def _panel_rects(self):
        return [self.left_rect, self.right_rect, self.chat_rect, self.ask_area, self.mini_rect, self.hint_rect,
                pygame.Rect(0, 0, cfg.WINDOW_W, 80)]

    # ------------------------------------------------------------ events
    def handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                self.running = False
            elif ev.type == pygame.KEYDOWN:
                self._key_event(ev)
            elif ev.type == pygame.MOUSEWHEEL:
                self.view.zoom(1 if ev.y > 0 else -1)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self._mouse_down(ev.pos)
            elif ev.type == pygame.MOUSEMOTION and self.drag:
                self._mouse_move(ev.pos)
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                self._mouse_up(ev.pos)

    def _key(self, key):
        if key == pygame.K_ESCAPE:
            self.running = False
        elif key == pygame.K_SPACE:
            self.toggle_pause()
        elif key == pygame.K_r:
            self.reset()
        elif key in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.set_speed(SPEEDS[key - pygame.K_1])
        elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
            self.view.zoom(1)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.view.zoom(-1)
        elif key == pygame.K_f:
            self.center_on_selected()
        elif key == pygame.K_v:
            self.view.reset_view()
        elif key == pygame.K_TAB:
            ids = list(self.society.agents)
            self.selected_id = ids[(ids.index(self.selected_id) + 1) % len(ids)]

    def _over_panel(self, pos):
        return any(r.collidepoint(pos) for r in self._panel_rects())

    def _mouse_down(self, pos):
        for b in self.buttons:
            if b.rect.collidepoint(pos):
                b.on_click()
                return
        for rect, question in self.chip_rects:
            if rect.collidepoint(pos):
                self.society.ask(question, self.selected_id)
                return
        if self.input_rect.collidepoint(pos):
            self.input_active = True
            return
        for rect, aid in self.roster_rects:
            if rect.collidepoint(pos):
                self.selected_id = aid
                self.center_on_selected()
                return
        if self.mini_rect.collidepoint(pos):
            self._minimap_click(pos)
            return
        if not self._over_panel(pos):
            self.drag = [pos, pos, False]

    def _mouse_move(self, pos):
        start, last, moved = self.drag
        if not moved and abs(pos[0] - start[0]) + abs(pos[1] - start[1]) > DRAG_THRESHOLD:
            moved = True
        if moved:
            self.view.pan_screen(-(pos[0] - last[0]), -(pos[1] - last[1]))
        self.drag = [start, pos, moved]

    def _mouse_up(self, pos):
        if self.drag and not self.drag[2]:
            aid = self.view.pick(*pos)
            if aid:
                self.selected_id = aid
        self.drag = None

    def _minimap_click(self, pos):
        r = self.mini_rect.inflate(-16, -16)
        fx = (pos[0] - r.x) / r.w
        fy = (pos[1] - r.y) / r.h
        self.view.set_cam(fx * cfg.WORLD_W, fy * cfg.WORLD_H)

    # ------------------------------------------------------------ update
    def update(self, dt):
        self.t += dt
        keys = pygame.key.get_pressed()
        dx = (keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT])
        dy = (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP])
        if (dx or dy) and not self.input_active:      # WASD must not move the camera while typing
            self.view.pan_screen(dx * PAN_SPEED * dt, dy * PAN_SPEED * dt)
        if not self.paused:
            self.society.advance(dt * self.speed)
        self._collect_tags()
        self.tags = [tg for tg in self.tags if self.t - tg[3] < 1.6]
        self.ticker_x += 55 * dt

    def _collect_tags(self):
        logs = self.society.logs
        # the log list is capped, so compare lengths carefully
        if len(logs) < self.log_seen:
            self.log_seen = max(0, len(logs) - 10)
        for entry in logs[self.log_seen:]:
            if entry.agent_id and entry.kind == "trade":
                self.tags.append([entry.agent_id, "$ trade", CYAN, self.t])
            elif entry.agent_id and entry.kind == "alert":
                self.tags.append([entry.agent_id, "! urgent", (255, 110, 110), self.t])
            elif entry.agent_id and entry.kind == "reply":
                self.tags.append([entry.agent_id, "> reply", CYAN, self.t])
        self.log_seen = len(logs)

    # -------------------------------------------------------------- draw
    def draw(self):
        scr = self.screen
        live_tags = [(tg[0], tg[1], tg[2], self.t - tg[3]) for tg in self.tags]
        self.view.draw(scr, self.society, self.selected_id, self.paused, self.t, live_tags)
        if self.paused:
            pill(scr, "PAUSED", (cfg.WINDOW_W // 2, 106), self.f_big, bg=(150, 40, 50), border=(255, 130, 130))
        self._ticker()
        self._title_bar()
        self._left_panel()
        self._inspector()
        self._chat()
        self._ask_box()
        self._minimap()
        self._hints()

    def _ticker(self):
        scr = self.screen
        glass(scr, (0, 0, cfg.WINDOW_W, TICKER_H), radius=0, alpha=225, border=(60, 110, 160, 90))
        pill(scr, "LIVE", (40, TICKER_H // 2), self.f_sb, dot=(255, 90, 100), bg=(20, 30, 54), alpha=255)
        clip = pygame.Rect(84, 0, cfg.WINDOW_W - 96, TICKER_H)
        recent = [e for e in self.society.logs[-8:]]
        line = "      |      ".join(e.text for e in recent) if recent else "Waiting for the society to wake up..."
        img = self.f_s.render(line, True, (190, 212, 236))
        span = img.get_width() + clip.w
        off = self.ticker_x % span
        prev = scr.get_clip()
        scr.set_clip(clip)
        scr.blit(img, (clip.right - off, 7))
        scr.set_clip(prev)

    def _title_bar(self):
        scr = self.screen
        glass(scr, (16, 36, cfg.WINDOW_W - 32, 40), radius=12, alpha=210)
        text(scr, self.f_title, "AI Agent Society", (240, 250, 255), (30, 56), "midleft")
        t = int(self.society.time)
        text(scr, self.f_bb, f"Sim time {t // 60:02d}:{t % 60:02d}", CYAN, (236, 56), "midleft")
        mouse = pygame.mouse.get_pos()
        for b in self.buttons:
            b.draw(scr, self.f_bb, mouse)

    # ------------------------------------------------------------- panels
    def _left_panel(self):
        scr = self.screen
        r = self.left_rect
        glass(scr, r)
        text(scr, self.f_h, "SOCIETY STATS", CYAN, (r.x + 16, r.y + 12))
        st = self.society.stats()
        cells = [("Population", st["population"], (240, 250, 255)), ("Total food", st["total_food"], (120, 230, 140)),
                 ("Market stock", st["market_food"], (120, 230, 140)), ("Total wealth", st["total_wealth"], AMBER),
                 ("Trades done", st["trades"], CYAN),
                 ("In danger", st["in_danger"], (255, 110, 110) if st["in_danger"] else (240, 250, 255))]
        col_w = (r.w - 32) // 2
        for i, (label, value, color) in enumerate(cells):
            cx, cy = r.x + 16 + (i % 2) * col_w, r.y + 38 + (i // 2) * 40
            text(scr, self.f_s, label, (140, 160, 188), (cx, cy))
            text(scr, self.f_big, str(value), color, (cx, cy + 13))
        y = r.y + 38 + 3 * 40 + 4
        for label, val, color in (("Avg hunger", st["avg_hunger"], (240, 96, 90)),
                                  ("Avg energy", st["avg_energy"], (90, 200, 240))):
            text(scr, self.f_s, f"{label} {val:.0f}", (170, 188, 212), (r.x + 16, y - 3))
            bar(scr, r.x + 130, y, r.w - 146, 8, val / 100, color)
            y += 16

        y += 8
        pygame.draw.line(scr, (60, 100, 150), (r.x + 14, y), (r.right - 14, y))
        text(scr, self.f_h, "AGENTS", CYAN, (r.x + 16, y + 8))
        self.roster_rects = []
        y += 30
        for a in self.society.agents.values():
            row = pygame.Rect(r.x + 10, y, r.w - 20, 30)
            sel = a.id == self.selected_id
            if sel:
                s = pygame.Surface(row.size, pygame.SRCALPHA)
                pygame.draw.rect(s, (45, 212, 191, 60), s.get_rect(), border_radius=8)
                pygame.draw.rect(s, (45, 212, 191, 200), s.get_rect(), 1, border_radius=8)
                scr.blit(s, row.topleft)
            pygame.draw.circle(scr, PROF_COLOR[a.profession], (row.x + 14, row.centery), 6)
            text(scr, self.f_sb, a.name, (240, 250, 255), (row.x + 28, row.y + 3))
            text(scr, self.f_s, fit(a.activity_text, self.f_s, 100), (160, 180, 206), (row.x + 28, row.y + 16))
            if a.in_danger:
                pill(scr, "DANGER", (row.right - 38, row.centery), self.f_s, bg=(120, 30, 40), border=(255, 110, 110))
            else:
                bar(scr, row.right - 70, row.y + 7, 60, 4, a.hunger / 100, (240, 96, 90))
                bar(scr, row.right - 70, row.y + 16, 60, 4, a.energy / 100, (90, 200, 240))
            self.roster_rects.append((row, a.id))
            y += 32

    def _inspector(self):
        scr = self.screen
        r = self.right_rect
        glass(scr, r)
        a = self.society.agents.get(self.selected_id)
        text(scr, self.f_h, "AGENT INSPECTOR", CYAN, (r.x + 16, r.y + 12))
        if a is None:
            return
        x = r.x + 16
        col = PROF_COLOR[a.profession]
        pygame.draw.circle(scr, col, (x + 8, r.y + 52), 8)
        text(scr, self.f_big, a.name, (240, 250, 255), (x + 24, r.y + 40))
        text(scr, self.f_s, a.id, (140, 160, 188), (x + 24 + self.f_big.size(a.name)[0] + 8, r.y + 46))
        pill(scr, a.profession, (r.right - 16 - 44, r.y + 52), self.f_sb, bg=(*col,), fg=(10, 20, 30), alpha=255)

        text(scr, self.f_bb, f"Doing: {a.activity_text}", AMBER, (x, r.y + 72))
        why = a.task.reason.replace(a.tag, "It", 1) if a.task else "Evaluating needs..."
        yy = r.y + 94
        for line in wrap(f"Why: {why}", self.f_s, r.w - 32)[:3]:
            text(scr, self.f_s, line, (170, 188, 212), (x, yy))
            yy += 15

        yy = r.y + 146
        for label, val, color in (("Hunger", a.hunger, (240, 96, 90)), ("Energy", a.energy, (90, 200, 240)),
                                  ("Health", a.health, (120, 230, 140))):
            text(scr, self.f_s, f"{label} {val:.0f}", (220, 234, 248), (x, yy - 3))
            bar(scr, x + 96, yy, r.w - 144, 8, val / 100, color)
            yy += 17
        text(scr, self.f_bb, f"Coins {a.money}   Food {a.food}   Knowledge {a.knowledge}", (240, 250, 255), (x, yy + 4))

        yy += 30
        pygame.draw.line(scr, (60, 100, 150), (r.x + 14, yy), (r.right - 14, yy))
        text(scr, self.f_sb, "Decision history", CYAN, (x, yy + 6))
        yy += 24
        for t, msg in reversed(a.history[-5:]):
            if yy > r.bottom - 18:
                break
            line = fit(f"{int(t) // 60:02d}:{int(t) % 60:02d}  {msg.replace(a.tag, 'It', 1)}", self.f_s, r.w - 32)
            text(scr, self.f_s, line, (160, 180, 206), (x, yy))
            yy += 16

    def _chat(self):
        scr = self.screen
        r = self.chat_rect
        text(scr, self.f_sb, "CITY CHAT", CYAN, (r.x + 4, r.y - 18))
        rows = []
        width = r.w - 28
        for entry in reversed(self.society.logs):
            agent = self.society.agents.get(entry.agent_id) if entry.agent_id else None
            body = entry.text
            name = ""
            if agent and body.startswith(agent.tag):
                name = agent.name
                body = body[len(agent.tag):].lstrip()
            elif agent and entry.kind == "reply":      # answers to the user's questions
                name = agent.name
            name_w = self.f_bb.size(name + "  ")[0] if name else 0
            lines = wrap(body, self.f_b, width - name_w)
            rows.append((entry, agent, name, name_w, lines))
            if sum(len(x[4]) for x in rows) >= 7:
                break
        y = r.bottom
        for entry, agent, name, name_w, lines in rows:
            h = len(lines) * 18 + 10
            if y - h < r.y:
                break
            y -= h + 4
            glass(scr, (r.x, y, r.w, h), radius=12, alpha=190, border=(80, 140, 190, 70))
            for i, ln in enumerate(lines):
                if i == 0 and name:
                    text(scr, self.f_bb, name, PROF_COLOR[agent.profession], (r.x + 14, y + 5))
                    text(scr, self.f_b, ln, KIND_COLORS.get(entry.kind, (214, 226, 242)), (r.x + 14 + name_w, y + 5))
                else:
                    text(scr, self.f_b, ln, KIND_COLORS.get(entry.kind, (214, 226, 242)),
                         (r.x + 14 + (name_w if name else 0) * 0, y + 5 + i * 18))

    # ------------------------------------------------------------ ask box
    def _key_event(self, ev):
        """Keyboard: while the ask box is active, keys are TEXT, not shortcuts."""
        if self.input_active:
            self._typing(ev)
        elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.input_active = True
        else:
            self._key(ev.key)

    def _typing(self, ev):
        if ev.key == pygame.K_ESCAPE:
            self.input_active = False
        elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.input_text.strip():
                self.society.ask(self.input_text, self.selected_id)
                self.input_text = ""
            else:
                self.input_active = False            # Enter on an empty box closes it
        elif ev.key == pygame.K_BACKSPACE:
            self.input_text = self.input_text[:-1]
        elif ev.unicode and ev.unicode.isprintable() and len(self.input_text) < MAX_QUESTION:
            self.input_text += ev.unicode

    def _chip_layout(self):
        x, y = self.ask_area.x, self.ask_area.y
        chips = []
        for question in SUGGESTIONS:
            w = self.f_s.size(question)[0] + 22
            chips.append((pygame.Rect(x, y, w, 24), question))
            x += w + 6
        return chips

    def _target_label(self):
        text_now = self.input_text.strip()
        if text_now:
            targets, _ = resolve_targets(text_now, self.society, self.selected_id)
        else:
            agent = self.society.agents.get(self.selected_id)
            targets = [agent] if agent else []
        if not targets:
            return "Ask:"
        if len(targets) == 1:
            return f"Ask {targets[0].name}:"
        return f"Ask {len(targets)} agents:"

    def _ask_box(self):
        scr = self.screen
        mouse = pygame.mouse.get_pos()
        self.chip_rects = self._chip_layout()
        for rect, question in self.chip_rects:
            hover = rect.collidepoint(mouse)
            glass(scr, rect, radius=12, alpha=220, fill=(24, 38, 66) if hover else (13, 21, 40),
                  border=CYAN if hover else (60, 110, 160))
            text(scr, self.f_s, question, (214, 226, 242), rect.center, "center")

        r = self.input_rect
        glass(scr, r, radius=12, alpha=235, border=CYAN if self.input_active else (60, 110, 160))
        label = text(scr, self.f_sb, self._target_label(), CYAN, (r.x + 14, r.centery), "midleft")
        right_hint = "Enter send  |  Esc close" if self.input_active else "Press Enter to type"
        hint = text(scr, self.f_s, right_hint, (120, 140, 170), (r.right - 14, r.centery), "midright")
        x0, x1 = label.right + 10, hint.left - 12
        if self.input_text or self.input_active:
            shown = self.input_text
            while shown and self.f_b.size(shown)[0] > x1 - x0:     # keep the end visible
                shown = shown[1:]
            t = text(scr, self.f_b, shown, (240, 250, 255), (x0, r.centery), "midleft")
            if self.input_active and int(self.t * 2) % 2 == 0:     # blinking cursor
                pygame.draw.line(scr, CYAN, (t.right + 2, r.centery - 9), (t.right + 2, r.centery + 9), 2)
        else:
            placeholder = fit("Click here or press Enter, then type a question...", self.f_b, x1 - x0)
            text(scr, self.f_b, placeholder, (120, 140, 170), (x0, r.centery), "midleft")

    def _minimap(self):
        scr = self.screen
        r = self.mini_rect
        glass(scr, r, radius=12, alpha=215)
        inner = r.inflate(-16, -16)
        sx, sy = inner.w / cfg.WORLD_W, inner.h / cfg.WORLD_H
        colors = {"house": (120, 140, 190), "work": CYAN, "market": (255, 86, 190), "farm": (130, 222, 96),
                  "park": (60, 220, 200)}
        for p in self.society.places.values():
            x, y, w, h = p.rect
            rect = pygame.Rect(inner.x + x * sx, inner.y + y * sy, max(3, w * sx), max(3, h * sy))
            s = pygame.Surface(rect.size, pygame.SRCALPHA)
            s.fill((*colors[p.kind], 90))
            scr.blit(s, rect.topleft)
            pygame.draw.rect(scr, colors[p.kind], rect, 1)
        pygame.draw.line(scr, (80, 110, 150), (inner.x, inner.y + 316 * sy), (inner.right, inner.y + 316 * sy))
        for a in self.society.agents.values():
            c = (255, 255, 255) if a.id == self.selected_id else PROF_COLOR[a.profession]
            pygame.draw.circle(scr, c, (int(inner.x + a.x * sx), int(inner.y + a.y * sy)), 3 if a.id != self.selected_id else 4)
        cx, cy = inner.x + self.view.cam[0] * sx, inner.y + self.view.cam[1] * sy
        pygame.draw.circle(scr, AMBER, (int(cx), int(cy)), 8, 1)

    def _hints(self):
        scr = self.screen
        r = self.hint_rect
        glass(scr, r, radius=12, alpha=205)
        text(scr, self.f_sb, "Drag pan  |  WASD pan  |  Wheel zoom", (214, 226, 242), (r.x + 12, r.y + 8))
        text(scr, self.f_s, "Click agent or name to inspect  |  Tab next", (150, 170, 196), (r.x + 12, r.y + 27))
        text(scr, self.f_s, "Enter: ask an agent  |  F follow  |  V view", (150, 170, 196), (r.x + 12, r.y + 43))
