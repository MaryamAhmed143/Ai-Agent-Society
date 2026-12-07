"""decision_engine.py - explainable decision making for agents.

IMPORTANT (honesty note for your viva):
  * This module is RULE-BASED. It is an if/else priority system. It is NOT
    machine learning.
  * Adaptive behaviour (trust scores, action preferences that change after
    good/bad outcomes) is added in Stage 4 and will be kept clearly separate.
  * In Stage 3 the if/else chain below is replaced by a real DecisionTree
    data structure that produces the same decisions.

Every decision carries a human-readable `reason`, which is what appears in the
live event console.
"""
from dataclasses import dataclass
from typing import Optional

import config as cfg


@dataclass
class Decision:
    action: str
    place: Optional[str]     # key of the place to go to; None = act where I stand
    duration: float
    priority: int
    reason: str


def rest_duration(agent):
    gain_per_sec = cfg.REST_RATE - cfg.ENERGY_RATE * 0.5
    need = (cfg.REST_TARGET - agent.energy) / gain_per_sec
    return max(2.0, min(30.0, need))


def decide(agent, society):
    """Look at the agent's needs and return the best Decision."""
    tag = agent.tag
    hunger, energy = agent.hunger, agent.energy

    # ---- 1. survival: critical needs beat everything else -------------
    if hunger >= cfg.CRITICAL_HUNGER:
        if agent.food > 0:
            return Decision(cfg.EAT, None, cfg.ACTION_TIME[cfg.EAT], cfg.P_SURVIVAL,
                            f"{tag} has critical hunger and food in its bag. "
                            f"Eating right now is its highest priority.")
        return _find_food(agent, society, cfg.P_SURVIVAL, "has critical hunger")

    if energy <= cfg.CRITICAL_ENERGY:
        return Decision(cfg.REST, agent.home_key, rest_duration(agent), cfg.P_EXHAUSTED,
                        f"{tag} is exhausted (energy {energy:.0f}). "
                        f"Going home to rest is now its highest priority.")

    # ---- 2. normal needs ------------------------------------------------
    if hunger >= cfg.HUNGRY:
        if agent.food > 0:
            return Decision(cfg.EAT, agent.home_key, cfg.ACTION_TIME[cfg.EAT], cfg.P_NEED,
                            f"{tag} is hungry and has food. It will go home and eat.")
        return _find_food(agent, society, cfg.P_NEED, "is hungry")

    if energy <= cfg.TIRED:
        return Decision(cfg.REST, agent.home_key, rest_duration(agent), cfg.P_NEED,
                        f"{tag} is tired (energy {energy:.0f}). It will rest at home.")

    # ---- 3. prepare: buy food before it is needed ---------------------
    if (agent.profession != cfg.FARMER and agent.food == 0 and hunger >= 30
            and agent.money >= cfg.FOOD_PRICE * 2 and society.market_food > 0
            and not agent.recently_failed("buy", society.time)):
        return Decision(cfg.BUY, "market", cfg.ACTION_TIME[cfg.BUY], cfg.P_PREPARE,
                        f"{tag} has no food in its bag but has enough money. "
                        f"It will buy food before it gets hungry.")

    # ---- 4. social time (personality matters here) -----------------------
    if (agent.money >= 30 and hunger < 40 and energy > 60
            and agent.rng.random() < 0.18 * agent.sociability):
        return Decision(cfg.SOCIALIZE, "park", cfg.ACTION_TIME[cfg.SOCIALIZE], cfg.P_SOCIAL,
                        f"{tag} is comfortable and sociable. It will relax in the park.")

    # ---- 5. routine job of the profession ---------------------------------
    return _routine(agent)


def _find_food(agent, society, priority, cause):
    tag = agent.tag
    if agent.profession == cfg.FARMER:
        return Decision(cfg.FARM, "farm", cfg.ACTION_TIME[cfg.FARM], priority,
                        f"{tag} {cause} and has no food. As a farmer it will harvest its own crops.")

    if agent.money < cfg.FOOD_PRICE:
        why = "it has no money"
    elif society.market_food <= 0:
        why = "the market is out of food"
    elif agent.recently_failed("buy", society.time):
        why = "its last purchase failed"
    else:
        return Decision(cfg.BUY, "market", cfg.ACTION_TIME[cfg.BUY], priority,
                        f"{tag} {cause} and has no food. Finding food has become its "
                        f"highest priority, so it heads to the market.")
    return Decision(cfg.FORAGE, "farm", cfg.ACTION_TIME[cfg.FORAGE], priority,
                    f"{tag} {cause}, but {why}. It will ask the farm for help.")


def _routine(agent):
    tag = agent.tag
    prof = agent.profession
    if prof == cfg.FARMER:
        if agent.food >= cfg.FARM_KEEP + 3:
            return Decision(cfg.SELL, "market", cfg.ACTION_TIME[cfg.SELL], cfg.P_ROUTINE,
                            f"{tag} has surplus food ({agent.food} units). "
                            f"It will sell the extra at the market.")
        return Decision(cfg.FARM, "farm", cfg.ACTION_TIME[cfg.FARM], cfg.P_ROUTINE,
                        f"{tag} is in good shape and will grow food on the farm.")
    if prof == cfg.WORKER:
        return Decision(cfg.WORK, "work", cfg.ACTION_TIME[cfg.WORK], cfg.P_ROUTINE,
                        f"{tag} is in good shape and will work to earn money.")
    if prof == cfg.TRADER:
        return Decision(cfg.TRADE, "market", cfg.ACTION_TIME[cfg.TRADE], cfg.P_ROUTINE,
                        f"{tag} is in good shape and will do business at the market.")
    if prof == cfg.RESEARCHER:
        return Decision(cfg.RESEARCH, "work", cfg.ACTION_TIME[cfg.RESEARCH], cfg.P_ROUTINE,
                        f"{tag} is in good shape and will do research at the workplace lab.")
    return Decision(cfg.LEAD, "park", cfg.ACTION_TIME[cfg.LEAD], cfg.P_ROUTINE,
                    f"{tag} is in good shape and will organise the community in the park.")
