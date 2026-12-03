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

"""Access to the F-curves of an action.

An action holds one slot for each data-block it animates, and the F-curves of
a slot live in a channelbag. The functions here find or create those for an
"owner", the object (or other data-block) being animated, so the rest of the
add-on never has to walk layers, strips and channelbags itself.

Reading never fails: an owner without animation gets ``NO_FCURVES``, which can
be searched and looped over like the real collection. Pass ``ensure=True`` when
F-curves are about to be created.
"""

from bpy_extras import anim_utils


class _NoFCurves:
    """Stands in for the F-curves of an owner that has none in an action."""

    __slots__ = ()

    def __iter__(self):
        return iter(())

    def __len__(self):
        return 0

    def __bool__(self):
        return False

    def __contains__(self, item):
        return False

    def find(self, data_path, index=0):
        return None


NO_FCURVES = _NoFCurves()


def assigned_action(owner):
    """The action assigned to ``owner``, or None."""
    anim_data = getattr(owner, "animation_data", None)
    return anim_data.action if anim_data is not None else None


def slot_of(owner, action):
    """The slot of ``action`` that animates ``owner``, or None."""
    if owner is None or action is None:
        return None
    anim_data = getattr(owner, "animation_data", None)
    if anim_data is not None:
        if anim_data.action == action and anim_data.action_slot is not None:
            return anim_data.action_slot
        for track in anim_data.nla_tracks:
            for strip in track.strips:
                if strip.action == action and strip.action_slot is not None:
                    return strip.action_slot
    for slot in action.slots:
        if owner in slot.users():
            return slot
    return None


def ensure_slot(owner, action):
    """The slot of ``action`` for ``owner``, created when it is missing.

    When ``action`` is the action assigned to the owner, the slot is assigned
    as well, so the owner is animated by it."""
    slot = slot_of(owner, action)
    if slot is None:
        slot = action.slots.new(owner.id_type, owner.name)
    anim_data = getattr(owner, "animation_data", None)
    if anim_data is not None and anim_data.action == action and anim_data.action_slot != slot:
        anim_data.action_slot = slot
    return slot


def channelbag_of(owner, action, ensure=False):
    """The channelbag that holds the F-curves of ``owner`` in ``action``.

    Returns None when there is none, unless ``ensure`` is set, in which case
    the slot, layer, strip and channelbag are created as needed."""
    if action is None:
        return None
    if ensure:
        return anim_utils.action_ensure_channelbag_for_slot(action, ensure_slot(owner, action))
    slot = slot_of(owner, action)
    if slot is None:
        return None
    return anim_utils.action_get_channelbag_for_slot(action, slot)


def fcurves_of(owner, action, ensure=False):
    """The F-curves of ``owner`` in ``action``, or NO_FCURVES."""
    channelbag = channelbag_of(owner, action, ensure)
    return channelbag.fcurves if channelbag is not None else NO_FCURVES


def assigned_fcurves(owner):
    """The F-curves of ``owner`` in the action assigned to it, or NO_FCURVES."""
    return fcurves_of(owner, assigned_action(owner))


def group_fcurve(owner, fcurve, group_name):
    """Put ``fcurve`` into the channel group ``group_name``, creating the group
    when needed. Returns the group, or None when the F-curve is not one of the
    owner's."""
    channelbag = channelbag_of(owner, fcurve.id_data)
    if channelbag is None:
        return None
    group = channelbag.groups.get(group_name)
    if group is None:
        group = channelbag.groups.new(group_name)
    fcurve.group = group
    return group


def remove_unused_slots(action):
    """Remove the slots of ``action`` that no data-block uses."""
    if action is None:
        return
    for slot in [slot for slot in action.slots if not slot.users()]:
        action.slots.remove(slot)
