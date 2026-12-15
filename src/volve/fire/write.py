"""Shovel writes: `Person << x['R'](y)` adds an R edge between every x and y that match.

Like Cypher's `MATCH ... CREATE`: the node variables are matched, every hop is created, and
shovelling the same pattern twice adds the edges twice. An undirected hop is created from left to
right. An edge variable's filter, as in `KNOWS[{'since': 2024}]`, gives the new edge its properties.
"""

from __future__ import annotations

from .expr import Bindings
from .graph import Edge, Graph, Node, freeze_properties
from .helpers import empty, is_in
from .pattern import Hop, Pattern, condition_variables


# create_edges(graph, x['KNOWS'](y)[x['name'] == 'Alice']) -> [Edge(...), ...], one per hop per match
def create_edges(graph: Graph, pattern: Pattern) -> list[Edge]:
    """Match the node variables of `pattern`, then add one edge per hop for every match.

    Edge variables cannot be tested, since their edges do not exist yet. Returns the new edges.
    """
    from .match import Env, match_scope

    # Check everything before anything is written
    pattern.require_plain("shovelled into a graph")
    if empty(pattern.hops):
        raise TypeError("shovel a pattern with at least one hop, like x['R'](y), or a dict for a node")
    rels = [hop.rel for hop in pattern.hops]
    if any(len((bad_rel := rel)._types) != 1 for rel in rels):
        raise TypeError(f"cannot create an edge of type {bad_rel._type}; name one type")
    for rel in rels: freeze_properties(rel._props)  # raises on a value an edge cannot hold

    # An edge's own filters become its properties; any other test of an edge is an error
    own_filters = [condition for rel in rels for condition in rel._filters]
    conditions = [condition for condition in pattern.conditions if not is_in(condition, own_filters)]
    if any(not empty(condition_variables((bad := condition), set(pattern.variables())) & set(rels))
           for condition in conditions):
        raise TypeError(f"{bad!r} tests an edge that does not exist yet")

    # Match everything first, so new edges cannot change what matches
    nodes_only = Pattern(nodes=pattern.nodes, conditions=tuple(conditions))
    nodes_only.validate()
    envs = list(match_scope(nodes_only, Env(graph), pattern.is_simple))
    return [_create(graph, env, hop) for env in envs for hop in pattern.hops]


# _create(graph, {x: alice, y: bob}, x-[KNOWS]->y) -> the edge alice -[KNOWS]-> bob
def _create(graph: Graph, env: Bindings, hop: Hop) -> Edge:
    """Add the edge of one hop between the nodes of one match. An "in" hop points back; "any" goes left to right."""
    source, target = env[hop.source], env[hop.target]
    assert isinstance(source, Node) and isinstance(target, Node)  # required node variables are bound
    if (hop.direction == "in"): source, target = target, source
    return graph.add_edge(source, hop.rel._types[0], target, hop.rel._props)
