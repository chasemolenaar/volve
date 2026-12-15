#%%
# Examples for volve/earth/nest.py
# Run from the repository root: PYTHONPATH=src python examples/nest.py
import pathlib
import runpy

from volve.earth.nest import MultiDimensional, _

data = runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / "test" / "data" / "trees.py"))
events, grades = data["events"], data["grades"]
#%%
E = MultiDimensional(events)
E['item', :, 'method']
E['item', :, 'method', :, 'request', 'auth', _['value'] == 50]
#%%
G = MultiDimensional(grades)
scores = G[:, 'score']
      
#%%
X = MultiDimensional([
    [[1, 2, 3], [4, 5, 6], [7, 8, 9]],
    [[10, 11, 12], [13, 14, 15], [16, 17, 18]],
    [[19, 20, 21], [22, 23, 24], [25, 26, 27]] 
])
print(X[:, :, 2])
# The J[...] examples need space_services.json: see examples/nest_space_services.py
