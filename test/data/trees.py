"""Sample nested data for the EARTH tests and examples/nest.py.

space_services is loaded from space_services.json when that file is in the
folder you run from.
"""
#%%
import json
import os

file_path = 'space_services.json'

# Check if the file exists
if os.path.exists(file_path):
    with open(file_path) as f:
        space_services = json.load(f)
else:
    print(f"File '{file_path}' not found.")

events = {
    'item': [
        {
            'method': [
                {
                    'name': 'Alpha',
                    'event': [{'script': {'id': 'A1'}}],
                    'request': {'auth': {'basic': ['token1', 'token2'], 'value': 50}}
                },
                {
                    'name': 'Beta',
                    'event': [{'script': {'id': 'B1'}}],
                    'request': {'auth': {'basic': ['token3'], 'value': 100}}
                },
                {
                    'name': 'Gamma',
                    'event': [{'script': {'id': 'B2'}}],
                    'request': {'auth': {'basic': ['token4','token5','token6'], 'value': 300}}
                }
            ]
        },
        {
            'method': [
                {
                    'name': 'Delta',
                    'event': [{'script': {'id': 'C1'}}],
                    'request': {'auth': {'basic': ['token4'], 'value': 0}}
                }
            ]
        }
    ]
}

grades = {
    'Quiz 1':  {'score': 7,  'out_of': 10 },
    'Quiz 2':  {'score': 3,  'out_of': 5  },
    'Test 1':  {'score': 24, 'out_of': 30 },
    'Quiz 3':  {'score': 9,  'out_of': 10 },
    'Quiz 4':  {'score': 8,  'out_of': 10 },
    'Quiz 5':  {'score': 13, 'out_of': 15 },
    'Quiz 6':  {'score': 5,  'out_of': 5  },
    'Midterm': {'score': 36, 'out_of': 40 },
    'Quiz 7':  {'score': 7,  'out_of': 10 },
    'Quiz 8':  {'score': 12, 'out_of': 15 },
    'Quiz 9':  {'score': 10, 'out_of': 10 },
    'Test 2':  {'score': 27, 'out_of': 30 },
    'Final':   {'score': 88, 'out_of': 100},
}

test = {
    'items': [
        {
            'code': 200,
            'status': 'OK',
            'time': '2025-09-05T12:00:00Z',
            'payload': {
                'event': [{'script': {'id': 'A1'}}],
                'request': {'auth': {'basic': ['token1', 'token2'], 'value': 'X'}}
            }
        },
        {
            'code': 404,
            'status': 'Not Found',
            'time': '2025-09-05T12:01:00Z',
            'payload': {}
        },
        {
            'code': 500,
            'status': 'Internal Server Error',
            'time': '2025-09-05T12:02:00Z',
            'payload': {}
        },
        {
            'code': 429,
            'status': 'Too Many Requests',
            'time': '2025-09-05T12:03:00Z',
            'payload': {}
        },
        {
            'code': 200,
            'status': 'OK',
            'time': '2025-09-05T12:04:00Z',
            'payload': {
                'event': [{'script': {'id': 'C1'}}],
                'request': {'auth': {'basic': ['token4'], 'value': 'Z'}}
            }
        }
    ],
    'metadata': {
        'total_count': 5,
        'page_size': 10,
        'current_page': 1
    },
}

cube1 = [[[1]]]
cube2 = [[[1, 2], [3, 4]],[[5, 6], [7, 8]]]
cube3 = [
    [[1, 2, 3], [4, 5, 6], [7, 8, 9]],
    [[10, 11, 12], [13, 14, 15], [16, 17, 18]],
    [[19, 20, 21], [22, 23, 24], [25, 26, 27]],
]
cube4 = [
    [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16]],
    [[17, 18, 19, 20], [21, 22, 23, 24], [25, 26, 27, 28], [29, 30, 31, 32]],
    [[33, 34, 35, 36], [37, 38, 39, 40], [41, 42, 43, 44], [45, 46, 47, 48]],
    [[49, 50, 51, 52], [53, 54, 55, 56], [57, 58, 59, 60], [61, 62, 63, 64]]
]
tessaract2 = [
    [[[1,2],[3,4]],
     [[5,6],[7,8]]],
    [[[9,10],[11,12]],
     [[13,14],[15,16]]]
]

