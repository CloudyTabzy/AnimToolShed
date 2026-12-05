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

import math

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
        for strip in nla_strips(owner):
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


class TimeMap:
    """How an owner plays the keys of an action in time.

    A key of an action that sits in an NLA strip is played on the scene frame
    ``start + rate * key time``: the strip can be moved, scaled and reversed.
    For an action that is played as it is, both times are the same.

    A strip that repeats its action plays each key once in every cycle.
    ``to_scene`` and ``to_keys`` give the one cycle that Blender maps to the
    action (the first, or the last of a reversed strip), as Blender's own
    keying does; ``all_to_scene`` gives every cycle."""

    __slots__ = ("start", "rate", "repeats")

    def __init__(self, start=0.0, rate=1.0, repeats=None):
        self.start = start
        self.rate = rate
        #for a strip that repeats its action: (frame start, frame end, action start, action end, scale, reversed)
        self.repeats = repeats

    @property
    def same(self):
        return self.start == 0.0 and self.rate == 1.0

    def to_scene(self, key_time):
        """The scene frame on which the key at ``key_time`` is played."""
        return key_time if self.same else self.start + self.rate * key_time

    def to_keys(self, scene_time):
        """Where in the action the scene frame ``scene_time`` is stored."""
        return scene_time if self.same else (scene_time - self.start) / self.rate

    def all_to_scene(self, key_time):
        """Every scene frame on which the key at ``key_time`` is played, one for each cycle of a strip that
        repeats its action. A frame where one cycle ends belongs to the next one; only the strip's last frame
        plays the end of the action."""
        if self.repeats is None:
            return [self.to_scene(key_time)]
        start, end, action_start, action_end, scale, reverse = self.repeats
        cycle = (action_end - action_start) * scale
        if cycle <= 1e-6 or not action_start - 1e-4 <= key_time <= action_end + 1e-4:
            return [self.to_scene(key_time)]
        offset = ((action_end - key_time) if reverse else (key_time - action_start)) * scale
        frames = []
        for index in range(int(math.ceil((end - start) / cycle - 1e-6))):
            frame = start + index * cycle + offset
            if frame > end + 1e-4:
                break
            if frame < start + (index + 1) * cycle - 1e-4 or abs(frame - end) <= 1e-4:
                frames.append(frame)
        return frames

    def cycle_starts(self):
        """The scene frames on which a strip that repeats its action starts it again. The motion jumps there
        unless the action ends as it begins."""
        if self.repeats is None:
            return []
        start, end, action_start, action_end, scale, _ = self.repeats
        cycle = (action_end - action_start) * scale
        if cycle <= 1e-6:
            return []
        return [start + index * cycle for index in range(1, int(math.ceil((end - start) / cycle - 1e-6)))]

    def plays_key_on(self, scene_time):
        """True when the key that ``to_keys`` stores the scene frame at is played on that frame. Always for an
        action that is played once; for a strip that repeats it only in the cycle that maps to the action,
        the others repeat that one."""
        if self.repeats is None:
            return True
        key_time = self.to_keys(scene_time)
        return any(abs(frame - scene_time) <= 1e-3 for frame in self.all_to_scene(key_time)) \
            and self.repeats[2] - 1e-4 <= key_time <= self.repeats[3] + 1e-4


SAME_TIME = TimeMap()


def _time_map(start, rate, strip=None):
    repeats = None
    if strip is not None and abs(strip.repeat - 1.0) > 1e-6:
        repeats = (strip.frame_start, strip.frame_end, strip.action_frame_start, strip.action_frame_end,
                   abs(strip.scale), strip.use_reverse)
    if repeats is None and (abs(rate) < 1e-6 or (abs(start) < 1e-6 and abs(rate - 1.0) < 1e-6)):
        return SAME_TIME
    return TimeMap(start, rate, repeats)


def nla_strips(owner, playing=False):
    """The NLA strips of ``owner``, also the strips inside meta strips. With
    ``playing`` only those that are played: not on a muted track, not muted
    themselves and not inside a muted meta strip."""
    anim_data = getattr(owner, "animation_data", None)
    if anim_data is None:
        return

    def inner(strips):
        for strip in strips:
            if playing and strip.mute:
                continue
            yield strip
            if strip.type == 'META':
                yield from inner(strip.strips)

    for track in anim_data.nla_tracks:
        if playing and track.mute:
            continue
        yield from inner(track.strips)


def _tweak_strip(owner, start, rate):
    """The strip that is edited in tweak mode: a strip of the assigned action that Blender maps the same way."""
    anim_data = owner.animation_data
    for strip in nla_strips(owner):
        if strip.action != anim_data.action:
            continue
        strip_rate = -strip.scale if strip.use_reverse else strip.scale
        edge = strip.frame_end if strip.use_reverse else strip.frame_start
        if abs(strip_rate - rate) < 1e-5 and abs(edge - strip_rate * strip.action_frame_start - start) < 1e-4:
            return strip
    return None


def set_scene_frame(scene, frame):
    """Go to a scene frame that may lie between two frames. The whole frame is the floor: int() rounds toward
    0, which puts a time before frame 0 a frame late (-2.33 on -1.33), and frame_set(int(frame)) drops the part
    between two frames altogether."""
    whole = math.floor(frame)
    scene.frame_set(int(whole), subframe=frame - whole)


def tweaked_range(owner):
    """The first and the last scene frame of the strip that is edited in tweak mode, or None outside tweak
    mode. A key outside it is not played, and on a reversed strip it moves the action's frame range, by which
    Blender places the action in time."""
    anim_data = getattr(owner, "animation_data", None)
    if anim_data is None or not anim_data.use_tweak_mode or anim_data.action is None:
        return None
    start = anim_data.nla_tweak_strip_time_to_scene(0.0)
    rate = anim_data.nla_tweak_strip_time_to_scene(1.0) - start
    strip = _tweak_strip(owner, start, rate)
    return None if strip is None else (strip.frame_start, strip.frame_end)


def time_map(owner, action):
    """How ``owner`` plays the keys of ``action`` in time, as a TimeMap.

    The assigned action is played as it is, unless a strip is being edited in
    tweak mode: then it is the action of that strip, and Blender tells where
    its keys are played. Any other action is looked up in the owner's strips."""
    anim_data = getattr(owner, "animation_data", None)
    if anim_data is None or action is None:
        return SAME_TIME
    if anim_data.action == action:
        if not anim_data.use_tweak_mode:
            return SAME_TIME
        start = anim_data.nla_tweak_strip_time_to_scene(0.0)
        rate = anim_data.nla_tweak_strip_time_to_scene(1.0) - start
        return _time_map(start, rate, _tweak_strip(owner, start, rate))
    for strip in nla_strips(owner):
        if strip.action == action:
            rate = -strip.scale if strip.use_reverse else strip.scale
            edge = strip.frame_end if strip.use_reverse else strip.frame_start
            return _time_map(edge - rate * strip.action_frame_start, rate, strip)
    return SAME_TIME


def fading_frames(owner):
    """The whole scene frames on which an NLA strip of ``owner`` fades in or out, or has an animated
    influence. What is played there changes between the keys, so a bake that samples the keys misses it."""
    frames = set()
    for strip in nla_strips(owner, playing=True):
        first, last = int(math.floor(strip.frame_start)), int(math.ceil(strip.frame_end))
        if strip.use_animated_influence:
            frames.update(range(first, last + 1))
            continue
        if strip.blend_in > 0.0:
            frames.update(range(first, int(math.ceil(strip.frame_start + strip.blend_in)) + 1))
        if strip.blend_out > 0.0:
            frames.update(range(int(math.floor(strip.frame_end - strip.blend_out)), last + 1))
    return frames


def keys_are_blended(owner):
    """True when a key of the assigned action can differ from the value of the
    property it animates: the owner has NLA strips, and Blender blends the
    action with what they play."""
    anim_data = getattr(owner, "animation_data", None)
    if anim_data is None or not anim_data.use_nla:
        return False
    return any(len(track.strips) for track in anim_data.nla_tracks)


def keys_are_values(owner):
    """True when a key that Blender inserts for a property of ``owner`` gets
    the value of the property, on the scene frame: the assigned action is not
    played together with NLA tracks, and no strip is edited in tweak mode."""
    anim_data = getattr(owner, "animation_data", None)
    if anim_data is None or anim_data.action is None or anim_data.use_tweak_mode:
        return False
    return not anim_data.use_nla or len(anim_data.nla_tracks) == 0


class KeyBatch:
    """Keys that are collected during a bake and written to each F-curve in
    one go after the last frame.

    ``keyframe_insert`` finds the F-curve, converts the value for the NLA and
    recalculates the whole curve for every key: a bake spent most of its time
    there. ``add`` takes a key only when ``keyframe_insert`` would write the
    value of the property into an F-curve that exists already, and returns
    False otherwise, so that the caller keys it the usual way. ``write`` gives
    the same keys as ``keyframe_insert``: an existing key on the frame keeps
    its interpolation and handle types, a new one takes those of the key
    before it. From Python every new key is a selected bezier key with auto
    clamped handles, whatever the preferences for new keys say, so an empty
    F-curve takes all its keys in one call."""

    def __init__(self):
        self.keys = {}
        self.targets = {}

    def add(self, owner, data_path, index, frame):
        """Collect the key of ``data_path`` and ``index`` of ``owner`` on the
        scene frame ``frame``, with the value the property has now."""
        key = (owner, data_path, index)
        if key not in self.targets:
            self.targets[key] = self._target(owner, data_path, index)
        target = self.targets[key]
        if target is None:
            return False
        fcurve, source, attribute, is_array = target
        value = getattr(source, attribute)
        self.keys.setdefault(fcurve, []).append((frame, value[index] if is_array else value))
        return True

    def write(self):
        """Write the collected keys and update each F-curve once."""
        for fcurve, keys in self.keys.items():
            points = fcurve.keyframe_points
            if not len(points) and self._apart(keys):
                points.add(len(keys))
                points.foreach_set("co", [number for key in keys for number in key])
            else:
                for frame, value in keys:
                    points.insert(frame, value, options={'FAST'})
            fcurve.update()
        self.keys.clear()

    @staticmethod
    def _apart(keys):
        """True when the frames rise and no two are close enough for ``insert``
        to merge them into one key (closer than 0.01 frames)."""
        return all(later[0] - earlier[0] >= 0.02 for earlier, later in zip(keys, keys[1:]))

    @staticmethod
    def _target(owner, data_path, index):
        """The F-curve ``keyframe_insert`` would key, and where the value is
        read: (F-curve, data, attribute, is_array). None when the key has to
        go through ``keyframe_insert``."""
        if not keys_are_values(owner):
            return None
        channelbag = channelbag_of(owner, owner.animation_data.action)
        fcurve = channelbag.fcurves.find(data_path, index=index) if channelbag is not None else None
        if fcurve is None or fcurve.lock or len(fcurve.sampled_points):
            return None
        prefix, _, attribute = data_path.rpartition(".")
        if not attribute.isidentifier():
            #a custom property, such as ["prop"]
            return None
        try:
            source = owner.path_resolve(prefix) if prefix else owner
            value = getattr(source, attribute)
        except (ValueError, AttributeError):
            return None
        is_array = hasattr(value, "__len__") and not isinstance(value, str)
        if is_array:
            if index >= len(value):
                return None
            value = value[index]
        if not isinstance(value, float):
            return None
        return fcurve, source, attribute, is_array


def remove_unused_slots(action):
    """Remove the slots of ``action`` that no data-block uses."""
    if action is None:
        return
    for slot in [slot for slot in action.slots if not slot.users()]:
        action.slots.remove(slot)
