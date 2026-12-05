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

"""The bezier handles of the path keys."""

import bpy
from .. import anim_tools
from ...addon import ADDON_PACKAGE
from ...core import animdata
from ...core import library
import math
import numpy as np
from mathutils import Matrix, Vector
from .channels import add_frame_offset, get_fcu_path
from .coords import (
    camera_to_world, coords_2d_update, coords_cursor_offset, in_camera_space, item_cursor_offset, world_to_camera,
)

def handles_selection_clear(self):
    '''Deselect every handle. The handles of keys that stay selected are kept: get_handles drops the others'''
    self.bones_selected_handles_l.clear()
    self.bones_selected_handles_r.clear()

def drop_unselected_handles(self):
    '''Forget the handles of keys that are not selected any more, and deselect them'''
    selected = self.bones_selected_keyframes
    for handles in (self.bones_handles_right, self.bones_handles_left, self.bones_handles_frames, self.bones_handles_types):
        for obj_bonename in list(handles):
            frames = selected.get(obj_bonename, ())
            for frame in [frame for frame in handles[obj_bonename] if frame not in frames]:
                del handles[obj_bonename][frame]
            if not handles[obj_bonename]:
                del handles[obj_bonename]
    for handles in (self.bones_selected_handles_r, self.bones_selected_handles_l):
        for obj_bonename in list(handles):
            frames = selected.get(obj_bonename, ())
            handles[obj_bonename] = [frame for frame in handles[obj_bonename] if frame in frames]
            if not handles[obj_bonename]:
                del handles[obj_bonename]

def align_handles(handle, other_handle, keyframe_coord, dist_len = None):
    '''Keep handles aligned - flip the handle distance from keyframe and use lerp to keep length'''
    other_handle_distance = ((other_handle - keyframe_coord) *-1)
    handle_distance = (handle - keyframe_coord)

    #use lerp to keep the handle length
    factor = handle_distance.length /other_handle_distance.length
    if dist_len:
        factor *= dist_len

    handle = keyframe_coord.lerp(keyframe_coord + other_handle_distance, factor)

    return handle

def set_scene_time(scene, time):
    '''Go to a time that can lie between two frames, also before frame 0'''
    if time != scene.frame_current_final:
        frame = math.floor(time)
        scene.frame_set(int(frame), subframe = time - frame)

def get_distance(key, self, context, bone, obj_bonename, frame, space = None):
    '''get the distance between the initial coordinates and the current one and convert to local matrix distance.
    The parents and the object are taken on the frame of the key or the handle that moved, or from space when they
    are the same on every frame (still_space)'''

    initial_coord = self.initial_coord
    if key == 'keyframe':
        loc_coord = Vector(self.bones_keyframes_coords[obj_bonename][frame])
        initial_coord = Vector(self.initial_keyframe_coords[obj_bonename][frame])
        handle_frame = None
        
    elif key == 'handle_r':
        if frame not in self.bones_handles_right[obj_bonename]:
            return
        loc_coord = self.bones_handles_right[obj_bonename][frame]
        if obj_bonename not in self.bones_selected_handles_r:
            return False
        if frame not in self.bones_selected_handles_r[obj_bonename]:
            return False
        handle_frame = self.bones_handles_frames[obj_bonename][frame][1]
        
    elif key == 'handle_l':
        if frame not in self.bones_handles_left[obj_bonename]:
            return
        loc_coord = self.bones_handles_left[obj_bonename][frame]
        if obj_bonename not in self.bones_selected_handles_l:
            return False
        if frame not in self.bones_selected_handles_l[obj_bonename]:
            return False
        handle_frame = self.bones_handles_frames[obj_bonename][frame][0]
        
    if space is None:
        set_scene_time(context.scene, frame if handle_frame is None else handle_frame)
    if in_camera_space(self, context):
        #a path in camera space draws what the camera of each frame sees: the bone goes where the camera of this
        #frame sees the point that was dropped
        loc_coord = camera_to_world(self, context, obj_bonename, loc_coord)
        initial_coord = camera_to_world(self, context, obj_bonename, initial_coord)
    if handle_frame is not None and moves_head(bone):
        #a constraint that moves the head: the change of the handle's values that moves its point by the drag
        measured = measured_space(self, context, bone.id_data, bone, bone.location)
        return measured.inverted_safe() @ (Vector(loc_coord) - Vector(initial_coord))
    inverse = (location_space(self, bone.id_data, bone) if space is None else space).inverted_safe()

    # Converting the distance loc_coord - self.initial_coord to local space distance
    distance = (inverse @ loc_coord) - (inverse @ initial_coord)

    return distance

def get_rotation_difference(key, self, context, pb, obj_bonename, frame):
    '''Get the difference of the bone rotation vectors and convert to a rotation difference'''
    obj = pb.id_data
    scene = context.scene
    
    if key == 'keyframe':
        loc_coord = Vector(self.bones_keyframes_coords[obj_bonename][frame])

    elif key == 'handle_r':
        if frame not in self.bones_handles_right[obj_bonename]:
            return
        loc_coord = self.bones_handles_right[obj_bonename][frame]
        if obj_bonename not in self.bones_selected_handles_r:
            return False
        if frame not in self.bones_selected_handles_r[obj_bonename]:
            return False
        frame = self.bones_handles_frames[obj_bonename][frame][1]
        
    elif key == 'handle_l':
        if frame not in self.bones_handles_left[obj_bonename]:
            return
        loc_coord = self.bones_handles_left[obj_bonename][frame]
        if obj_bonename not in self.bones_selected_handles_l:
            return False
        if frame not in self.bones_selected_handles_l[obj_bonename]:
            return False
        frame = self.bones_handles_frames[obj_bonename][frame][0]
    
    set_scene_time(scene, frame)

    # --- step 1: target orientation ---
    
    head   = obj.matrix_world @ pb.head
    if in_camera_space(self, context):
        #the point the tail is dragged to, where the camera of this frame sees it (the cursor offset taken out)
        loc_coord = camera_to_world(self, context, obj_bonename, loc_coord)
    # Adding the offset from the cursor offset in case it was turned on
    elif 'mp_cursor_offset' in pb.keys():
        head += Vector(pb['mp_cursor_offset'])

    target = (loc_coord - head).normalized()

    bone_world = obj.matrix_world @ pb.matrix
    y_axis = (bone_world.to_3x3() @ Vector((0,1,0))).normalized()

    q = y_axis.rotation_difference(target)

    target_world = q.to_matrix().to_4x4() @ bone_world
    target_world.translation = head
    target_pose = obj.matrix_world.inverted() @ target_world

    # --- step 2: delta rotation, in the parent space of the bone on this frame ---
    
    space = pb.matrix @ pb.matrix_basis.inverted_safe()
    current_rot = rotation_values(pb, pb.matrix_basis)
    target_rot = rotation_values(pb, space.inverted_safe() @ target_pose)
    
    # Get the difference between the rotation to the current one
    diff_rot = target_rot - current_rot

    return diff_rot

def rotation_values(pb, matrix):
    '''The rotation of a matrix in the rotation mode of the bone, close to the bone's own values: an euler that
    turns the other way round, or a quaternion with the other sign, would be a jump between two equal rotations'''
    rotation = matrix.to_3x3().normalized()
    if len(pb.rotation_mode) == 3:
        return Vector(rotation.to_euler(pb.rotation_mode, pb.rotation_euler))
    quaternion = rotation.to_quaternion()
    if pb.rotation_mode == 'AXIS_ANGLE':
        #a turn by -a about an axis is a turn by a about the flipped axis, and a full turn more is the same rotation:
        #take the form of the bone's own values
        axis, angle = quaternion.to_axis_angle()
        own_angle, own_axis = pb.rotation_axis_angle[0], Vector(pb.rotation_axis_angle[1:])
        if axis.dot(own_axis) < 0:
            axis, angle = -axis, -angle
        angle += math.tau * round((own_angle - angle) / math.tau)
        return Vector((angle, *axis))
    quaternion.make_compatible(pb.rotation_quaternion)
    return quaternion

def blend_on(self, bone, transform, curves, frame):
    '''anim_tools.blend_of_keys, kept for the rest of a release when the release keeps a cache (self.blend_cache): the
    strips below do not change within it, and a location key is blended in a straight line, so its blend does not
    depend on its value. Each measurement keys the property twice through Blender'''
    cache = getattr(self, 'blend_cache', None)
    if cache is None or transform != 'location':
        return anim_tools.blend_of_keys(bone, transform, curves, frame)
    name = bone.name if self.posemode else ''
    entry = (bone.id_data.name, name, round(frame, 4), tuple((fcu.data_path, fcu.array_index) for fcu in curves))
    if entry not in cache:
        cache[entry] = {(fcu.data_path, fcu.array_index) : value for fcu, value in anim_tools.blend_of_keys(bone, transform, curves, frame).items()}
    return {fcu : cache[entry][(fcu.data_path, fcu.array_index)] for fcu in curves}

def key_change(self, context, bone, obj_bonename, frame, change, key):
    '''A change of the property on the frame of a key, as a change of the keys of the assigned action. They are the
    same without the NLA. In the NLA a key is blended with what the strips play: a rotation key gets the value Blender
    would key for the changed pose; a location key and a handle move by the change divided by how much a key counts
    on that frame, as location is blended in a straight line. Where the layer has no influence nothing changes'''
    obj = bone.id_data
    if not change or animdata.keys_are_values(obj):
        return change
    path, array_len = get_fcu_path(context, self.posemode, obj, obj_bonename[1])
    transform = path.rsplit('.', 1)[-1]
    fcurves = animdata.assigned_fcurves(obj)
    curves = [fcurves.find(data_path = path, index = i) for i in range(array_len)]
    found = [fcu for fcu in curves if fcu is not None]
    if key == 'keyframe' and transform != 'location':
        #the pose of the key's frame, changed
        set_scene_time(context.scene, frame)
        current = tuple(bone.path_resolve(transform))
        setattr(bone, transform, [value + change[i] for i, value in enumerate(current)])
        try:
            keyed = anim_tools.keyed_values(bone, transform, found, frame)
        finally:
            setattr(bone, transform, current)
        key_time = add_frame_offset(obj, frame, add = True)
        return [keyed[fcu] - fcu.evaluate(key_time) if fcu is not None else 0.0 for fcu in curves]
    #a location key or a handle: location is blended in a straight line, a key moves by the change divided by how much
    #a key counts on that frame
    blend = blend_on(self, bone, transform, found, frame)
    return [change[i] / blend[fcu][1] if fcu is not None and blend[fcu][1] else 0.0 for i, fcu in enumerate(curves)]

def keys_blocked(self, obj):
    '''Why the keys of an object of the path cannot be changed now, reported to the user; None when they can. The
    path leaves out what cannot be changed when it starts, but the action can be swapped for a linked one while it
    runs, and Blender does not save keys of a linked action'''
    reason = library.blocked(obj)
    if reason is not None:
        self.report({'WARNING'}, reason)
    return reason

def update_mp_handle_types(self, context, handle_value):
    '''update the values of the handles types from the motion path'''
    if not self.bones_selected_keyframes:
        return
    update_frames = []
    for obj_bonename, frames in self.bones_selected_keyframes.items():
        objname, bonename = obj_bonename
        obj = context.view_layer.objects[objname]
        if keys_blocked(self, obj):
            continue
        fcurves = animdata.assigned_fcurves(obj)
        path, array_len = get_fcu_path(context, self.posemode, obj, bonename)
        
        for i in range(array_len):
            fcu = fcurves.find(data_path = path, index = i)
            if fcu is None:
                continue
            for keyframe_point in fcu.keyframe_points:
                frame = round(add_frame_offset(obj, keyframe_point.co[0]))
                if frame not in frames:
                    continue
                handles = get_mp_handle_side(self, obj_bonename, frame)
                
                if handle_value in {'LINEAR', 'BEZIER', 'CONSTANT'}:
                    #in this case handle_type is actually applying interpolation
                    keyframe_point.interpolation = handle_value
                else:
                    if 'handle_r' in handles:
                        keyframe_point.handle_right_type = handle_value
                    if 'handle_l' in handles:
                        keyframe_point.handle_left_type = handle_value
                        
                update_frames.append(frame)
                
            fcu.update()
    return update_frames

def get_mp_handle_side(self, obj_bonename, frame):
    '''In case of only one side is selected and need one handle type updated'''
    handles = set()
    if obj_bonename in self.bones_selected_handles_r:
        if frame in self.bones_selected_handles_r[obj_bonename]:
            handles.add('handle_r')
    if obj_bonename in self.bones_selected_handles_l:
        if frame in self.bones_selected_handles_l[obj_bonename]:
            handles.add('handle_l')
            
    if not handles:
        handles = {'handle_r', 'handle_l'}
        
    return handles

def mp_update_keyframes(self, context, obj_bonename, frame_distance, key):
    '''updating the selected keyframes or handles after being moved and translated from world to local space'''
    
    objname, bonename = obj_bonename
    obj = context.view_layer.objects[objname]
    
    fcurves = animdata.assigned_fcurves(obj)
    path, array_len = get_fcu_path(context, self.posemode, obj, bonename)
    
    for i in range(array_len):
        fcu = fcurves.find(data_path = path, index = i)
        if fcu is None:
            continue
        keyframes = set()
        for keyframe_point in fcu.keyframe_points:
            frame = keyframe_point.co[0]
            frame = round(add_frame_offset(obj, frame, add = False))
            if frame not in frame_distance.keys():
                continue   
            keyframes.add(frame)
            distance = frame_distance[frame]

            #update only the keyframes with handles
            if key == 'keyframe':
                keyframe_point.co[1] += distance[i]
                keyframe_point.handle_right[1] += distance[i]
                keyframe_point.handle_left[1] += distance[i]
                
            elif distance: #update only the handles
                #when using auto handles, update only from one side
                side_auto = get_side_auto(self, obj_bonename, frame, key)

                mp_update_keyframe_handles(self, obj_bonename, keyframe_point, frame, distance[i], 'handle_right', side_auto)
                
                mp_update_keyframe_handles(self, obj_bonename, keyframe_point, frame, distance[i], 'handle_left', side_auto)

            # add keyframes to channels that are missing a frame
        missing_frames = set(frame_distance.keys()).difference(keyframes)
        if not missing_frames:
            continue
        for missing_frame in missing_frames:
            # Reverting to the real frame withou offset before adding the keyframe. The value is the curve's there
            key_time = add_frame_offset(obj, missing_frame, add = True)
            value = fcu.evaluate(key_time)
            if key == 'keyframe':
                value += frame_distance[missing_frame][i]

            keyframe_point = fcu.keyframe_points.insert(key_time, value)

    fcurves.update()

def mp_update_keyframe_handles(self, obj_bonename, keyframe_point, frame, distance, handle, side_auto):
    
    selection = self.bones_selected_handles_r if handle == 'handle_right' else self.bones_selected_handles_l
    #getting the right side handles
    if obj_bonename not in selection:
        return
    if side_auto not in {handle[:8], None}:
        return
    if frame not in selection[obj_bonename]:
        return

    keyframe_handle = getattr(keyframe_point, handle)  
    prev_handle = keyframe_handle.copy()
    obj = bpy.context.view_layer.objects[obj_bonename[0]]
    #getting the avg frame between all the handles
    avg_frame = self.bones_handles_frames[obj_bonename][frame][1] if handle == 'handle_right' else self.bones_handles_frames[obj_bonename][frame][0]
    avg_frame = add_frame_offset(obj, avg_frame, add = True) #reversing frame offset

    factor = abs((avg_frame - keyframe_point.co[0]) / (keyframe_handle[0] - keyframe_point.co[0]))
    
    #getting the value at avg
    handle_avg_value = keyframe_point.co.lerp(keyframe_handle, factor)
    handle_avg_value[1] += distance
    #move back to the previous handle position
    keyframe_handle = keyframe_point.co.lerp(handle_avg_value, 1/factor)

    if self.bones_handles_types[obj_bonename][frame] == 'VECTOR':
        keyframe_point.handle_left_type = 'FREE'
        keyframe_point.handle_right_type = 'FREE'
        self.bones_handles_types[obj_bonename][frame] = 'FREE'        
    setattr(keyframe_point, handle, keyframe_handle)

    if self.bones_handles_types[obj_bonename][frame] == 'AUTO':
        dist_len = abs((keyframe_handle - keyframe_point.co).length / (prev_handle - keyframe_point.co).length)
        other_handle = 'handle_left' if handle == 'handle_right' else 'handle_right'
        other_keyframe_handle = getattr(keyframe_point, other_handle)
        
        other_new_value = align_handles(other_keyframe_handle, keyframe_handle, keyframe_point.co, dist_len)
        setattr(keyframe_point, other_handle, other_new_value)
        
        keyframe_point.handle_left_type = 'ALIGNED'
        keyframe_point.handle_right_type = 'ALIGNED'

def get_side_auto(self, obj_bonename, frame, key):
    '''In case of using automatic handles, and both sides are selected and being moved'''
    if obj_bonename not in self.bones_handles_types:
        return None
    if frame not in self.bones_handles_types[obj_bonename]:
        return None
    if self.bones_handles_types[obj_bonename][frame] != 'AUTO':
        return None
    if obj_bonename in self.bones_selected_handles_r and obj_bonename in self.bones_selected_handles_l:
        if frame in self.bones_selected_handles_r[obj_bonename] and frame in self.bones_selected_handles_l[obj_bonename]:
            return key
        
    return None

def handles_frame_remove(self, obj_bonename, frame):
    handles = [self.bones_selected_handles_l, self.bones_selected_handles_r,
               self.bones_handles_right, self.bones_handles_left]
    for handle in handles:
        if obj_bonename not in handle:
            continue
        #bones_selected_handles r using lists and bones_handles are using dict
        if isinstance(handle[obj_bonename], list):
            if frame in handle[obj_bonename]:
                handle[obj_bonename].remove(frame)
        elif isinstance(handle[obj_bonename], dict):
            del handle[obj_bonename][frame]
            if not len(handle[obj_bonename]):
                del handle[obj_bonename]

def get_avg_handles(handle_side, keys, handles):
    '''Get the average frame and values of all the handles'''
    #get the average of the frames from all the handles on all the location keyframes
    handles_frame_avg = sum(handle[0] for handle in handles)/len(handles)

    new_handles = []
    for keyframe in keys:
        if keyframe is None:
            new_handles.append(None)
            continue

        handle = getattr(keyframe, handle_side)
        try:
            factor = (handles_frame_avg - keyframe.co[0]) / (handle[0] - keyframe.co[0])
        except ZeroDivisionError:
            factor = 1

        new_value = keyframe.co.lerp(handle, factor)
        new_handles.append(new_value[1])

    return handles_frame_avg, new_handles

def get_handle_type(self, obj_bonename, frame, keys):
    
    handles = []
    for key in keys:
        if key is None:
            continue
        handles.append(key.handle_left_type)
        handles.append(key.handle_right_type)

    handle_type = 'FREE' if any([handle in {'FREE', 'VECTOR'}for handle in handles]) else 'AUTO'
    if obj_bonename in self.bones_handles_types:
        self.bones_handles_types[obj_bonename].update({frame: handle_type})
    else:
        self.bones_handles_types.update({obj_bonename : {frame : handle_type}})

class KeyValues:
    '''What the handles need of a keyframe point, copied. The point itself is not held: measuring the blend of a key
    in the NLA inserts and removes keys, and a point held across that can read memory that was freed'''
    __slots__ = ("co", "handle_left", "handle_right", "handle_left_type", "handle_right_type")

    def __init__(self, point):
        self.co = point.co.copy()
        self.handle_left = point.handle_left.copy()
        self.handle_right = point.handle_right.copy()
        self.handle_left_type = point.handle_left_type
        self.handle_right_type = point.handle_right_type

def get_frame_keys(obj, fcurves, path, array_len, frames):
    '''Creating a dict with the keyframe points from all the location channels to be used for the handles'''
    frame_keys = dict() 
    #iterate over the location arrays
    key_fcurves = []
    frames = set(frames)
    #outside tweak mode the keys are played on their own frames
    anim_data = obj.animation_data
    offset = anim_data.use_nla and anim_data.use_tweak_mode and len(anim_data.nla_tracks)
    for i in range(array_len):
        fcu = fcurves.find(data_path = path, index = i)
        if fcu is None:
            continue
        #the times of all the keys are read at once, and only the keys on the frames are looked at
        keyframe_points = fcu.keyframe_points
        key_times = np.empty(len(keyframe_points) * 2)
        keyframe_points.foreach_get('co', key_times)
        for index, frame in enumerate(key_times[::2].tolist()):
            # Rounded like the frames of the keys on the path: a key that a scaled strip plays between two frames
            # is drawn on the nearer one
            frame = round(add_frame_offset(obj, frame) if offset else frame)
            if frame not in frames:
                continue
            keyframe_point = keyframe_points[index]
            if keyframe_point.interpolation != 'BEZIER':
                continue
            if frame not in frame_keys:
                #create an empty handle, in case one of the handles doesn't exist
                frame_keys.update({frame : [None] * array_len})
            frame_keys[frame][i] = KeyValues(keyframe_point)
            key_fcurves.append(fcu)

    return frame_keys, key_fcurves

def handles_as_values(self, obj, bone, path, fcurves, keys, handle_values):
    '''The values of the handles as values of the property, one list for each side. A channel without a key on the
    frame keeps the value of its curve there, and a channel without an F-curve is None (it is taken from the pose
    on the handle's frame). In the NLA a key is blended with what the strips play: a handle shows what its value
    would make of the property on the frame of the key, measured with Blender's own keying'''
    key_time = next(key.co[0] for key in keys if key is not None)
    key_scene = add_frame_offset(obj, key_time)
    transform = path.rsplit('.', 1)[-1]
    curves = [fcurves.find(data_path = path, index = i) for i in range(len(keys))]
    blend = blend_on(self, bone, transform, [fcu for fcu in curves if fcu is not None], key_scene)
    if any(offset is None for offset, factor in blend.values()):
        #where the layer has no influence a handle changes nothing: it stays on the pose of the key's frame
        set_scene_time(bpy.context.scene, key_scene)
        pose = tuple(bone.path_resolve(transform))
    result = []
    for side_values in handle_values:
        values = []
        for i, fcu in enumerate(curves):
            if fcu is None:
                values.append(None)
                continue
            offset, factor = blend[fcu]
            if offset is None:
                values.append(pose[i])
                continue
            value = side_values[i] if keys[i] is not None else fcu.evaluate(key_time)
            values.append(offset + factor * value)
        result.append(values)
    return result

#constraints that turn or scale their owner and never move its head, or an object's origin
HEAD_KEEPING = {'COPY_ROTATION', 'COPY_SCALE', 'DAMPED_TRACK', 'TRACK_TO', 'LOCKED_TRACK', 'LIMIT_ROTATION',
                'LIMIT_SCALE', 'MAINTAIN_VOLUME', 'STRETCH_TO'}

def keeps_head(owner):
    '''True when the owner has constraints that act and none of them can move its head'''
    acting = [constraint for constraint in owner.constraints if not constraint.mute and constraint.influence > 0.0]
    return bool(acting) and all(constraint.type in HEAD_KEEPING for constraint in acting)

def unconstrained_space(self, obj, bone):
    '''The space of the location of the bone or object before its own constraints, from the evaluated pose of its
    parents; None where it does not take them the plain way (local location, inherit rotation, full inherit scale,
    not connected; an object parent)'''
    if not self.posemode:
        #the matrix_basis of an object holds its deltas too: the space is its parent's
        if obj.parent is None:
            return Matrix.Identity(4)
        if obj.parent_type != 'OBJECT':
            return None
        return obj.parent.matrix_world @ obj.matrix_parent_inverse
    rest = bone.bone
    if rest.use_connect or not rest.use_local_location:
        return None
    parent = bone.parent
    if parent is None:
        return obj.matrix_world @ rest.matrix_local
    if not rest.use_inherit_rotation or rest.inherit_scale != 'FULL':
        return None
    return obj.matrix_world @ parent.matrix @ parent.bone.matrix_local.inverted_safe() @ rest.matrix_local

#rounds of correcting a dropped key of a bone whose constraints can move its head
SETTLE_ROUNDS = 8

def moves_head(owner):
    '''True when a constraint of the owner that acts may move its head: the space of its location from the evaluated
    pose is only close then'''
    return any(not constraint.mute and constraint.influence > 0.0 for constraint in owner.constraints) and not keeps_head(owner)

def head_with_location(self, context, obj, bone, location):
    '''Where the head of the bone, or the object, is on the frame the scene stands on with its location set to
    location: evaluated, and the location put back. For a constraint that moves the head in a way no space follows'''
    saved = bone.location.copy()
    bone.location = location
    context.view_layer.update()
    head = obj.matrix_world @ bone.head if self.posemode else obj.matrix_world.translation.copy()
    bone.location = saved
    context.view_layer.update()
    return head

def measured_space(self, context, obj, bone, location, nudge = 0.01):
    '''How the head moves for a change of the location, on the frame the scene stands on, measured with three small
    nudges from location: exact for a constraint that follows the location in proportion (Copy Location at part
    influence, a blended Child Of), close for a limit'''
    location = Vector(location)
    head = head_with_location(self, context, obj, bone, location)
    columns = []
    for i in range(3):
        moved = location.copy()
        moved[i] += nudge
        columns.append((head_with_location(self, context, obj, bone, moved) - head) * (1.0 / nudge))
    return Matrix([[columns[j][i] for j in range(3)] for i in range(3)])

def dropped_point(self, context, obj_bonename, coord):
    '''The world point a key dropped on the drawn coordinate stands for, on the frame the scene stands on'''
    if in_camera_space(self, context):
        return camera_to_world(self, context, obj_bonename, coord)
    return Vector(coord) - item_cursor_offset(self, obj_bonename)

def settle_dropped_keys(self, context, bone, obj_bonename, dropped):
    '''Correct the keys of a bone or object whose own constraints can move its head (Copy Location at part
    influence, a limit, a blended Child Of) until its head is where each key was dropped: in rounds, each with the
    scene evaluated on the key's frame. A correction that does not bring the head closer is taken back, so a key that
    a limit holds stays at the closest place and does not drift. Returns the keys that stayed away from their drop'''
    obj = bone.id_data
    scene = context.scene
    frames = dict.fromkeys(dropped)
    last = dict()
    errors = dict()
    steps = dict()
    spaces = dict()
    for _ in range(SETTLE_ROUNDS):
        corrections = dict()
        taken_back = dict()
        for frame in list(frames):
            scene.frame_set(int(frame))
            head = obj.matrix_world @ bone.head if self.posemode else obj.matrix_world.translation
            error = dropped_point(self, context, obj_bonename, dropped[frame]) - head
            if frame in errors:
                if error.length > errors[frame].length * 0.9:
                    #no closer: the last correction goes back, and the key stays
                    taken_back[frame] = [-value for value in last[frame]]
                    del frames[frame]
                    continue
                #how far the head followed the last change corrects the space along that change (a secant step)
                step = steps[frame]
                answer = errors[frame] - error - spaces[frame] @ step
                #(mathutils has no division of a matrix by a number)
                spaces[frame] = spaces[frame] + Matrix([[answer[i] * step[j] for j in range(3)] for i in range(3)]) * (1.0 / step.dot(step))
            else:
                spaces[frame] = location_space(self, obj, bone).to_3x3()
            errors[frame] = error
            if error.length < 1e-5:
                del frames[frame]
                continue
            steps[frame] = spaces[frame].inverted_safe() @ error
            last[frame] = key_change(self, context, bone, obj_bonename, frame, steps[frame], 'keyframe')
            corrections[frame] = last[frame]
        corrections.update(taken_back)
        if not corrections:
            break
        mp_update_keyframes(self, context, obj_bonename, corrections, 'keyframe')
        if not frames:
            break
    return [frame for frame, error in errors.items() if error.length > 1e-3]

def acting_constraints(owner):
    '''True when a constraint of the owner acts: not muted, with some influence'''
    return any(not constraint.mute and constraint.influence > 0.0 for constraint in owner.constraints)

def handle_share(self, obj_bonename, frame, key):
    '''How much a change of a handle's value moves the curve on the handle's own frame: the weight of that control
    point of its bezier segment at the handle's place in the segment. A handle of a rotation path is drawn on the path
    at its frame, so a drag turns it by the change divided by this. 1 for a key, and for a handle before the first key
    or after the last, where no segment of the curve reaches'''
    if key == 'keyframe':
        return 1.0
    times = self.bones_handles_frames.get(obj_bonename, {}).get(frame)
    keys = sorted(self.mp_bones_keys.get(obj_bonename, []))
    if times is None or frame not in keys:
        return 1.0
    index = keys.index(frame)
    if key == 'handle_r':
        if index + 1 >= len(keys):
            return 1.0
        place = (times[1] - frame) / (keys[index + 1] - frame)
        share = 3 * (1 - place) ** 2 * place
    else:
        if index == 0:
            return 1.0
        place = (times[0] - keys[index - 1]) / (frame - keys[index - 1])
        share = 3 * (1 - place) * place ** 2
    if not 0.0 < place < 1.0:
        return 1.0
    #a handle very close to its key moves the curve little: the share is kept from making the handle jump far
    return max(share, 0.1)

def settle_dropped_turns(self, context, bone, obj_bonename, dropped, key = 'keyframe'):
    '''Correct the rotation keys, or the handles, of a bone on a rotation path until its tail points where each was
    dropped, on the key's frame or the handle's own: in rounds, each with the scene evaluated there. The turn taken
    from the evaluated pose would align the tail if nothing turned it, and a handle moves the curve by its share
    (handle_share); how much of the first turn the tail followed (the gain: the bone's own constraints take a part, and a
    handle that is not a third into its segment moves the curve by another share) scales the next one. A turn that
    does not bring the tail closer is taken back, so a key that a constraint holds stays and does not drift. Returns
    the keys that stayed away from their drop'''
    obj = bone.id_data
    scene = context.scene
    side = {'handle_l' : 0, 'handle_r' : 1}.get(key)
    frames = dict.fromkeys(dropped)
    last = dict()
    angles = dict()
    gains = dict()
    for _ in range(SETTLE_ROUNDS):
        corrections = dict()
        taken_back = dict()
        for frame in list(frames):
            if side is None:
                scene.frame_set(int(frame))
            else:
                #the handle's own frame, between two frames (frame_set evaluates again also on the same time)
                time = self.bones_handles_frames[obj_bonename][frame][side]
                scene.frame_set(math.floor(time), subframe = time - math.floor(time))
            head = obj.matrix_world @ bone.head
            tail = obj.matrix_world @ bone.tail
            aim = dropped_point(self, context, obj_bonename, dropped[frame]) - head
            angle = (tail - head).angle(aim, 0.0)
            if frame in angles:
                if angle > angles[frame] * 0.9:
                    #no closer: the last turn goes back, and the key stays
                    taken_back[frame] = [-value for value in last[frame]]
                    del frames[frame]
                    continue
                #the part of the first full turn the tail followed, kept for the rounds after it: estimated again on
                #every round, the errors of the estimates multiplied and a turn overshot
                if frame not in gains:
                    gains[frame] = min(max(1.0 - angle / angles[frame], 0.05), 2.0)
            angles[frame] = angle
            if angle < 1e-5:
                del frames[frame]
                continue
            turn = get_rotation_difference(key, self, context, bone, obj_bonename, frame)
            if not turn:
                del frames[frame]
                continue
            scale = 1.0 / (gains.get(frame, 1.0) * handle_share(self, obj_bonename, frame, key))
            last[frame] = key_change(self, context, bone, obj_bonename, frame, [value * scale for value in turn], key)
            corrections[frame] = last[frame]
        corrections.update(taken_back)
        if not corrections:
            break
        mp_update_keyframes(self, context, obj_bonename, corrections, key)
        if not frames:
            break
    return [frame for frame, angle in angles.items() if angle > 1e-3]

def location_space(self, obj, bone):
    '''The space the location of the bone or object is in, in world space, on the frame the scene stands on:
    its parents and its rest position. Taken from the evaluated pose, which holds the bone's own constraints: a
    constraint that only turns or scales the bone is left out, the head stays where the location puts it'''
    if keeps_head(bone):
        space = unconstrained_space(self, obj, bone)
        if space is not None:
            return space
    world = obj.matrix_world @ bone.matrix if self.posemode else bone.matrix_world
    return world @ bone.matrix_basis.inverted_safe()

OBJECT_TRANSFORMS = {'location', 'rotation_euler', 'rotation_quaternion', 'rotation_axis_angle', 'scale',
                     'delta_location', 'delta_rotation_euler', 'delta_rotation_quaternion', 'delta_scale'}

def animated_paths(owner):
    '''The data paths of owner that one of its actions, in any strip, or a driver changes'''
    anim_data = getattr(owner, 'animation_data', None)
    if anim_data is None:
        return set()
    actions = {anim_data.action} | {strip.action for strip in animdata.nla_strips(owner)}
    paths = {fcu.data_path for action in actions if action is not None for fcu in animdata.fcurves_of(owner, action)}
    paths.update(fcu.data_path for fcu in anim_data.drivers)
    return paths

def driven_paths(owner):
    anim_data = getattr(owner, 'animation_data', None)
    return {fcu.data_path for fcu in anim_data.drivers} if anim_data is not None else set()

def object_still(obj):
    '''True when the world matrix of obj and of its parents is the same on every frame'''
    while obj is not None:
        if obj.constraints or obj.rigid_body is not None or OBJECT_TRANSFORMS & animated_paths(obj):
            return False
        if obj.parent is not None and obj.parent_type != 'OBJECT':
            return False
        obj = obj.parent
    return True

def frame_scripts():
    '''True when a handler of another add-on or of the file runs on a change of frame: it can move anything'''
    for handlers in (bpy.app.handlers.frame_change_pre, bpy.app.handlers.frame_change_post):
        for handler in handlers:
            module = getattr(handler, '__module__', None) or ''
            if module != ADDON_PACKAGE and not module.startswith(ADDON_PACKAGE + '.'):
                return True
    return False

def still_space(self, context, obj, bone):
    '''The space the location of the bone or the object is in (location_space), when it is the same on every
    frame; None when it may not be. Then the parents and the object are not animated, driven or constrained, in no
    strip either, no IK moves them, and the bone takes its parents' transforms the plain way. Placing a handle or
    dropping a key needs the scene evaluated on its frame otherwise, which is what a release spends its time on in a
    heavy scene. Not in camera space, where the camera can move, and not while a script of another add-on or of the
    file runs on every change of frame'''
    if in_camera_space(self, context) or frame_scripts():
        return None
    if not self.posemode:
        if obj.constraints or obj.rigid_body is not None or not object_still(obj.parent):
            return None
        return unconstrained_space(self, obj, bone)
    if unconstrained_space(self, obj, bone) is None:
        return None
    if not object_still(obj) or animated_paths(obj.data):
        return None
    chain = [bone] + list(bone.parent_recursive)
    if any(pose_bone.constraints for pose_bone in chain):
        return None
    parents = tuple(pose_bone.path_from_id() for pose_bone in chain[1:])
    if parents and any(path.startswith(parents) for path in animated_paths(obj)):
        return None
    own = bone.path_from_id()
    if any(path.startswith(own) for path in driven_paths(obj)):
        return None
    #an IK or spline IK constraint moves the bones of its chain, also when it sits on another bone
    names = {pose_bone.name for pose_bone in chain}
    for pose_bone in obj.pose.bones:
        for constraint in pose_bone.constraints:
            if constraint.type not in {'IK', 'SPLINE_IK'}:
                continue
            moved = [pose_bone] + list(pose_bone.parent_recursive)
            if constraint.chain_count:
                moved = moved[:constraint.chain_count + 1]
            if names.intersection(moved_bone.name for moved_bone in moved):
                return None
    return unconstrained_space(self, obj, bone)

def location_values(self, bone, values):
    '''The location a handle's values give, a channel without an F-curve from the pose. An object's delta location
    moves it as well (its matrix_basis holds the deltas, location_space does not)'''
    location = Vector([bone.location[i] if value is None else value for i, value in enumerate(values)])
    if not self.posemode:
        location += Vector(bone.delta_location)
    return location

def handle_coords(self, obj, bone, values):
    '''The world position of a handle from its values, on the frame the scene stands on'''
    return location_space(self, obj, bone) @ location_values(self, bone, values)

def handle_coords_on(self, context, obj, bone, values, time, space):
    '''The world position of a handle from its values, with the parents and the object on the frame of the handle:
    from space when it is the same on every frame. A channel without an F-curve takes the pose on that frame, which is
    the current one unless the NLA plays it'''
    if space is None or (None in values and not animdata.keys_are_values(obj)):
        set_scene_time(context.scene, time)
        if moves_head(bone):
            #a constraint that moves the head: where it is with the handle's values, evaluated
            return head_with_location(self, context, obj, bone, Vector([bone.location[i] if value is None else value for i, value in enumerate(values)]))
        return handle_coords(self, obj, bone, values)
    return space @ location_values(self, bone, values)

def path_point_at(self, obj_bonename, frame):
    '''The place on the path at a frame between two of its points. The handles of the first and the last key
    lie before and after the path: there the path goes on in the direction of its first or last step'''
    points = self.bones_points[obj_bonename]
    if len(points) < 2:
        return Vector(points[0])
    position = frame - self.avz_frame_start[obj_bonename]
    i = min(max(math.floor(position), 0), len(points) - 2)
    return Vector(points[i]).lerp(Vector(points[i + 1]), position - i)

def get_handles(self, context, only_missing = False):
    '''Getting the coordinates and frames of the handles of the selected keys, and dropping those of the keys that
    are not selected any more. Placing a handle evaluates the scene on its frame, twice for each key. After the keys
    changed every handle is recalculated; only_missing, for a change of the selection, recalculates only the keys
    that have no handles yet'''
    drop_unselected_handles(self)
    if not self.bones_selected_keyframes:
        return
    if not bpy.context.scene.emp.handles:
        return
    scene = bpy.context.scene
    frame_current = scene.frame_current_final
    for obj_bonename, frames in self.bones_selected_keyframes.items():
        if only_missing:
            known = self.bones_handles_right.get(obj_bonename, {})
            frames = [frame for frame in frames if frame not in known]
            if not frames:
                continue
        obj = bpy.context.view_layer.objects[obj_bonename[0]]
        bone = obj.pose.bones[obj_bonename[1]] if self.posemode else obj
        path, array_len = get_fcu_path(context, self.posemode, obj, obj_bonename[1])
        fcurves = animdata.assigned_fcurves(obj)
        space = still_space(self, context, obj, bone) if self.channels == 'HEADS' else None

        #get all the keyframes and handles in a dictionary with rounded frames as the keys
        frame_keys, key_fcurves = get_frame_keys(obj, fcurves, path, array_len, frames)

        #Get the average frame and then the value of the handles in this avg point
        for frame, keys in frame_keys.items():
            
            handles_right = [keyframe.handle_right for keyframe in keys if keyframe is not None]
            handles_left = [keyframe.handle_left for keyframe in keys if keyframe is not None]
            
            handles_right_frame, handle_right_values = get_avg_handles('handle_right', keys, handles_right)
            handles_left_frame, handle_left_values = get_avg_handles('handle_left', keys, handles_left)
            handles_right_frame = add_frame_offset(obj, handles_right_frame, add = False)
            handles_left_frame = add_frame_offset(obj, handles_left_frame, add = False)

            if self.channels == 'HEADS':
                handle_right_values, handle_left_values = handles_as_values(self, obj, bone, path, fcurves, keys, (handle_right_values, handle_left_values))

            get_handle_type(self, obj_bonename, frame, keys)

            if self.channels == 'HEADS':
                #the parents and the object on the frame of the handle
                handle_right_coords = handle_coords_on(self, context, obj, bone, handle_right_values, handles_right_frame, space)
                if in_camera_space(self, context):
                    handle_right_coords = world_to_camera(self, context, obj_bonename, handle_right_coords)
            else:
                # In case of rotation motion path, get only the coordinates of the tail
                # Can eventually do this without using frame_set, just recalculating the subframe
                handle_right_coords = path_point_at(self, obj_bonename, handles_right_frame)

            if self.channels == 'HEADS':
                #Getting the coordinates for the Left handles
                handle_left_coords = handle_coords_on(self, context, obj, bone, handle_left_values, handles_left_frame, space)
                if in_camera_space(self, context):
                    handle_left_coords = world_to_camera(self, context, obj_bonename, handle_left_coords)
            else:
                # In case of rotation motion path, get only the coordinates of the tail. The points of the path are
                # in world space already
                handle_left_coords = path_point_at(self, obj_bonename, handles_left_frame)

            # Add the Cursor offset (in camera space it is added on the way into the camera's view)
            if self.channels == 'HEADS':
                if not in_camera_space(self, context) and self.cursor_offset:
                    coords_cursor_offset(bone, handle_right_coords)
                    coords_cursor_offset(bone, handle_left_coords)

            #update the coordinates of the handles
            if obj_bonename in self.bones_handles_left:
                
                self.bones_handles_right[obj_bonename].update({frame : handle_right_coords})
                self.bones_handles_left[obj_bonename].update({frame : handle_left_coords})
                self.bones_handles_frames[obj_bonename].update({frame : (handles_left_frame, handles_right_frame)})
                #get the relation between the keyframe frames and the handle frames
            else:
                self.bones_handles_right.update({obj_bonename : {frame : handle_right_coords}})
                self.bones_handles_left.update({obj_bonename : {frame : handle_left_coords}})
                self.bones_handles_frames.update({obj_bonename : {frame : (handles_left_frame, handles_right_frame)}})              
    
    if scene.frame_current_final != frame_current:
        scene.frame_set(int(frame_current), subframe = frame_current%1)
        
    coords_2d_update(self, bpy.context)
    return

def mp_handles_on_off(self, context):
    '''Turn on or off motion path handles'''
    
    if self.mp_handles == context.scene.emp.handles:
        return
    
    if context.scene.emp.handles:
        get_handles(self, context)
    else:
        #reset all the handle values when turning off
        self.bones_handles_right = dict()
        self.bones_handles_left = dict()
        self.bones_selected_handles_r = dict()
        self.bones_selected_handles_l = dict()
        self.bones_handles_frames = dict()
        self.coords2d_handles_r = dict()
        self.coords2d_handles_l = dict()
    
    self.update = True
    anim_tools.redraw_areas(['VIEW_3D'])
    self.mp_handles = context.scene.emp.handles
