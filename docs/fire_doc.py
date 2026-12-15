# FIRE DOCUMENTATION
# This describes all the facilities particular to graph queries
# The Cypher beside each pattern shows what it means
# Runnable code is in examples/friends.py

GRAPHS
# FIRE queries a labelled property graph: a directed multigraph with properties
# Node: a string id, a set of labels and properties
# Edge: a string id, one type, a source, a target, and properties
# Parallel edges and self-loops are allowed
from volve import Graph, Nom, collect, count
_ = Nom()

g = Graph()
g.add_node("alice", "User", {"name": "Alice", "age": 34})
g.add_node("bob", "User", {"name": "Bob", "age": 27})
g.add_node("carol", "User", {"name": "Carol", "age": 41})
g.add_edge("alice", "FRIENDS_WITH", "bob")
g.add_edge("bob", "FRIENDS_WITH", "carol")
User = g.label("User")

PROPERTIES
# Property values are single scalars:
# bool, int, float, Decimal, str, date, datetime (without a timezone)
# None means absent
# Lists, maps, NaN, infinity, NaT, unpaired surrogates and timezone-aware datetimes
# are refused (aware datetimes as query constants too)
# Subclasses (str and int enums, NumPy scalars, pandas Timestamps) become their base type
# Nodes and edges are immutable
# TODO: update and delete

PATTERNS
# A pattern is a query written ahead of running it
# It is immutable and lazy: nothing happens until it is run
query = (user := User())['FRIENDS_WITH':](friend := User())['FRIENDS_WITH':](foaf := User())[
    user['name'] == 'Alice',
    {'friend': friend['name'], 'foaf': foaf['name']},
]
query()
>>> [{'friend': 'Bob', 'foaf': 'Carol'}]
query()  <=>  list(query)  <=>  query.run(g)

  //////////////
 //// HOPS ////
//////////////
# Hops are written as indices and calls on variables

VARIABLES
# Calling a label creates a variable
u = User()                  <=>  (u:User)
User[{'name': 'Alice'}]     <=>  (:User {name: 'Alice'})
# A variable is a Python object: every use of the same object is the same variable
# A walrus on the bare label would bind one object to every name:
(user := User) is (friend := User)
>>> True
# So that 'friend != user' could not mean anything, hence User()

ARROWS
x['R':](y)       <=>  (x)-[:R]->(y)
x[:'R'](y)       <=>  (x)<-[:R]-(y)
x['R'](y)        <=>  (x)-[:R]-(y)
x['R':]()        <=>  (x)-[:R]->()
x['R':](User)    <=>  (x)-[:R]->(:User)    # anonymous

EDGE VARIABLES
# Use Rel to bind the edge itself and read its properties
from volve import Rel
r = Rel('ORDERS')
x[r:](y)         <=>  (x)-[r:ORDERS]->(y)
r['quantity']    <=>  r.quantity
# An edge variable can appear in only one hop
# So a pattern cannot be reused inside itself, as in p[+p]: build it again

EDGE TYPES
# An edge type can be an object, like a label
from volve import RelType
KNOWS, FRIENDS, WIN = RelType('KNOWS'), RelType('FRIENDS'), RelType('WIN')
x[KNOWS:](y)                 <=>  (x)-[:KNOWS]->(y)
r = KNOWS()                  # a fresh edge variable, like Rel('KNOWS')
x[KNOWS[{'since': 2024}]](y) <=>  (x)-[:KNOWS {since: 2024}]-(y)
x[KNOWS | FRIENDS](y)        <=>  (x)-[:KNOWS|FRIENDS]-(y)
x[[KNOWS, FRIENDS]](y)       <=>  (x)-[:KNOWS]-(y), (x)-[:FRIENDS]-(y)    # both edges
x[~WIN](y)                   <=>  WHERE NOT (x)-[:WIN]-(y)    # y stays unbound
# A chain cannot continue after a negated hop: join another pattern with &

JOINS
p & q            <=>  comma-separated paths in one MATCH

PLY
# >> joins a stem (a node and an edge) to what follows, which must start with a node
x['R':] >> y['S':] >> z      ===  x['R':](y)['S':](z)
my_friends = (u := User())['FRIENDS_WITH':]
friends_of_friends = (f := User())['FRIENDS_WITH':](ff := User())
my_friends >> friends_of_friends
stem >>= y['S':](z)          ===  stem = stem >> y['S':](z)

SHOVEL
# << writes into the graph a label is bound to, and returns the label
User <<= {'name': 'Dan', 'age': 22}          # a node, with a generated id
User <<= (User[{'name': 'Dan'}])['FRIENDS_WITH':](User[{'name': 'Alice'}])
# Like MATCH ... CREATE: the nodes are matched, every hop is created
# Shovelling the same pattern twice creates the edges twice
# An undirected hop is created left to right; an edge filter gives the new edge its properties
User <<= (User[{'name': 'Dan'}])[[FRIENDS, KNOWS[{'since': 2024}]]](User[{'name': 'Bob'}])

BINDING
# A variable binds one node (or edge) and keeps that binding across hops
# This is what closes a cycle, so the following finds triangles:
x['R':](y)['R':](z)['R':](x)

SEARCH
# Depth-first with backtracking
# It extends from bound variables where it can
# Otherwise it starts from the smallest label index
# Each condition applies as soon as its variables are bound

UNIQUENESS
# Cypher's rule: within one scope an edge is used at most once
# So a path cannot walk straight back
# Nodes may be revisited through other edges
p.simple()       # additionally makes distinct node variables bind distinct nodes

SCOPES
# The required pattern, each optional part, and each exists sub-pattern
# Uniqueness does not cross scopes, as it does not cross MATCH clauses in Cypher
# Without variable-length paths every query is finite, so cycles cannot cause loops

  ////////////////////
 //// CONDITIONS ////
////////////////////
FILTERS
# Conditions go in the brackets after a pattern
# Several conditions separated by commas must all hold
p[user['name'] == 'Alice']       <=>  WHERE user.name = 'Alice'
# Conditions are Logex subclasses, so & | ~ combine them
(user['age'] > 30) & (user['name'] != 'Bob')

PODS
# Pods apply to a value with == or !=
user['age'] == (_ > 30) & (_ < 40)
# Sets are membership, as are lists inside a dict filter
user['name'] == {'Alice', 'Bob'}
User[{'name': ['Alice', 'Bob']}]
# A custom Pod(lambda ...) works too

AGEX
# An Agex matches a fixed-width row of expressions, position by position
from volve import Agex, matches, o
matches(Agex([o, 'Bob', _ > 30]), a['name'], b['name'], c['age'])
# TODO: '...' is not supported here

NEGATION & EXISTENCE
~p               <=>  NOT (...)
p.exists()       <=>  EXISTS { ... }
# Variables that appear only inside ~p are existential

UNKNOWNS (TERNARY LOGIC)
# Truth is three-valued (true, false, unknown), as in Cypher
# Reading a missing property gives null, and comparing null gives unknown
~unknown           ===  unknown
unknown | True     ===  True
unknown & False    ===  False
# A match is kept only if every condition is true
x['k'] == None     # absent
x['k'] != None     # present
x['k'] == o        # also present
# Values of different kinds are never equal and cannot be ordered
True, 1, '1'       # three different values
# Numbers compare exactly
Decimal('0.1') != 0.1
>>> True

LOUD FAILURES
# Python would silently misread these, so they raise instead
and, or, not          # write & | ~
1 < x['a'] < 5        # write (x['a'] > 1) & (x['a'] < 5)
{*x['name']}          # write collect(x['name'])
len(x)                # write count(x)
User == User          # create variables with User()

  /////////////////
 //// RESULTS ////
/////////////////
SELECTION
# With no selection each result is a Match
# match[variable] is a Node, an Edge or None
p[{'n': x['name']}]            <=>  RETURN x.name AS n
p[x['name'], y['name']]        <=>  RETURN x.name, y.name
# A dict gives dict rows, positional selection gives tuple rows (they cannot be mixed)

DISTINCT
x['name'](_)     <=>  DISTINCT
p.distinct()     <=>  DISTINCT

AGGREGATES
from volve import avg, greatest, least, total
count(x)             <=>  count(x)
collect(x['name'])   <=>  collect(x.name)
total(x['age'])      <=>  sum(x.age)
least(x['age'])      <=>  min(x.age)
greatest(x['age'])   <=>  max(x.age)
avg(x['age'])        <=>  avg(x.age)
# total, least and greatest avoid shadowing Python's sum, min and max
# (a trailing underscore is already reserved for named noms)
# Grouping is implicit, as in Cypher: the other columns form the groups
(a := User())['FRIENDS_WITH':](b := User())[{'name': a['name'], 'n': count(b)}]()
>>> [{'name': 'Alice', 'n': 1}, {'name': 'Bob', 'n': 1}]

ORDERING
+x['age']        <=>  ORDER BY x.age ASC
-count(x)        <=>  ORDER BY count(x) DESC
# With DISTINCT or aggregation, order only by selected expressions (or by an aggregate)
# Order is deterministic: matches are first sorted by element id, in order of the
# variables, and ORDER BY is a stable sort after that
# Nulls sort last ascending and first descending

LIMITS
p[:5]            <=>  LIMIT 5
p[5:10]          <=>  SKIP 5 LIMIT 5

  //////////////////
 //// OPTIONAL ////
//////////////////
# +part is a left outer join, matching Cypher's OPTIONAL MATCH
p[+q]            <=>  p.optional(q)
# The + may sit on the opening node alone; it still covers the whole part
(+x)['R'](y)     <=>  +x['R'](y)
c = User[{'name': 'Carol'}]
c[+c['FRIENDS_WITH':](f := User()), {'name': c['name'], 'friends': count(f)}]()
>>> [{'name': 'Carol', 'friends': 0}]

#(1) The required pattern and its conditions are matched
#(2) Each optional part is tried for each match, in the order written
#    All its matches are kept; if it has none, the match is kept once
#    with the part's new variables null
#(3) A condition INSIDE the part decides which optional matches count
+x['R':](y)[y['k'] > 1]
#    A condition on the OUTER query that mentions an optional variable
#    filters the joined rows, which can remove the nulls
#(4) A part that continues from a variable an earlier part left null matches nothing

# TODO: an optional part nested inside another
# TODO: a projection inside a part
# TODO: ~p or exists referring to a variable from an optional part
#! One difference from Cypher: a query that BEGINS with OPTIONAL MATCH returns a row
#! of nulls when nothing matches. FIRE needs one required node, so it returns no rows

  //////////////////////////
 //// SYNTAX QUESTIONS ////
//////////////////////////
# The questions ideas.py raises about graph queries (line numbers refer to ideas.py)
# Each has a test in test/test_fire_syntax_questions.py unless another file is named

RESOLVED
# (user:=User) for variables  ->  (user:=User())
#     a walrus binds the same object to every name
# _['x'] := user['x'] names a column  ->  a dict: {'x': user['x']}
#     := on a subscript is a SyntaxError
# {*friend['name']}  ->  collect(friend['name'])
#     unpacking happens before the query runs
# len(friend)  ->  count(friend)
#     len must return a number at once
# sum(...)  ->  total(...)
#     the builtin iterates at once
# x(_) or .uniq()  ->  x(_) is DISTINCT
#     the sketches' own spelling
# GROUP BY (lines 489-493)  ->  implicit, as in Cypher
# Arrows (lines 4749-4753)  ->  ['R':] out, [:'R'] in, ['R'] either
#     lines 4767-4769 contradict the legend (test_fire_matching.py)
# [:'R':] for either way  ->  means incoming
#     Python builds the same slice as [:'R']
# "How do we represent OPTIONAL?" (line 5136)  ->  +pattern
#     + marks the nullable side in the SQL sketches
# Trailing () as the OPTIONAL marker  ->  rejected
#     Label() means "new variable"
# +x for ascending order as well  ->  both kept
#     one applies to patterns, one to values
# ~(a)['R']()['R'](b)  ->  not exists, works as written
# x != (a & b) (lines 5013-5031)  ->  write (x != a) & (x != b)
#     & on variables raises
# r:= on a relationship  ->  Rel('R'), needed for edge properties
# Spellings of IN (lines 4387-4421)  ->  x == {a, b}
#     'in' cannot be overloaded this way
# match[where][*select]  ->  works
#     select holds dicts or expressions (test_fire_ideas.py)
# p.born > 1990 for "born before 1990" (line 5046)  ->  p['born'] < 1990
#     follows the Cypher (test_fire_ideas.py)

UNRESOLVED (THESE RAISE)
#? Variable-length and shortest paths: [...], [*_], shortestPath (lines 4822-4836)
#? Attribute access: u.name, _.name (lines 4950-4998)
#? _['name'] meaning "the current row" in a projection (line 4721)
#? type(r) on an edge variable (lines 4725-4730); negated hops are x[~R](y)
#? One label unpacked into several variables (lines 4776, 4812)
#? Filtering on an aggregate, WITH ... WHERE (lines 4839-4847)
#? Update and delete; Person('john') |= ... (lines 5033-5041). Creating is <<

# Also untouched: the relational (WATER) join notations (--, -+, >>, |-), |=
# assignment and type coercion such as Orders |= int(...), and union of patterns
