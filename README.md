# DroneOps Agent: LLM-Powered Drone Delivery Planner

Duke AIPI — Assignment 3 | Dohoon Kim

## What This Project Does

A conversational AI agent that plans drone deliveries using natural language.
The agent connects Claude API (LLM) to a STRIPS-based BFS planner from Assignment 1.

| Component | Role |
|---|---|
| **Claude API** | Understands natural language, picks the right tool |
| **STRIPS Domain** | Models drones, packages, battery, routes (from Assignment 1) |
| **BFS Planner** | Finds optimal delivery plans (from Assignment 1) |
| **5 Tools** | build, solve, simulate, modify, analyze |
| **Agent Loop** | Connects LLM to tools (no frameworks, hand-written) |

## Architecture

```
User (Colab / Terminal)
  |
Agent Loop (agent.py)
  |-- Claude API  -->  understands request, picks tool
  |-- 5 Tools:
        1. build_problem    - create a delivery problem
        2. solve_plan       - find optimal plan (BFS)
        3. simulate_plan    - step-by-step execution
        4. modify_problem   - change constraints
        5. analyze_plan     - efficiency metrics
```

## How to Run (Google Colab)

1. Open `DroneOps_Agent_Assignment3.ipynb` in Google Colab
2. Paste your Anthropic API key in the setup cell
3. Run all cells top to bottom

## Files

| File | What It Does |
|---|---|
| `DroneOps_Agent_Assignment3.ipynb` | **Main notebook** - run this in Colab |
| `domain.py` | STRIPS domain: actions, fluents (from Assignment 1) |
| `planner.py` | BFS forward search planner (from Assignment 1) |
| `agent.py` | Agent: Claude API + 5 tools + agent loop + terminal chat |
| `eval_agent.py` | Evaluation: 15 test scenarios with scoring |
| `ui.py` | Optional: Streamlit web chat interface |
| `requirements.txt` | Python dependencies |

## Evaluation

15 test scenarios across 6 categories:

| Category | Tests | What It Measures |
|---|---|---|
| basic | 3 | Solve, simulate, analyze default problem |
| build | 2 | Custom problem creation and solving |
| modify | 3 | Battery, route, package changes |
| error | 2 | Impossible/invalid request handling |
| NLU | 2 | Natural language understanding |
| multi/knowledge | 3 | Tool chaining and domain questions |

Metrics: tool selection accuracy, execution accuracy, response quality, avg response time.

## Domain Constraints

- Battery: Full -> Low -> Empty (each flight uses one level)
- Empty battery = cannot fly, must recharge at charging station
- Drone carries only 1 package at a time
- Recharging requires empty cargo
- Not all locations are directly connected

## Built With

- Python
- Claude API (Anthropic) - LLM with tool-use
- STRIPS + BFS planner (from Assignment 1)
