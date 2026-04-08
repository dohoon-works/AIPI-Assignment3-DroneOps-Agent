# agent.py  –  DroneOps Agent (all-in-one)
#
# This is the main file for Assignment 3.
# It contains:
#   1. Claude API call function
#   2. Five tool functions (build, solve, simulate, modify, analyze)
#   3. Agent loop (plan -> tool-call -> respond)
#   4. Terminal chat interface (input/print)
#
# Run:  python agent.py

from __future__ import annotations

import json
import os
import time
import httpx
from dotenv import load_dotenv

from domain import (
    build_example_problem, build_custom_problem,
    generate_ground_actions,
    At, CanFly, ChargingStation, CargoEmpty, Carrying,
    BatteryFull, BatteryLow, BatteryEmpty, Dest, Delivered,
)
from planner import forward_search_bfs, apply_action

# Load API key from .env file
load_dotenv()


# ===================================================================
# SECTION 1: Claude API call (no frameworks, just HTTP)
# ===================================================================

API_URL = "https://api.anthropic.com/v1/messages"
MODEL   = "claude-sonnet-4-20250514"

# System prompt: tells Claude who it is and what tools it has
SYSTEM_PROMPT = """You are DroneOps, an AI assistant for drone delivery planning.

You help users plan drone deliveries using a STRIPS-based automated planner.
The planner uses BFS (breadth-first search) to find optimal plans.

Domain constraints:
- Battery has 3 levels: Full -> Low -> Empty. Each flight uses one level.
- Empty battery = cannot fly. Must recharge at a charging station.
- Drone carries only 1 package at a time.
- Recharging requires empty cargo + charging station location.
- Not all locations are directly connected.

Your tools:
1. build_problem - Create a new delivery problem
2. solve_plan - Find an optimal delivery plan using BFS
3. simulate_plan - Show step-by-step plan execution
4. modify_problem - Change the current problem
5. analyze_plan - Get efficiency metrics

Always explain results clearly. After solving, offer to simulate or analyze."""


def call_claude(messages, tools):
    """
    Call the Claude API with messages and tools.
    Returns the raw response dict.
    """
    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise ValueError("Set ANTHROPIC_API_KEY in your .env file!")

    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }

    body = {
        "model": MODEL,
        "max_tokens": 4096,
        "system": SYSTEM_PROMPT,
        "messages": messages,
        "tools": tools,
    }

    # Send the request
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(API_URL, headers=headers, json=body)
        resp.raise_for_status()
        return resp.json()


# ===================================================================
# SECTION 2: Shared state (the current problem and last plan)
# ===================================================================

# These globals store the current problem so tools can share data.
# Simple approach - no classes needed.

current_problem = None   # dict with all problem params
last_plan       = None   # list of Action objects
last_plan_info  = None   # dict with plan stats


# ===================================================================
# SECTION 3: Five tool functions
# ===================================================================

# --- Tool 1: Build a new problem ---

def tool_build_problem(args):
    """Create a new drone delivery problem from parameters."""
    global current_problem, last_plan, last_plan_info

    try:
        # Save problem parameters
        current_problem = {
            "drones":            args["drones"],
            "packages":          args["packages"],
            "locations":         args["locations"],
            "can_fly_edges":     [tuple(e) for e in args["fly_edges"]],
            "charging_stations": args["charging_stations"],
            "destinations":      args["destinations"],
            "drone_starts":      args["drone_starts"],
            "drone_batteries":   args.get("drone_batteries",
                                          {d: "Full" for d in args["drones"]}),
            "package_locations": args["package_locations"],
        }
        last_plan = None
        last_plan_info = None

        # Test that it builds OK
        init, goal, actions = build_custom_problem(**current_problem)

        return {
            "status": "success",
            "drones": len(current_problem["drones"]),
            "packages": len(current_problem["packages"]),
            "locations": len(current_problem["locations"]),
            "flight_routes": len(current_problem["can_fly_edges"]),
            "total_actions": len(actions),
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# --- Tool 2: Solve the current problem ---

def tool_solve_plan(args):
    """Run BFS planner on the current (or default) problem."""
    global current_problem, last_plan, last_plan_info

    try:
        # Use default or current problem
        if args.get("use_default", False) or current_problem is None:
            init, goal, actions = build_example_problem()
            # Save as current so other tools can use it
            current_problem = {
                "drones": ["D1"], "packages": ["P1", "P2"],
                "locations": ["Depot", "CustomerA", "Station", "CustomerB"],
                "can_fly_edges": [
                    ("Depot","CustomerA"), ("CustomerA","Depot"),
                    ("CustomerA","Station"), ("Station","CustomerA"),
                    ("Depot","Station"), ("Station","Depot"),
                    ("Station","CustomerB"), ("CustomerB","Station"),
                ],
                "charging_stations": ["Station"],
                "destinations": {"P1": "CustomerA", "P2": "CustomerB"},
                "drone_starts": {"D1": "Depot"},
                "drone_batteries": {"D1": "Full"},
                "package_locations": {"P1": "Depot", "P2": "Station"},
            }
        else:
            init, goal, actions = build_custom_problem(**current_problem)

        # Run the BFS planner
        start_time = time.time()
        plan, explored = forward_search_bfs(init, goal, actions)
        elapsed = round(time.time() - start_time, 4)

        if plan is None:
            last_plan = None
            last_plan_info = None
            return {
                "status": "no_plan_found",
                "states_explored": explored,
                "time_seconds": elapsed,
            }

        # Save the plan
        last_plan = plan
        last_plan_info = {
            "plan_length": len(plan),
            "states_explored": explored,
            "time_seconds": elapsed,
        }

        return {
            "status": "success",
            "plan_length": len(plan),
            "states_explored": explored,
            "time_seconds": elapsed,
            "plan": [a.name for a in plan],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# --- Tool 3: Simulate the plan step by step ---

def tool_simulate_plan(args):
    """Show what happens at each step of the plan."""
    global last_plan, current_problem

    try:
        if last_plan is None:
            return {"status": "error", "message": "No plan yet. Run solve_plan first."}

        # Rebuild the initial state
        if current_problem:
            init, goal, actions = build_custom_problem(**current_problem)
        else:
            init, goal, actions = build_example_problem()

        state = init
        steps = []

        for i, act in enumerate(last_plan):
            state = apply_action(state, act)

            # Read drone info from state
            drone_loc = "?"
            battery   = "?"
            cargo     = "empty"
            delivered = []

            for f in state:
                if f.startswith("At(D") and "," in f:
                    parts = f[3:-1].split(",")
                    drone_loc = parts[1]
                elif f.startswith("BatteryFull("):
                    battery = "Full"
                elif f.startswith("BatteryLow("):
                    battery = "Low"
                elif f.startswith("BatteryEmpty("):
                    battery = "Empty"
                elif f.startswith("Carrying("):
                    cargo = f[9:-1].split(",")[1]
                elif f.startswith("Delivered("):
                    delivered.append(f[10:-1])

            steps.append({
                "step": i + 1,
                "action": act.name,
                "drone_at": drone_loc,
                "battery": battery,
                "carrying": cargo,
                "delivered": delivered if delivered else "none",
            })

        return {"status": "success", "total_steps": len(steps), "steps": steps}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# --- Tool 4: Modify the current problem ---

def tool_modify_problem(args):
    """Change parts of the current problem (add/remove locations, etc.)."""
    global current_problem, last_plan, last_plan_info

    try:
        if current_problem is None:
            return {"status": "error",
                    "message": "No problem loaded. Use build_problem or solve_plan first."}

        changes = []

        # Add locations
        for loc in args.get("add_locations", []):
            if loc not in current_problem["locations"]:
                current_problem["locations"].append(loc)
                changes.append(f"Added location: {loc}")

        # Add flight routes
        for edge in args.get("add_fly_edges", []):
            e = tuple(edge)
            if e not in current_problem["can_fly_edges"]:
                current_problem["can_fly_edges"].append(e)
                changes.append(f"Added route: {e[0]} -> {e[1]}")

        # Remove flight routes
        for edge in args.get("remove_fly_edges", []):
            e = tuple(edge)
            if e in current_problem["can_fly_edges"]:
                current_problem["can_fly_edges"].remove(e)
                changes.append(f"Removed route: {e[0]} -> {e[1]}")

        # Add packages
        for pkg_id, info in args.get("add_packages", {}).items():
            if pkg_id not in current_problem["packages"]:
                current_problem["packages"].append(pkg_id)
                current_problem["package_locations"][pkg_id] = info["location"]
                current_problem["destinations"][pkg_id] = info["destination"]
                changes.append(f"Added package {pkg_id}")

        # Remove packages
        for pkg_id in args.get("remove_packages", []):
            if pkg_id in current_problem["packages"]:
                current_problem["packages"].remove(pkg_id)
                current_problem["package_locations"].pop(pkg_id, None)
                current_problem["destinations"].pop(pkg_id, None)
                changes.append(f"Removed package: {pkg_id}")

        # Add charging stations
        for s in args.get("add_charging_stations", []):
            if s not in current_problem["charging_stations"]:
                current_problem["charging_stations"].append(s)
                changes.append(f"Added charging station: {s}")

        # Change battery level
        for d, batt in args.get("set_drone_battery", {}).items():
            current_problem["drone_batteries"][d] = batt
            changes.append(f"Set {d} battery to {batt}")

        # Move drone starting position
        for d, loc in args.get("move_drone", {}).items():
            current_problem["drone_starts"][d] = loc
            changes.append(f"Moved {d} to {loc}")

        # Clear old plan (problem changed, need to re-solve)
        last_plan = None
        last_plan_info = None

        return {"status": "success", "changes": changes}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# --- Tool 5: Analyze the plan ---

def tool_analyze_plan(args):
    """Compute efficiency metrics for the last solved plan."""
    global last_plan, last_plan_info

    try:
        if last_plan is None:
            return {"status": "error", "message": "No plan to analyze. Run solve_plan first."}

        names = [a.name for a in last_plan]

        # Count each action type
        fly_count      = sum(1 for n in names if n.startswith("Fly_"))
        pickup_count   = sum(1 for n in names if n.startswith("Pickup"))
        deliver_count  = sum(1 for n in names if n.startswith("Deliver"))
        recharge_count = sum(1 for n in names if n.startswith("Recharge"))

        num_packages = len(current_problem["packages"]) if current_problem else 2
        steps_per_pkg = round(len(last_plan) / max(num_packages, 1), 2)

        return {
            "status": "success",
            "plan_length": len(last_plan),
            "fly_actions": fly_count,
            "pickup_actions": pickup_count,
            "deliver_actions": deliver_count,
            "recharge_actions": recharge_count,
            "steps_per_package": steps_per_pkg,
            "states_explored": last_plan_info.get("states_explored", "?"),
            "planning_time": last_plan_info.get("time_seconds", "?"),
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ===================================================================
# SECTION 4: Tool definitions (tells Claude what tools are available)
# ===================================================================

# This is the format Claude API expects for tool definitions.

TOOLS = [
    {
        "name": "build_problem",
        "description": "Build a new drone delivery problem from parameters.",
        "input_schema": {
            "type": "object",
            "properties": {
                "drones":            {"type": "array", "items": {"type": "string"}},
                "packages":          {"type": "array", "items": {"type": "string"}},
                "locations":         {"type": "array", "items": {"type": "string"}},
                "fly_edges":         {"type": "array", "items": {"type": "array", "items": {"type": "string"}},
                                      "description": "Flight routes as [from, to] pairs"},
                "charging_stations": {"type": "array", "items": {"type": "string"}},
                "destinations":      {"type": "object", "description": "{package: destination}"},
                "drone_starts":      {"type": "object", "description": "{drone: start_location}"},
                "drone_batteries":   {"type": "object", "description": "{drone: Full/Low/Empty}"},
                "package_locations": {"type": "object", "description": "{package: location}"},
            },
            "required": ["drones", "packages", "locations", "fly_edges",
                         "charging_stations", "destinations", "drone_starts",
                         "package_locations"],
        },
    },
    {
        "name": "solve_plan",
        "description": "Run BFS planner to find optimal plan. Set use_default=true for the built-in example (1 drone, 2 packages).",
        "input_schema": {
            "type": "object",
            "properties": {
                "use_default": {"type": "boolean",
                                "description": "Use the default example problem"},
            },
        },
    },
    {
        "name": "simulate_plan",
        "description": "Simulate last plan step-by-step showing drone location, battery, cargo, and deliveries at each step.",
        "input_schema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "modify_problem",
        "description": "Modify the current problem: add/remove locations, routes, packages, charging stations, or change battery/position.",
        "input_schema": {
            "type": "object",
            "properties": {
                "add_locations":        {"type": "array", "items": {"type": "string"}},
                "add_fly_edges":        {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
                "remove_fly_edges":     {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
                "add_packages":         {"type": "object", "description": "{id: {location, destination}}"},
                "remove_packages":      {"type": "array", "items": {"type": "string"}},
                "add_charging_stations": {"type": "array", "items": {"type": "string"}},
                "set_drone_battery":    {"type": "object", "description": "{drone: Full/Low/Empty}"},
                "move_drone":           {"type": "object", "description": "{drone: location}"},
            },
        },
    },
    {
        "name": "analyze_plan",
        "description": "Analyze last plan: action counts, battery usage, steps per package, planning time.",
        "input_schema": {
            "type": "object",
            "properties": {},
        },
    },
]

# Map tool names to functions
TOOL_MAP = {
    "build_problem":  tool_build_problem,
    "solve_plan":     tool_solve_plan,
    "simulate_plan":  tool_simulate_plan,
    "modify_problem": tool_modify_problem,
    "analyze_plan":   tool_analyze_plan,
}


# ===================================================================
# SECTION 5: Agent loop (the core logic)
# ===================================================================

def agent_chat(user_message, messages):
    """
    Process one user message through the agent loop.

    The loop:
      1. Send user message + tools to Claude
      2. If Claude wants to call a tool -> execute it, send result back
      3. Repeat until Claude gives a text response
      4. Return the final text

    Returns: (response_text, tool_log)
    """
    # Add user message to conversation history
    messages.append({"role": "user", "content": user_message})

    tool_log = []

    # Loop: Claude may call multiple tools before responding
    for _ in range(5):  # safety limit

        # Call Claude
        response = call_claude(messages, TOOLS)
        content    = response.get("content", [])
        stop       = response.get("stop_reason", "")

        # Separate text and tool calls
        text_parts = []
        tool_calls = []
        for block in content:
            if block["type"] == "text":
                text_parts.append(block["text"])
            elif block["type"] == "tool_use":
                tool_calls.append(block)

        # No tool calls = final answer
        if not tool_calls:
            final_text = "\n".join(text_parts)
            messages.append({"role": "assistant", "content": final_text})
            return final_text, tool_log

        # Claude wants to use tools
        # Save Claude's response (with tool_use blocks) to history
        messages.append({"role": "assistant", "content": content})

        # Execute each tool
        tool_results = []
        for tc in tool_calls:
            name  = tc["name"]
            args  = tc["input"]
            tc_id = tc["id"]

            print(f"  [Tool: {name}]")

            # Run the tool function
            if name in TOOL_MAP:
                result = TOOL_MAP[name](args)
            else:
                result = {"status": "error", "message": f"Unknown tool: {name}"}

            tool_log.append({"tool": name, "input": args, "output": result})

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tc_id,
                "content": json.dumps(result, default=str),
            })

        # Send tool results back to Claude
        messages.append({"role": "user", "content": tool_results})

    # Fallback if loop limit reached
    return "Sorry, something went wrong. Please try again.", tool_log


# ===================================================================
# SECTION 6: Terminal chat interface
# ===================================================================

def main():
    """Simple terminal chat loop."""
    print("=" * 50)
    print("  🚁 DroneOps Agent")
    print("  AI-powered drone delivery planner")
    print("=" * 50)
    print()
    print("Try these commands:")
    print('  - "Solve the default example problem"')
    print('  - "Simulate the plan step by step"')
    print('  - "What if the battery starts low?"')
    print('  - "Analyze the plan efficiency"')
    print('  - Type "quit" to exit')
    print()

    messages = []  # conversation history

    while True:
        user_input = input("You: ").strip()

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Bye!")
            break

        try:
            response, tool_log = agent_chat(user_input, messages)
            print(f"\nDroneOps: {response}\n")
        except Exception as e:
            print(f"\nError: {e}\n")


if __name__ == "__main__":
    main()
