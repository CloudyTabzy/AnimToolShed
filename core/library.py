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

"""Data that is linked from another file.

Blender does not save what is changed on linked data: after the file is opened
again the change is gone. Its own tools refuse such data, but Python may write
to it, so the tools of the add-on have to ask first.

A rig is animated through a library override. The override is a local object
and can be changed, while its armature data stays linked.
"""


def is_editable(id_data):
    """False for a data-block that is linked from a library, and for a library
    override that only exists to keep a hierarchy together."""
    if id_data is None or not id_data.is_editable:
        return False
    override = id_data.override_library
    return override is None or not override.is_system_override


def blocked(obj):
    """Why the object or its keys cannot be changed, as a message for the
    user. None when they can."""
    if not is_editable(obj):
        override = obj.override_library if obj is not None else None
        if override is not None and override.is_system_override:
            return '"%s" is a library override that is not editable. Make it editable in the Outliner to change it' % obj.name
        return '"%s" is linked from a library. Make a library override to change it' % obj.name
    anim_data = getattr(obj, "animation_data", None)
    action = anim_data.action if anim_data is not None else None
    if action is not None and not is_editable(action):
        return 'The action "%s" is linked from a library. Make it local to change its keys' % action.name
    return None


def can_change(obj):
    """True when the object and the action that animates it can be changed."""
    return obj is not None and blocked(obj) is None


def changeable(objects):
    """The objects that can be changed, in the order they were given."""
    return [obj for obj in objects if can_change(obj)]


def keep_override_groups(objects, object_groups, bone_groups):
    """Make Blender save what the property groups with these names hold on
    library overrides.

    A property group of an add-on on an override is saved value by value when
    the linked data has that group as well. When it has not, as in a rig file
    that was made without the add-on, Blender stores the group as one
    replacement, which it cannot read back: the values are gone when the file
    is opened again. Reading the group on the linked data creates it there,
    in memory only, and that is enough."""
    for obj in objects:
        override = obj.override_library
        reference = override.reference if override is not None else None
        if reference is None:
            continue
        for name in object_groups:
            if obj.is_property_set(name) and not reference.is_property_set(name):
                getattr(reference, name)
        if obj.pose is None or reference.pose is None:
            continue
        for bone in obj.pose.bones:
            for name in bone_groups:
                if not bone.is_property_set(name):
                    continue
                linked_bone = reference.pose.bones.get(bone.name)
                if linked_bone is not None and not linked_bone.is_property_set(name):
                    getattr(linked_bone, name)


def poll(cls, context):
    """For the poll of an operator that changes the selected objects or their
    bones. False when nothing of the selection can be changed, with the reason
    as the tooltip of the button."""
    objects = list(context.selected_objects)
    if context.object is not None and context.object not in objects:
        objects.append(context.object)
    if not objects or any(can_change(obj) for obj in objects):
        return True
    cls.poll_message_set(blocked(objects[0]))
    return False
