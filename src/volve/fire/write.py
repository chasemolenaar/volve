"""Shovel writes: ``Person << x['R'](y)`` adds an R edge between every x and y that match.

Like Cypher's ``MATCH ... CREATE``: the node variables are matched, every hop is created,
and shovelling the same pattern twice adds the edges twice. An undirected hop is created
from left to right. An edge variable's filter, as in ``KNOWS[{'since': 2024}]``, gives the
new edge its properties.
"""

from __future__ import annotations

from .graph import Edge, Graph, Node, freeze_properties
from .pattern import Pattern, condition_variables


def create_edges(graph: Graph, pattern: Pattern) -> list[Edge]:
    """Match the node variables of pattern, then add one edge per hop for every match.

    Edge variables cannot be tested, since their edges do not exist yet. Returns the new edges.
    """
    pattern.require_plain("shovelled into a graph")
    if not pattern.hops:
        raise TypeError("shovel a pattern with at least one hop, like x['R'](y), or a dict for a node")
    rels = [hop.rel for hop in pattern.hops]
    for rel in rels:
        if len(rel._types) != 1:
            raise TypeError(f"cannot create an edge of type {rel._type}; name one type")
        freeze_properties(rel._props)  # check values before anything is written
    rel_filters = {id(c) for rel in rels for c in rel._filters}
    conditions = []
    for condition in pattern.conditions:
        if id(condition) in rel_filters:
            continue
        if condition_variables(condition, set(pattern.variables())) & set(rels):
            raise TypeError(f"{condition!r} tests an edge that does not exist yet")
        conditions.append(condition)

    from .match import Env, match_scope
    nodes_only = Pattern(nodes=pattern.nodes, conditions=tuple(conditions))
    nodes_only.validate()
    envs = list(match_scope(nodes_only, Env(graph), pattern.is_simple))
    created: list[Edge] = []
    for env in envs:  # match everything first, so new edges cannot change what matches
        for hop in pattern.hops:
            source, target = env[hop.source], env[hop.target]
            assert isinstance(source, Node) and isinstance(target, Node)  # required node variables
            if hop.direction == "in":
                source, target = target, source
            created.append(graph.add_edge(source, hop.rel._types[0], target, hop.rel._props))
    return created
