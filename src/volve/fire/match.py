"""The in-memory executor: a backtracking search that binds variables across hops.

A match assigns one node to every node variable and one edge to every edge variable. Within one
scope (the required part, each optional part, each exists sub-pattern) an edge is used at most
once, which is Cypher's rule and keeps a path from walking back over itself. `pattern.simple()`
also forbids two node variables from binding the same node.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from itertools import chain

from .expr import Condition, Variable
from .graph import Edge, Graph, Node
from .helpers import empty
from .pattern import Hop, NodeVar, Pattern, condition_variables, split_conditions
from .project import Row, project

Element = Node | Edge | None

# One way to continue a hop: (edge, the variable at its far end, that node's id)
Step = tuple[Edge, NodeVar, str]

# A condition waiting to run, with the variables it needs bound first
Pending = tuple[Condition, set[Variable]]


class Env(dict[Variable, Element]):
    """Variable bindings, plus the graph that exists-conditions search. `bind` returns a copy with more."""

    def __init__(self, graph: Graph,
                 bindings: Mapping[Variable, Element] | Iterable[tuple[Variable, Element]] = ()) -> None:
        super().__init__(bindings)
        self.graph = graph

    def bind(self, *pairs: tuple[Variable, Element]) -> Env: return Env(self.graph, [*self.items(), *pairs])


# _candidates(graph, User()) -> every User node; _candidates(graph, NodeVar()) -> every node
def _candidates(graph: Graph, variable: NodeVar) -> list[Node]:
    """The nodes a variable could bind to: those with its label, or every node."""
    return graph.nodes(getattr(variable._label, "name", None))


# _fits(x, alice, env, simple=True) -> False when another variable already holds alice
def _fits(variable: NodeVar, node: Node, env: Env, simple: bool) -> bool:
    """Whether `variable` may bind `node`: the label matches and, if simple, the node is unused."""
    wrong_label = (variable._label is not None and variable._label.name not in node.labels)
    if (wrong_label): return False
    if (not simple):  return True
    else:             return not _held_elsewhere(variable, node, env)


# _held_elsewhere(x, alice, {y: alice}) -> True
def _held_elsewhere(variable: NodeVar, node: Node, env: Env) -> bool:
    """Whether another node variable is bound to `node`, counting those bound outside an optional part."""
    return any(other is not variable
           and isinstance(other, NodeVar)
           and isinstance(bound, Node)
           and bound.id == node.id
           for other, bound in env.items())


# (A)[e1](B), (A)[e2](C), A bound -> [(e1, B, "b"), (e2, C, "c")]
def _steps(env: Env, hop: Hop) -> Iterator[Step]:
    """Edges that continue from a bound end of the hop: (edge, other variable, other node id)."""
    # `near` is bound and `far` is the next variable
    forward = (hop.source in env)  # forward when the source is already bound
    if (forward): near, far = hop.source, hop.target
    else:         near, far = hop.target, hop.source

    # Retrieve the bound node's id and the relationship type to traverse
    near_node = env[near]
    assert near_node is not None  # match_scope never extends a scope from a null variable
    node_id, rel_types = near_node.id, hop.rel._types  # a hop over A | B follows edges of either type

    # Traverse outgoing edges => target nodes
    def outgoing() -> Iterator[Step]: return (
        (edge, far, edge.target)
        for rel_type in rel_types
        for edge in env.graph.outgoing(node_id, rel_type)
    )

    # Traverse incoming edges => source nodes.
    # Exclude self-loops in undirected traversals to avoid counting them twice.
    def incoming() -> Iterator[Step]: return (
        (edge, far, edge.source)
        for rel_type in rel_types
        for edge in env.graph.incoming(node_id, rel_type)
        if edge.source != edge.target or hop.direction != "any"
    )

    # Select traversal from direction and endpoint
    match (forward, hop.direction):
        case (True, "out") | (False, "in"):  return outgoing()
        case (True, "in") | (False, "out"):  return incoming()
        case (_, "any"):                     return chain(outgoing(), incoming())
        case _:                              return iter(())


# _follow(env, r, e1, y, "b", simple) -> env + {r: e1, y: bob}, or None when y cannot be bob
def _follow(env: Env, hop: Hop, edge: Edge, far: NodeVar, far_id: str, simple: bool) -> Env | None:
    """Bind the edge, and the node at its far end unless that end is already bound."""
    if (far in env and getattr(env[far], "id", None) == far_id): return env.bind((hop.rel, edge))  # closes a cycle
    if (far in env):                                             return None                       # bound elsewhere
    node = env.graph.node(far_id)
    if _fits(far, node, env, simple): return env.bind((hop.rel, edge), (far, node))
    else:                             return None


# match_scope(x['R'](y), Env(graph), simple=False) -> {x: alice, R: e1, y: bob}, {x: bob, R: e2, y: carol}, ...
def match_scope(pattern: Pattern, env: Env, simple: bool,
                conditions: tuple[Condition, ...] | None = None) -> Iterator[Env]:
    """Every way to extend `env` so that the pattern's hops and conditions hold, lazily.

    A backtracking search: each step either follows a hop from a bound node or binds a new
    starting node. A condition runs as soon as all of its variables are bound. `conditions`
    replaces the pattern's own conditions when given.
    """
    # A variable left null by an optional part cannot be matched further
    if any(node in env and env[node] is None for node in pattern.nodes):
        return iter(())

    scope = set(pattern.variables())
    if (conditions is None): conditions = pattern.conditions
    pending = [(condition, condition_variables(condition, scope) & scope) for condition in conditions]

    # search(env, hops, pending, used) -> every extension of `env` over `hops`, skipping `used` edge ids
    def search(env: Env, hops: list[Hop], pending: list[Pending], used: frozenset[str]) -> Iterator[Env]:
        # Run every condition whose variables are all bound; stop at the first that is not True
        ready   = [condition for condition, needed in pending if needed.issubset(env)]
        waiting = [(condition, needed) for condition, needed in pending if not needed.issubset(env)]
        if any(condition.truth(env) is not True for condition in ready):
            return iter(())

        # Prefer a hop that is already anchored; one anchored at both ends prunes the most
        anchored = [hop for hop in hops if hop.source in env or hop.target in env]
        if empty(anchored):
            return start(env, hops, waiting, used)
        hop = max(anchored, key=lambda h: (h.source in env) + (h.target in env))
        return extend(env, hop, [h for h in hops if h is not hop], waiting, used)

    # extend(env, x-[R]->y, ...) with x bound -> the searches after each unused R edge out of x
    def extend(env: Env, hop: Hop, rest: list[Hop], waiting: list[Pending], used: frozenset[str]) -> Iterator[Env]:
        steps = ((edge, _follow(env, hop, edge, far, far_id, simple))
                 for edge, far, far_id in _steps(env, hop) if edge.id not in used)
        return chain.from_iterable(search(bound, rest, waiting, used | {edge.id})
                                   for edge, bound in steps if bound is not None)

    # start(env, [x-[R]->y], ...) with nothing bound -> the searches after binding x or y (the rarer one)
    def start(env: Env, hops: list[Hop], waiting: list[Pending], used: frozenset[str]) -> Iterator[Env]:
        if empty(hops): free = [node for node in pattern.nodes if node not in env]
        else:           free = [*(hop.source for hop in hops), *(hop.target for hop in hops)]
        if empty(free): return iter([env])  # everything is bound: a match

        first = min(free, key=lambda v: len(_candidates(env.graph, v)))
        fitting = (node for node in _candidates(env.graph, first) if _fits(first, node, env, simple))
        return chain.from_iterable(search(env.bind((first, node)), hops, waiting, used) for node in fitting)

    return search(env, list(pattern.hops), pending, frozenset())


# _with_optional(env, x['S'](z)) -> its matches, or [env + {S: None, z: None}] when there are none
def _with_optional(env: Env, part: Pattern, simple: bool) -> list[Env]:
    """Extend one match with every match of an optional part, or with nulls when it has none."""
    found = list(match_scope(part, env, simple))
    if empty(found): return [env.bind(*((v, None) for v in part.variables() if v not in env))]
    else:            return found


# run(graph, x['R'](y)[+y['S'](z), y['age'] > 3]) -> rows
def run(graph: Graph, pattern: Pattern) -> list[Row]:
    """Validate and match a pattern, run its optional parts, and project the results."""
    pattern.validate()

    # Conditions that mention an optional variable can only run after the optional parts
    early, late = split_conditions(pattern)
    envs = list(match_scope(pattern, Env(graph), pattern.is_simple, early))
    for part in pattern.optionals:
        envs = [extended for env in envs for extended in _with_optional(env, part, pattern.is_simple or part.is_simple)]
    envs = [env for env in envs if all(condition.truth(env) is True for condition in late)]
    return project(pattern, envs)
