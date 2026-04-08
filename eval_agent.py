# planner.py  –  BFS forward planner (from Assignment 1, unchanged)

from __future__ import annotations
from collections import deque
from domain import Action


def apply_action(state, action):
    """Apply STRIPS add/delete effects, return new state."""
    return frozenset((set(state) - set(action.delete)) | set(action.add))


def forward_search_bfs(initial_state, goal, actions, max_expansions=50_000):
    """
    Breadth-first forward search.
    Returns (plan, states_explored).  plan is None if no solution found.
    """
    queue   = deque([initial_state])
    visited = {initial_state}
    parent  = {}                    # state -> (prev_state, action)
    explored = 0

    while queue:
        state = queue.popleft()
        explored += 1

        # Goal check
        if goal.issubset(state):
            # Reconstruct plan
            plan = []
            cur = state
            while cur != initial_state:
                prev, act = parent[cur]
                plan.append(act)
                cur = prev
            plan.reverse()
            return plan, explored

        if explored >= max_expansions:
            break

        # Try every action
        for act in actions:
            if not act.pre.issubset(state):
                continue
            nxt = apply_action(state, act)
            if nxt in visited:
                continue
            visited.add(nxt)
            parent[nxt] = (state, act)
            queue.append(nxt)

    return None, explored
