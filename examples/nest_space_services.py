#%%
# Examples for volve/earth/nest.py on space_services.json, which is not in the repository.
# Put the file in the folder you run from, then: PYTHONPATH=src python examples/nest_space_services.py
import pathlib
import runpy

from volve.earth.nest import MultiDimensional, _

data = runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / "test" / "data" / "trees.py"))
space_services = data.get("space_services")
#%%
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
