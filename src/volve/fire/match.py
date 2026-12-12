"""The in-memory executor: backtracking search that binds variables across hops.

A match assigns one node to every node variable and one edge to every edge variable.
Within one scope (the required part, each optional part, each exists sub-pattern) an
edge is used at most once, which is Cypher's rule and keeps a path from walking back
over itself. ``pattern.simple()`` additionally forbids two node variables from binding
the same node.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping

from .expr import Condition, Variable
from .graph import Edge, Graph, Node
from .pattern import Hop, NodeVar, Pattern, condition_variables, split_conditions
from .project import Row, project

Element = Node | Edge | None


class Env(dict[Variable, Element]):
    """Variable bindings, plus the graph that exists-conditions search."""

    def __init__(self, graph: Graph,
                 bindings: Mapping[Variable, Element] | Iterable[tuple[Variable, Element]] = ()) -> None:
        super().__init__(bindings)
        self.graph = graph

    def bind(self, *pairs: tuple[Variable, Element]) -> Env:
        """A copy with more variables bound."""
        result = Env(self.graph, self)
        for variable, element in pairs:
            result[variable] = element
        return result


def _candidates(graph: Graph, variable: NodeVar) -> list[Node]:
    """The nodes a variable could bind to: those with its label, or every node."""
    return graph.nodes(None if variable._label is None else variable._label.name)


def _fits(variable: NodeVar, node: Node, env: Env, simple: bool) -> bool:
    """Whether variable may bind node: the label matches and, if simple, the node is unused."""
    if variable._label is not None and variable._label.name not in node.labels:
        return False
    if simple:
        # Every node bound so far counts, including those bound outside an optional part.
        return not any(isinstance(other, NodeVar) and other is not variable and isinstance(bound, Node)
                       and bound.id == node.id for other, bound in env.items())
    return True


def _steps(env: Env, hop: Hop) -> Iterator[tuple[Edge, NodeVar, str]]:
    """Edges that continue from a bound end of the hop: (edge, other variable, other node id)."""
    from_source = hop.source in env
    near, far = (hop.source, hop.target) if from_source else (hop.target, hop.source)
    direction = hop.direction
    if not from_source and direction != "any":
        direction = "in" if direction == "out" else "out"
    near_node = env[near]
    assert near_node is not None  # match_scope never extends a scope from a null variable
    node_id = near_node.id
    for type in hop.rel._types:
        if direction in ("out", "any"):
            for edge in env.graph.outgoing(node_id, type):
                yield edge, far, edge.target
        if direction in ("in", "any"):
            for edge in env.graph.incoming(node_id, type):
                if direction == "any" and edge.source == edge.target:
                    continue  # an undirected hop matches a self-loop once
                yield edge, far, edge.source


def match_scope(pattern: Pattern, env: Env, simple: bool,
                conditions: tuple[Condition, ...] | None = None) -> Iterator[Env]:
    """Every way to extend ``env`` so that the pattern's hops and conditions hold.

    A backtracking search: each step either follows a hop from a bound node or binds a
    new starting node. A condition runs as soon as all of its variables are bound.
    ``conditions`` replaces the pattern's own conditions when given.
    """
    nodes = pattern.nodes
    if any(node in env and env[node] is None for node in nodes):
        return  # a variable left null by an optional part cannot be matched further
    scope = set(pattern.variables())
    pending = [(condition, condition_variables(condition, scope) & scope)
               for condition in (pattern.conditions if conditions is None else conditions)]

    def search(env: Env, hops: tuple[Hop, ...], pending: list[tuple[Condition, set[Variable]]],
               used: frozenset[str]) -> Iterator[Env]:
        """Extend env over the remaining hops, skipping edges already used in this scope."""
        waiting = []
        for condition, needed in pending:
            if not all(variable in env for variable in needed):
                waiting.append((condition, needed))
            elif condition.truth(env) is not True:
                return

        # Prefer a hop that is already anchored; one anchored at both ends prunes the most.
        anchored = [i for i, h in enumerate(hops) if h.source in env or h.target in env]
        if anchored:
            index = max(anchored, key=lambda i: (hops[i].source in env) + (hops[i].target in env))
            hop = hops[index]
            rest = hops[:index] + hops[index + 1:]
            for edge, far, far_id in _steps(env, hop):
                if edge.id in used:
                    continue
                if far in env:
                    if getattr(env[far], "id", None) != far_id:
                        continue
                    bound = env.bind((hop.rel, edge))
                else:
                    node = env.graph.node(far_id)
                    if not _fits(far, node, env, simple):
                        continue
                    bound = env.bind((hop.rel, edge), (far, node))
                yield from search(bound, rest, waiting, used | {edge.id})
            return

        # Otherwise bind a new starting node, from the smallest candidate set.
        free = [h.source for h in hops] + [h.target for h in hops] if hops else [n for n in nodes if n not in env]
        if not free:
            yield env
            return
        start = min(free, key=lambda v: len(_candidates(env.graph, v)))
        for node in _candidates(env.graph, start):
            if _fits(start, node, env, simple):
                yield from search(env.bind((start, node)), hops, waiting, used)

    yield from search(env, pattern.hops, pending, frozenset())


def run(graph: Graph, pattern: Pattern) -> list[Row]:
    """Validate and match a pattern, run its optional parts, and project the results."""
    pattern.validate()
    # Conditions that mention an optional variable can only run after the optional parts.
    early, late = split_conditions(pattern)
    envs = list(match_scope(pattern, Env(graph), pattern.is_simple, early))
    for part in pattern.optionals:
        extended: list[Env] = []
        for env in envs:
            found = list(match_scope(part, env, pattern.is_simple or part.is_simple))
            extended.extend(found or [env.bind(*((v, None) for v in part.variables() if v not in env))])
        envs = extended
    envs = [env for env in envs if all(condition.truth(env) is True for condition in late)]
    return project(pattern, envs)
