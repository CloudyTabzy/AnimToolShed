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
from ...core import animdata
import math
import operator
from mathutils import Vector
from mathutils import Matrix
from .channels import add_frame_offset, get_fcu_path
from .coords import coords_2d_update, coords_cursor_offset

def handles_selection_clear(self):
    self.bones_selected_handles_l.clear()
    self.bones_selected_handles_r.clear()
    self.bones_handles_right.clear()
    self.bones_handles_left.clear()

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

def get_distance(key, self, context, bone, obj_bonename, frame):
    '''get the distance between the initial coordinates and the current one and convert to local matrix distance'''
    # parent_frame = None
    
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
        
    if bone.parent:
        if handle_frame:
            # handle_frame = add_frame_offset(bone.id_data, handle_frame, add = True)
            if handle_frame != context.scene.frame_current_final:
                handle_subframe, handle_frame = math.modf(handle_frame)
                context.scene.frame_set(int(handle_frame), subframe = handle_subframe)
        parent_matrix = bone.parent.matrix if self.posemode else bone.parent.matrix_world
    else:
        parent_matrix = Matrix.Identity(4)
    
    matrix_diff = self.matrix_diff[obj_bonename]

    # Converting the distance loc_coord - self.initial_coord to local space distance
    distance =  (parent_matrix.inverted() @  matrix_diff.inverted() @ loc_coord) - (parent_matrix.inverted()  @ matrix_diff.inverted() @ initial_coord)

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
    
    if frame != context.scene.frame_current_final:
        subframe, new_frame = math.modf(frame)
        
        scene.frame_set(int(new_frame), subframe = subframe)

    # --- step 1: target orientation ---
    
    head   = obj.matrix_world @ pb.head
    # Adding the offset from the cursor offset in case it was turned on
    if 'mp_cursor_offset' in pb.keys():
        head += Vector(pb['mp_cursor_offset'])

    target = (loc_coord - head).normalized()

    bone_world = obj.matrix_world @ pb.matrix
    y_axis = (bone_world.to_3x3() @ Vector((0,1,0))).normalized()

    q = y_axis.rotation_difference(target)

    target_world = q.to_matrix().to_4x4() @ bone_world
    target_world.translation = head
    target_pose = obj.matrix_world.inverted() @ target_world

    # --- step 2: delta rotation ---
    
    parent_matrix = pb.parent.matrix if pb.parent else Matrix.Identity(4)
    matrix_diff = self.matrix_diff[obj_bonename]

        
    current_rot = parent_matrix.inverted() @  matrix_diff.inverted() @ pb.matrix
    target_rot  = parent_matrix.inverted() @  matrix_diff.inverted() @ target_pose
    
    if len(pb.rotation_mode) == 3:
        current_rot = Vector(current_rot.to_euler(pb.rotation_mode))
        target_rot = Vector(target_rot.to_euler(pb.rotation_mode))
    else:
        current_rot = current_rot.to_quaternion()
        target_rot = target_rot.to_quaternion()
    
    # Get the difference between the rotation to the current one
    diff_rot = target_rot - current_rot

    return diff_rot

def update_mp_handle_types(self, context, handle_value):
    '''update the values of the handles types from the motion path'''
    if not self.bones_selected_keyframes:
        return
    update_frames = []
    for obj_bonename, frames in self.bones_selected_keyframes.items():
        objname, bonename = obj_bonename
        obj = context.view_layer.objects[objname]
        fcurves = animdata.assigned_fcurves(obj)
        path, array_len = get_fcu_path(context, self.posemode, obj, bonename)
        
        for i in range(array_len):
            fcu = fcurves.find(data_path = path, index = i)
            if fcu is None:
                continue
            for keyframe_point in fcu.keyframe_points:
                frame = round(keyframe_point.co[0])
                frame = add_frame_offset(obj, frame)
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
    
    # for obj_bonename in self.bones_selected_keyframes.keys():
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
            # frame = round(keyframe_point.co[0], 2)
            frame = keyframe_point.co[0]
            frame = round(add_frame_offset(obj, frame, add = False))
            # if frame not in self.bones_selected_keyframes[obj_bonename]:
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
        # missing_frames = set(self.bones_selected_keyframes[obj_bonename]).difference(keyframes)
        missing_frames = set(frame_distance.keys()).difference(keyframes)
        if not missing_frames:
            continue
        for missing_frame in missing_frames:
            value = fcu.evaluate(missing_frame)
            if key == 'keyframe':
                value += frame_distance[missing_frame][i]

            # Reverting to the real frame withou offset before adding the keyframe
            missing_frame = add_frame_offset(obj, missing_frame, add = True)
            keyframe_point = fcu.keyframe_points.insert(missing_frame, value)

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

        # multiply_factor = round(keyframe.co[0])/keyframe.co[0]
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

def get_frame_keys(obj, fcurves, path, array_len, frames):
    '''Creating a dict with the keyframe points from all the location channels to be used for the handles'''
    frame_keys = dict() 
    #iterate over the location arrays
    key_fcurves = []
    for i in range(array_len):
        fcu = fcurves.find(data_path = path, index = i)
        if fcu is None:
            continue
        for keyframe_point in fcu.keyframe_points:
            frame = keyframe_point.co[0]
            # Subframes will be disabled because they don't exist inside the rounded keyframes
            frame = round(add_frame_offset(obj, frame),2)
            if frame not in frames:
                continue
            if keyframe_point.interpolation != 'BEZIER':
                continue
            if frame not in frame_keys:
                #create an empty handle, in case one of the handles doesn't exist
                frame_keys.update({frame : [None] * array_len})
            frame_keys[frame][i] = keyframe_point
            key_fcurves.append(fcu)

    return frame_keys, key_fcurves

def add_layer_to_handles(obj, path, frame, handle_right_values, handle_left_values):
    if not obj.animation_data.use_nla:
        return handle_right_values, handle_left_values
    if not obj.animation_data.use_tweak_mode and obj.animation_data.action:
        if obj.animation_data.action_influence == 1 and obj.animation_data.action_blend_type == 'REPLACE':
            return handle_right_values, handle_left_values
        
    blend_types = {'REPLACE' : operator.add, 'ADD' : operator.add, 'COMBINE' : operator.add, 'SUBTRACT' : operator.sub, 'MULTIPLY' : operator.mul}
    value_add = Vector((0, 0, 0))
    handle_right_diff = Vector((0, 0, 0))
    handle_left_diff = Vector((0, 0, 0))
    
    for track in obj.animation_data.nla_tracks:
        if track.mute:
            continue
        for strip in track.strips:
            if strip.mute:
                continue
            fcurves = animdata.fcurves_of(obj, strip.action)
            for i in range(3):
                fcu = fcurves.find(data_path = path, index = i)
                if fcu is None:
                    continue
                
                #get the difference value between the keyframe and the handle, and add the overall values to it
                if strip.action == obj.animation_data.action:
                    handle_right_diff[i] = handle_right_values[i] - fcu.evaluate(frame)
                    handle_left_diff[i] = handle_left_values[i] - fcu.evaluate(frame)
                
                influence = strip.influence if strip.use_animated_influence else 1

                value_add[i] = handles_add_to_value(value_add[i], fcu, frame, influence, strip.blend_type, blend_types)
                    
    #In case not in tweak mode and there is an action on top of all the tracks
    if not obj.animation_data.use_tweak_mode and obj.animation_data.action:
        fcurves = animdata.assigned_fcurves(obj)
        
        for i in range(3):
            fcu = fcurves.find(data_path = path, index = i)
            if fcu is None:
                continue
            #get the difference value between the keyframe and the handle, and add the overall values to it
            handle_right_diff[i] = handle_right_values[i] - fcu.evaluate(frame)
            handle_left_diff[i] = handle_left_values[i] - fcu.evaluate(frame)
            value_add[i] = handles_add_to_value(value_add[i], fcu, frame, obj.animation_data.action_influence, obj.animation_data.action_blend_type, blend_types)
            
    handle_right_values = handle_right_diff + value_add 
    handle_left_values = handle_left_diff + value_add
                    
    return handle_right_values, handle_left_values

def handles_add_to_value(value_add, fcu, frame, influence, blend_type, blend_types):
                
    if blend_type =='REPLACE':
        value_add = value_add * (1 - influence) + fcu.evaluate(frame) * influence
    else:
        value_add = blend_types[blend_type](value_add, fcu.evaluate(frame) * influence)
            
    return value_add

def get_handles(self, context):
    '''Getting the coordinates and frames of the handles'''
    if not self.bones_selected_keyframes:
        return
    if not bpy.context.scene.emp.handles:
        return
    scene = bpy.context.scene
    frame_current = scene.frame_current_final
    for obj_bonename, frames in self.bones_selected_keyframes.items():
        obj = bpy.context.view_layer.objects[obj_bonename[0]]
        bone = obj.pose.bones[obj_bonename[1]] if self.posemode else obj
        path, array_len = get_fcu_path(context, self.posemode, obj, obj_bonename[1])
        fcurves = animdata.assigned_fcurves(obj)

        #get all the keyframes and handles in a dictionary with rounded frames as the keys
        # frame_keys = get_frame_keys(obj, fcurves, path, array_len, frames)
        frame_keys, key_fcurves = get_frame_keys(obj, fcurves, path, array_len, frames)

        #Get the average frame and then the value of the handles in this avg point
        for frame, keys in frame_keys.items():
            
            # frame = add_frame_offset(obj, frame)
            handles_right = [keyframe.handle_right for keyframe in keys if keyframe is not None]
            handles_left = [keyframe.handle_left for keyframe in keys if keyframe is not None]
            
            handles_right_frame, handle_right_values = get_avg_handles('handle_right', keys, handles_right)
            handles_left_frame, handle_left_values = get_avg_handles('handle_left', keys, handles_left)
            handles_right_frame = add_frame_offset(obj, handles_right_frame, add = False)
            handles_left_frame = add_frame_offset(obj, handles_left_frame, add = False)

            if self.channels == 'HEADS':
                if None in keys:
                    #if a keyframe is missing then get the array from the matrix basis
                    handle_right_values = [bone.matrix_basis.translation[i] if key is None else handle_right_values[i] for i, key in enumerate(keys)]
                    handle_left_values = [bone.matrix_basis.translation[i] if key is None else handle_left_values[i] for i, key in enumerate(keys)]
                handle_right_values, handle_left_values = add_layer_to_handles(obj, path, frame, handle_right_values, handle_left_values)

            get_handle_type(self, obj_bonename, frame, keys)

            if self.channels == 'HEADS':
                scene.frame_set(int(handles_right_frame), subframe = handles_right_frame % 1)
                bone_right_matrix = bone.matrix.copy() if self.posemode else bone.matrix_world.copy()
                bone_right_matrix_basis = bone.matrix_basis.copy()
                if self.camera_space:
                    cam = context.scene.camera
                    bone_right_matrix = bone_right_matrix @ cam.matrix_world.inverted()
                    bone_right_matrix_basis = bone_right_matrix_basis @ cam.matrix_world.inverted()
                handle_right_coords = bone_right_matrix @ bone_right_matrix_basis.inverted() @ Vector(handle_right_values) 
            else:
                # In case of rotation motion path, get only the coordinates of the tail
                # Can eventually do this without using frame_set, just recalculating the subframe
                handle_r_i = int(handles_right_frame) - self.avz_frame_start[obj_bonename]
                right_coord = Vector(self.bones_points[obj_bonename][handle_r_i])
                next_coord = Vector(self.bones_points[obj_bonename][handle_r_i+1])
                handle_right_coords = right_coord.lerp(next_coord, handles_right_frame % 1)
                # handle_right_coords = bone.tail.copy()

            if self.channels == 'HEADS':
                #Getting the coordinates for the Left handles
                scene.frame_set(int(handles_left_frame), subframe = handles_left_frame % 1)
                bone_left_matrix = bone.matrix.copy() if self.posemode else bone.matrix_world.copy()
                bone_left_matrix_basis = bone.matrix_basis.copy()                    
                handle_left_coords = bone_left_matrix @ bone_left_matrix_basis.inverted() @ Vector(handle_left_values) 
            else:
                # In case of rotation motion path, get only the coordinates of the tail
                handle_l_i = int(handles_left_frame) - self.avz_frame_start[obj_bonename]
                left_coord = Vector(self.bones_points[obj_bonename][handle_l_i])
                prev_coord = Vector(self.bones_points[obj_bonename][handle_l_i+1])
                handle_left_coords = left_coord.lerp(prev_coord, handles_left_frame % 1)
                # handle_left_coords = bone.tail.copy()

            if self.posemode:
                handle_right_coords =  obj.matrix_world @ handle_right_coords
                handle_left_coords = obj.matrix_world @ handle_left_coords

            # Add Camera or Cursor offsets
            if self.channels == 'HEADS':
                if self.camera_space:
                    i = round(frame - self.avz_frame_start[obj_bonename])
                    scene.frame_set(int(frame), subframe = frame % 1)
                    # Getting the offset from the actual world space position to remove from the handles
                    cam_space_offset = bone.matrix.translation - Vector(self.bones_points[obj_bonename][i])
                    handle_right_coords -= cam_space_offset
                    handle_left_coords -= cam_space_offset

                elif self.cursor_offset:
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
