"""Prime pairs: notes on planned volve syntax for finding twin primes."""
def is_even(number):
  """True if number is even."""
  return number % 2 == 0

# Planned syntax, not implemented yet (kept here as notes):
PLANNED = r"""
from volve import _ 



primes = vl([2,3,5,7,11,13,17,19,23])
[(p, p + 2) for p in primes if (p + 2) in primes]

primes[(p:=_, p+2)]
[(3,5), (5,7), (11,13), (17,19)]


df_with_really_long_name[(_['age'] >= 18) & (_['status'] == 'active')]

filter = (_['age'] >= 18) & (_['status'] == 'active')
df_with_really_long_name[filter]
df_us[filter & (_['country'] == 'US')]

[1,2,-2,1] === [2,-2,1,1]

json['items'][i]['name'] == 'item1'
json['items', :, 'name'] == 'item1'

coords = ('items', 0, 'name')
json[coords] == 'item1'

json['items', :, 'name']
json['items', :, 'name'] == ['item1', 'item2', 'item3']

json['items', [0,1,2], 'name'] == ['item1', 'item2', 'item3']
json['items', [(0, 'name'), (1, 'email')]] == ['item1', 'email2']
"""
