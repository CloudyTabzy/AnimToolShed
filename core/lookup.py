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

"""Objects, pose bones and F-curves, found again by name.

A reference to Blender data that a tool keeps from one step to the next, such
as the steps of a modal operator, can be freed in between: by an undo, by
deleting the data, or by adding keys to a curve, which moves its keys to new
memory. Writing to such a reference changes nothing or crashes Blender. A tool
keeps the keys these functions make and looks the data up on every step.
"""

import bpy

from . import animdata


def object_key(obj):
    """The key of an object: its name and the file of its library."""
    return (obj.name, obj.library.filepath if obj.library else None)


def find_object(key):
    """The object of ``object_key``, or None when it is gone."""
    return bpy.data.objects.get(key)


def item_key(item):
    """The key of a pose bone or an object."""
    if isinstance(item, bpy.types.PoseBone):
        return (object_key(item.id_data), item.name)
    return (object_key(item), None)


def find_item(key):
    """The pose bone or object of ``item_key``, or None when it is gone."""
    obj = find_object(key[0])
    if obj is None or key[1] is None:
        return obj
    return obj.pose.bones.get(key[1]) if obj.pose is not None else None


def fcurve_key(owner, fcurve):
    """The key of an F-curve of the action assigned to ``owner``."""
    return (object_key(owner), fcurve.data_path, fcurve.array_index)


def find_fcurve(key):
    """The F-curve of ``fcurve_key`` in the action that is assigned to the
    object now, or None."""
    obj = find_object(key[0])
    if obj is None:
        return None
    channelbag = animdata.channelbag_of(obj, animdata.assigned_action(obj))
    return channelbag.fcurves.find(key[1], index=key[2]) if channelbag is not None else None
