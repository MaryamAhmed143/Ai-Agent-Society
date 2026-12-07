"""society.py - the simulation engine (no drawing code in here).

The Society owns the world rules: it creates agents, advances time, executes
the *effects* of actions (eating, buying, farming ...), keeps statistics and
the event log. The Agent decides; the Society makes it happen.
"""
import random

import config as cfg
import dialogue
from agents import Agent
from locations import ROAD_Y, build_places, make_path

NAMES = ["Sana", "Bilal", "Zain", "Hira", "Omar", "Maha", "Faraz", "Iqra"]
PROFESSIONS = [cfg.FARMER, cfg.WORKER, cfg.TRADER, cfg.RESEARCHER, cfg.LEADER]
SKIN = [(244, 208, 170), (222, 170, 125), (186, 130, 90), (140, 96, 66)]
HAIR = [(40, 30, 28), (90, 60, 40), (30, 30, 36), (150, 100, 50)]

# small offsets so agents sharing a place do not stand on each other
SLOT_OFFSETS = [(-34, 0), (-17, 14), (0, -2), (17, 14), (34, 0), (-26, 28), (26, 28)]


class DuplicateAgentError(ValueError):
    pass


class LogEntry:
    def __init__(self, time, text, kind, agent_id):
        self.time, self.text, self.kind, self.agent_id = time, text, kind, agent_id


class Society:
    def __init__(self, seed=7, agent_count=5):
        self.seed = seed
        self.rng = random.Random(seed)
        self.time = 0.0
        self.places = build_places(agent_count)
        self.agents = {}                    # id -> Agent  (a dict = hash table)
        self.logs = []                      # replaced by a linked list in Stage 3
        self.market_food = cfg.START_MARKET_FOOD
        self.trades_completed = 0
        self.food_produced = 0
        self.questions_asked = 0
        self._create_agents(agent_count)
        self.log(f"Society created with {len(self.agents)} agents. Click an agent to inspect it.",
                 "system")

    # ---------------------------------------------------------- creation
    def _create_agents(self, count):
        for i in range(count):
            house = self.places[f"house_{i}"]
            personality = {"sociability": self.rng.random(),
                           "diligence": self.rng.random(),
                           "generosity": self.rng.random()}
            agent = Agent(
                agent_id=f"A{i + 1:02d}",
                name=NAMES[i % len(NAMES)],
                profession=PROFESSIONS[i % len(PROFESSIONS)],
                home_key=house.key, slot=i, start_pos=house.entrance,
                rng=random.Random(self.seed * 100 + i),
                skin=self.rng.choice(SKIN), hair=self.rng.choice(HAIR),
                personality=personality,
                hunger=self.rng.uniform(15, 60), energy=self.rng.uniform(40, 95),
                money=self.rng.randint(20, 45), food=self.rng.randint(0, 2))
            self.add_agent(agent)

    def add_agent(self, agent):
        if agent.id in self.agents:
            raise DuplicateAgentError(f"Agent id {agent.id} already exists")
        self.agents[agent.id] = agent

    # --------------------------------------------------------- navigation
    def entrance_for(self, agent, place_key):
        place = self.places[place_key]
        x, y = place.entrance
        if place.shared:
            dx, dy = SLOT_OFFSETS[agent.slot % len(SLOT_OFFSETS)]
            x, y = x + dx, y + dy
        return (x, y)

    def path_for(self, agent, target, place_key):
        lane = ROAD_Y + (agent.slot % 5 - 2) * 5
        same = agent.current_place == place_key and agent.state != cfg.WALKING
        return make_path((agent.x, agent.y), target, lane, same)

    # ----------------------------------------------------------- time loop
    def advance(self, dt):
        """Advance by dt seconds in small, stable steps."""
        while dt > 1e-9:
            step = min(0.05, dt)
            self.update(step)
            dt -= step

    def update(self, dt):
        self.time += dt
        for agent in list(self.agents.values()):
            agent.update(dt, self)

    # ----------------------------------------------------------- logging
    def log(self, text, kind="info", agent_id=None):
        self.logs.append(LogEntry(self.time, text, kind, agent_id))
        if len(self.logs) > 400:
            self.logs.pop(0)

    # ----------------------------------------------------- asking agents
    def ask(self, question, selected_id=None):
        """The user asks one agent (or several) a question.

        Returns a list of (agent_id, reply). The question and every reply are
        written to the event log so they appear in the city chat. Asking never
        changes an agent's needs, money or decisions.
        """
        question = " ".join(str(question).split())[:140]
        if not question or not self.agents:
            return []
        targets, cleaned = dialogue.resolve_targets(question, self, selected_id)
        if not targets:
            return []
        who = targets[0].name if len(targets) == 1 else f"{len(targets)} agents"
        self.log(f'You asked {who}: "{cleaned}"', "user")
        results = []
        for agent in targets:
            answer = dialogue.reply(agent, self, cleaned)
            agent.note_question(self.time, cleaned)
            self.log(answer, "reply", agent.id)
            results.append((agent.id, answer))
        self.questions_asked += 1
        return results

    # ------------------------------------------------- action effects
    def execute(self, agent, task):
        handler = getattr(self, f"_do_{task.action}")
        handler(agent)

    def _do_eat(self, agent):
        if agent.food <= 0:
            agent.remember(self.time, "Tried to eat but had no food.")
            self.log(f"{agent.tag} tried to eat but had no food.", "warn", agent.id)
            return
        before = agent.hunger
        agent.food -= 1
        agent.hunger = max(0.0, agent.hunger - cfg.EAT_AMOUNT)
        agent.remember(self.time, f"Ate. Hunger {before:.0f} -> {agent.hunger:.0f}.")
        self.log(f"{agent.tag} ate. Hunger dropped from {before:.0f} to {agent.hunger:.0f}.",
                 "result", agent.id)

    def _do_rest(self, agent):
        agent.remember(self.time, f"Rested. Energy is now {agent.energy:.0f}.")
        self.log(f"{agent.tag} finished resting (energy {agent.energy:.0f}).", "result", agent.id)

    def _do_buy(self, agent):
        price = cfg.FOOD_PRICE
        want = 3 if agent.hunger < cfg.HUNGRY else 2
        qty = min(want, self.market_food, agent.money // price)
        if qty <= 0:
            why = "the market has no food" if self.market_food <= 0 else "it cannot afford food"
            agent.fail_until["buy"] = self.time + 25
            agent.remember(self.time, f"Could not buy food: {why}.")
            self.log(f"{agent.tag} could not buy food because {why}.", "warn", agent.id)
            return
        cost = qty * price
        agent.money -= cost
        agent.food += qty
        self.market_food -= qty
        self.trades_completed += 1
        agent.remember(self.time, f"Bought {qty} food for {cost} coins.")
        self.log(f"{agent.tag} bought {qty} food for {cost} coins.", "trade", agent.id)

    def _do_sell(self, agent):
        qty = agent.food - cfg.FARM_KEEP
        if qty <= 0:
            return
        earned = qty * cfg.SELL_PRICE
        agent.food -= qty
        agent.money += earned
        self.market_food += qty
        self.trades_completed += 1
        agent.remember(self.time, f"Sold {qty} food for {earned} coins.")
        self.log(f"{agent.tag} sold {qty} food to the market for {earned} coins.", "trade", agent.id)

    def _do_forage(self, agent):
        agent.food += 1
        agent.remember(self.time, "Received 1 food from the farm.")
        self.log(f"{agent.tag} received 1 food from the farm.", "result", agent.id)

    def _do_farm(self, agent):
        agent.food += cfg.FARM_YIELD
        self.food_produced += cfg.FARM_YIELD
        agent.remember(self.time, f"Harvested {cfg.FARM_YIELD} food.")

    def _do_work(self, agent):
        agent.money += cfg.WAGE_WORK
        agent.remember(self.time, f"Worked a shift, earned {cfg.WAGE_WORK} coins.")

    def _do_research(self, agent):
        agent.money += cfg.WAGE_RESEARCH
        agent.knowledge += 1
        agent.remember(self.time, "Finished research. Knowledge +1.")

    def _do_trade(self, agent):
        agent.money += cfg.WAGE_TRADE
        agent.remember(self.time, f"Brokered deals, earned {cfg.WAGE_TRADE} coins.")

    def _do_lead(self, agent):
        agent.money += cfg.WAGE_LEAD
        agent.remember(self.time, f"Organised the community, earned {cfg.WAGE_LEAD} coins.")

    def _do_socialize(self, agent):
        agent.remember(self.time, "Relaxed in the park.")

    # -------------------------------------------------------- statistics
    def stats(self):
        agents = list(self.agents.values())
        n = len(agents)
        return {
            "population": n,
            "total_food": sum(a.food for a in agents) + self.market_food,
            "market_food": self.market_food,
            "total_wealth": sum(a.money for a in agents),
            "avg_hunger": sum(a.hunger for a in agents) / n if n else 0,
            "avg_energy": sum(a.energy for a in agents) / n if n else 0,
            "in_danger": sum(1 for a in agents if a.in_danger),
            "trades": self.trades_completed,
        }
