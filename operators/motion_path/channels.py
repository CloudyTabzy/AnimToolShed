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

"""Reading the animation: channels, F-curve paths, key frames and the frame range."""

import bpy
from .. import anim_tools
from ...core import animdata
import numpy as np
import bisect

def get_transform_channel(posemode, context, posebone):
    '''Get the transform channel for the motion path'''
    if posemode:
        # Getting path depending on the channel settings in the motion path
        if context.scene.emp.channels == 'HEADS':
            transform = 'location'
        else:
            # Get the rotation channel depending the rotation mode
            rot_mod = posebone.rotation_mode
            transform = anim_tools.rot_mode_to_channel(rot_mod)
    else:
        transform = 'location'

    return transform

def get_fcu_path(context, posemode, obj, bonename):
    '''get the datapath of the location, check if it's a bone or object'''
    if posemode:
        posebone = obj.pose.bones[bonename]
        bone_path = posebone.path_from_id()
        # Getting path depending on the channel settings in the motion path
        transform = get_transform_channel(posemode, context, posebone)

        path = bone_path + '.' + transform
    else:
        path = 'location'

    array_len = 4 if path.endswith('rotation_quaternion') or path.endswith('rotation_axis_angle') else 3

    return path, array_len

def get_keyframe_locations(self, keyframe_coords):
    ''' get a list with the average of all the keyframe world locations'''
    
    locations = []
    for obj_bonename, frames in self.bones_selected_keyframes.items():
        for frame in frames:
            locations.append(keyframe_coords[obj_bonename][frame])
            
    return locations

def add_frame_offset(obj, frame, add = False):
    '''Adding strip offset'''
    anim_data = obj.animation_data
    if not anim_data.use_nla or not anim_data.use_tweak_mode:
        return frame
    if not len(anim_data.nla_tracks):
        return frame
    #without add: the scene frame on which a key is played. With add: where a scene frame is stored
    return anim_data.nla_tweak_strip_time_to_scene(frame, invert = add)

def get_previous_frame(frame, frames):
    # Getting the previous Previous frame
    prev_i = bisect.bisect_left(frames, frame)
    if prev_i:
        prev_i -= 1 
    prev_neighbor = frames[prev_i]

    return prev_neighbor

def get_next_frame(frame, frames):
    # Getting the previous neighbor frame
    next_i = bisect.bisect_right(frames, frame)
    if next_i >= len(frames):
        next_neighbor = frame
    else:
        next_neighbor = frames[next_i]

    return next_neighbor

def turn_nfr_on(preferences, start):
    '''Motion path doesnt draw negative frames if it's turned off and we are using MANUAL'''
    edit = preferences.edit
    nfr = edit.use_negative_frames

    #if it's already turned on
    if start >= 0 or nfr:
        return nfr

    edit.use_negative_frames = True

    return nfr

def get_frame_range(scene, obj):
    '''Get the frame range values depending on the frame range type'''
    emp = scene.emp
    if emp.frame_range  == 'SCENE':
        frame_start = scene.frame_start if not scene.use_preview_range else scene.frame_preview_start
        frame_end = scene.frame_end if not scene.use_preview_range else scene.frame_preview_end
    elif emp.frame_range  == 'KEYS_ALL':
        frame_start = int(obj.animation_data.action.frame_range[0])
        frame_end = int(obj.animation_data.action.frame_range[1])
    elif emp.frame_range == 'MANUAL':
        frame_start = emp.frame_start
        frame_end = emp.frame_end
    elif emp.frame_range == 'AROUND':
        # scene_start = scene.frame_start if not scene.use_preview_range else scene.frame_preview_start
        # scene_end = scene.frame_end if not scene.use_preview_range else scene.frame_preview_end
        keys_start = int(obj.animation_data.action.frame_range[0])
        keys_end = int(obj.animation_data.action.frame_range[1])
        frame_start = keys_start # max([scene_start, keys_start])
        frame_end = keys_end # min([scene_end, keys_end])

    return frame_start, frame_end

def update_mp_bones_keys(self, item, obj_bonename):
    '''Updating the list of motion path keyframes in a dictionary'''

    transform = get_transform_channel(self.posemode, bpy.context, item)

    frames_with_offset = map(lambda frame: round(add_frame_offset(item.id_data, frame)), get_bone_keyframes(item, transform)[::2])
    frames_with_offset = sorted(set(frames_with_offset))

    #Limiting the frames inside manual range
    if self.frame_range_type == 'MANUAL':
        frame_start, frame_end = self.frame_start[obj_bonename], self.frame_end[obj_bonename]
        frames_with_offset = [frame for frame in frames_with_offset if frame_start <= frame <= frame_end]

    self.mp_bones_keys.update({obj_bonename : frames_with_offset})

def update_avz_frame_start(self, context, obj_bonename):
    '''an extra start property in case the motion path starts between keyframes and is cyclic
    I need to calculate everything coming from the keyframe'''
    objname, bonename = obj_bonename
    obj = context.view_layer.objects[objname]
    
    item = obj.pose.bones[bonename] if self.posemode else obj
    
    # if obj_bonename in self.mp_bones_keys:
    #     frames = sorted(set(self.mp_bones_keys[obj_bonename]))
    # else:
    update_mp_bones_keys(self, item, obj_bonename)
    # update_keyframe_coords(self)
    frames = self.mp_bones_keys[obj_bonename]
    frame_start = self.frame_start[obj_bonename]
    #in case there is no keyframes
    if not frames:
        self.avz_frame_start.update({obj_bonename: frame_start})
        return
        
    
    if self.frame_start[obj_bonename] in frames:
        self.avz_frame_start.update({obj_bonename: frame_start}) 
        return
    
    i = bisect.bisect_left(frames, frame_start)
    
    avz_frame_start = round(frames[i-1]) if i else round(frames[i])
    
    #this should apply only when it's smaller then the actual frame start
    if avz_frame_start > frame_start:
        avz_frame_start = frame_start
    
    self.avz_frame_start.update({obj_bonename: avz_frame_start})

def frame_range_reset(self, context):
    ''' Get the original frame range back to Blender's motion path '''
    obj_bonenames = {obj_bonename for obj_bonename in self.mp_bones_keys.keys()}
    for obj_bone in obj_bonenames:
        obj = context.view_layer.objects[obj_bone[0]] 
        avz_mp = obj.pose.animation_visualization.motion_path if self.posemode else obj.animation_visualization.motion_path
        avz_mp.frame_start = self.avz_frame_start[obj_bone]
        avz_mp.frame_end = self.frame_end[obj_bone]

def available_for_update(modifiers):
    '''check if the values of the modifiers are equal'''
    if not len(modifiers): 
        return True
    if len(modifiers) < 3:
        return False
    props = ['cycles_after', 'cycles_before', 'frame_end', 'frame_start', 'mode_after', 'mode_before','use_restricted_range']
    #list of all the dictionaries
    mod_dicts = []
    
    for mod in modifiers:
        mod_props = dict()
        for prop in props:
            value = getattr(mod, prop)
            mod_props.update({prop : value})
        mod_dicts.append(mod_props)
    if mod_dicts[0] == mod_dicts[1] == mod_dicts[2]:
        return True
    else:
        return False

def restrict_range(start_cyclic, end_cyclic, restrict_start_point, restrict_end_point):
    if start_cyclic < restrict_start_point:
        start_cyclic = restrict_start_point
    if end_cyclic > restrict_end_point:
        end_cyclic = restrict_end_point
    if end_cyclic < restrict_start_point or restrict_start_point > restrict_end_point:
        start_cyclic = end_cyclic = 0
    
    return start_cyclic, end_cyclic

def find_fcu_group(obj, path):
    '''find the fcurve group '''
    fcurves_container = animdata.channelbag_of(obj, animdata.assigned_action(obj))
    if fcurves_container is None:
        return None
    for group in fcurves_container.groups:
        for channel in group.channels:
            if path == channel.data_path:
                return group
    return None

def get_layer_properties(items):
    '''get all the layer properties to check if something has changed'''
    for item in items:
        obj = item.id_data
        layer_properties = []
        if not obj.animation_data.use_nla:
            return layer_properties
        if not obj.animation_data.use_tweak_mode and obj.animation_data.action:
            if obj.animation_data.action_influence == 1 and obj.animation_data.action_blend_type == 'REPLACE':
                return layer_properties
        if not len(obj.animation_data.nla_tracks):
            return layer_properties
        
        layer_properties.append(obj.animation_data.action)
        track_props = {'is_solo', 'mute'}
        for track in obj.animation_data.nla_tracks:
            layer_properties.append(track)
            for prop in track_props:
                layer_properties.append(prop)
            if track.mute:
                continue
            for strip in track.strips:
                layer_properties.append(strip)
                for prop in dir(strip):
                    value = getattr(strip, prop)
                    if not isinstance(value, int) and not isinstance(value, float) and not isinstance(value, bool):
                        continue
                    if strip.is_property_readonly(prop):
                        continue
                    layer_properties.append(value)
                
    #get custom frame range property from anim layers addon
    if hasattr(obj, 'Anim_Layers') and hasattr(obj, 'als') and len(obj.Anim_Layers):
        layer = obj.Anim_Layers[obj.als.layer_index]
        if hasattr(layer, 'frame_range'):
            layer_properties.append(layer.frame_range)
        elif hasattr(layer, 'custom_frame_range'):
            layer_properties.append(layer.custom_frame_range)
        
    return layer_properties

def get_mp_items(self):
    '''Get the objects or bones that are included in the motion path
    since it's getting broken when using undo'''
    if self.posemode:
        self.items = [bpy.data.objects[objname].pose.bones[bonename] for objname, bonename in self.mp_bone_names]
    else:
        self.items = [bpy.data.objects[objname] for objname, bonename in self.mp_bone_names]

def get_current_bones_keys(self, context):
    '''create the dictionary from the current selected bones keyframes values to compare and check if they changed.
    the keyframes include all channels and bezier handle values'''
    #if we are currently moving the selection with motion path, then we just need to check the location keyframes
    current_selected_items = bpy.context.selected_pose_bones if self.posemode else bpy.context.selected_objects
    if not current_selected_items:
        return None
    
    current_bones_keys = dict()
    
    key_props = ['co', 'handle_left','handle_right']# 'handle_left_type', 'handle_right_type' , 'interpolation'

    for item in current_selected_items:
        
        if item in self.items and context.scene.emp.channels == 'HEADS':
            # Get only the relevant transform for location motion path item
            transforms = [get_transform_channel(self.posemode, context, item)]
        else:
            # Replace the rotation path with the actual rotation of the selection
            rotation = 'rotation_euler' if len(item.rotation_mode) == 3 else 'rotation_' + item.rotation_mode.lower()
            transforms = ['location', rotation, 'scale']
        
        #create the dictionary of the bones and their keyframes
        obj_bonename = (item.id_data.name, item.name)
        current_bones_keys.update({obj_bonename : []})
        #add all the keyframes and interpolations
        for transform in transforms:
            for prop in key_props:
                current_bones_keys[obj_bonename] = list(get_bone_keyframes(item, transform, prop, current_bones_keys[obj_bonename]))
    
    return current_bones_keys

def get_bone_keyframes(bone, transform = 'location', property = 'co', bones_keys = []):
    '''get the keyframes of the selected bones or objects'''
    
    def get_property(length):
        # For single keyframes skip the handles
        if 'handle' in property and length == 2:
            return []

        if property != 'interpolation':
            keyframes = np.zeros(length)
            # keyframes = [None]*length
            fcu.keyframe_points.foreach_get(property, keyframes)
            # Removing the first handle from the left
            if property == 'handle_left':
                keyframes = keyframes[2:]
            # Removing the last handle from the right
            if property == 'handle_right':
                keyframes = keyframes[:-2]
        else:
            keyframes = []
            for keyframe in fcu.keyframe_points:
                keyframes.append(keyframe.interpolation)
                keyframes.append(keyframe.handle_left_type)
                keyframes.append(keyframe.handle_right_type)

        return keyframes

    if transform == 'rotation_quaternion' or transform == 'rotation_axis_angle':
        array_len = 4
    else:
        array_len = 3
    
    #get the keyframes
    bone_path = bone.path_from_id() + '.' if type(bone) == bpy.types.PoseBone else ''
    
    obj = bone.id_data
    
    if obj.animation_data is None:
        return []
    if obj.animation_data.action is None:
        return []
    
    fcurves = animdata.assigned_fcurves(obj)

    for i in range(array_len):
        fcu = fcurves.find(data_path = bone_path + transform, index = i)
        if fcu is None:
            continue
        if fcu.mute:
            continue
        length = len(fcu.keyframe_points) * 2
        
        keyframes = get_property(length)
                    
        bones_keys = np.append(bones_keys, keyframes)
  
    return bones_keys
