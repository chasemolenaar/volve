"""Examples of MultiDimensional queries on the data in test/data/trees.py."""
#%%
# Examples for volve/earth/nest.py
# Run from the repository root: PYTHONPATH=src python examples/nest.py
import pathlib
import runpy

from volve.earth.nest import MultiDimensional, _

data = runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / "test" / "data" / "trees.py"))
events, grades = data["events"], data["grades"]
# Loaded only if space_services.json is in the folder you run from; without it J[...] gives None
space_services = data.get("space_services")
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
J = MultiDimensional(space_services)
# J['item',0:,'item',0,'request','method']
# J['item',0:,'item',0,'request','method']
# J['item',0:,'item',0,'request']
# J['item',2:]
J['item',0,'item',0:,['name',('event',0,'script','id'),('request','auth','basic',[0,1],'value')]]
#%%
#J['item',0,'item',:,['name',_['event',0,'script','id'],_['request','auth','basic',:,'value']]]
id = _['event',0,'script','id']
creds = _['request','auth','basic',:,'value']
J['item',:,'item',:,_['name',id,creds]]
# J['item',:,'item',:,['name',]]
#%%
# TODO: Indexers should be able to store indexers inside (recursively)
# Now I want to retrieve the same data, but transform it into a different structure
# I want to create a mapping of event IDs to their corresponding credentials
event_creds_map = {id: creds}
# I want to create a list of dictionaries, each containing the name, event ID, and credentials
event_creds_list = [{'name': _['name'], 'event_id': id, 'credentials': creds}]
# What should a dict be used for in indexing?
#%%
# Ponder What Else We Could be Using the _ for
# Filtering:  J[_['col'] > 5]
# Maps:       J[_['col'] * 2]
# Conditions: J[{_['col'] < 0: -_['col']}]
# Reductions: (_+_)
# _(str) creates a regex matching object
# Custom Filtering logic, per dimension
J['item', :, _['name'] == 'Authorization']
# Alternative
# J['item', :, {'score': _<5}]
# This is inferior because we can't join with ORs
# _: as general (else clause)
# If no else clause, return data as is
# PROBLEM: We need to verify on an index
# AND index further in the same line
# J[
#     'item',
#         :,
#             {_['name'] == 'Authorization':
#                     _['item',
#                         :,
#                             [
#                                 'name',_['event',0,'script','id'],_['request','auth','basic',:,'value']
#                 ]
#             ]
#         }
# ]
#%%
id = _['event',0,'script','id']
creds = _['request','auth','basic',:,'value']
J['item', :, {_['name'] == 'Authorization': _['item',:,['name',id,creds]]}]
#%%
J = MultiDimensional(space_services)
# J['item',0:,'item',0,'request','method']
# J['item',0:,'item',0,'request','method']
# J['item',0:,'item',0,'request']
# J['item',2:]
J['item',0,'item',0:,['name',('event',0,'script','id'),('request','auth','basic',[0,1],'value')]]
J[('item',0)] == J['item',0]
#%%
# Store the coordinates as _['item',0,'item',0:,['name',('event',0,'script','id'),'request']]
J['item',0,'item',:,['name',_['event',0,'script','id'],_['request','auth','basic',:,'value']]]
id = _['event',0,'script','id']
creds = _['request','auth','basic',:,'value']
J['item',0,'item',:,['name',id,creds]]
