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

"""The order in which objects and pose bones were selected.

Blender only knows which items are selected and which one is active, not the
order they were picked in. Several tools need that order (chains built from a
selection, cascading offsets), so a handler records it after every change.

Only names are stored. References to bones and objects become invalid when
Blender reallocates them (undo, mode switches, file load), and reading such a
reference can crash Blender, so items are looked up again on every request.
"""

import contextlib

import bpy

from .lookup import object_key as _object_key

_bone_keys = []    # [((object name, library path), bone name)]
_object_keys = []  # [(object name, library path)]
_paused = 0        # how many paused() blocks are open


@contextlib.contextmanager
def paused():
    """Skip the bookkeeping after dependency graph updates inside this block.

    For long operations that do not change the selection but evaluate the
    scene thousands of times, like a bake."""
    global _paused
    _paused += 1
    try:
        yield
    finally:
        _paused -= 1


def is_paused():
    return _paused > 0


def _bone_key(pose_bone):
    return (_object_key(pose_bone.id_data), pose_bone.name)


def _ordered(tracked, selected, key_of, active):
    """``selected`` sorted by the tracked order. Newly selected items come
    after the known ones, and the active item is always last."""
    by_key = {key_of(item): item for item in selected}
    keys = [key for key in tracked if key in by_key]
    known = set(keys)
    keys += [key_of(item) for item in selected if key_of(item) not in known]
    if active is not None:
        active_key = key_of(active)
        if active_key in by_key:
            keys.remove(active_key)
            keys.append(active_key)
    return keys, [by_key[key] for key in keys]


def _context_items(context):
    bones = context.selected_pose_bones or []
    objects = context.selected_objects or []
    return bones, objects


def record(context=None):
    """Note the current selection. Called after every dependency graph update."""
    global _bone_keys, _object_keys
    context = context or bpy.context
    # A context without a screen (while a window closes) has no selection
    # members: the order is kept for the next update.
    if not hasattr(context, "selected_objects"):
        return
    bones, objects = _context_items(context)
    _bone_keys, _ = _ordered(_bone_keys, bones, _bone_key, context.active_pose_bone)
    _object_keys, _ = _ordered(_object_keys, objects, _object_key, context.active_object)


def reset(context=None):
    """Forget the order and start again from the current selection."""
    global _bone_keys, _object_keys
    _bone_keys, _object_keys = [], []
    record(context)


def clear():
    global _bone_keys, _object_keys
    _bone_keys, _object_keys = [], []


def ordered_bones(context):
    """The selected pose bones in the order they were selected, active last."""
    record(context)
    bones, _ = _context_items(context)
    return _ordered(_bone_keys, bones, _bone_key, context.active_pose_bone)[1]


def ordered_objects(context):
    """The selected objects in the order they were selected, active last."""
    record(context)
    _, objects = _context_items(context)
    return _ordered(_object_keys, objects, _object_key, context.active_object)[1]


def tracked_objects():
    """The objects of the last recorded selection, whether or not they are
    still selected. Objects that no longer exist are left out."""
    objects = (bpy.data.objects.get(key) for key in _object_keys)
    return [obj for obj in objects if obj is not None]


def tracked_bones():
    """The pose bones of the last recorded selection, whether or not they are
    still selected. Bones that no longer exist are left out."""
    bones = []
    for object_key, bone_name in _bone_keys:
        obj = bpy.data.objects.get(object_key)
        pose_bone = obj.pose.bones.get(bone_name) if obj is not None and obj.pose else None
        if pose_bone is not None:
            bones.append(pose_bone)
    return bones
