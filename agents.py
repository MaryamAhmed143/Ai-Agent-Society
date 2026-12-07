"""agents.py - the Agent class: needs, inventory, movement and task execution.

An agent is a small state machine:

    IDLE --decide--> WALKING --arrive--> PERFORMING --done--> IDLE
                        ^                    |
                        +---- interrupt -----+   (only for survival needs)
"""
import math

import config as cfg
from decision_engine import decide


class Agent:
    def __init__(self, agent_id, name, profession, home_key, slot, start_pos, rng,
                 skin, hair, personality, hunger, energy, money, food):
        self.id = agent_id
        self.name = name
        self.profession = profession
        self.home_key = home_key
        self.slot = slot                       # used to spread agents out
        self.rng = rng
        self.skin, self.hair = skin, hair
        self.personality = personality         # dict of traits 0..1

        # needs
        self.hunger = hunger                   # 0 = full ... 100 = starving
        self.energy = energy                   # 100 = fresh ... 0 = exhausted
        self.health = 100.0
        # resources
        self.money = money
        self.food = food
        self.knowledge = 0

        # movement / state machine
        self.x, self.y = start_pos
        self.facing = 1
        self.path = []
        self.state = cfg.IDLE
        self.task = None
        self.timer = 0.0
        self.think_timer = 1.0
        self.current_place = home_key
        self.walk_phase = rng.random() * 6.28

        # memory
        self.history = []                      # newest last, capped
        self.chats = []                        # questions the user asked this agent (time, text)
        self.fail_until = {}                   # e.g. {"buy": time_until_we_retry}
        self.last_logged_action = None
        self.actions_done = 0

    # ----------------------------------------------------------- helpers
    @property
    def tag(self):
        return f"Agent {self.id} ({self.name})"

    @property
    def sociability(self):
        return self.personality["sociability"]

    @property
    def in_danger(self):
        return (self.hunger >= cfg.DANGER_HUNGER or self.energy <= cfg.DANGER_ENERGY
                or self.health < 40)

    @property
    def activity_text(self):
        if self.task is None:
            return "Thinking"
        if self.state == cfg.WALKING:
            return f"Walking to {self.task.place.replace('_', ' ') if self.task.place else 'here'}"
        return self.task.action.capitalize()

    def recently_failed(self, key, now):
        return self.fail_until.get(key, 0) > now

    def note_question(self, now, question):
        self.chats.append((now, question))
        if len(self.chats) > 20:
            self.chats.pop(0)

    def remember(self, now, text):
        self.history.append((now, text))
        if len(self.history) > 40:
            self.history.pop(0)

    # ------------------------------------------------------------ update
    def update(self, dt, society):
        self._tick_needs(dt)

        if self.state == cfg.IDLE:
            self._choose(society)
        else:
            self.think_timer -= dt
            if self.think_timer <= 0:
                self.think_timer = 1.0
                self._check_interrupt(society)

        if self.state == cfg.WALKING:
            self._walk(dt, society)
        elif self.state == cfg.PERFORMING:
            self._perform(dt, society)

    def _tick_needs(self, dt):
        resting = self.state == cfg.PERFORMING and self.task and self.task.action == cfg.REST
        working = self.state == cfg.PERFORMING and self.task and self.task.action in (
            cfg.WORK, cfg.FARM, cfg.RESEARCH)
        if resting:
            self.energy += cfg.REST_RATE * dt
            self.hunger += cfg.HUNGER_RATE * 0.5 * dt
        else:
            drain = cfg.ENERGY_RATE + (cfg.WORK_EXTRA_ENERGY_DRAIN if working else 0)
            self.energy -= drain * dt
            self.hunger += cfg.HUNGER_RATE * dt
        self.energy = max(0.0, min(100.0, self.energy))
        self.hunger = max(0.0, min(100.0, self.hunger))
        # starving hurts, otherwise health slowly recovers (agents never die in Stage 2)
        if self.hunger >= 100 or self.energy <= 0:
            self.health = max(5.0, self.health - 2.0 * dt)
        else:
            self.health = min(100.0, self.health + 0.5 * dt)

    # --------------------------------------------------------- deciding
    def _choose(self, society):
        decision = decide(self, society)
        self._start(decision, society)
        important = decision.priority >= cfg.P_NEED
        if important or decision.action != self.last_logged_action:
            society.log(decision.reason, "decision", self.id)
        self.last_logged_action = decision.action

    def _check_interrupt(self, society):
        if self.task is None or self.task.priority >= cfg.INTERRUPT_PRIORITY:
            return
        decision = decide(self, society)
        if decision.priority >= cfg.INTERRUPT_PRIORITY:
            society.log(f"{self.tag} drops what it is doing: " + decision.reason[len(self.tag) + 1:],
                        "alert", self.id)
            self._start(decision, society)
            self.last_logged_action = decision.action

    def _start(self, decision, society):
        self.task = decision
        self.timer = decision.duration
        self.remember(society.time, decision.reason)
        if decision.place is None:
            self.path = []
        else:
            target = society.entrance_for(self, decision.place)
            self.path = society.path_for(self, target, decision.place)
        if self.path:
            self.state = cfg.WALKING
        else:
            self._arrive()

    # --------------------------------------------------------- movement
    def _walk(self, dt, society):
        if not self.path:
            self._arrive()
            return
        tx, ty = self.path[0]
        dx, dy = tx - self.x, ty - self.y
        dist = math.hypot(dx, dy)
        step = cfg.WALK_SPEED * dt
        if abs(dx) > 0.5:
            self.facing = 1 if dx > 0 else -1
        if dist <= step:
            self.x, self.y = tx, ty
            self.path.pop(0)
            if not self.path:
                self._arrive()
        else:
            self.x += dx / dist * step
            self.y += dy / dist * step

    def _arrive(self):
        if self.task.place:
            self.current_place = self.task.place
        self.state = cfg.PERFORMING
        self.timer = self.task.duration

    def _perform(self, dt, society):
        self.timer -= dt
        if self.timer <= 0:
            society.execute(self, self.task)
            self.actions_done += 1
            self.state = cfg.IDLE
