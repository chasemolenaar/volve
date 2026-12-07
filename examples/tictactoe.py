"""Tic-tac-toe with volve.

Planned syntax, not implemented yet (kept here as notes):

    from agex import volve

    volve([1, 2, 3]) == [1, o, 3]

    Volve |= list
    list |= Volve

    1 in Volve

    Volve in [1, 2, 3]

    A = Volve(1)
    A in [1, 2, 3]   # True (because A == 1)

    [1, o] in [1, 2, 3]


    Volve([o, o, o]) in [['-', 'x', '-'], ['x', 'x', 'o'], ['o', 'o', 'x']]

    Custom([['x'],['x'],['x']]) in [['x', 'x', '-'], ['x', '-', 'o'], ['x', 'o', 'x']]
"""
#%%
# What works today: Agex finds a line of three
from volve import Agex, MultiDimensional


def winner(board):
    """The player with three in a row on a 3x3 board, or None."""
    B = MultiDimensional(board)
    lines = [*board, *(B[:, c] for c in range(3)),
             [board[i][i] for i in range(3)], [board[i][2 - i] for i in range(3)]]
    for player in 'xo':
        if any(Agex([player] * 3) == line for line in lines):
            return player
    return None

print(winner([['x', 'x', '-'], ['x', '-', 'o'], ['x', 'o', 'x']]))  # x

#%%

class Custom:
    """A row pattern that records the rows it has been compared with."""
    def __init__(self, pattern):
        self.pattern = pattern
        self._seen_rows = []

    def __eq__(self, row):
        # Ignore non-list comparisons
        if not isinstance(row, list):
            return False

        self._seen_rows.append(row)

        # Once we've seen all 3 rows of the board, evaluate the full 2D match!
        if len(self._seen_rows) == 3:
            board = self._seen_rows
            self._seen_rows = []  # Reset for future 'in' checks
            return self._matches_board(board)

        # Return False on rows 0 and 1 so list.__contains__ keeps feeding us rows
        return False

    def _matches_board(self, board):
        # Check if pattern (e.g. [['x'], ['x'], ['x']]) appears anywhere in 3x3 board
        p_rows = len(self.pattern)
        p_cols = len(self.pattern[0])

        for r in range(3 - p_rows + 1):
            for c in range(3 - p_cols + 1):
                if all(
                    board[r + dr][c + dc] == self.pattern[dr][dc]
                    for dr in range(p_rows)
                    for dc in range(p_cols)
                ):
                    return True
        return False

board = [
    ['x', 'x', '-'],
    ['x', '-', 'o'],
    ['x', 'o', 'x']
]

print(Custom([['x'], ['x'], ['x']]) in board)  # True (Left column match!)
print(Custom([['o'], ['o'], ['o']]) in board)  # False

