"""config.py - every tunable number, name and colour lives here.

Keeping them in one file means you can change the behaviour of the whole
simulation (how fast agents get hungry, how much food costs, ...) without
touching the logic. Rates are "per simulated second".
"""

# ----------------------------------------------------------------- window
WINDOW_W, WINDOW_H = 1280, 720
FPS = 60
MAP_W, MAP_H = 860, 632            # size of the town in "world units"
WORLD_W, WORLD_H = MAP_W, MAP_H    # older name, still used by the city view

# --------------------------------------------------------- need dynamics
HUNGER_RATE = 1.4            # hunger points gained per second (0 = full, 100 = starving)
ENERGY_RATE = 0.9            # energy points lost per second
WORK_EXTRA_ENERGY_DRAIN = 0.6
REST_RATE = 7.0              # energy points regained per second while resting
REST_TARGET = 92
EAT_AMOUNT = 45              # hunger removed by one unit of food
WALK_SPEED = 75              # pixels per second

# thresholds used by the decision engine
CRITICAL_HUNGER = 80
HUNGRY = 55
CRITICAL_ENERGY = 15
TIRED = 35
DANGER_HUNGER = 85
DANGER_ENERGY = 10

# ----------------------------------------------------------------- economy
FOOD_PRICE = 8               # coins to buy one unit at the market
SELL_PRICE = 5               # coins a farmer gets per unit sold
WAGE_WORK = 14
WAGE_RESEARCH = 10
WAGE_TRADE = 8
WAGE_LEAD = 7
FARM_YIELD = 4
FARM_KEEP = 3                # food a farmer keeps for itself before selling extra
START_MARKET_FOOD = 12

# ------------------------------------------------------------ action names
EAT, REST, WORK, FARM = "eat", "rest", "work", "farm"
BUY, SELL, FORAGE = "buy", "sell", "forage"
TRADE, RESEARCH, LEAD, SOCIALIZE = "trade", "research", "lead", "socialize"

ACTION_TIME = {
    EAT: 2.0, WORK: 5.0, FARM: 6.0, BUY: 1.5, SELL: 1.5, FORAGE: 3.0,
    TRADE: 4.0, RESEARCH: 6.0, LEAD: 5.0, SOCIALIZE: 4.0,
}

# decision priorities (higher number = more urgent)
P_SURVIVAL = 100
P_EXHAUSTED = 95
INTERRUPT_PRIORITY = 90      # only decisions at/above this can interrupt a task
P_NEED = 60
P_PREPARE = 45
P_ROUTINE = 30
P_SOCIAL = 15

# ------------------------------------------------------------- professions
FARMER, WORKER, TRADER, RESEARCHER, LEADER = (
    "Farmer", "Worker", "Trader", "Researcher", "Community Leader")

# agent states
IDLE, WALKING, PERFORMING = "idle", "walking", "performing"

# ------------------------------------------------------------------ colours
# night-city palette (neon on dark navy)
C_BG = (7, 11, 22)
C_PANEL = (13, 21, 40)
C_PANEL_2 = (24, 38, 66)
C_BORDER = (38, 64, 104)
C_TEXT = (226, 236, 248)
C_MUTED = (130, 152, 184)
C_ACCENT = (34, 211, 238)
C_AMBER = (251, 191, 36)
C_RED = (248, 113, 113)
C_GREEN = (74, 222, 128)
C_BLUE = (96, 165, 250)
C_PINK = (244, 114, 182)
C_PURPLE = (192, 132, 252)
