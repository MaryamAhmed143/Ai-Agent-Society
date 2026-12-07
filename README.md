# AI Agent Society: An Intelligent Multi-Agent Simulation

Data Structures course project (BS Software Engineering, semester 2).
A small virtual town where autonomous agents get hungry and tired, walk between
places, earn and spend money, and explain every decision in a live event log.

**Current status: Stage 2 of 7 (first working milestone, 5 agents) plus a neon city view and an ask-the-agents box.**

## Run on Windows (VS Code terminal)

```powershell
cd ai_agent_society
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Run the tests:

```powershell
python -m unittest discover -s tests -t . -v
```

Controls: click an agent (in the city or the roster) to inspect it, drag to pan,
mouse wheel to zoom, `WASD` pan, `F` follow agent, `V` reset view, `Tab` next agent,
`Space` pause/resume, `1` `2` `3` speed (1x/2x/4x), `R` reset, `Esc` quit.

## Ask the agents

Press `Enter` (or click the box at the bottom), type a question and press `Enter`
again. The selected agent answers in the city chat. You can also:

* start with a name or ID: `Hira, what are you doing?`, `A03 how are you`
* ask everyone: `everyone, how are you?` (up to 6 agents answer)
* ask about another agent: `how is Sana?`, `who is Omar`
* click a suggestion button above the box

While the box is open, letters are text (they do not trigger shortcuts like `R` or `F`).
`Esc` closes the box (a second `Esc` quits).

Things you can ask about: how they are, what they are doing, why, what they will do
next, food, hunger, energy, money, the market, the town, danger, recent actions.

**Honesty note:** this is not a language model and not machine learning. It is
keyword matching ("intents") plus sentence templates filled with the agent's real
numbers and decisions, so answers always agree with the inspector. Asking a question
never changes the simulation. Friendship and trust answers are placeholders until the
relationship graph exists (Stage 4).

## Architecture (simple version)

| File | Job | Knows about Pygame? |
|---|---|---|
| `config.py` | All numbers, action names, colours | no |
| `locations.py` | Map layout and walking paths | no |
| `decision_engine.py` | Looks at an agent's needs and returns a `Decision` with a reason | no |
| `agents.py` | `Agent`: needs, inventory, movement, task state machine | no |
| `society.py` | The simulation engine: time, world rules, statistics, event log | no |
| `dialogue.py` | Answers questions typed by the user, using the agent's real state | no |
| `iso_view.py` | Draws the isometric neon night city, buildings and agents | yes |
| `ui_kit.py` | Shared drawing helpers: glass panels, pills, text, bars, buttons | yes |
| `interface.py` | Ticker, floating panels, city chat, minimap, mouse/keyboard | yes |
| `main.py` | The loop: events -> update -> draw | yes |

The simulation never imports Pygame, so it can be tested without a window.
Dependencies point one way only (no circular imports):
`main -> interface -> iso_view / ui_kit / society -> agents -> decision_engine -> config`.

## Honesty note: rules vs. learning

The decision engine is **rule-based** (priorities and if/else conditions).
It is not machine learning. Adaptive behaviour (trust scores and preferences
that change after good or bad outcomes) arrives in Stage 4 and will be kept
clearly separate from the rules.

## Data structure plan

| Structure | Used for | Stage |
|---|---|---|
| Hash table (`dict`) | Agent lookup by unique ID, duplicate-ID check | 2 (basic), formalised in 3 |
| Graph | Friendship, trust, trading and cooperation links, BFS/DFS | 3 |
| Queue | FIFO inbox for messages and interaction requests | 3 |
| Priority queue (heap) | Urgent actions: survival before routine trades | 3 |
| Stack | Snapshots for Undo/Restore | 3 |
| Custom linked list | Log of important simulation events | 3 |
| Decision tree | Replaces the if/else chain in `decision_engine.py` | 3 |

## Known limits at Stage 2

* Trader and Community Leader income is a simple wage; real trading and
  cooperation between agents comes in Stage 4.
* The event log is a plain list for now; the custom linked list replaces it in Stage 3.
* Agents never die; starving only lowers health.
* The map supports 5 houses; the town grows with the population in later stages.
