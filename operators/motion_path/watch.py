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

"""Noticing what changed outside the tool: keys, layers, names, the frame range, interpolation."""

import bpy
import numpy as np
import copy
from ...core import quiet
from .state import flags, serialize_dict
from .channels import (
    add_frame_offset, get_current_bones_keys, get_frame_range, get_layer_properties, turn_nfr_on,
    update_avz_frame_start,
)
from .coords import coords_2d_update, update_keyframe_coords
from .velocity import calculate_velocities
from .handles import get_handles, handles_frame_remove, update_mp_handle_types
from .points import get_mp_points, update_mp_points

def mp_set_interpolation(self, context, event):
    
    if flags.interpolation:
        #with no key selected the choice applies to nothing
        frames = update_mp_handle_types(self, context, flags.interpolation) or []
        if frames:
            #remove handles that are not bezier anymore
            if flags.interpolation != 'BEZIER':
                for obj_bonename in self.mp_bone_names:
                    for frame in frames:
                        handles_frame_remove(self, obj_bonename, frame)

            update_mp_points(self, context, frames)
            calculate_velocities(self, context)
            update_keyframe_coords(self)
            #a key that is bezier again gets its handles back
            if flags.interpolation == 'BEZIER':
                get_handles(self, context, only_missing = True)
            #get current bones keys to avoid recalculation of path points
            self.current_bones_keys = get_current_bones_keys(self, context)
        flags.interpolation = None
        self.update = True
        
    if event.type != 'T' or event.value != 'PRESS' or not self.ctrl:
        return
    self.ctrl = False
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.type != 'VIEW_3D':
                continue
            if  area.width > event.mouse_x > area.x and  area.y + area.height > event.mouse_y > area.y:
                context.window_manager.popup_menu(draw_interpolation_menu, title = 'Set Interpolation')
                return

def mp_set_handle_type(self, context, event):
    
    if flags.handle_type:
        frames = update_mp_handle_types(self, context, flags.handle_type)
        if not frames:
            #with no key selected the choice applies to nothing, also not to a key selected later
            flags.handle_type = None
            return False
        update_mp_points(self, context, frames)
        calculate_velocities(self, context)
        update_keyframe_coords(self)
        #get current bones keys to avoid recalculation of path points
        self.current_bones_keys = get_current_bones_keys(self, context)
        flags.handle_type = None
        self.update = True
        return True
        
    if event.type != 'V' or event.value != 'PRESS':
        return False
    if not self.bones_selected_keyframes:
        return False
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.type != 'VIEW_3D':
                continue
            if  area.width > event.mouse_x > area.x and  area.y + area.height > event.mouse_y > area.y:
                context.window_manager.popup_menu(draw_handle_type_menu, title = 'Set Keyframe Handle Type')
                return True

def draw_handle_type_menu(self, context):
    '''Draw the menu for the handle types of the selected keyframes'''
    layout = self.layout
    layout.prop(context.scene.emp, 'handle_types', expand = True)

def draw_interpolation_menu(self, context):
    layout = self.layout
    layout.prop(context.scene.emp, 'interpolation', expand = True)

def update_handle_type_prop(self, context):
    '''updating handle type when the property is being selected'''
    flags.handle_type = self.handle_types

def update_interpolation_prop(self, context):
    flags.interpolation = self.interpolation

def update_frame_range_type(self, context):
    '''Updating depends on the frame range selected'''

    scene = context.scene
    emp = context.scene.emp
    # If motion path is not turned on then skip it
    if not emp.motion_path:
        return

    clear_frame_range_owner()

    if self.frame_range == 'MANUAL':
        update_manual_frame_range(self, context)        
        return
    
    # When using scene frame range then subscribe to the scene frame range
    if self.frame_range == 'SCENE':
        subscribe_to_scene_frame_range(scene)
    else:
        flags.frame_range_update = True

@quiet.update_callback
def update_manual_frame_range(self, context):

    if self.frame_start > self.frame_end:
        self.frame_start = self.frame_end
    if self.frame_start > self.frame_end:
        self.frame_end = self.frame_start

    # In the first time it's activated frame end has value of 0 and it will get the scene frame range
    scene = context.scene
    if not self.frame_end:
        quiet.write(self, 'frame_start', scene.frame_start if not scene.use_preview_range else scene.frame_preview_start)
        quiet.write(self, 'frame_end', scene.frame_end if not scene.use_preview_range else scene.frame_preview_end)
    
    flags.frame_range_update = True

def update_scene_frame_range():
    flags.frame_range_update = True

def clear_frame_range_owner():
    if flags.frame_range_owner is not None:
        bpy.msgbus.clear_by_owner(flags.frame_range_owner)
        flags.frame_range_owner = None

def subscribe_to_scene_frame_range(scene):
    '''subscribe_to_frame_end and frame preview end'''

    flags.frame_range_owner = object()

    subscriptions = {"frame_start", "frame_end", "frame_preview_start", "frame_preview_end","use_preview_range" }

    for subscribe in subscriptions:
        
        bpy.msgbus.subscribe_rna(
        key=scene.path_resolve(subscribe, False),
        owner=flags.frame_range_owner,
        args=(),
        notify=update_scene_frame_range,)

    update_scene_frame_range()

def mp_frame_range_change(self, context):
    '''Updating the motion path when changing the frame range'''
    
    if not flags.frame_range_update:
        return False
    flags.frame_range_update = False

    scene = context.scene
    emp = scene.emp

    nfr = context.preferences.edit.use_negative_frames
    frames = []

    #update all the frame ranges and types
    for obj_bonename in self.mp_bone_names:
        objname, bonename = obj_bonename
        obj = context.view_layer.objects[objname]
        avz_mp = obj.pose.animation_visualization.motion_path if self.posemode else obj.animation_visualization.motion_path
        
        frame_start, frame_end = get_frame_range(scene, obj)  

        #Negative frame range, needs to be checked in case frame start is minus
        
        prev_frame_start = self.avz_frame_start.get(obj_bonename)#[obj_bonename]
        prev_frame_end = self.frame_end[obj_bonename]
        
        #apply the property to all the settings
        if (frame_start != self.frame_start[obj_bonename] or frame_end != self.frame_end[obj_bonename]):
            self.frame_start[obj_bonename] = frame_start # = emp['frame_start']
            self.frame_end[obj_bonename] = frame_end # = emp['frame_end']
            self.frame_range_type = emp.frame_range #= avz_mp.range
            self.use_preview_range = scene.use_preview_range
            update_avz_frame_start(self, context, obj_bonename)
            turn_nfr_on(context.preferences, self.avz_frame_start[obj_bonename])
            avz_mp.frame_start = frame_start
            avz_mp.frame_end = frame_end

        if obj_bonename not in self.bones_points:
            continue

        #update the begining of the motion path
        if self.avz_frame_start[obj_bonename] != prev_frame_start:
            if self.avz_frame_start[obj_bonename] > prev_frame_start:
                remove_points = self.avz_frame_start[obj_bonename] - prev_frame_start
                self.bones_points[obj_bonename] = self.bones_points[obj_bonename][remove_points:]
                update_keyframe_coords(self)

            elif self.avz_frame_start[obj_bonename] < prev_frame_start:
                extra_points = np.zeros((abs(prev_frame_start - self.avz_frame_start[obj_bonename]), 3))
                self.bones_points[obj_bonename] = np.concatenate((extra_points, self.bones_points[obj_bonename]))
                frames += list(range(self.avz_frame_start[obj_bonename], (prev_frame_start)))

         #update the end of the motion path
        if self.frame_end[obj_bonename] != prev_frame_end:
            if self.frame_end[obj_bonename]  < prev_frame_end:
                remove_points = prev_frame_end - self.frame_end[obj_bonename]
                self.bones_points[obj_bonename] = self.bones_points[obj_bonename][:-remove_points]
                update_keyframe_coords(self)

            elif self.frame_end[obj_bonename] > prev_frame_end:
                extra_frames = self.frame_end[obj_bonename] - prev_frame_end
                extra_points = np.zeros((abs(extra_frames), 3))
                self.bones_points[obj_bonename] = np.concatenate((self.bones_points[obj_bonename], extra_points))
                frames += (range(prev_frame_end, self.frame_end[obj_bonename]))
    
    if context.preferences.edit.use_negative_frames != nfr: 
        context.preferences.edit.use_negative_frames = nfr

    if frames:
        update_mp_points(self, context, frames, fr_update = True)
        update_keyframe_coords(self)
        calculate_velocities(self, context)

    self.update = True
    
    return True

def compare_bone_keys(self,context, event):
    '''check if the keyframe values were changed'''
    
    if not flags.anim_update:
        return False

    current_bones_keys = get_current_bones_keys(self, context)
    if self.current_bones_keys == current_bones_keys:
        return False
    if not current_bones_keys:
        return False
    if not self.current_bones_keys:
        return False
    frames = []
    skip = True

    for obj_bonename, values in self.current_bones_keys.items():
        if obj_bonename not in current_bones_keys:
            # object might have not been selected, then just continue and eventually skip
            continue
        if self.current_bones_keys[obj_bonename] == current_bones_keys[obj_bonename]:
            continue
        skip = False

        if not len(current_bones_keys[obj_bonename]) and len(self.current_bones_keys[obj_bonename]):
            continue
        if len(current_bones_keys[obj_bonename]) and not len(self.current_bones_keys[obj_bonename]):
            continue
        
        #creating a new 2D array, with frames and then values
        old_array = np.stack((values[::2], values[1::2]))
        new_array = np.stack((current_bones_keys[obj_bonename][::2], current_bones_keys[obj_bonename][1::2]))

        # Detect first and last frames if they moved on the timeline update the whole path
        old_first_frame, old_last_frame = round(old_array[0][0]), round(old_array[0][-1])
        new_first_frame, new_last_frame = round(new_array[0][0]), round(new_array[0][-1])

        if round(old_first_frame) != round(new_first_frame) or round(old_last_frame) != round(new_last_frame):
            frames = []
            flags.frame_range_update = True
            continue
        
        if old_array.shape[1] != new_array.shape[1]:
            #checking if frames were added or removed
            old_array_indices = np.where(np.isin(old_array[0], new_array[0], invert=True))[0]
            new_array_indices = np.where(np.isin(new_array[0], old_array[0], invert=True))[0]

            #checking if frames were added or removed
            old_array_indices = np.where(np.isin(old_array[0], new_array[0], invert=True))[0]
            new_array_indices = np.where(np.isin(new_array[0], old_array[0], invert=True))[0]

            #Getting all the new frames
            frames = [old_array[0][i] for i in old_array_indices]
            frames += [new_array[0][i] for i in new_array_indices]
        else:
            #Checking if any values or frames were changed
            #finding the difference between the arrays
            diff_values = np.round(old_array[1], decimals = 3) - np.round(new_array[1], decimals = 3)
            diff_frames = np.round(old_array[0], decimals = 2) - np.round(new_array[0], decimals = 2)
            #checking if there are values or frames that are not 0 after substraction
            i_values = np.nonzero(diff_values)
            i_frames = np.nonzero(diff_frames)
            #flatten the array
            frames = np.union1d(new_array[0][i_frames[0]], new_array[0][i_values[0]])

        obj = context.view_layer.objects[obj_bonename[0]]
        frames = list(map(lambda frame: add_frame_offset(obj, frame), frames))

    if skip:
        return False
    
    self.initial_keyframe_coords = copy.deepcopy(self.bones_keyframes_coords)
        
    if len(frames):
        update_mp_points(self, context, frames, None, None)
    else:
        get_mp_points(self, context)
        #the handles of keys next to the changed ones change too
        get_handles(self, context)

    calculate_velocities(self, context)
    update_keyframe_coords(self)
    coords_2d_update(self, context)
    self.current_bones_keys = current_bones_keys
    # Update the drawing
    self.update = True

    #update selected keyframes in case they were removed
    for obj_bonename, selected_frames in self.bones_selected_keyframes.items():
        key_frames = set(self.mp_bones_keys[obj_bonename])
        if not set(selected_frames).issubset(key_frames):
            for frame in selected_frames:
                if frame not in key_frames:
                    self.bones_selected_keyframes[obj_bonename].remove(frame)
                    handles_frame_remove(self, obj_bonename, frame)
                    #store selected keyframes in a property because of undo/redo
                    context.scene.emp.selected_keyframes = serialize_dict(self.bones_selected_keyframes)
                    
    return True

def compare_obj_layers(self, context, event):
    '''redraw motion path if layer properties changed'''
    def refresh_motion_path(old_bones_keys):
        get_mp_points(self, context)
        update_frame_offsets(self, context, old_bones_keys)
        update_keyframe_coords(self)
        get_handles(self, context)
        calculate_velocities(self, context)
        # Get the coords of the keyframes
        coords_2d_update(self, context)
        self.update = True

    if not flags.layers_update:
        return
    flags.layers_update = False
    obj = context.object
    if not obj.animation_data:
        return
    if not obj.animation_data.use_nla:
        if len(self.obj_layer_properties):
            refresh_motion_path(self.mp_bones_keys)
            self.obj_layer_properties = []
        return
    if not len(obj.animation_data.nla_tracks):
        return
    if event.value not in {'NOTHING', 'RELEASE'} and event.type not in {'INBETWEEN_MOUSEMOVE', 'MOUSEMOVE', self.select_mouse}:
        return

    if self.obj_layer_properties:
        #Action is the first item, checking if it was changed on layer change
        if context.object.animation_data.action != self.obj_layer_properties[0]:
            self.bones_selected_keyframes = dict() 
            self.bones_selected_handles_r = dict()
            self.bones_selected_handles_l = dict()
    
    obj_layer_properties = get_layer_properties(self.items)
    if self.obj_layer_properties == obj_layer_properties:
        return
    old_bones_keys = self.mp_bones_keys.copy()

    refresh_motion_path(old_bones_keys)
    self.obj_layer_properties = obj_layer_properties

def update_frame_offsets(self, context, old_bones_keys):
    '''update all the frame offsets for selected keyframes'''

    for obj_bonename, frames in self.bones_selected_keyframes.items():
        obj = context.view_layer.objects[obj_bonename[0]]
        #create a dictionary with the old as keys and new frames as values
        old_new_frames = dict(zip(old_bones_keys[obj_bonename], self.mp_bones_keys[obj_bonename]))
        
        self.bones_selected_keyframes[obj_bonename] = [old_new_frames.get(frame) for frame in frames]
        
        keyframe_coords = self.bones_keyframes_coords[obj_bonename]
        self.bones_keyframes_coords[obj_bonename] = {old_new_frames.get(frame) : coords  for frame, coords in keyframe_coords.items()}

        if obj_bonename in self.bones_selected_handles_l:
            handles_l = self.bones_selected_handles_l[obj_bonename]
            self.bones_selected_handles_l[obj_bonename] = [old_new_frames.get(frame) for frame in handles_l]
        if obj_bonename in self.bones_selected_handles_r:
            handles_r = self.bones_selected_handles_r[obj_bonename]
            self.bones_selected_handles_r[obj_bonename] = [old_new_frames.get(frame) for frame in handles_r]

def clear_names_owner():
    if flags.names_owner is not None:
        bpy.msgbus.clear_by_owner(flags.names_owner)
        flags.names_owner = None

def subscribe_to_names(emp):
    '''subscribe_to_object and bone names in case they were changed by the user'''
    flags.names_owner = object()

    subscribe_object = (bpy.types.Object, 'name')
    subscribe_posebone = (bpy.types.PoseBone, 'name')
    subscribe_bone = (bpy.types.Bone, 'name')

    for subscribe in [subscribe_object, subscribe_posebone, subscribe_bone]:
        
        bpy.msgbus.subscribe_rna(
        key=subscribe,
        owner=flags.names_owner,
        args=(),
        notify=update_names,)

def update_names():
    flags.names_update = True

def check_bone_names(self, context):
    #check if the object or bone name was changed
    if not flags.names_update:
        return
    flags.names_update = False

    changed = False
    for i, obj_bonename in enumerate(self.mp_bone_names):
        obj_name, bonename = obj_bonename
        #find the object name if it was changed
        if obj_name not in context.view_layer.objects:
            for obj in context.view_layer.objects:
                if 'atb_mp_name' not in obj.keys():
                    continue
                if obj['atb_mp_name'] == obj_name:
                    self.mp_bone_names[i] = (obj.name, bonename)
                    update_dictionaries_keys(self, (obj.name, bonename), obj_bonename)
                    obj['atb_mp_name'] = obj.name
                    break
            changed = True
        else:
            obj = context.view_layer.objects[obj_name]
        
        if obj is None:
            continue

        if not self.posemode:
            continue

        #check if bone names were changed
        if bonename not in obj.pose.bones:
            for bone in obj.pose.bones:
                if 'atb_mp_name' not in bone.keys():
                    continue
                if bone['atb_mp_name'] == bonename:
                    #if it found the old name in the property then update all the attributes with the new name
                    self.mp_bone_names[i] = (obj.name, bone.name)
                    update_dictionaries_keys(self, (obj.name, bone.name), obj_bonename)
                    bone['atb_mp_name'] = bone.name
                    break
            changed = True
                
    return changed

def update_dictionaries_keys(self, new_names, old_names):
    '''update all the attributes with the new object and bone names, replacing the dict keys but keeping the values
    using this when name of objects or bones was changed'''
    
    dicts_to_update = [self.bones_points, self.mp_bones_keys, self.frame_start, self.frame_end, self.avz_frame_start, self.bones_keyframes_coords,
    self.bones_selected_keyframes,self.bones_selected_handles_r, self.bones_selected_handles_l, self.bones_handles_right,
    self.bones_handles_left, self.bones_handles_frames, self.bones_handles_types, self.mp_bones_keys, self.current_bones_keys,
    self.camspace_points, self.batch_line, self.batch_points, self.batch_keyframes, self.batch_selected]

    # Adding the bone names from the 2d dictionaries where bone_frame is inside the values
    dicts_to_update += list(self.coords2d_bones_frames.values())
    dicts_to_update += list(self.coords2d_handles_r.values())
    dicts_to_update += list(self.coords2d_handles_l.values())

    # Perform the update for each dictionary
    for d in dicts_to_update:
        if old_names not in d:
            continue
        d[new_names] = d.pop(old_names)

########################################################################################################################
