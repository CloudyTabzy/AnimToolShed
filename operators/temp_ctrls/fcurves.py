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

"""The F-curves of bones and controllers: frame ranges, the keys to keep and the curves a bake writes to."""

import bpy
import numpy as np
from .. import anim_tools
from ...core import animdata

def copy_modifiers(modifier):
    #Copy the attributes of the modifier
    mod_attr = {}
    for key in dir(modifier): #add all the attributes into a dictionary
        value = getattr(modifier, key)
        mod_attr.update({key: value})    
    #mod_list.append(attr)

    return mod_attr

def paste_modifiers(fcu, mod_attr):
    #for mod in mod_list:
    if mod_attr['type'] == 'CYCLES' and len(fcu.modifiers): #can add cycle modifier only as the first modifier
        return
    new_mod = fcu.modifiers.new(mod_attr['type'])
    # if new_mod is None:
    #     return
    for attr, value in mod_attr.items():
        if type(value) is float or type(value) is int or type(value) is bool:
            if not new_mod.is_property_readonly(attr):
                setattr(new_mod, attr, value)

def update_range_type(self, context):
    #get the default for custom frame range from the current scene frame range
    if self.bake_range_type != 'CUSTOM':
        return
    if self.bake_range[1]:
        return
    self.bake_range = (context.scene.frame_start, context.scene.frame_end)

def update_bake_range(self, context):
    #Make sure the start frame is not bigger or equal to the end frame
    if self.bake_range_type != 'CUSTOM':
        return
    if self.bake_range[0] >= self.bake_range[1]:
        self['bake_range'][1] = self.bake_range[0] + 1

def key_frames(fcu, owner):
    '''The scene frames on which the owner plays the keys of the F-curve, rounded as the bake uses them.
    They differ from the frames the keys are stored at when the action is in a moved or scaled strip'''
    time = animdata.time_map(owner, fcu.id_data)
    return [round(time.to_scene(keyframe.co[0]), 2) for keyframe in fcu.keyframe_points]

def get_framerange(fcu = None, owner = None):
    #get the start and end frames, in the time of the scene
    scene = bpy.context.scene
    bake_range_type = scene.btc.bake_range_type

    #check that there is something in the action otherwise use the scene frame range
    frame_end = fcu.id_data.frame_range[1] if fcu else None

    if bake_range_type == 'KEYFRAMES' and fcu and frame_end:
        time = animdata.time_map(owner, fcu.id_data)
        if len(fcu.keyframe_points) < 2:
            action = fcu.id_data
            action_start, action_end = sorted(time.to_scene(frame) for frame in action.frame_range)
            if action_end - action_start > 5:
                frame_start = round(action_start)
                frame_end = round(action_end+1)
            else:
                #In case the action is very short, because maybe it's just adjustment layer then get the scene frame range
                frame_start = scene.frame_start
                frame_end = scene.frame_end+1
        else:
            #if it is not smartbake or if it's only 2 frames
            fcu_start, fcu_end = sorted(time.to_scene(frame) for frame in fcu.range())
            frame_start = round(fcu_start)
            frame_end = round(fcu_end+1)

    elif bake_range_type == 'CUSTOM':
        frame_start = scene.btc.bake_range[0]
        frame_end = scene.btc.bake_range[1]+1

    else:# bake_range_type == 'SCENE' or if fcu is none
        frame_start = scene.frame_start
        frame_end = scene.frame_end+1
        
    return frame_start, frame_end

class smartfcu:
    def __init__(self, fcu, posebone, sb = True, ik = False, owner = None):
        '''owner is the object that plays fcu, when it is not the object of the posebone'''
        self.posebone = posebone
        self.org_obj = posebone.id_data
        #the object that plays self.fcu, the F-curve the keys are written to
        self.owner = self.org_obj
        self.fcu = fcu
        if fcu:
            self.data_path = fcu.data_path
            self.index = fcu.array_index
            self.group = fcu.group.name if fcu.group else posebone.name
            self.extrapolation = fcu.extrapolation
        else:
            self.extrapolation = 'CONSTANT'

        self.modifiers = []
        self.interpolations = dict()
        self.handle_left_types = dict()
        self.handle_right_types = dict()
        self.frames = []
        self.all_frames = []
        
        if ik:
            return
        #get the start and end frames
        scene = bpy.context.scene
        self.bake_range_type = scene.btc.bake_range_type
        if owner is None:
            owner = self.org_obj
        self.frame_start, self.frame_end = get_framerange(fcu, owner)

        self.update_frames(fcu, sb, owner)

    def key_time(self):
        '''How the keys of self.fcu are played in time'''
        return animdata.time_map(self.owner, self.fcu.id_data)

    def update_frames(self, fcu, sb, owner = None):
        '''update the fcurve frames from all the actions '''

        if owner is None:
            owner = self.org_obj
        frame_start, frame_end = get_framerange(fcu, owner)
        #In case of multiple actions(layers) it will get the min and max of their frame ranges
        if hasattr(self, 'frame_start'):
            self.frame_start = min(self.frame_start, frame_start)
            self.frame_end = max(self.frame_end, frame_end)
        else:
            self.frame_start = frame_start
            self.frame_end = frame_end

        #Get all the frames either smartbake or not
        if sb and self.bake_range_type == 'KEYFRAMES' and fcu: #and (len(fcu.keyframe_points) > 2 or len(self.frames) > 2)
            self.frames += key_frames(fcu, owner)

            #Filter out the frames that are out of range
            self.frames += list(filter(lambda frame:  self.frame_start <= frame <= self.frame_end, self.frames))
        #bake on every frame if there is no smartbake or not enough keyframes
        else:
            self.frames += [frame for frame in range( self.frame_start, self.frame_end)]

        self.frames = sorted(set(self.frames))

    def add_interpolations(self, ctrl_fcu = None):
        
        #the keys with the scene frame they are played on
        time = self.key_time()
        keyframe_points = [(round(time.to_scene(keyframe.co[0]), 2), keyframe) for keyframe in self.fcu.keyframe_points]
        #if there are keyframes from the ctrl fcurve then add them to the interpolations
        if ctrl_fcu:
            keyframe_points += [(round(keyframe.co[0], 2), keyframe) for keyframe in ctrl_fcu.keyframe_points]
        if len(keyframe_points):
            #updating and not just getting a new dict in case of baking both from origin and from the ctrls
            self.interpolations.update({frame : keyframe.interpolation for frame, keyframe in keyframe_points})
            self.handle_left_types.update({frame : keyframe.handle_left_type for frame, keyframe in keyframe_points})
            self.handle_right_types.update({frame : keyframe.handle_right_type for frame, keyframe in keyframe_points})
        else:
            self.interpolations = {frame : 'BEZIER' for frame in self.frames}
            self.handle_left_types = self.handle_right_types = {frame : 'FREE' for frame in self.frames}

        #A frame that comes from another layer or from a key on the controller has no key on this F-curve yet.
        #It becomes a bezier key like the others, otherwise the curve after it is not fitted and keeps default handles
        for frame in self.frames:
            if frame not in self.interpolations:
                self.interpolations[frame] = 'BEZIER'
                self.handle_left_types[frame] = self.handle_right_types[frame] = 'FREE'

    def add_inbetweens(self):
        '''Two frames inside every gap between keys. The values baked on them are turned into handles afterwards.
        Whole frames are used when the gap has room for them: what is baked from is often keyed on
        whole frames only, and is then not exact in between'''
        self.inbetweens = []
        for i, frame in enumerate(self.frames[:-1]):
            next_frame = self.frames[i+1]
            gap = next_frame - frame
            if gap <= 1:
                continue
            first, second = round(frame + gap/3), round(frame + gap*2/3)
            if not frame < first < second < next_frame:
                first, second = round(frame + gap/3, 2), round(frame + gap*2/3, 2)
            self.inbetweens += [first, second]
        self.inbetweens.sort()
        self.all_frames += sorted(self.frames + self.inbetweens)
    
    def add_no_inbetweens(self):
        self.all_frames = self.frames
        self.inbetweens = []
        #give only linear interpolation to all the keyframes
        self.interpolations = {frame : 'LINEAR' for frame in self.frames}
        
    def copy(self, smartfcurve, copy_fcurves = True):
        '''Copying the smartfcurve attribute from another one'''
        self.posebone = smartfcurve.posebone
        if hasattr(smartfcurve, 'ctrlbone'):
            self.ctrlbone = smartfcurve.ctrlbone

        if copy_fcurves:
            self.fcu = smartfcurve.fcu
            self.data_path = smartfcurve.data_path
            self.index = smartfcurve.index

        if hasattr(smartfcurve, 'group'):
            self.group = smartfcurve.group
        self.frames = smartfcurve.frames
        self.all_frames = smartfcurve.all_frames
        self.modifiers = smartfcurve.modifiers
        self.frame_start = smartfcurve.frame_start
        self.frame_end = smartfcurve.frame_end
        if hasattr(smartfcurve, 'inbetweens'):
            self.inbetweens = smartfcurve.inbetweens
        if hasattr(smartfcurve, 'interpolations'):
            self.interpolations = smartfcurve.interpolations
        if hasattr(smartfcurve, 'handle_left_types'):
            self.handle_left_types = smartfcurve.handle_left_types
        if hasattr(smartfcurve, 'handle_right_types'):
            self.handle_right_types = smartfcurve.handle_right_types

    def update_fcurves(self, fcu, data_path, owner = None):
        '''update the fcurves, for example after adding a new one. owner is the object that plays fcu'''
        self.fcu = fcu
        if owner is not None:
            self.owner = owner
        if fcu.group:
            self.group = fcu.group.name
        self.data_path = data_path

def get_bone_fcurves(posebone):
    '''get all the fcurves of a bone'''
    transform_fcus = dict()
    actions = set()
    #get the keyframes
    bone_path = posebone.path_from_id()
    obj = posebone.id_data
    transformations = ["rotation_quaternion","rotation_euler", "rotation_axis_angle", "location", "scale"]
    
    #Get all the actions from all the layers of the bone
    get_bone_layers_actions(posebone, actions)

    if obj.animation_data.action:
        actions.add(obj.animation_data.action)

    
    if not actions:
        return transform_fcus
    
    for action in actions:
        fcurves = animdata.fcurves_of(obj, action)
        
        for transform in transformations:
            if transform == 'rotation_quaternion' or transform == 'rotation_axis_angle':
                array_len = 4
            else:
                array_len = 3
            #check if it's a vector or just one string
            for i in range(array_len):
                fcu = fcurves.find(data_path = bone_path + '.' + transform, index = i)
                if fcu is None:
                    continue

                if transform not in transform_fcus:
                    transform_fcus.update({transform : [fcu]})
                else:
                    transform_fcus[transform].append(fcu)

    return transform_fcus

def add_bone_fcurves(posebone, transform_fcus):
    '''add new fcurves to a bone'''

    #get the keyframes
    bone_path = posebone.path_from_id()
    obj = posebone.id_data
    
    rotation = anim_tools.rot_mode_to_channel(posebone.rotation_mode)
          
    transformations = ['location', rotation]
    fcurves = animdata.fcurves_of(obj, animdata.assigned_action(obj), ensure=True)

    for transform in transformations:
        if transform in transform_fcus:
            continue
        if transform == 'rotation_quaternion' or transform == 'rotation_axis_angle':
            array_len = 4
        else:
            array_len = 3

        for i in range(array_len):
            fcu = fcurves.new(data_path = bone_path + '.' + transform, index = i, group_name = posebone.name)
            # bone_fcurves.append(fcu)
            if transform not in transform_fcus:
                transform_fcus.update({transform : [fcu]})
            else:
                transform_fcus[transform].append(fcu)
            
    return transform_fcus

def get_transforms_array(posebone, track_filter = False):
    '''return a dictionary with all the transforms and array of the bone depending on its rotation mode'''

    
    setup = posebone.btc.setup if type(posebone) == bpy.types.PoseBone else None
    transforms = {"location" : 3, "scale" : 3} if setup not in {'TRACK_TO', 'TRACK_TO_EMPTY'} or not track_filter else dict()

    if len(posebone.rotation_mode) == 3:
        transforms.update({'rotation_euler' : 3})
    else:
        transforms.update({'rotation_' + posebone.rotation_mode.lower() : 4})

    return transforms

def add_missing_ctrl_smartfcurves(self, ctrl_bone, posebone, smartfcus):
    '''Add Transform smartfcurves that are missing from the Temp Ctrls Used in smartbake_to_ctrls'''

    # if posebone.btc.setup == 'ROOT':
    #     return
    
    #Get the transform of the controller in case it's a different rotation order
    ctrl_transforms = get_transforms_array(ctrl_bone)
    path = posebone.path_from_id()
    #####Find the MISSING transforms and get them also smartfcurves###
    for transform, arrays in ctrl_transforms.items():
        for array in range(arrays):
            data_path = path + '.' + transform
            smartfcurve = smartfcus.get((data_path, array))
            if smartfcurve:
                continue
            if 'rotation' in transform:
                if len(ctrl_bone.rotation_mode) == 3 and array > 2:
                    continue

            smartfcurve = smartfcu(None, posebone, self.smartbake)
            smartfcurve.data_path, smartfcurve.index = data_path, array
            find_smartfcus_to_copy(smartfcurve, smartfcus)
            smartfcus.update({(data_path, array) : smartfcurve})

def find_smartfcus_to_copy(smartfcurve, smartfcus):
    '''Find an fcurve to copy keyframes from. Either from a different array or transform'''
    data_path = smartfcurve.data_path

    #Get the keyframes from another array in the same transform
    for i in range(4):
        if smartfcurve.index == i:
            continue
        smartfcu_copy = smartfcus.get((data_path, i))
        if not smartfcu_copy:
            continue
        smartfcurve.copy(smartfcu_copy, copy_fcurves = False)
        if smartfcurve.frames:
            return
    
    #Get keyframes from another transform channel
    transforms = get_transforms_array(smartfcurve.posebone)
    path = smartfcurve.data_path.split('"].')[0]
    org_transform = smartfcurve.data_path.split('"].')[1]

    for transform, array_index in transforms.items():
        if transform == org_transform:
            continue
        data_path_copy = path + '"].' + transform

        for i in range(array_index):
            smartfcu_copy = smartfcus.get((data_path_copy, i))
            if not smartfcu_copy:
                continue
            
            smartfcurve.copy(smartfcu_copy, copy_fcurves = False)
            if smartfcurve.frames:
                return

def get_bone_layers_actions(bone, actions):
    '''get the actions from all layers'''
    if not bpy.context.scene.btc.bake_layers:
        return actions
    
    obj = bone.id_data
    if not obj.animation_data:
        return actions
    if not obj.animation_data.use_nla:
        return actions
    for track in obj.animation_data.nla_tracks:
        if track.mute:
            continue
        for strip in track.strips:
            if strip.mute:
                continue
            if strip.action in actions:
                continue
            actions.add(strip.action)
            
    return actions

def deselect_all_fcurves(fcurves):
    #hide and unselect all the fcurve channels
    if not len(fcurves):
        #an action that was just created has none
        return
    array_true = [True] * len(fcurves)
    array_false = [False] * len(fcurves)
    fcurves.foreach_set('hide', array_true)
    fcurves.foreach_set('select', array_false)

def get_enabled_keyframes(ctrl_rig, action_frames_remove):
    '''Get all the frames where Temp Ctrls are turned off'''
    
    action = ctrl_rig.animation_data.action
    
    if action in action_frames_remove:
        return action_frames_remove[action]
    
    fcurves = animdata.fcurves_of(ctrl_rig, action)
    enable_fcu = fcurves.find('animtoolbox.ctrls_enabled')
    if not enable_fcu:
        return None
    
    action_frame_range = action.frame_range
    frames_remove = []

    keyframes = np.zeros(len(enable_fcu.keyframe_points)*2)
    enable_fcu.keyframe_points.foreach_get('co', keyframes)
    frames = keyframes[::2]
    values = keyframes[1::2]
 
    if values[0] == 0:
        frames_remove += list(range(round(action_frame_range[0]), round(frames[0])))
    
    for i in range(1, len(frames)):
        if values[i-1] == 0 and values[i] == 1:
            frames_remove += list(range(round(frames[i-1]), round(frames[i])))
    
    if values[-1] == 0:
        frames_remove += list(range(round(frames[-1]), round(action_frame_range[1])))
        
    action_frames_remove.update({action : frames_remove})
    
    return frames_remove

def replace_rot_mode(origin_data_path, posebone):
    #use bone rotation mode
    transform = origin_data_path.split('"].')[-1]
    if 'rotation' in transform:
        rot_type = 'euler' if posebone.rotation_mode not in {'QUATERNION', 'AXIS_ANGLE'} else posebone.rotation_mode.lower()
        origin_data_path = origin_data_path.replace(transform, 'rotation_' + rot_type)
    return origin_data_path

def filter_transform(transform, array_index):
    #Skipping transforms that are excluded in the filter
    atb  = bpy.context.scene.animtoolbox
    if transform == 'rotation_euler':
        # it's a 4 array by default so move 1 array forward for rotation euler
        array_index +=1

    if 'rotation' in transform:
        transform = transform[:8]
    filter_transform = getattr(atb, 'filter_' + transform)

    return True if filter_transform[array_index] else False

def add_missing_fcurves(action, posebone, smartfcus):
    #Get a dictionary with the transformations and arrays
    
    transforms = get_transforms_array(posebone, track_filter = True)
    obj = posebone.id_data
    fcu_container = animdata.channelbag_of(obj, action, ensure=True)
    if fcu_container is None:
        return
    
    for transform, index_len in transforms.items():
        data_path = posebone.path_from_id() + '.' + transform

        for array_index in range(index_len):
            if filter_transform(transform, array_index):
                continue

            smartfcurve = smartfcus.get((data_path, array_index))
            
            if smartfcurve:
                continue
            try:
                fcu = fcu_container.fcurves.new(data_path, index = array_index, group_name = posebone.name)
                smartfcurve = get_smartfcurve(fcu, smartfcus, posebone, fcu.data_path, fcu.array_index, True)

                smartfcus.update({(data_path, array_index) : smartfcurve})
            except RuntimeError:
                continue

def smartbake_add_fcurve(fcu_container , data_path, array_index, groupname):
    '''Add a new fcurve to an action if it's still not existing'''

    return fcu_container.fcurves.ensure(data_path, index = array_index, group_name = groupname)

def get_smartfcurve(fcu, smartfcus, posebone, data_path, index = None, sb = True, owner = None):
    '''owner is the object that plays fcu, when it is not the object of the posebone'''

    array_index = fcu.array_index if fcu else index

    #check if it has any transformation
    if data_path.split('.')[-1] not in ['location', 'rotation_euler', 'rotation_quaternion', 'scale']:
        return None

    #if the smartfcurve exist then update it, else create one
    if (data_path, array_index) in smartfcus:
        smartfcurve = smartfcus[(data_path, array_index)]
        #merge frames with previous frames
        smartfcurve.update_frames(fcu, sb, owner)
    else:
        smartfcurve = smartfcu(fcu, posebone, sb, owner = owner)
        smartfcus.update({(data_path, array_index) : smartfcurve})
        smartfcurve.data_path = data_path
        smartfcurve.index = array_index

    #add the modifiers
    if fcu:
        for mod in fcu.modifiers:
            smartfcurve.modifiers.append(mod)
            
    return smartfcurve

def get_smartframes(scene, smartfcus):
    '''add inbetweens to the smartfcurves and add to the overall smartframes using this after all the layers have been iterated'''
    
    # #add in betweens and interpolations
    smartbake = scene.btc.smartbake
    smartframes = set()

    def get_frames(smartfcurve):
        if scene.btc.bake_range_type == 'KEYFRAMES':
            
            #if there are still no frames applied then take it from another related smartfcurve
            if not smartfcurve.frames:
                find_smartfcus_to_copy(smartfcurve, smartfcus)

            #check after merging all the layers if thereäs still more then two keyframes
            if len(smartfcurve.frames) > 2 and smartbake:
                smartfcurve.add_interpolations()
                smartfcurve.add_inbetweens()
                return smartfcurve
            else:
                #if there is still not enough keyframes then just use the whole frame range
                smartfcurve.frames = [frame for frame in range(smartfcurve.frame_start, smartfcurve.frame_end)]        

        smartfcurve.add_no_inbetweens()

        return smartfcurve
    
    for smartfcurve in smartfcus.values():
        get_frames(smartfcurve)

        #Add to the overall smartframes
        smartframes = set(smartfcurve.all_frames).union(smartframes)

    return smartframes

def remove_unnecessey_keyframes(smartfcurve):
    '''remove unnecessey keyframes that were  created on extra index when using keyframe insert, usually on quaternions'''
    keyframes = smartfcurve.fcu.keyframe_points
    if len(keyframes) == len(smartfcurve.all_frames) or not smartfcurve.all_frames:
        return    
    #Only the baked range is cleaned. Keys before and after it are animation that the bake did not touch
    baked_frames = set(smartfcurve.all_frames)
    first_frame, last_frame = min(baked_frames), max(baked_frames)
    time = smartfcurve.key_time()
    i = 0

    while i < len(keyframes):
        key = keyframes[i]
        frame = round(time.to_scene(key.co[0]), 2)
        if first_frame <= frame <= last_frame and frame not in baked_frames:
            keyframes.remove(key)
        else:
            i += 1

def count_fcurve_ranges(obj, posebones):
    
    #get all the paths of the bones
    bone_path_ids = [bone.path_from_id() for bone in posebones if bone.btc.setup_id]

    frame_range = set()
    fcurves = animdata.assigned_fcurves(obj)
    for fcu in fcurves:
        path = fcu.data_path.split('"].')[0] + ('"]')
        if path not in bone_path_ids:
            continue
        frame_range.add(round(fcu.range()[0], 2))
        frame_range.add(round(fcu.range()[1], 2))
    return sorted(frame_range)       

# class ConvertRotatinMode(bpy.types.Operator):
#     """Bake all the bones with constraints to the empties"""
#     bl_idname = "anim.convert_rotation_mode"
#     bl_label = "Convert Rotation Mode"
#     bl_options = {'REGISTER', 'UNDO'}

#     # @classmethod
#     # def poll(cls, context):
#     #     return context.object.type == 'ARMATURE'
    
#     def execute(self, context):
#         #obj = context.object
#         scene = context.scene
#         selected_bones = context.selected_pose_bones

#         return {'FINISHED'}
def check_for_actions(obj):
    '''checking if any action exist in the object, either active action or in the nla'''
    if not obj or obj.animation_data is None:
        return False
    if obj.animation_data.action:
        return True
    #if there is no action assigned and no use of nla then quit
    if not obj.animation_data.use_nla:
        return False
    for track in obj.animation_data.nla_tracks:
        for strip in track.strips:
            if strip.action:
                return True

    return False

def bake_layers_default(obj, scene):
    #Turn bake layers automatically if there is no active action but the layers are turned on
    if not obj.animation_data:
        return
    if not obj.animation_data.use_nla:
        return
    strips = [strip for track in obj.animation_data.nla_tracks for strip in track.strips]
    if obj.animation_data.action is None and len(strips):
        scene.btc.bake_layers = True
        
    #check if there is an offset, then use scene frame range by default
    # for strip in strips:
    #     start_offset = strip.action.frame_range[0] - strip.frame_start
    #     strip_offset = (strip.action_frame_start - strip.frame_start - start_offset) * strip.scale + start_offset
    #     offset = strip.action_frame_start * strip.scale - strip.action_frame_start * strip.scale + strip_offset
    #     if offset:
    #         scene.btc.bake_range_type = 'SCENE'
    #         break

def custom_range_switch(scene, action, rig):
    '''Adding on and off keyframes to start and end of Custom Frame Range'''
    if scene.btc.bake_range_type != 'CUSTOM':
        return
    frame_start, frame_end = scene.btc.bake_range
    fcurves = animdata.fcurves_of(rig, action)
    fcu = fcurves.find(data_path = 'animtoolbox.ctrls_enabled', index = 0)
    if fcu is None:
        fcu = fcurves.new('animtoolbox.ctrls_enabled')
    fcu.keyframe_points.add(4)
    
    fcu.keyframe_points[-1].co = (frame_start-1, 0)
    fcu.keyframe_points[-2].co = (frame_start, 1)
    fcu.keyframe_points[-3].co = (frame_end, 1)
    fcu.keyframe_points[-4].co = (frame_end+1, 0)

    fcu.update()

def create_anim_data_action(rig, obj, action = None):
    #creating and adding the action
    if obj.animation_data is None:
        return
    if rig.animation_data is not None:
        if rig.animation_data.action is not None:
            return rig.animation_data.action
    
    name = obj.name
    
    actions = set()
    if obj.animation_data.action:
        name = obj.animation_data.action.name
        actions.add(obj.animation_data.action)
    get_bone_layers_actions(obj, actions)

    if not len(actions):
        return None
    
    anim_data = rig.animation_data_create() if rig.animation_data is None else rig.animation_data

    #Check if we are using the same action with a new slot or a new action
    if action is None:
        action = bpy.data.actions.new(name = 'Temp_Ctrls_' + name)
        
    anim_data.action = action
    animdata.channelbag_of(rig, action, ensure=True)

    return action
