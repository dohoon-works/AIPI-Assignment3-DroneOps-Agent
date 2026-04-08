# eval_agent.py  –  Evaluate the DroneOps agent
#
# Tests the agent on 15 scenarios and prints a score report.
# Run:  python eval_agent.py

from __future__ import annotations

import json
import time
from dotenv import load_dotenv
load_dotenv()

from agent import agent_chat, TOOL_MAP
import agent as agent_module  # to reset globals


# ---------- Test scenarios ----------

SCENARIOS = [
    # --- Basic (solve / simulate / analyze) ---
    {
        "id": "T01", "category": "basic",
        "desc": "Solve default problem",
        "msg": "Solve the default example problem with 1 drone and 2 packages.",
        "expect_tool": "solve_plan",
        "expect_ok": True,
    },
    {
        "id": "T02", "category": "basic",
        "desc": "Simulate the plan",
        "msg": "Simulate the plan step by step.",
        "expect_tool": "simulate_plan",
        "expect_ok": True,
        "needs": "T01",
    },
    {
        "id": "T03", "category": "basic",
        "desc": "Analyze the plan",
        "msg": "Analyze the plan efficiency.",
        "expect_tool": "analyze_plan",
        "expect_ok": True,
        "needs": "T01",
    },
    # --- Build custom problem ---
    {
        "id": "T04", "category": "build",
        "desc": "Build a custom problem",
        "msg": ("Create a problem: drone D1 at Warehouse (full battery). "
                "Packages: P1 at Warehouse -> HouseA, P2 at Hub -> HouseB. "
                "Locations: Warehouse, HouseA, HouseB, Hub. "
                "Hub is a charging station. "
                "Routes: Warehouse<->HouseA, HouseA<->Hub, Hub<->HouseB, Warehouse<->Hub."),
        "expect_tool": "build_problem",
        "expect_ok": True,
    },
    {
        "id": "T05", "category": "build",
        "desc": "Solve the custom problem",
        "msg": "Now solve this problem.",
        "expect_tool": "solve_plan",
        "expect_ok": True,
        "needs": "T04",
    },
    # --- Modify ---
    {
        "id": "T06", "category": "modify",
        "desc": "Change battery to Low",
        "msg": "What if the drone starts with low battery instead of full?",
        "expect_tool": "modify_problem",
        "expect_ok": True,
        "needs": "T01",
    },
    {
        "id": "T07", "category": "modify",
        "desc": "Add a flight route",
        "msg": "Add a direct route from Depot to CustomerB and back.",
        "expect_tool": "modify_problem",
        "expect_ok": True,
        "needs": "T01",
    },
    {
        "id": "T08", "category": "modify",
        "desc": "Add a new package",
        "msg": "Add package P3 at Station that needs to go to CustomerA.",
        "expect_tool": "modify_problem",
        "expect_ok": True,
        "needs": "T01",
    },
    # --- Error handling ---
    {
        "id": "T09", "category": "error",
        "desc": "Simulate with no plan",
        "msg": "Simulate the plan.",
        "expect_tool": "simulate_plan",
        "expect_ok": False,
    },
    {
        "id": "T10", "category": "error",
        "desc": "Impossible problem (no routes)",
        "msg": ("Create a problem: D1 at A, P1 at A -> B. "
                "Locations: A, B. No charging stations. No flight routes."),
        "expect_tool": "build_problem",
        "expect_ok": True,
        "notes": "build succeeds, but solving should fail",
    },
    # --- Natural language understanding ---
    {
        "id": "T11", "category": "understanding",
        "desc": "NL problem description",
        "msg": ("I have a drone at a depot with full battery. "
                "It must deliver one package from the depot to a customer. "
                "There's a charging station between them. "
                "The drone can fly depot to station, station to customer, and back."),
        "expect_tool": "build_problem",
        "expect_ok": True,
    },
    {
        "id": "T12", "category": "understanding",
        "desc": "Vague modification",
        "msg": "Make the battery worse.",
        "expect_tool": "modify_problem",
        "expect_ok": True,
        "needs": "T01",
    },
    # --- Multi-step ---
    {
        "id": "T13", "category": "multi",
        "desc": "Solve and analyze in one request",
        "msg": "Solve the default example and analyze its efficiency.",
        "expect_tool": "solve_plan",
        "expect_ok": True,
    },
    # --- General knowledge ---
    {
        "id": "T14", "category": "knowledge",
        "desc": "Domain question (no tool needed)",
        "msg": "What constraints does the drone have?",
        "expect_tool": None,
        "expect_ok": True,
    },
    {
        "id": "T15", "category": "knowledge",
        "desc": "Explain how the planner works",
        "msg": "How does the planner find a solution?",
        "expect_tool": None,
        "expect_ok": True,
    },
]


# ---------- Helper: reset agent state ----------

def reset_agent():
    agent_module.current_problem = None
    agent_module.last_plan = None
    agent_module.last_plan_info = None


# ---------- Run one scenario ----------

def run_scenario(scenario, messages):
    """Run one scenario, return result dict."""
    sid  = scenario["id"]
    desc = scenario["desc"]
    print(f"\n--- {sid}: {desc} ---")
    print(f"  User: {scenario['msg'][:70]}...")

    start = time.time()
    try:
        response, tool_log = agent_chat(scenario["msg"], messages)
        elapsed = round(time.time() - start, 2)
        error = None
    except Exception as e:
        elapsed = round(time.time() - start, 2)
        response = ""
        tool_log = []
        error = str(e)

    tools_used = [t["tool"] for t in tool_log]

    # Check: right tool?
    expected = scenario["expect_tool"]
    if expected is None:
        tool_ok = len(tools_used) == 0
    else:
        tool_ok = expected in tools_used

    # Check: execution success?
    if tool_log:
        last_status = tool_log[-1]["output"].get("status", "?")
        if scenario["expect_ok"]:
            exec_ok = last_status == "success"
        else:
            # We expect failure or error
            exec_ok = last_status != "success"
    else:
        exec_ok = True  # no tool = knowledge question

    # Check: non-empty response?
    has_response = len(response.strip()) > 10

    result = {
        "id": sid, "category": scenario["category"], "desc": desc,
        "tool_ok": tool_ok, "exec_ok": exec_ok,
        "has_response": has_response, "error": error,
        "time": elapsed, "tools_used": tools_used,
    }

    mark = "✓" if (tool_ok and exec_ok) else "✗"
    print(f"  {mark} tool_ok={tool_ok}, exec_ok={exec_ok}, time={elapsed}s")
    print(f"  Response: {response[:100]}...")
    return result


# ---------- Main evaluation ----------

def main():
    print("=" * 60)
    print("  DroneOps Agent Evaluation")
    print("=" * 60)

    results = []

    # Group scenarios: independent vs. dependent
    independent = [s for s in SCENARIOS if "needs" not in s]
    dependent   = [s for s in SCENARIOS if "needs" in s]

    # Run independent scenarios (fresh agent each time)
    for sc in independent:
        reset_agent()
        messages = []
        r = run_scenario(sc, messages)
        results.append(r)

    # Run dependent scenarios (need context from a previous one)
    # Group by dependency
    deps = {}
    for sc in dependent:
        deps.setdefault(sc["needs"], []).append(sc)

    for dep_id, group in deps.items():
        reset_agent()
        messages = []
        # First run the dependency
        dep_sc = next(s for s in SCENARIOS if s["id"] == dep_id)
        print(f"\n  (Setting up {dep_id} for dependencies...)")
        agent_chat(dep_sc["msg"], messages)

        for sc in group:
            r = run_scenario(sc, messages)
            results.append(r)

    # ---------- Print report ----------
    print("\n" + "=" * 60)
    print("  EVALUATION REPORT")
    print("=" * 60)

    total      = len(results)
    tool_ok    = sum(1 for r in results if r["tool_ok"])
    exec_ok    = sum(1 for r in results if r["exec_ok"])
    response_ok = sum(1 for r in results if r["has_response"])
    errors     = sum(1 for r in results if r["error"])
    avg_time   = sum(r["time"] for r in results) / max(total, 1)

    print(f"\n  Total tests:            {total}")
    print(f"  Tool selection correct: {tool_ok}/{total}  ({100*tool_ok//total}%)")
    print(f"  Execution correct:      {exec_ok}/{total}  ({100*exec_ok//total}%)")
    print(f"  Has response:           {response_ok}/{total}  ({100*response_ok//total}%)")
    print(f"  Errors:                 {errors}/{total}")
    print(f"  Avg response time:      {avg_time:.1f}s")

    # By category
    cats = sorted(set(r["category"] for r in results))
    print(f"\n  {'Category':<15} {'Tool%':>7} {'Exec%':>7} {'Count':>6}")
    print("  " + "-" * 40)
    for cat in cats:
        cr = [r for r in results if r["category"] == cat]
        ct = len(cr)
        tc = sum(1 for r in cr if r["tool_ok"])
        ec = sum(1 for r in cr if r["exec_ok"])
        print(f"  {cat:<15} {100*tc//ct:>6}% {100*ec//ct:>6}% {ct:>6}")

    # Detail
    print(f"\n  {'ID':<5} {'OK':>4} {'Time':>6}  {'Tools'}")
    print("  " + "-" * 45)
    for r in results:
        ok = "✓" if (r["tool_ok"] and r["exec_ok"]) else "✗"
        tools = ", ".join(r["tools_used"]) if r["tools_used"] else "(none)"
        print(f"  {r['id']:<5} {ok:>4} {r['time']:>5.1f}s  {tools}")

    # Save to file
    report = {
        "summary": {
            "total": total,
            "tool_accuracy": f"{100*tool_ok//total}%",
            "exec_accuracy": f"{100*exec_ok//total}%",
            "avg_time": f"{avg_time:.1f}s",
        },
        "results": results,
    }
    with open("eval_results.json", "w") as f:
        json.dump(report, f, indent=2)
    print(f"\n  Results saved to eval_results.json")


if __name__ == "__main__":
    main()
