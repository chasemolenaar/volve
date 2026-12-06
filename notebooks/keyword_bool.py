#%% 

# EXPLORATION
# 1. Equip pods with recursive `and` queues (test on 3 pods at once)
# 2. Build inequality `!=` (20 != (_<10))
# 3. Overload `or` and `not` keywords similarly to `and`
# 4. Overload `&`, `|`, `^`, and `~` operators
# 5. Remove `eval` usage; try a cleaner, safer method

#%%
class Pod:
    def __init__(self, op, value): self.op, self.value = op, value
    def __eq__(self, subject): 
        return eval(f'{subject} {self.op} {self.value}')
   
    def __repr__(self): return f'(_ {self.op} {self.value})'

class Nom:
    def __lt__(self, other): return Pod('<', other)    
    def __ge__(self, other): return Pod('>=', other)             
    def __le__(self, other): return Pod('<=', other)
    def __gt__(self, other): return Pod('>', other)
    def __eq__(self, other): return Pod('==', other)
    def __ne__(self, other): return Pod('!=', other)

_ = Nom()

#%%

child = (_ < 18)
adult = (18 < _ < 65)
adult = (18 == _) and (_ < 65)

20 == adult


#%%

class QueryStateTracker:
    # Use a list queue to accumulate all left-hand truthy operands in order
    query_queue = []

class CustomQuery:
    def __init__(self, results):
        self.results = results

    def extend(self, other):
        self.results.extend(other.results)
        return self

    def __bool__(self):
        # Collect every operand evaluated along the chain
        QueryStateTracker.query_queue.append(self)
        return True

    def __and_keyword_fallback__(self):
        # If there's nothing in the queue, this object wasn't part of a chain
        if not QueryStateTracker.query_queue:
            return self
            
        # The first item in the queue becomes our base accumulator (e.g., query_a)
        base = QueryStateTracker.query_queue.pop(0)
        
        # Extend the base with any remaining intermediate queries in the queue (e.g., query_b)
        while QueryStateTracker.query_queue:
            next_query = QueryStateTracker.query_queue.pop(0)
            if next_query is not base:
                base.extend(next_query)
        
        # Finally, extend the accumulated base with the rightmost object (self / query_c)
        if base is not self:
            base.extend(self)
            
        return base

    def __repr__(self):
        # Fallback executes, collapses the state, and we return the string of the collapsed base
        collapsed_query = self.__and_keyword_fallback__()
        return f"CustomQuery({collapsed_query.results})"


# --- Execution ---
query_a = CustomQuery([Pod('>=', 18)])
query_b = CustomQuery([Pod('<', 65)])

# The chain evaluates cleanly without needing a manual trailing method call!
result = (query_a and query_b)
print(result)




#%%
#--------------------------------------------

class QueryStateTracker:
    # Use a list queue to accumulate all left-hand truthy operands in order
    query_queue = []

class CustomQuery:
    def __init__(self, results):
        self.results = results

    def extend(self, other):
        self.results.extend(other.results)
        return self

    def __bool__(self):
        # Collect every operand evaluated along the chain
        QueryStateTracker.query_queue.append(self)
        return True

    def __and_keyword_fallback__(self):
        # If there's nothing in the queue, this object wasn't part of a chain
        if not QueryStateTracker.query_queue:
            return self
            
        # The first item in the queue becomes our base accumulator (e.g., query_a)
        base = QueryStateTracker.query_queue.pop(0)
        
        # Extend the base with any remaining intermediate queries in the queue (e.g., query_b)
        while QueryStateTracker.query_queue:
            next_query = QueryStateTracker.query_queue.pop(0)
            if next_query is not base:
                base.extend(next_query)
        
        # Finally, extend the accumulated base with the rightmost object (self / query_c)
        if base is not self:
            base.extend(self)
            
        return base

    def __repr__(self):
        # Fallback executes, collapses the state, and we return the string of the collapsed base
        collapsed_query = self.__and_keyword_fallback__()
        return f"CustomQuery({collapsed_query.results})"


# --- Execution ---
query_a = CustomQuery(["data"])
query_b = CustomQuery(["as"])
query_c = CustomQuery(["code"]) 

# The chain evaluates cleanly without needing a manual trailing method call!
result = (query_a and query_b and query_c)
print(result)

query_d = CustomQuery(["all"])
query_e = CustomQuery(["data"])
query_f = CustomQuery(["shapes"])

result = (query_d and query_e and query_f)
print(result)



#%%

False and True  # False
A and B 
bool(A) == False
>>> A
