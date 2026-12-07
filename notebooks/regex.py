#%%
from example_package_chasemolenaar import example
example.add_one(2)

#%%
from volve import example
example.is_even(6)

#%%

x = [1,2,3,4]

s = {*x}
for i in s:
    print(i)

#%%

parent = {
    ("Mark", "Chase"): True,
    ("Mark", "Jake"): True,
    ("Mark", "Ryanne"): True,
    ("Tracy", "Chase"): True,
    ("Tracy", "Jake"): True,
    ("Tracy", "Ryanne"): True,
    ("Gayle", "Mark"): True,
    ("Harold", "Mark"): True,
    ("Bob", "Tracy"): True,
    ("Pat", "Tracy"): True,
}

female = {
    ("Ryanne"): True,
    ("Tracy"): True,
    ("Gayle"): True,
    ("Pat"): True,
}

parent[("Mark", "Chase")] & parent[("Tracy", "Jake")] & female[("Tracy")]

#%%
def grandma(X, Z, Y):
    return parent[(X, Y)] & parent[(Y, Z)] & female[(X)]
    # top = parent[(X, Y)]
    # bottom = parent[(Y, Z)]
    # gender = female[(X)]
    # print(top, bottom, gender)

grandma("Gayle", "Chase", "Mark")

#%%

from __future__ import annotations
from dataclasses import dataclass
from typing import \
    Any, Dict, FrozenSet, Iterable, Iterator, List, \
    Mapping, Optional, Sequence, Tuple, Union, Set

# TODO: rename to Witness
# VAR class for witness variables, frozen (cannot be modified)
@dataclass(frozen=True)
class Var:
    name: str
    def __repr__(self) -> str:  # Regurgitates name when called
        return self.name
    
# Witness Object
o = Var("o")

def is_var(x: Any) -> bool:
    return isinstance(x, Var)

# ----------------------------
# Truth state (set of solutions / bindings)
# ----------------------------

# For the witnesses
Binding = FrozenSet[Tuple[Var, Any]]  # immutable representation of {Var: value}

class Truth:
    """
    Holds zero or more solutions (variable bindings). Behaves like a truth value:
    - True iff there is at least one solution.
    - '&' is conjunction via join/unification of bindings.
    """
    __slots__ = ("_solutions",)

    # Initialization of Truth stores all the solutions at once!
    def __init__(self, solutions: Iterable[Binding]):
        self._solutions: FrozenSet[Binding] = frozenset(solutions)

    # Bool coercion returns True is there are ANY solutions (1+)
    def __bool__(self) -> bool:
        return bool(self._solutions)

    # Prints True if there are 1+ solutions, False otherwise
    def __repr__(self) -> str:
        # So it *prints* like True/False in the REPL
        return "True" if bool(self) else "False"

    # Converts _solutions => solutions
    # frozenset({frozenset({(key, value)})}) ==> [{key: value}]
    def solutions(self) -> List[Dict[str, Any]]:  # [{"": ?}]
        """Optional: inspect solutions as normal dicts (by var name)."""
        out: List[Dict[str, Any]] = []
        for b in self._solutions:
            out.append({v.name: val for (v, val) in b})
        return out

    # Truth & Truth => Truth
    def __and__(self: "Truth", other: "Truth") -> "Truth":
        # Natural join on compatible bindings
        if not self._solutions or not other._solutions:
            return Truth([])

        joined: List[Binding] = []
        for a in self._solutions:
            da = dict(a)                # Converted from frozenset => dict
            for b in other._solutions:
                db = dict(b)            # Converted from frozenset => dict

                # Check compatibility
                ok = True
                for v, val in db.items():
                    if v in da and da[v] != val:   # If they share the same key, but not the same value at that key, abort
                        ok = False
                        break
                if not ok:
                    continue

                # Only proceed if all shared keys have the same values
                # Merge
                merged = dict(da)   # ??? Seems unnecessary since da is already a dict?
                merged.update(db)
                joined.append(frozenset(merged.items()))

        return Truth(joined)


# Convenient constants
TRUE = Truth([frozenset()])  # one empty binding
FALSE = Truth([])            # no bindings


# ----------------------------
# Predicate
# ----------------------------

class Predicate:
    """
    A predicate is callable. It can be built from a dict like {("Mark","Chase"): True, ...}.
    Calling it:
      - with all ground args -> returns Truth(True/False)
      - with Vars (like o) -> returns Truth containing bindings for those Vars
    """
    
    def __init__(self, name: str, facts: Mapping[Any, bool], arity: int):
        self.name = name
        self.arity = arity
        # Normalize facts into a set of tuples of length arity
        self._facts: FrozenSet[Tuple[Any, ...]] = frozenset(self._normalize_facts(facts))

    # {.: T|F} -> [(.*)]
    def _normalize_facts(self, facts: Mapping[Any, bool]) -> Iterator[Tuple[Any, ...]]:
        for k, v in facts.items():
            if not v:
                continue

            # Allow arity-1 facts written as {"Ryanne": True} or {("Ryanne",): True}
            if self.arity == 1 and not isinstance(k, tuple):
                tup = (k,)
            else:
                if not isinstance(k, tuple):
                    raise TypeError(f"{self.name}/{self.arity}: fact key must be a tuple (got {type(k)}: {k!r})")
                tup = k

            if len(tup) != self.arity:
                raise ValueError(f"{self.name}/{self.arity}: fact {tup!r} has wrong arity")
            yield tup

    def __call__(self, *args: Any) -> Truth:
        if len(args) != self.arity:
            raise TypeError(f"{self.name}/{self.arity}: expected {self.arity} args, got {len(args)}")

        # Fast path: all ground arguments => simple membership test
        if not any(is_var(a) for a in args):
            return TRUE if tuple(args) in self._facts else FALSE

        # Var path: scan facts and unify, producing bindings
        sols: List[Binding] = []
        for fact in self._facts:
            bindings: Dict[Var, Any] = {}
            ok = True
            for term, value in zip(args, fact):
                if is_var(term):
                    v: Var = term
                    if v in bindings and bindings[v] != value:
                        ok = False
                        break
                    bindings[v] = value
                else:
                    if term != value:
                        ok = False
                        break
            if ok:
                sols.append(frozenset(bindings.items()))
        return Truth(sols)

    def __repr__(self) -> str:
        return f"Predicate({self.name}/{self.arity})"


# ----------------------------
# Your data
# ----------------------------

parent_data = {
    ("Mark", "Chase"): True,
    ("Mark", "Jake"): True,
    ("Mark", "Ryanne"): True,
    ("Tracy", "Chase"): True,
    ("Tracy", "Jake"): True,
    ("Tracy", "Ryanne"): True,
    ("Gayle", "Mark"): True,
    ("Harold", "Mark"): True,
    ("Bob", "Tracy"): True,
    ("Pat", "Tracy"): True,
}

female_data = {
    "Ryanne": True,
    "Tracy": True,
    "Gayle": True,
    "Pat": True,
}

parent = Predicate("parent", parent_data, arity=2)
female = Predicate("female", female_data, arity=1)


# ----------------------------
# Your rule
# ----------------------------

def grandma(X, Z, Y=o):
    return parent(X, Y) & parent(Y, Z) & female(X)


# ----------------------------
# Tests
# ----------------------------

print(grandma("Gayle", "Chase"))          # True  (because o can be Mark)
print(grandma("Harold", "Chase"))         # False (Harold isn't female)
print(grandma("Pat", "Chase"))            # True  (Pat -> Tracy -> Chase)

# If you want to see WHICH witness values satisfied it:
t = grandma("Gayle", "Chase")
print(t.solutions())  # [{'o': 'Mark'}]

#%%
# r"/email: /username/@/domain//" 

import re
from typing import Any

def find(regex: str, text: str) -> re.Match | None:
    pattern = _unslash_regex(regex)
    return re.findall(pattern, text)

def search(regex: str, text: str) -> re.Match | None:
    pattern = _unslash_regex(regex)
    return re.search(pattern, text)

def _unslash_regex(regex: str) -> str:
    if not isinstance(regex, str):
        raise TypeError("Regex must be a string or Volve object")
    
    if len(regex) < 2 or not regex.startswith("/") or not regex.endswith("/"):
        raise ValueError("Slash regex must begin and end with '/'")
    
    body = regex[1:-1]  # Shed outer slashes /.../
    out = []            # Building output char by char
    i = 0               # ith char

    while i < len(body):
        char = body[i]

        # Escaped Slash \/
        if char == "\\" and body[i+1] == "/":
            out.append("/")
            i += 2
            continue

        # Interpolation (grab expression, skip ahead)
        if char == "/":
            # Extract expression after "/"
            expr, i = _read_interpolation(body, i + 1)
            out.append(_eval_interpolation(expr))
            continue

        out.append(char)
        i += 1

    return "".join(out)

def _read_interpolation(body: str, start: int) -> tuple[str, int]:
    # Parenthesized Interpolation: /(a / b)/
    ...
    # Normal Interpolation: /a + b/
    for i in range(start, len(body)):
        # Iterate until end of expression (ends with /)
        if body[i] == "/":
            expr = body[start:i].strip()
            return expr, i + 1

    raise SyntaxError("Unclosed inerpolation, missing ending '/'")

def _eval_interpolation(expr: str) -> str:
    if expr == "":
        return ""
    
    # Membership syntax: /*xs/ (chooses any one in list)
    if expr[0] == "*":
        values = eval(expr[1:].strip())
        return "(?:" + "|".join(re.escape(str(v)) for v in values) + ")"
    
    # Splice syntax: /*xs/
    ...
    
    # Exclusion syntax: /~s/
    if expr[0] == "~":
        values = eval(expr[1:].strip())
        return "(?!" + re.escape(str(value)) + ")"

    # Normal safe interpolation
    value = eval(expr)
    return re.escape(str(value)) 

text = "Product ID: ABC-1234"
match = search(r"/ID: ([A-Z]+)-(\d+)/", text)

types = ["Product", "Sale", "Vendor"]
match = find(r"//*types/ ID: ([A-Z]+)-(\d+)/", text)

match

#%%

### INCORPORATE LISTS ###

#? Return volve object later
def find(regex: str, text):
    out = _unslash_regex(regex)
    print(out)
    # Do for each list item
    if isinstance(out, list):
        return [re.findall(o, t) for o, t in zip(out, text)]
    elif isinstance(out, str):
        return re.findall(out, text)

def search(regex: str, text):
    out = _unslash_regex(regex)
    if isinstance(out, list):
        return [re.search(o, t) for o, t in zip(out, text)]
    elif isinstance(out, str):
        return re.search(out, text)

def _is_regex(s: str) -> bool:
    return (len(s) > 1 and s.startswith("/") and s.endswith("/"))

def _escape(s) -> bool:
    '''Converts enclosed strings into regex-safe strings'''
    # If regex, no need to escape, but do shed outer slashes /.../
    if _is_regex(s):
        return str(s)[1:-1]       # coerce to string, shed outer slashes /.../
    else:
        return re.escape(str(s))  # escape regex characters \+ \* \. ...
    
def _unslash_regex(regex: str) -> str | list[str]:
    #? Must change to include lists of strings
    if not isinstance(regex, str):
        raise TypeError("Regex must be a string or Volve object")
    
    if not _is_regex(regex):
        raise ValueError("Regex must begin and end with '/'")
    
    body = regex[1:-1]  # Shed outer slashes /.../
    out = [""]          # Building output char by char
    i = 0               # ith char

    while i < len(body):
        char = body[i]

        # Escaped Slash \/
        if char == "\\" and body[i+1] == "/":
            # Append "/" to each pattern
            out = [o + "/" for o in out]
            i += 2
            continue

        # Interpolation (grab expression, skip ahead)
        if char == "/":
            # Extract expression between /.../
            expr, i = _interpolate(body, i + 1)
            value = _eval(expr)
            print(value)
            if _is_regex("/" + value + "/"):
                return _unslash_regex("/" + value + "/")

            # Array regex: /*types/
            if isinstance(value, list):
                # Append value to each corresponding pattern
                # (ex: "abc" + ["0", "1", "2"] => ["abc0","abc1","abc2"]
                out = [o + v for o, v in zip(out * len(value), value)]
            else:
                # If not list, append just to patterns, to 1-item list
                # (ex: "abc" + "0" => ["abc0"])
                out = [o + value for o in out]

            continue

        # Append next char to each pattern
        out = [o + char for o in out]
        i += 1

    # Return patterns list if multiple, else return single string
    return out if len(out) > 1 else out[0]

#? This is written strangely, since it uses the entire body...?
def _interpolate(body: str, start: int) -> tuple[str, int]:
    '''Extracts text between /.../, returns '''
    # Parenthesized Interpolation: /(a / b)/
    ...
    # Normal Interpolation: /a + b/
    for i in range(start, len(body)):
        # Iterate until end of expression (ends with /)
        if body[i] == "/":
            expr = body[start:i].strip()
            return expr, i + 1

    raise SyntaxError("Unclosed inerpolation, missing ending '/'")

def _eval(expr: str) -> str:
    if expr == "":
        return ""
    
    print(expr)
    if _is_regex(expr):
        return _eval(expr[1:-1])
    
    # Array regex syntax: /*types/
    if expr[0] == "*":
        values = eval(expr[1:].strip())  # eval(types)
        return [_escape(v) for v in values]
    
    # Membership syntax: /=list/ (chooses any one in list)
    if expr[0] == "=":
        values = eval(expr[1:].strip())   # eval(list)
        print("(?:" + "|".join(_escape(v) for v in values) + ")")
        return "(?:" + "|".join(_escape(v) for v in values) + ")"
    
    # Splice syntax: /*xs/
    ...
    
    # Exclusion syntax: /~s/ (Can easily be done with "/(?!/s/)/")
    # if expr[0] == "~":
    #     v = eval(expr[1:].strip())
    #     return "(?!" + _escape(v) + ")"

    # Normal safe interpolation: /s/
    v = eval(expr)
    return _escape(v)


# types = ["Product", "Sale", "Vendor"]
# match = find(r"//=types/ ID: ([A-Z]+)-(\d+)/", text)

# Deconstruct the alphanumeric part
AN = 'a-z0-9'
username = r'/[/AN/\_\+\-\.]+/'
domain = r'/[/AN/\-]+\.[a-z]+/'
email = r'//username/@/domain//'

find(email, "chasemolenaar@gmail.com")


#%%

### RECURSION!!! ###

#? Return volve object later
def find(regex: str, text):
    out = _unslash_regex(regex)
    print(out)
    # Do for each list item
    if isinstance(out, list):
        return [re.findall(o, t) for o, t in zip(out, text)]
    elif isinstance(out, str):
        return re.findall(out, text)

def search(regex: str, text):
    out = _unslash_regex(regex)
    if isinstance(out, list):
        return [re.search(o, t) for o, t in zip(out, text)]
    elif isinstance(out, str):
        return re.search(out, text)

def _is_regex(s: str) -> bool:
    return (len(s) > 1 and s.startswith("/") and s.endswith("/"))

def _escape(s) -> bool:
    '''Converts enclosed strings into regex-safe strings'''
    # If regex, no need to escape, but do shed outer slashes /.../
    if _is_regex(s):
        return str(s)[1:-1]       # coerce to string, shed outer slashes /.../
    else:
        return re.escape(str(s))  # escape regex characters \+ \* \. ...
    
def _unslash_regex(regex: str) -> str | list[str]:
    #? Must change to include lists of strings
    if not isinstance(regex, str):
        raise TypeError("Regex must be a string or Volve object")
    
    if not _is_regex(regex):
        raise ValueError("Regex must begin and end with '/'")
    
    body = regex[1:-1]  # Shed outer slashes /.../
    out = [""]          # Building output char by char
    i = 0               # ith char

    while i < len(body):
        print(out)
        char = body[i]

        # Escaped Slash \/
        if char == "\\" and body[i+1] == "/":
            # Append "/" to each pattern
            out = [o + "/" for o in out]
            i += 2  # Skip 2 chars "\/" forward
            continue

        # Interpolation (grab expression, skip ahead)
        if char == "/":
            # Extract expression between /.../
            expr, i = _interpolate(body, i)
            print(expr)
            expr = _unslash_regex(expr)
            value = _eval(expr)

            # Array regex: /*types/
            if isinstance(value, list):
                # Append value to each corresponding pattern
                # (ex: "abc" + ["0", "1", "2"] => ["abc0","abc1","abc2"]
                out = [o + v for o, v in zip(out * len(value), value)]
            else:
                # If not list, append just to patterns, to 1-item list
                # (ex: "abc" + "0" => ["abc0"])
                out = [o + value for o in out]

            continue

        # Append next char to each pattern
        out = [o + char for o in out]
        i += 1

    # Return patterns list if multiple, else return single string
    return out if len(out) > 1 else out[0]

#? This is written strangely, since it uses the entire body...?
def _interpolate(body: str, start: int) -> tuple[str, int]:
    '''Extracts text between /.../, returns '''
    # Parenthesized Interpolation: /(a / b)/
    ...
    # Normal Interpolation: /a + b/
    for i in range(start + 1, len(body)):  # start + 1 to skip opening '/'
        # Iterate until end of expression (ends with /)
        if body[i] == "/":
            expr = body[start:i+1].strip()
            return expr, i   # return "/a + b/", index of last '/'

    raise SyntaxError("Unclosed inerpolation, missing ending '/'")

def _eval(expr: str) -> str:
    if expr == "":
        return ""
    
    print(expr)
    if _is_regex(expr):
        return _eval(expr[1:-1])
    
    # Array regex syntax: /*types/
    if expr[0] == "*":
        values = eval(expr[1:].strip())  # eval(types)
        return [_escape(v) for v in values]
    
    # Membership syntax: /=list/ (chooses any one in list)
    if expr[0] == "=":
        values = eval(expr[1:].strip())   # eval(list)
        print("(?:" + "|".join(_escape(v) for v in values) + ")")
        return "(?:" + "|".join(_escape(v) for v in values) + ")"
    
    # Splice syntax: /*xs/
    ...
    
    # Exclusion syntax: /~s/ (Can easily be done with "/(?!/s/)/")
    # if expr[0] == "~":
    #     v = eval(expr[1:].strip())
    #     return "(?!" + _escape(v) + ")"

    # Normal safe interpolation: /s/
    v = eval(expr)
    return _escape(v)


# types = ["Product", "Sale", "Vendor"]
# match = find(r"//=types/ ID: ([A-Z]+)-(\d+)/", text)

# Deconstruct the alphanumeric part
AN = 'a-z0-9'
username = r'/[/AN/\_\+\-\.]+/'
domain = r'/[/AN/\-]+\.[a-z]+/'
email = r'//username/@/domain//'

find(email, "chase.molenaar@gmail.com")

#%%

# Capture username and reuse it later...
email = r'/email: /(username)/@\//domain/, name: /" ".join(username.split("."))//'
email = r'/email: /username/@/domain/ is valid/'

#? TODO deal with normal strings starting or ending with '/'
def _slash_split(regex: str):
    # Strip outer slashes, split by inner slashes (keeps escaped "\/")
    #: "/ABC: /DEF/ GHI\//"" => ["ABC: ", "DEF", " GHI\/"]
    slits = re.split(r"(?<!\\)/", regex)
    # Must have odd number of slits (thus even number of slashes)
    if len(slits) % 2 == 0:
        raise SyntaxError("Unclosed inerpolation, missing ending '/'")
    
    # Iterate each odd slit and evaluate (recursive when the eval is a regex itself!)
    for i in range(0, len(slits), 2):     # for i in range(2, len(slits)-1, 2):
        # If empty string, skip
        if slits[i] == "": continue

        # Membership syntax: /=list/ (chooses any one in list)
        elif slits[i][0] == "=":
            # list = ['A','B','C']; /=list/ => (?:A|B|C)
            values = eval(slits[i][1:])
            slits[i] = "(?:" + "|".join(re.escape(str(v)) for v in values) + ")"

        # Array syntax: /*list/ (expands into list)
        # elif slits[i][0] == "*":
        #     values = eval(slits[i][1:])  # eval(list)
        #     slits[i] = [_escape(v) for v in values]

        # Regular interpolation: /var/ (inserts string/regex into expression)
        else:
            slits[i] = _slash_split(eval(slits[i]))

    # pieces[1::2] = [eval(p.strip('/')) for p in pieces[1::2]]
    print(slits)
    return "".join(slits)
    # Remove the outer slashes by the very end! Or keep them in??? That makes more sense

def _find(regex: str, text):
    out = _slash_split(regex)
    # Do for each list item
    if isinstance(out, list):
        return [re.findall(o, t) for o, t in zip(out, text)]
    elif isinstance(out, str):
        return re.findall(out, text)

#_find(email, "email: chase.molenaar@gmail.com is valid")

# types = ["Product", "Sale", "Vendor"]
# text = "Product ID: P-001"
# _slash_split(r"//=types/ ID: ([A-Z]+)-(\d+)/")
# _find(r"//=types/ ID: ([A-Z]+)-(\d+)/", text)

sections = ["Product", "Sale", "Vendor"] 
texts = ["Product ID: P-001", "Sale ID: S-400", "Vendor ID: V-091"] 
regex = r"//*sections/ ID: ([A-Z]+)-(\d+)/" # array regex 
match = _find(regex, texts) 


#%%

# WORKS PERFECTLY!!
section = "Product"
text = "Product ID: P-001"
regex = r"//section/ ID: ([A-Z]+)-(\d+)/" # array regex 
match = find(regex, text) 
match

text = "Product ID: ABC-1234"
prefix = r"/[A-Z]+/"
num = r"/\d+/"
match = find(r"/ID: (/prefix/)-(/num/)/", text)


#%%

text = "Product ID: ABC-1234"
prefix = r"/[A-Z]+/"
number = r"/\d+/"
match = search(r"/ID: ([A-Z]+)-(\d+)/", text)

types = ["Product", "Sale", "Vendor"]
match = find(r"//=types/ ID: ([A-Z]+)-(\d+)/", text)

match

#%%

match = find(r"/(?:Product|Sale|Vendor) ID: ([A-Z]+)-(\d+)/", text)
match


#%%

sections = ["Product", "Sale", "Vendor"] 
texts = ["Product ID: P-001", "Sale ID: S-400", "Vendor ID: V-091"] 
regex = r"//*sections/ ID: ([A-Z]+)-(\d+)/" # array regex 
match = find(regex, texts) 
match
# [[('P', '001')], [('S', '400')], [('V', '091')]]

#%%

section = "Product"
texts = ["Product ID: P-001", "Sale ID: S-400", "Vendor ID: V-091"] 
regex = r"//section/ ID: ([A-Z]+)-(\d+)/" # array regex 
match = find(regex, texts) 
match

#%%

section = "Product"
text = "Product ID: P-001"
regex = r"//section/ ID: ([A-Z]+)-(\d+)/" # array regex 
match = find(regex, text) 
match

#%%

text = "Dates: 2026-06-05 and 2027-08-12"
pattern = r"/(\d{4})-(\d{2})-(\d{2})/"

# findall returns a list of tuples for ALL matches
all_matches = find(pattern, text)
all_matches[:][1]
# Output: [('2026', '06', '05'), ('2027', '08', '12')]

#%%

username = "yo"
domain = "gmail.com"

m = search(r"/email: /username/@/domain//","email: yo@gmail.com")
m.group(0)

#%%
min_digits, max_digits = 2, 5
digits = r"/.*(\d{/min_digits/,/max_digits/})/"

date = r"/(\d{4})-(\d{2})-(\d{2})/"
d = search(date, "Today is 2025/06/05")
d

#%%

find(r"/.*(\d{4})-(\d{2})-(\d{2})/", "Today is 2025-06-05")


#%%

