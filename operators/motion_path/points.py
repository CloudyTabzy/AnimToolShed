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

"""Sampling the path points from the animation."""

import bpy
from ...core import animdata
import math
from mathutils import Vector
from mathutils import Matrix
import numpy as np
from .channels import (
    add_frame_offset, available_for_update, frame_range_reset, get_fcu_path, get_next_frame,
    get_previous_frame, restrict_range, update_mp_bones_keys,
)
from .coords import add_cursor_offset, coords_2d_update, update_keyframe_coords
from .handles import get_handles

def add_distance_to_cyclic(self, frame, i, obj_bonename, distance):

    if obj_bonename in self.bones_cyclic:
        return
    if frame == self.mp_bones_keys[obj_bonename][-1]:
        self.bones_points[obj_bonename][i:] = self.initial_bones_points[obj_bonename][i:] + distance
    elif frame == self.mp_bones_keys[obj_bonename][0]:
        self.bones_points[obj_bonename][:i] = self.initial_bones_points[obj_bonename][:i] + distance

def add_distance_to_points(self, obj_bonename, frames_distance):
    '''Adding the distance to the inbetween frames '''

    for frame, distance in frames_distance.items():
        frame_index = self.mp_bones_keys[obj_bonename].index(frame)
        current_i = round(frame - self.avz_frame_start[obj_bonename])
        
        if frame_index: # Make sure it's a positive index
            # Get previous keyframe if it was not assigned during prop
            prev_key = round(self.mp_bones_keys[obj_bonename][frame_index -1], 2)
            if prev_key < 0:
                continue
            
            prev_dist = frames_distance[prev_key] if prev_key in frames_distance else Vector((0,0,0))
            prev_frames = int(frame - prev_key)
            
            prev_i = round(prev_key - self.avz_frame_start[obj_bonename])

            #Linear distribution of the points until the previous keyframe
            added_array = np.linspace(prev_dist, distance, prev_frames, endpoint=False)

            #apply the keyframe position
            if len(self.bones_points[obj_bonename][prev_i :current_i]) != len(added_array):
                continue
            self.bones_points[obj_bonename][prev_i :current_i] = self.initial_bones_points[obj_bonename][prev_i :current_i] + added_array
        
        #Interpolatin for the next keyframe
        if (frame_index + 1) >= len(self.mp_bones_keys[obj_bonename]):
            continue
        next_key = round(self.mp_bones_keys[obj_bonename][frame_index + 1], 2)
        #if the next keyframe is also being moved then skip it
        if next_key in frames_distance : #and frame in self.bones_selected_keyframes[obj_bonename]
            continue
        next_frames = int(next_key - frame)
        next_i = round(next_key - self.avz_frame_start[obj_bonename])

        #Linear distribution of the points until the next keyframe
        added_array = np.linspace(distance, Vector((0,0,0)), next_frames, endpoint=False)

        if len(self.bones_points[obj_bonename][current_i : next_i]) != len(added_array):
            continue
        self.bones_points[obj_bonename][current_i : next_i] = self.initial_bones_points[obj_bonename][current_i : next_i] + added_array

def check_frame_change(self, context):
    # Checking for frame change, updating here because modal operator is not updated during frame change
    if self.frame_current == context.scene.frame_current_final:
        return
    
    self.frame_current = context.scene.frame_current_final

    if self.camera_space:
        keyframe_coords = self.bones_keyframes_coords.copy()
        for obj_bonename in self.mp_bone_names:
            add_camera_space(self, context, obj_bonename)
        
        update_keyframe_coords(self)
        
        # updating handles offset
        for obj_bonename, frames_coords in self.bones_handles_left.items():
            for frame, coords in frames_coords.items():
                offset = Vector(self.bones_keyframes_coords[obj_bonename][frame] - keyframe_coords[obj_bonename][frame])
                coords += offset
                self.bones_handles_right[obj_bonename][frame] += offset

        coords_2d_update(self, context)

    self.update = True

def repeat_mp_difference(self, obj_bonename, repeat, difference, length, start, end, mod):

    for r in range(1, repeat + 1):
        #the index of the points where the values are being added
        start_repeat = start + length  * r
        end_repeat = end + length * r
        if end_repeat < 0:
            continue
        if start_repeat < 0:
            #the cyclic starts before 0, reseting to 0 and slicing it from the difference
            difference = difference[-start_repeat:]
            start_repeat = 0
            # continue
        
        diff_add = difference
        
        # Ensure the frame range is within the restriced range
        if mod.use_restricted_range:
            frame_start_repeat = start_repeat + self.avz_frame_start[obj_bonename]
            frame_end_repeat =  end_repeat + self.avz_frame_start[obj_bonename]
            
            adjusted_start = max(frame_start_repeat, mod.frame_start)
            adjusted_end = min(frame_end_repeat, mod.frame_end + 1)
            if not mod.frame_start < adjusted_start  < mod.frame_end and not mod.frame_start < adjusted_end < mod.frame_end:
                continue
            
            # adding the restricted frames to the frame range
            start_adjust =  round(adjusted_start - frame_start_repeat)
            end_adjust = round(frame_end_repeat - adjusted_end)
            start_repeat = int(round(start_repeat + start_adjust))
            end_repeat = int(round(end_repeat - end_adjust))
             #matching the difference array length to the restricted frame range
            diff_add = difference[max(0, start_adjust) : max(0, len(diff_add) - end_adjust)]

        if len(self.bones_points[obj_bonename][start_repeat : end_repeat]) != len(diff_add):
            #in case the cyclic is not complete and the last repeat is missing some frames from the difference array
            i = len(self.bones_points[obj_bonename][start_repeat : end_repeat]) - len(diff_add)
            diff_add = diff_add[:i]

        # Debug logging
        # print(f"Repeat #{r}: start={start_repeat}, end={end_repeat}, diff_add={len(diff_add)} end-start {end_repeat - start_repeat}")

        self.bones_points[obj_bonename][start_repeat : end_repeat] += diff_add

def get_cyclic_modifiers(self, context, obj, obj_bonename):

    objname, bonename = obj_bonename
    fcurves = animdata.assigned_fcurves(obj)
    path, array_len = get_fcu_path(context, self.posemode, obj, bonename)
    
    modifiers = []
    #get all the cyclic modifiers
    for i in range(array_len):
        fcu = fcurves.find(data_path = path, index = i)
        if fcu is None:
            continue
        if not len(fcu.modifiers):
            continue
        for mod in fcu.modifiers:
            if mod.type != 'CYCLES' or mod.mute:
                continue
            #Influence works in a strange way, recalcuating the whole path in this case
            if mod.use_influence and mod.influence < 1:
                return 
            #Blend mode works in a strange way, recalcuating the whole path in this case
            if mod.use_restricted_range:
                if mod.blend_in or mod.blend_out:
                    return
            #Currently including only none and repeat
            if mod.mode_before not in {'NONE', 'REPEAT'} or mod.mode_after not in {'NONE', 'REPEAT'}:
                return
            
            modifiers.append(mod)

    self.bones_cyclic.update({obj_bonename : modifiers})
    # if modifiers:# and available_for_update(modifiers):
    #     self.bones_cyclic.update({obj_bonename : modifiers})
    # elif obj_bonename in self.bones_cyclic:
    #     del self.bones_cyclic[obj_bonename]

def update_mp_points(self, context, frames, included = None, key = None, coord_3d = None, fr_update = False):
    '''change the frame range for the motion path to update only specific points'''
    frame_range = []
    # self.bones_cyclic = dict()

    def get_i_keyframe_and_modifiers():
        #get all the keyframes from all the arrays and check what is the last previous and next value
        fcurves = animdata.assigned_fcurves(obj)
        path, array_len = get_fcu_path(context, self.posemode, obj, bonename)
        
        #get all the cyclic modifiers
        for i in range(array_len):
            fcu = fcurves.find(data_path = path, index = i)
            if fcu is None:
                continue
            if len(fcu.modifiers):
                for mod in fcu.modifiers:
                    if mod.type != 'CYCLES' or mod.mute:
                        continue
                    
                    #Influence works in a strange way, recalcuating the whole path in this case
                    if mod.use_influence and mod.influence < 1:
                        get_mp_points(self, context)
                        return True
                    #Blend mode works in a strange way, recalcuating the whole path in this case
                    if mod.use_restricted_range:
                        if mod.blend_in or mod.blend_out:
                            get_mp_points(self, context)
                            return True
                    #Currently including only none and repeat
                    if mod.mode_before not in {'NONE', 'REPEAT'} or mod.mode_after not in {'NONE', 'REPEAT'}:
                        get_mp_points(self, context)
                        return True
                    
                    modifiers.append(mod)

            if not len(fcu.keyframe_points):
                continue
            keyframes = np.zeros(len(fcu.keyframe_points)*2)
            # keyframes = [0]* (len(fcu.keyframe_points)*2)
            fcu.keyframe_points.foreach_get('co', keyframes)
            #get the frames with the frame offset
            keyframes = list(map(lambda frame: add_frame_offset(obj, frame), keyframes[::2]))
            i_keyframes.update({i : keyframes})

        self.bones_cyclic.update({obj_bonename : modifiers})
        # if modifiers:
        #     
        # elif obj_bonename in self.bones_cyclic:
        #     del self.bones_cyclic[obj_bonename]

        return False
    
    def restore_points_before_cyclic():
        # Moving points back to the initial coords before adding cyclic
        if key != 'keyframe':
            return
        if obj_bonename not in self.bones_cyclic:
            return
        frames_negative_dist = dict()

        for frame, distance in self.frames_distance[obj_bonename].items():
            restore_point =  round(frame - self.avz_frame_start[obj_bonename])
            # if obj_bonename in self.bones_cyclic:
            #restoring previous points before repeating them in cyclic fcurves back to the initial coordinates
            self.bones_points[obj_bonename][restore_point] -= distance

            # Creates a copy of frame distance going backward
            frames_negative_dist.update({frame : distance * -1})

        add_distance_to_points(self, obj_bonename, frames_negative_dist)

    def get_prev_next_keyframes(frame_range):
        # Checking for the next and previous keyframes to get the frame range that needs to be updated
        for keyframes in i_keyframes.values():
            keyframes = np.round(keyframes)
            for frame in frames:

                prev_keyframe = get_previous_frame(frame, keyframes)
                
                #get frames that are pre first keyframe
                if frame < keyframes[0]:
                    prev_keyframe = frame
                    
                next_keyframe = get_next_frame(frame, keyframes)

                frame_range.append(prev_keyframe)
                frame_range.append(next_keyframe)

        return frame_range
    
    def add_distance_before_after(self, obj_bonename):
        '''Add distance before the first frame and after the last keyframe'''
        if key in {'handle_r', 'handle_l'}:
            return

        if obj_bonename not in self.mp_bones_keys:
            return

        if obj_bonename in self.bones_cyclic:
            return
        
        first = self.mp_bones_keys[obj_bonename][0]
        last = self.mp_bones_keys[obj_bonename][-1]
        first_last = [first, last] if first != last else [first]
        #all the keyframes that has distance restored used for inbetween frames
        for frame in first_last:
            if frame not in frames:
                continue
            restore_point =  round(frame - self.avz_frame_start[obj_bonename])
            coord = self.bones_points[obj_bonename][restore_point]
            # initial_coords = stored_bones_points[obj_bonename][restore_point : restore_point+3]
            if coord is None:
                continue
            if self.initial_keyframe_coords is None or obj_bonename not in self.initial_keyframe_coords:
                continue

            distance = coord - self.initial_keyframe_coords[obj_bonename][frame]

            if first == last and restore_point-1:
                # If there is only one keyframe which is the first and last Blender will still create
                # A motion path with the previous frame, so it needs to be restored before adding all the start and end points
                prev_initial = stored_bones_points[obj_bonename][restore_point-1]
                self.bones_points[obj_bonename][restore_point-1] = prev_initial

            #Adding the distance to the rest of the points before and after the first keys
            if frame == first:
                #adding distance to all frames before the first keyframe
                # length = restore_point # // 3
                # distance_array = np.tile(np.array(distance), round(length))
                self.bones_points[obj_bonename][:restore_point] += distance #distance_array

            if frame == last:
                #adding distance to all frames after the last keyframe
                remaining_points = self.bones_points[obj_bonename][restore_point+1:]
                if len(remaining_points) > 0:
                    # length = len(remaining_points)#//3
                    # distance_array = np.tile(np.array(distance), round(length))
                    # remaining_points += distance_array
                    remaining_points += distance
                
    for obj_bonename, keys in self.mp_bones_keys.items():
        objname, bonename = obj_bonename
        obj = context.view_layer.objects[objname]
        
        avz_mp = obj.pose.animation_visualization.motion_path if self.posemode else obj.animation_visualization.motion_path
        
        #Skip cyclic when the update frames are before or after the actual animation (when updating frame range)
        if fr_update:
            avz_mp.frame_start = min(frames)
            avz_mp.frame_end = max(frames) + 1
            continue
        
        if included:
            if obj_bonename not in included:
                continue
        
        modifiers = []
        # Storing previous status of modifiers for comparison
        prev_modifiers = self.bones_cyclic.get(obj_bonename)
        i_keyframes = dict()
        
        if get_i_keyframe_and_modifiers():
            return
        
        #if it's only partly cyclic then recalculate the whole motion path
        if not available_for_update(modifiers) or modifiers != prev_modifiers:
            get_mp_points(self, context)
            return
        
        get_prev_next_keyframes(frame_range)
        
        #usually breaks when selecting a layer with no keyframes
        if not frame_range or (min(frame_range), max(frame_range)) == (self.avz_frame_start[obj_bonename], self.frame_end[obj_bonename]):
            get_mp_points(self, context)
            return
        
        # restore_points_before_cyclic()

        #Temporarly change the frame range around the modified keyframes
        temp_start = min(frame_range) 
        temp_end = max(frame_range) #adding one frame to include the last frame in the calculation
        
        if temp_start < self.avz_frame_start[obj_bonename]:
            temp_start = self.avz_frame_start[obj_bonename]
                
        if temp_end > self.frame_end[obj_bonename]:
            temp_end = self.frame_end[obj_bonename]
        
        avz_mp.frame_start = round(temp_start)
        avz_mp.frame_end = round(temp_end)

    # cyclic_points = copy.deepcopy(self.bones_points)
    #creating a copy for cyclic points to be used after the distance array was added to the first and last keys
    if hasattr(self, 'initial_bones_points'):
        stored_bones_points = self.initial_bones_points
    else:
        stored_bones_points = self.bones_points.copy()

    # Storing also the camera space coordinates separatly
    if self.camera_space:
        stored_cam_space = self.camspace_points.copy()
    get_mp_points(self, context, included) #Recalculating the new points#
    
    #Merge new frames with previous frames
    for obj_bonename in self.mp_bones_keys.keys():
        if included:
            if obj_bonename not in included:
                continue
        objname, bonename = obj_bonename
        obj = context.view_layer.objects[objname]
        avz_mp = obj.pose.animation_visualization.motion_path if self.posemode else obj.animation_visualization.motion_path
        
        #start and end points
        # Need to add solution for negative points
        start_p = avz_mp.frame_start - self.avz_frame_start[obj_bonename]
        end_p = avz_mp.frame_end - self.avz_frame_start[obj_bonename] + 1
        if end_p > len(stored_bones_points[obj_bonename]):
            end_p = len(stored_bones_points[obj_bonename])

        if self.bones_points[obj_bonename].shape[0] != stored_bones_points[obj_bonename][start_p : end_p].shape[0]:
            #checking if length is not equal and recalculating the whole path if it's not
            print(f'length is not equal for {obj_bonename}')
            print(f'selected objects {context.selected_objects} bones {context.selected_pose_bones}')
            print(f'self.bones_points {self.bones_points[obj_bonename].shape[0]} stored_bones_points {stored_bones_points[obj_bonename][start_p : end_p].shape[0]}')
            frame_range_reset(self, context)
            get_mp_points(self, context, included)
            return
        
        #Get the difference between the old points and the new points to use in cyclic modifier
        # difference = self.bones_points[obj_bonename] - stored_bones_points[obj_bonename][start_p : end_p]
        
        if self.camera_space:
            stored_cam_start = stored_cam_space[obj_bonename][:start_p]
            stored_cam_end = stored_cam_space[obj_bonename][end_p:]
            self.camspace_points[obj_bonename] = np.concatenate((stored_cam_start, self.camspace_points[obj_bonename], stored_cam_end))
            add_camera_space(self, context, obj_bonename)
        else:
            restored_start = stored_bones_points[obj_bonename][:start_p]
            restored_end = stored_bones_points[obj_bonename][end_p:]
            self.bones_points[obj_bonename] = np.concatenate((restored_start, self.bones_points[obj_bonename], restored_end))

        difference = self.bones_points[obj_bonename][start_p : end_p] - stored_bones_points[obj_bonename][start_p : end_p]

        add_distance_before_after(self, obj_bonename)

        #skip if not cyclic
        if not obj_bonename in self.bones_cyclic or fr_update:
            continue
        if not len(self.bones_cyclic[obj_bonename]):
            continue

        end_key = max(self.mp_bones_keys[obj_bonename])
        start_key = min(self.mp_bones_keys[obj_bonename])
        length = round(end_key - start_key)

        if not length:
            continue

        mod = self.bones_cyclic[obj_bonename][0]
        
        if start_key < self.avz_frame_start[obj_bonename]:
            start_key = self.avz_frame_start[obj_bonename]
        
        repeat_after = math.ceil((self.frame_end[obj_bonename] - end_key)//length)
        repeat_before = math.ceil((start_key - self.avz_frame_start[obj_bonename])//length)

        # checking if it starts or finish earlier based on the cyclic settings
        cycles_before = mod.cycles_before
        if cycles_before:
            if repeat_before > cycles_before:
                repeat_before = cycles_before
        elif mod.mode_before == 'NONE':
            repeat_before = 0
        
        cycles_after = mod.cycles_after
        if cycles_after:
            if repeat_after > cycles_after:
                repeat_after = cycles_after
        elif mod.mode_after == 'NONE':
            repeat_after = 0        
        
        #getting the point for the restrict frame range
        restrict_start_point = round(mod.frame_start - self.avz_frame_start[obj_bonename])
        restrict_end_point = round(mod.frame_end - self.avz_frame_start[obj_bonename]) + 1
        
        #Restoring cyclic animation before distance array was added to all the before and after values
        start_after_cyclic = round(end_key - self.avz_frame_start[obj_bonename]) + 1
        end_after_cyclic = round(start_after_cyclic + length  * (repeat_after -1 )) + 1

        end_before_cyclic  = round(start_key - self.avz_frame_start[obj_bonename])
        start_before_cyclic = round(end_before_cyclic - length  * (repeat_before))

        #Add the difference to cyclic before
        if avz_mp.frame_end != self.frame_end[obj_bonename]:
            #Apply the restrict range
            if mod.use_restricted_range:
                start_after_cyclic, end_after_cyclic = restrict_range(start_after_cyclic, end_after_cyclic, restrict_start_point, restrict_end_point)
            # cyclic_points
            self.bones_points[obj_bonename][start_after_cyclic : end_after_cyclic] = stored_bones_points[obj_bonename][start_after_cyclic : end_after_cyclic]
            repeat_mp_difference(self, obj_bonename, repeat_after, difference[1:], length, start_p + 1, end_p, mod)
        
        #Add the difference to cyclic after
        if avz_mp.frame_start != self.avz_frame_start[obj_bonename]:
            
            #Apply the restrict range
            if mod.use_restricted_range:
                start_before_cyclic, end_before_cyclic = restrict_range(start_before_cyclic, end_before_cyclic, restrict_start_point, restrict_end_point)

            #Make sure the start index is not 0
            start_before_cyclic = max(0, start_before_cyclic)

            #Restore the original cyclic points before adding the difference
            self.bones_points[obj_bonename][start_before_cyclic : end_before_cyclic] = stored_bones_points[obj_bonename][start_before_cyclic : end_before_cyclic]
            repeat_mp_difference(self, obj_bonename, repeat_before, difference[:-1], -length, start_p, end_p -1, mod)
    
    #update the handles
    get_handles(self, context)
    frame_range_reset(self, context)

def get_mp_points(self, context, included = None):
    '''Using Blender's motion path to get the points for the editable motion path'''
    # print('get_mp_points')
    #add a timer while recalculting the motion path to avoid issues with g hotkey
    # self.timer_tick_counter = 0
    # self.timer = context.window_manager.event_timer_add(0.1, window=context.window)
    active_obj = context.view_layer.objects.active
    emp = context.scene.emp
    #Check for the current selection and change to the relevant selection if necessery
    #check this as a set since the bone order can change when another object is active
    if context.selected_pose_bones and self.posemode:
        selected_items = {(bone.id_data.name, bone.name) for bone in context.selected_pose_bones}
    elif context.selected_objects and not self.posemode:
        selected_items = {(obj.id_data.name, obj.name) for obj in context.selected_objects}
    else:
        selected_items = None

    # If the current frame is on subframe then switch to to a rounded frame, otherwise
    # Blender will create the motion path on one step from this subframe
    if context.scene.frame_subframe:
        context.scene.frame_set(round(context.scene.frame_current))

    #if the bone selection is changed then update the selection before running blender motion paths
    if set(self.mp_bone_names) != selected_items:
        if selected_items:
            for obj_bonename in selected_items:
                objname, bonename = obj_bonename
                obj = context.view_layer.objects[objname]
                context.view_layer.objects.active = obj
                if self.posemode:
                    obj.pose.bones[bonename].select = False
                else:
                    obj.select_set(False)

        for obj_bonename in self.mp_bone_names:
            objname, bonename = obj_bonename
            if included:
                if obj_bonename not in included:
                    continue
            obj = context.view_layer.objects[objname]
            context.view_layer.objects.active = obj
            if self.posemode:
                obj.pose.bones[bonename].select = True
            else:
                obj.select_set(True)

    #Iterating first over the objects and then over the bones
    for obj_bonename in self.mp_bone_names:
        # Check if the bone is supposed to be included
        if included:
            if obj_bonename not in included:
                continue
        objname, bonename = obj_bonename
        obj = context.view_layer.objects[objname]
        
        #blender also creates motion path per active object
        context.view_layer.objects.active = obj
        #Always using MANUAL because we are sampling every time separate chuncks
        range_type = 'MANUAL'

        avz_mp = obj.pose.animation_visualization.motion_path if self.posemode else obj.animation_visualization.motion_path
        if avz_mp.use_camera_space_bake != emp.camera_space :
            avz_mp.use_camera_space_bake = emp.camera_space

        if self.posemode:
            bpy.ops.pose.paths_calculate(range = range_type, bake_location = emp.channels)
        else:
            bpy.ops.object.paths_calculate(range = range_type)

    #Get all the point values from all the bones in the obj from Blender's motion path
    for obj_bonename in self.mp_bone_names:
        if included:
            if obj_bonename not in included:
                continue
        objname, bonename = obj_bonename
        obj = context.view_layer.objects[objname]
        context.view_layer.objects.active = obj
        if self.posemode and bonename not in obj.pose.bones:
            continue
        item = obj.pose.bones[bonename] if self.posemode else obj
        if item.motion_path is None:
            continue
        
        length = len(item.motion_path.points)*3
        points = np.zeros(length)
        item.motion_path.points.foreach_get('co', points)
        self.bones_points.update({obj_bonename : points.reshape(-1, 3)})
        
        update_camera_space(self, context, obj, obj_bonename)

        add_cursor_offset(self, context, obj_bonename, item)
        #get the frames from the keyframes sorted
        update_mp_bones_keys(self, item, obj_bonename)

    if self.posemode:
        bpy.ops.pose.paths_clear(only_selected=False)
    else:
        bpy.ops.object.paths_clear(only_selected=False)
        
    #select back the bones
    if set(self.mp_bone_names) != selected_items:
        if selected_items:
            for obj_bonename in selected_items:
                objname, bonename = obj_bonename
                obj = context.view_layer.objects[objname]
                if self.posemode:
                    obj.pose.bones[bonename].select = True
                else:
                    obj.select_set(True)

        for obj_bonename in self.mp_bone_names:
            if selected_items and obj_bonename in selected_items:
                continue
            objname, bonename = obj_bonename
            obj = context.view_layer.objects[objname]
            # context.view_layer.objects.active = obj
            if self.posemode:
                obj.pose.bones[bonename].select = False
            else:
                obj.select_set(False)
    
    context.view_layer.objects.active = active_obj

    if self.posemode:
        bpy.ops.pose.paths_clear(only_selected=False)
    else:
        bpy.ops.object.paths_clear(only_selected=False)


    #If it was originally on subframe then move back to the subframe
    if self.frame_current != context.scene.frame_current_final:
        context.scene.frame_set(int(self.frame_current), subframe = self.frame_current %1)

def check_camera_space(self, context, emp):
    '''Switch to camera space once it's turned on'''
    
    if self.camera_space == emp.camera_space:
        return False
    if not context.scene.camera:
        return False
    
    self.camera_space = emp.camera_space
    get_mp_points(self, context)
    update_keyframe_coords(self)
    coords_2d_update(self, context)
    self.update = True
    return True

def add_camera_space(self, context, obj_bonename):
    # Adding the camera matrix to the vectors
    cam = context.scene.camera

    # Adding the camera matrix to the vectors
    M_cam = np.array(cam.matrix_world, dtype=np.float32)
    R = np.array(M_cam[:3, :3], dtype=np.float32)
    T = np.array(M_cam[:3, 3], dtype=np.float32)

    self.bones_points[obj_bonename] = self.camspace_points[obj_bonename] @ R.T + T

def update_camera_space(self, context, obj, obj_bonename):

    # Switching to camera space
    avz_mp = obj.pose.animation_visualization.motion_path if self.posemode else obj.animation_visualization.motion_path
    if not avz_mp.use_camera_space_bake:
        return

    # Storing the original camera space points
    self.camspace_points[obj_bonename] = self.bones_points[obj_bonename].copy()

    add_camera_space(self, context, obj_bonename)

def matrix_differece(self, context):
    '''get the difference between the world matrix and the basis matrix in local space, for converting point distance to keyframes distance'''
    self.matrix_diff = dict()

    if self.posemode:
        for bone in context.selected_pose_bones:
            obj = bone.id_data
            parent_matrix = bone.parent.matrix if bone.parent else Matrix.Identity(4)
            
            #make sure the matrix is not zero to be able to invert it
            matrix_basis_inverted = bone.matrix_basis.inverted() if bone.matrix_basis.determinant() else Matrix.Identity(4)
            
            matrix_diff =  obj.matrix_world @ bone.matrix @ matrix_basis_inverted @ parent_matrix.inverted()
            self.matrix_diff.update({(bone.id_data.name, bone.name) : matrix_diff})
             #to get the new world matrix use bone.parent.matrix @ matrix_diff @ bone.matrix_basis and then get the translation
    else:
        for obj in context.selected_objects:
            parent_matrix = obj.parent.matrix_world if obj.parent else Matrix.Identity(4)
            
            #make sure the matrix is not zero to be able to invert it
            matrix_basis_inverted = obj.matrix_basis.inverted() if obj.matrix_basis.determinant() else Matrix.Identity(4)
            
            matrix_diff =  obj.matrix_world @ matrix_basis_inverted @ parent_matrix.inverted()
            self.matrix_diff.update({(obj.id_data.name, obj.name) : matrix_diff})
