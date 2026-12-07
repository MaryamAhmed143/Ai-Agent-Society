"""dialogue.py - ask an agent a question and get an answer.

HONEST NOTE (say this in your viva):
  This is NOT a language model and NOT machine learning. It is a small
  rule-based "intent matcher": keywords in the question choose an intent
  (status, food, money, why, ...) and a template for that intent is filled with
  the agent's REAL numbers and decisions (hunger, coins, current task, reason).
  Because every answer is built from real state, it always agrees with what the
  inspector shows. Answering never changes the simulation (it does not even
  touch the agents' random numbers).

How a question is handled:
  1. resolve_targets()  - who is being asked? ("Zain, ..." / "everyone, ..." /
                          the selected agent)
  2. detect_intents()   - which topics does the question mention? (max 3)
  3. reply()            - build the answer from the agent's current state.
"""
import re

import config as cfg

MAX_BROADCAST = 6           # at most this many agents answer an "everyone" question
MAX_PARTS = 3               # at most this many topics answered in one reply

SUGGESTIONS = ["How are you?", "What are you doing?", "Why?", "Do you have food?",
               "How is the town?"]

# ----------------------------------------------------------------- wording
ACTION_PHRASE = {
    cfg.EAT: "eating", cfg.REST: "resting",
    cfg.WORK: "working a shift at the workplace",
    cfg.FARM: "harvesting crops on the farm",
    cfg.BUY: "buying food at the market",
    cfg.SELL: "selling surplus food at the market",
    cfg.FORAGE: "asking the farm for food",
    cfg.TRADE: "doing business at the market",
    cfg.RESEARCH: "doing research in the lab",
    cfg.LEAD: "organising the community in the park",
    cfg.SOCIALIZE: "relaxing in the park",
}

JOB_TEXT = {
    cfg.FARMER: "I grow food on the farm and sell the surplus at the market.",
    cfg.WORKER: "I work shifts at the workplace to earn coins.",
    cfg.TRADER: "I do business at the market.",
    cfg.RESEARCHER: "I do research in the lab and add to the town's knowledge.",
    cfg.LEADER: "I organise the community in the park.",
}

# Stage 4 will replace the idea of "wage" with real trades; for now it is simple.
EARN_TEXT = {
    cfg.FARMER: f"I sell my surplus food for {cfg.SELL_PRICE} coins each.",
    cfg.WORKER: f"I earn {cfg.WAGE_WORK} coins per shift.",
    cfg.TRADER: f"I earn about {cfg.WAGE_TRADE} coins per round of business.",
    cfg.RESEARCHER: f"I earn {cfg.WAGE_RESEARCH} coins per research session.",
    cfg.LEADER: f"I earn {cfg.WAGE_LEAD} coins for organising the community.",
}


def _a(profession):
    p = profession.lower()
    return ("an " if p[0] in "aeiou" else "a ") + p


def hunger_word(h):
    if h < 25:
        return "not hungry at all"
    if h < cfg.HUNGRY:
        return "a little hungry"
    if h < cfg.CRITICAL_HUNGER:
        return "quite hungry"
    return "starving"


def energy_word(e):
    if e > 70:
        return "full of energy"
    if e > 40:
        return "doing okay on energy"
    if e > cfg.CRITICAL_ENERGY + 5:
        return "tired"
    return "exhausted"


def first_person(text, tag):
    """Turn the engine's third-person reason into first person.

    'Agent A03 (Zain) is tired (energy 34). It will rest at home.'
      -> 'I am tired (energy 34). I will rest at home.'
    """
    s = text.replace(tag, "I", 1) if text.startswith(tag) else text
    s = re.sub(r"\bits\b", "my", s)
    s = re.sub(r"\b[Ii]t\b", "I", s)
    s = re.sub(r"\bI is\b", "I am", s)
    s = re.sub(r"\b(I|and|but) has\b", r"\1 have", s)
    s = re.sub(r"\bI (gets|heads)\b", lambda m: "I " + m.group(1)[:-1], s)
    return s


# ------------------------------------------------------------ who is asked
def _or_hello(text):
    return text.strip() if re.search(r"\w", text) else "hello"


def resolve_targets(question, society, selected_id=None):
    """Return ([agents who should answer], cleaned question)."""
    agents = society.agents
    if not agents:
        return [], question.strip()
    q = question.strip()
    lookup = {}
    for a in agents.values():
        lookup[a.name.lower()] = a
        lookup[a.id.lower()] = a

    m = re.match(r"^\s*(?:everyone|everybody|all agents|all|guys|team)\b[\s,:!-]*(.*)$", q, re.I)
    if m:
        group = list(agents.values())[:MAX_BROADCAST]
        return group, _or_hello(m.group(1))

    m = re.match(r"^\s*(?:(?:hey|hi|hello|salam|ask|dear)\b)?[\s,]*@?([A-Za-z]\w*)\s*[,:!-]?\s*(.*)$", q, re.I)
    if m and m.group(1).lower() in lookup:
        return [lookup[m.group(1).lower()]], _or_hello(m.group(2))

    m = re.search(r"([A-Za-z]\w*)\s*[?!.]*\s*$", q)       # "how are you Hira?"
    # a trailing name addresses someone only right after "you": "how are you Hira?"
    directed_at_you = re.search(r"\b(you|u)[\s,]+[A-Za-z]\w*\s*[?!.]*\s*$", q, re.I)
    if m and m.group(1).lower() in lookup and len(q.split()) > 1 and directed_at_you:
        who = lookup[m.group(1).lower()]
        rest = q[:m.start()].strip(" ,")
        return [who], _or_hello(rest)

    chosen = agents.get(selected_id) or next(iter(agents.values()))
    return [chosen], q


# --------------------------------------------------------- understanding
_INTENT_PATTERNS = [
    ("thanks", r"\b(thanks|thank you|thx|shukriya|shukria)\b"),
    ("bye", r"\b(bye|goodbye|see you|take care|allah hafiz|khuda hafiz)\b"),
    ("greeting", r"\b(hi|hello|hey|salam|assalam\w*|aoa|good (morning|afternoon|evening))\b"),
    ("help_me", r"\b(what can i ask|what can you tell|help me|commands?|how (do|can) i (ask|talk))\b"),
    ("name", r"\b(your name|who are you|introduce yourself|your id)\b"),
    ("job", r"\b(your (job|profession|work|occupation|role)|what do you do|what('s| is) your job)\b"),
    ("why", r"\b(why|how come|reason|explain)\b"),
    ("doing", r"(?<!how are you )(?<!how are u )(?<!how r u )\bdoing\b|\bup to\b|\bbusy\b"),
    ("plan", r"\b(what next|what will you do|what are you going to|your plan|next step|what('s| is) next)\b"),
    ("status", r"\b(how are (you|u)|how r u|how do you feel|how('s| is) it going|are you (ok|okay|fine|well|alright)|feeling|status)\b"),
    ("food", r"\b(food|eat|ate|meal|crops?|harvest)\b"),
    ("hunger", r"\b(hungry|hunger|starv\w*|famished)\b"),
    ("energy", r"\b(tired|energy|sleep\w*|rest\w*|exhaust\w*)\b"),
    ("money", r"\b(money|coins?|rich|wealth\w*|poor|salary|paid|earn\w*|afford|cash|income)\b"),
    ("market", r"\b(market|price|prices|cost|buy|sell)\b"),
    ("town", r"\b(town|society|city|community|village|population|others)\b"),
    ("danger", r"\b(danger|safe|problem|trouble|worr\w*|need help|emergency|crisis)\b"),
    ("history", r"\b(what did you do|history|recent\w*|earlier|so far)\b"),
    ("friends", r"\b(friends?|friendship|trust\w*|relationship|neighbou?rs?)\b"),
]
_COMPILED = [(name, re.compile(pat)) for name, pat in _INTENT_PATTERNS]
# topics that are about the agent itself; if the question names ANOTHER agent
# ("what is Bilal doing?") these are answered about that agent instead.
_PERSONAL = {"status", "doing", "hunger", "energy", "food", "money", "plan", "danger", "job", "name"}


def _norm(question):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", question.lower())).strip()


def detect_intents(question):
    """Intent names found in the question, in the order they were asked (max 3)."""
    q = _norm(question)
    found = []
    for name, pat in _COMPILED:
        m = pat.search(q)
        if m:
            found.append((m.start(), name))
    found.sort()
    names = [n for _, n in found]
    if "why" in names:
        names = ["why"]
    if "status" in names:                       # the status answer already has both numbers
        names = [n for n in names if n not in ("hunger", "energy")]
    return names[:MAX_PARTS]


def _mentioned_others(agent, society, q):
    words = set(q.split())
    return [o for o in society.agents.values()
            if o.id != agent.id and (o.name.lower() in words or o.id.lower() in words)]


# --------------------------------------------------------------- answers
def _pick(agent, options):
    """Deterministic variety (never uses the agent's random generator)."""
    return options[(agent.actions_done + len(agent.name)) % len(options)]


def _tone(agent):
    s = agent.sociability
    return "chatty" if s > 0.66 else ("quiet" if s < 0.33 else "normal")


def _place_text(society, key):
    """'House 3' stays as is; other places get 'the' (the Market, the Farm)."""
    if key not in society.places:
        return "somewhere"
    name = society.places[key].name
    return name if name.startswith("House") else "the " + name


def _destination(agent, society):
    return _place_text(society, agent.task.place) if agent.task else "somewhere"


def _a_greeting(agent, society, ctx):
    short = ctx["combined"]
    tone = _tone(agent)
    if short:
        return _pick(agent, {"chatty": ["Hey there!", "Hello!"], "quiet": ["Hm. Hello."],
                             "normal": ["Hello.", "Hi!"]}[tone])
    options = {
        "chatty": [f"Hey there! I'm {agent.name}, {_a(agent.profession)}. Nice to see you!",
                   f"Hello! {agent.name} here. How can I help?"],
        "quiet": [f"Hm. Hello. I'm {agent.name}.", f"Yes? I'm {agent.name}."],
        "normal": [f"Hello. I'm {agent.name}, {_a(agent.profession)}.", f"Hi! {agent.name} here."],
    }[tone]
    return _pick(agent, options)


def _a_thanks(agent, society, ctx):
    return _pick(agent, {"chatty": ["You're welcome! Happy to chat any time."],
                         "quiet": ["Sure."], "normal": ["You're welcome.", "No problem."]}[_tone(agent)])


def _a_bye(agent, society, ctx):
    return "Bye! I'll get back to what I was doing."


def _a_help(agent, society, ctx):
    return ("You can ask me: How are you? What are you doing? Why? Do you have food? "
            "How much money do you have? How is the town? You can also start with a name "
            "(\"Sana, how are you?\") or say \"everyone, ...\".")


def _a_name(agent, society, ctx):
    home = society.places[agent.home_key].name if agent.home_key in society.places else "town"
    return f"I'm {agent.name} (ID {agent.id}), {_a(agent.profession)}. I live in {home}."


def _a_job(agent, society, ctx):
    return f"I'm {_a(agent.profession)}. {JOB_TEXT.get(agent.profession, '')}".strip()


def _a_status(agent, society, ctx):
    s = (f"I'm {energy_word(agent.energy)} and {hunger_word(agent.hunger)} "
         f"(hunger {agent.hunger:.0f}, energy {agent.energy:.0f}). "
         f"I have {agent.money} coins and {agent.food} food.")
    if _tone(agent) == "chatty" and len(ctx["names"]) == 1:
        s += " Thanks for asking!"
    return s


def _a_doing(agent, society, ctx):
    task = agent.task
    if task is None:
        return "I'm just deciding what to do next."
    phrase = ACTION_PHRASE.get(task.action, task.action)
    if agent.state == cfg.WALKING:
        return f"I'm heading to {_destination(agent, society)} to start {phrase}."
    return f"I'm {phrase} right now."


def _a_why(agent, society, ctx):
    if agent.task is not None:
        return first_person(agent.task.reason, agent.tag)
    return "I haven't decided what to do yet."


def _a_plan(agent, society, ctx):
    return (f"{_a_doing(agent, society, ctx)} After that I decide by priority: eat if my hunger is "
            f"above {cfg.HUNGRY}, rest if my energy is below {cfg.TIRED}, otherwise go back to my job.")


def _a_food(agent, society, ctx):
    if agent.food > 0:
        s = f"I have {agent.food} food in my bag."
        if agent.hunger >= cfg.HUNGRY:
            s += " I'll eat soon."
    elif agent.profession == cfg.FARMER:
        s = "My bag is empty, but I grow food on the farm."
    elif agent.money >= cfg.FOOD_PRICE:
        s = f"I have no food, but I can buy some at the market ({cfg.FOOD_PRICE} coins each)."
    else:
        s = "I have no food and I can't afford any right now."
    return s


def _a_hunger(agent, society, ctx):
    s = f"I'm {hunger_word(agent.hunger)} (hunger {agent.hunger:.0f}/100)."
    if agent.hunger >= cfg.HUNGRY:
        s += " I have food to eat." if agent.food > 0 else " I need to find food."
    return s


def _a_energy(agent, society, ctx):
    s = f"I'm {energy_word(agent.energy)} (energy {agent.energy:.0f}/100)."
    if agent.energy <= cfg.TIRED:
        s += " I should rest at home soon."
    return s


def _a_money(agent, society, ctx):
    return f"I have {agent.money} coins. {EARN_TEXT.get(agent.profession, '')}".strip()


def _a_market(agent, society, ctx):
    return (f"The market has {society.market_food} food left. Buying costs {cfg.FOOD_PRICE} coins "
            f"per unit, and farmers get {cfg.SELL_PRICE} when they sell.")


def _a_town(agent, society, ctx):
    st = society.stats()
    s = (f"There are {st['population']} of us. The town has {st['total_food']} food "
         f"({st['market_food']} at the market) and {st['total_wealth']} coins in total.")
    s += (f" {st['in_danger']} of us are in danger." if st["in_danger"] else " Nobody is in danger right now.")
    return s


def _a_danger(agent, society, ctx):
    problems = []
    if agent.hunger >= cfg.DANGER_HUNGER:
        problems.append(f"I'm starving (hunger {agent.hunger:.0f})")
    if agent.energy <= cfg.DANGER_ENERGY:
        problems.append(f"I'm exhausted (energy {agent.energy:.0f})")
    if agent.health < 40:
        problems.append(f"my health is low ({agent.health:.0f})")
    if problems:
        return "Yes, I'm in danger: " + " and ".join(problems) + "."
    return "I'm okay for now. My needs are under control."


def _a_history(agent, society, ctx):
    items = [first_person(text, agent.tag) for _, text in agent.history][-3:]
    if not items:
        return "I haven't done anything yet."
    return "Recently: " + " / ".join(reversed(items))


def _a_friends(agent, society, ctx):
    # Stage 4 will replace this with real data from the relationship graph.
    return "I haven't formed any friendships or trust scores yet."


_ANSWERS = {
    "greeting": _a_greeting, "thanks": _a_thanks, "bye": _a_bye, "help_me": _a_help,
    "name": _a_name, "job": _a_job, "status": _a_status, "doing": _a_doing, "why": _a_why,
    "plan": _a_plan, "food": _a_food, "hunger": _a_hunger, "energy": _a_energy,
    "money": _a_money, "market": _a_market, "town": _a_town, "danger": _a_danger,
    "history": _a_history, "friends": _a_friends,
}

FALLBACK = ("I'm not sure what you mean. Try asking about my hunger, energy, money or food, "
            "what I'm doing and why, or how the town is.")


def _about_other(agent, other, society, q):
    if re.search(r"\b(who|job|profession)\b", q):
        return f"{other.name} is {_a(other.profession)}."
    task = other.task
    if task is None:
        act = "thinking about what to do"
    elif other.state == cfg.WALKING:
        act = f"heading to {_place_text(society, task.place)}"
    else:
        act = ACTION_PHRASE.get(task.action, task.action)
    hungry, tired = other.hunger >= cfg.HUNGRY, other.energy <= cfg.TIRED
    if other.in_danger:
        look = "seems to be in real trouble"
    elif hungry and tired:
        look = "looks hungry and tired"
    elif hungry:
        look = "looks hungry"
    elif tired:
        look = "looks tired"
    else:
        look = "seems fine"
    return f"{other.name} is {act} and {look}."


def reply(agent, society, question):
    """Build the agent's answer from its real state. Does not change anything."""
    q = _norm(question)
    if not q:
        return "You didn't ask anything yet."
    names = detect_intents(question)
    others = _mentioned_others(agent, society, q)
    if others:
        names = [n for n in names if n not in _PERSONAL]

    ctx = {"names": names, "combined": len(names) > 1 or bool(others)}
    parts = []
    if "friends" not in names:
        parts += [_about_other(agent, o, society, q) for o in others[:2]]
    parts += [_ANSWERS[n](agent, society, ctx) for n in names]
    if not parts:
        parts = [FALLBACK]

    quick = {"thanks", "bye", "greeting", "help_me"}
    prefix = ""
    if names and not set(names) <= quick:
        if agent.hunger >= cfg.CRITICAL_HUNGER:
            prefix = f"I can't talk long, I'm starving (hunger {agent.hunger:.0f}). "
        elif agent.energy <= cfg.CRITICAL_ENERGY:
            prefix = f"Sorry, I'm exhausted (energy {agent.energy:.0f}), so I'll keep this short. "
        if prefix:
            parts = parts[:1]
    return prefix + " ".join(parts)
