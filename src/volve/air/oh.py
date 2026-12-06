

class Oh:
    # Defining __eq__ removes the default hash
    __hash__ = object.__hash__

    def __init__(self):
        pass

    def __eq__(self, other):
        if other is not None:
            return True
        return False

    def __ne__(self, other):
        return other is None

    def __getitem__(self, items):
        return NotImplemented

    def __iter__(self):
        return NotImplemented

    def __repr__(self):
        return "o"

# Initialize Oh class instance as `o`
o = Oh()
