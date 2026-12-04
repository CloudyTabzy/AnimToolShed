# ***** BEGIN GPL LICENSE BLOCK *****
#
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License
# as published by the Free Software Foundation; either version 2
# of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301, USA.
#
# ***** END GPL LICENCE BLOCK *****

"""What handlers and property callbacks tell the running motion path, and the stored key selection."""

import json
import ast

def serialize_dict(data):
    """Convert the dictionary to a JSON string, encoding tuple keys as strings."""
    converted_data = {str(key): value for key, value in data.items()}
    return json.dumps(converted_data)

def deserialize_dict(serialized):
    """Convert the JSON string back into a dictionary, decoding tuple keys.

    The string comes from the blend file, so it is read as data only: a key
    that is not an (object name, bone name) pair is dropped."""
    try:
        converted_data = json.loads(serialized)
    except ValueError:
        return {}
    if not isinstance(converted_data, dict):
        return {}
    data = {}
    for key, value in converted_data.items():
        try:
            key = ast.literal_eval(key)
        except (ValueError, SyntaxError):
            continue
        if not (isinstance(key, tuple) and len(key) == 2 and all(isinstance(name, str) for name in key)):
            continue
        if isinstance(value, list):
            data[key] = value
    return data

class PathFlags:
    '''Notes that handlers and property callbacks leave for the running motion path.

    They are called by Blender and cannot reach the operator, so they raise a
    flag here and the operator picks it up in its next modal step.'''

    def __init__(self):
        self.frame_range_owner = None   # message bus owner for the scene frame range
        self.names_owner = None         # message bus owner for object and bone names
        self.clear()

    def clear(self):
        self.undo = False                # an undo or redo happened
        self.anim_update = False         # an action changed
        self.layers_update = False       # something with NLA tracks changed
        self.frame_range_update = False  # the frame range, or the option that picks it, changed
        self.names_update = False        # an object or bone was renamed
        self.velocity_update = False     # the velocity colors have to be worked out again
        self.handle_type = None          # handle type chosen for the selected keys
        self.interpolation = None        # interpolation chosen for the selected keys

flags = PathFlags()
