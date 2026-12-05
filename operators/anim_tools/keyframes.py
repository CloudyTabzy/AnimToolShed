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

"""Keyframe tools: the offset slider, the inbetween slider and Share Keys."""

import bpy
import numpy as np
from .. import temp_ctrls
from ...core import animdata
from ...core import library
from ...core import quiet
from ...core import selection
from .common import redraw_areas
from .filters import filter_properties
from .rotations import rot_mode_to_channel

class Keyframe_Offset(bpy.types.Operator):
    """Tool in the toolbar for interactive offsets keyframes"""
    bl_idname = "anim.keyframe_offset"
    bl_label = "Keyframe Offset"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        return {'FINISHED'}
    
    def invoke(self, context, event):
        self.mouse_x = event.mouse_x
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    
    def modal(self, context, event):
        scene = context.scene
        value = 0
        if event.mouse_x > self.mouse_x:
            value = event.mouse_x - self.mouse_x
            self.mouse_x = event.mouse_x
            
        elif event.mouse_x < self.mouse_x:
            value = event.mouse_x - self.mouse_x
            self.mouse_x = event.mouse_x
            
        scene.animtoolbox.keyframes_offset += value*0.01
            
        if event.type in {'ESC'} or event.value == 'RELEASE':  # Cancel
            self.execute(context)
            return {'FINISHED'}
        return {'RUNNING_MODAL'}

def keyframes_offset_slider(self, context):
    '''interactive slider offsets keyframes and adds a property'''
    if context.selected_objects is None:
        return
    frame_offset = init_frame_offset = self.keyframes_offset
    bone_selection = selection.ordered_bones(context)
    for obj in selection.ordered_objects(context):
        if not library.can_change(obj):
            continue
        if obj.animation_data is None:
            continue
        if obj.animation_data.action is None:
            continue
        #Sort the F-curves by bone once, instead of searching all of them again for every bone
        bones_fcurves = dict()
        for fcu in animdata.assigned_fcurves(obj):
            bones_fcurves.setdefault(bone_path_of(fcu.data_path), []).append(fcu)

        add_offset(obj, frame_offset, obj.animtoolbox.keyframes_offset, fcurves = bones_fcurves.get(None, ()))
        obj.animtoolbox.keyframes_offset = frame_offset
        frame_offset += init_frame_offset
        
        if obj.mode != 'POSE':
            continue
        
        frame_offset_bone = init_frame_offset
        for bone in bone_selection:
            if bone.id_data != obj:
                continue
            #add the offset property to the bone
            if 'keyframes_offset' not in bone:
                bone['keyframes_offset'] = 0.0
            bone_id = bone.path_from_id()
            add_offset(obj, frame_offset_bone, bone['keyframes_offset'], bone_id, fcurves = bones_fcurves.get(bone_id, ()))
            bone['keyframes_offset'] = frame_offset_bone
            
            frame_offset_bone += init_frame_offset
                
    #if init_frame_offset is 0 then remove the keyframes offset properties            
    if not init_frame_offset:
        remove_offset_property(context)

def remove_offset_property(context):
    'removes the keyframes offset properties from the bones and objects'
    for obj in context.selected_objects:
        if not library.is_editable(obj):
            continue
        if obj.mode == 'POSE':
            for bone in context.selected_pose_bones:
                if 'keyframes_offset' in bone:
                    del bone['keyframes_offset']
        obj.animtoolbox.keyframes_offset = 0

def bone_path_of(data_path):
    '''The pose.bones["name"] part of the data path of a bone channel, None for other channels'''
    if not data_path.startswith('pose.bones["'):
        return None
    index = 12
    while index < len(data_path) and data_path[index] != '"':
        #a quote inside the name is written with a backslash before it
        index += 2 if data_path[index] == '\\' else 1
    return data_path[:index + 2] if data_path[index:index + 2] == '"]' else None

def add_offset(obj, offset, prev_offset, bone_id = None, fcurves = None):
    '''Move the keys of the object, or of one of its bones, in time.
    fcurves: the F-curves to look at, when the caller has sorted them already'''

    if fcurves is None:
        fcurves = animdata.assigned_fcurves(obj)

    #The offset is in frames of the scene. A scaled strip plays its keys faster or slower, a reversed one backwards
    shift = (offset - prev_offset) / animdata.time_map(obj, animdata.assigned_action(obj)).rate

    for fcu in fcurves:
        if bone_id is not None:
            if bone_id not in fcu.data_path:
                continue
        else:
            #if it's object animation, then skip bone fcurves
            if len(fcu.data_path.split(".")) != 1:
                continue
            
        if filter_properties(bpy.context.scene.animtoolbox, fcu):
            continue
        #create a sequence with all the keyframes
        keyframes = np.zeros([len(fcu.keyframe_points)*2])
        updated_left_handle = np.zeros([len(fcu.keyframe_points)*2])
        updated_right_handle = np.zeros([len(fcu.keyframe_points)*2])
        
        fcu.keyframe_points.foreach_get('co', keyframes)
        fcu.keyframe_points.foreach_get('handle_left', updated_left_handle) 
        fcu.keyframe_points.foreach_get('handle_right', updated_right_handle)
        
        if bpy.context.scene.animtoolbox.filter_keyframes:
            select_control_points = np.zeros([len(fcu.keyframe_points)])
            fcu.keyframe_points.foreach_get('select_control_point', select_control_points)
        else:
            select_control_points = 1

        #add the new frame values only to the frames, every second item
        keyframes[::2] += shift * select_control_points
        updated_left_handle[::2] += shift * select_control_points
        updated_right_handle[::2] += shift * select_control_points
        
        #add the new values to all the keyframes altogether
        fcu.keyframe_points.foreach_set('co', keyframes)
        fcu.keyframe_points.foreach_set('handle_left', updated_left_handle)     
        fcu.keyframe_points.foreach_set('handle_right', updated_right_handle)
        fcu.update()

def get_locked_fcus(obj, locked_fcus = None):
        # Locked fcus might have been already created, if it's not None it was already not checked
        if locked_fcus is not None:
            return locked_fcus
        locked_fcus = set()
        if not obj.animation_data:
            return locked_fcus
        if not obj.animation_data.action:
            return locked_fcus
        fcurves = animdata.assigned_fcurves(obj)
        locked_fcus = {(fcu.data_path, fcu.array_index) for fcu in fcurves if fcu.lock}
        return locked_fcus

def add_keyframe(bone, locked_fcus = None):
    
    obj = bone.id_data
        
    rotation = 'rotation_euler' if len(bone.rotation_mode) == 3 else 'rotation_' + bone.rotation_mode.lower()
          
    transforms = ['location', rotation, 'scale']
    path =  bone.path_from_id() + '.' if obj.mode == 'POSE' else ''

    locked_fcus = get_locked_fcus(obj, locked_fcus)

    #insert keyframe only to channels that are not excluded
    for transform in transforms:
        data_path = path + transform
        length = len(getattr(bone, transform))

        for i in range(length):
            # Check if this channel being filtered
            if temp_ctrls.filter_transform(transform, i):
                continue
            # Skip if the fcurve was locked
            if (data_path, i) in locked_fcus:
                continue

            bone.keyframe_insert(transform, index = i, group = bone.name, frame = bpy.context.scene.frame_current_final)

KEPT_FLOATS = ('co', 'handle_left', 'handle_right')
KEPT_FLAGS = ('select_control_point', 'select_left_handle', 'select_right_handle')

def keyed_values(target, transform, curves, frame):
    '''The values Blender would key for a property of the target on this frame: {F-curve : value}.

    With strips in the NLA a key is not the value of the property, it is blended with what the strips play.
    Blender does that conversion when it inserts a key. So the keys are inserted and read, and after that
    the F-curves are put back as they were: every key with its handles and selection, because Blender also
    recalculates the automatic handles of a curve it inserts a key into'''
    obj = target.id_data
    stored_at = animdata.time_map(obj, animdata.assigned_action(obj)).to_keys(frame)
    value = target.path_resolve(transform)
    is_array = hasattr(value, '__len__') and not isinstance(value, str)

    def key_on_frame(fcu):
        #the times of all the keys are read at once
        times = np.empty(len(fcu.keyframe_points) * 2)
        fcu.keyframe_points.foreach_get('co', times)
        found = np.flatnonzero(np.abs(times[::2] - stored_at) < 1e-3)
        return int(found[0]) if len(found) else None

    kept = dict()
    for fcu in curves:
        points = fcu.keyframe_points
        arrays = dict()
        for name in KEPT_FLOATS:
            arrays[name] = np.empty(len(points) * 2)
            points.foreach_get(name, arrays[name])
        for name in KEPT_FLAGS:
            arrays[name] = np.empty(len(points), dtype = bool)
            points.foreach_get(name, arrays[name])
        kept[fcu] = (len(points), key_on_frame(fcu), arrays)

    for fcu in curves:
        target.keyframe_insert(transform, index = fcu.array_index if is_array else -1, frame = frame)
    values = {fcu : fcu.evaluate(stored_at) for fcu in curves}

    for fcu in curves:
        count, existing, arrays = kept[fcu]
        points = fcu.keyframe_points
        index = key_on_frame(fcu)
        if existing is None and index is not None and len(points) > count:
            #the key was inserted only to be read
            points.remove(points[index])
        fcu.update()
        for name, array in arrays.items():
            points.foreach_set(name, array)
    return values

def blend_of_keys(target, transform, curves, frame):
    '''How a key of each F-curve becomes the value of the property on a scene frame: {F-curve : (offset, factor)},
    so that value = offset + factor * key.

    Without strips that is (0, 1). In the NLA Blender blends a key with what the strips play. Where the strips
    replace, add, subtract or multiply a channel (location always) the blend is a straight line, so it is measured
    with Blender's own conversion: the keys for two values of the property, one apart. A factor of 0 means that no
    key changes the property there, because the layer has no influence on that frame; the offset is None then, as
    keys cannot measure it'''
    if animdata.keys_are_values(target.id_data):
        return {fcu : (0.0, 1.0) for fcu in curves}
    original = tuple(target.path_resolve(transform))
    first = keyed_values(target, transform, curves, frame)
    setattr(target, transform, [value + 1.0 for value in original])
    try:
        second = keyed_values(target, transform, curves, frame)
    finally:
        setattr(target, transform, original)
    blend = dict()
    for fcu in curves:
        step = second[fcu] - first[fcu]
        if abs(step) > 1e-6:
            blend[fcu] = (original[fcu.array_index] - first[fcu] / step, 1.0 / step)
        else:
            blend[fcu] = (None, 0.0)
    return blend

def get_fcu_inbetweens(bone, frame, fcu_inbetweens, inbetweens):
    obj = bone.id_data
    
    rot_channel = rot_mode_to_channel(bone.rotation_mode)
          
    transforms = ['location', rot_channel, 'scale']

    fcurves = animdata.assigned_fcurves(obj)
    #On a frame between the keys the values are only sampled. In a layer they have to be the values of a key
    blended = frame in inbetweens and animdata.keys_are_blended(obj)
        
    #insert keyframe only to channels that are not excluded
    location, rotation, scale = bone.matrix_basis.decompose()
    for transform in transforms:
        path =  bone.path_from_id() + '.' + transform if obj.mode == 'POSE' else transform
        length = len(getattr(bone, transform))
        if blended:
            curves = [fcurves.find(data_path = path, index = i) for i in range(length)]
            blended_values = keyed_values(bone, transform, [fcu for fcu in curves if fcu and not fcu.lock], frame)
        for i in range(length):
            fcu = fcurves.find(data_path = path, index = i)
            if not fcu:
                continue
            if fcu.lock:
                continue
            if not inbetweens:
                # If there is no inbetweens then we just want to store the fcurves for auto handles
                fcu_inbetweens[fcu] = None
                continue
            
            if blended:
                coords = {i : blended_values[fcu]}
            elif 'rotation' in transform:
                if transform == 'rotation_euler':
                    coords = bone.matrix_basis.to_euler(bone.rotation_mode)
                else:
                    coords = rotation
            else:
                coords = locals()[transform]

            if fcu in fcu_inbetweens:
                fcu_inbetweens[fcu].update({frame : coords[i]})
            else:
                fcu_inbetweens.update({fcu : {frame : coords[i]}})

    return fcu_inbetweens

@quiet.update_callback
def add_inbetween_key(self, context):
    '''Adding a Breakdown keyframe that works also in Layers'''
    obj = context.object
    if obj is None or not library.can_change(obj):
        quiet.write(self, 'inbetweener', 0.0)
        return
    #The keys of a strip that is edited in tweak mode are stored on other frames than they are played on
    time = animdata.time_map(obj, animdata.assigned_action(obj))
    frame = round(time.to_keys(context.scene.frame_current), 3)
    if obj.mode == 'POSE':
        paths = [bone.path_from_id() for bone in context.selected_pose_bones or []]

    for fcu in animdata.assigned_fcurves(obj):
        #filter selected bones
        if obj.mode == 'POSE': #apply only to selected bones
            if fcu.data_path.split('].')[0]+']' not in paths:
                continue
        if filter_properties(context.scene.animtoolbox, fcu):
            continue
        #Find the values of the keys around the current frame, and a key that is already on it.
        #Only values and an index are kept: adding a key reallocates the keyframe points.
        value_before = value_after = index_on_frame = None
        for index, keyframe in enumerate(fcu.keyframe_points):
            key_frame = round(keyframe.co[0], 3)
            if key_frame > frame:
                value_after = keyframe.co[1]
                break
            elif key_frame < frame:
                value_before = keyframe.co[1]
            else:
                index_on_frame = index
            
        if value_before is None or value_after is None:
            continue
        if time.rate < 0:
            #a reversed strip plays its keys backwards, the key before the current frame is the one stored after it
            value_before, value_after = value_after, value_before
        value = value_before + (value_after - value_before) * (self.inbetweener + 1)*0.5
        if index_on_frame is None:
            fcu.keyframe_points.insert(frame, value)
        else:
            fcu.keyframe_points[index_on_frame].co_ui = (frame, value)
        fcu.update()
        
    quiet.write(self, 'inbetweener', 0.0)

class ApplyKeyframesOffset(bpy.types.Operator):
    """Keep the keys where the Keyframe Offset slider moved them, and set the slider back to 0"""
    bl_idname = "anim.apply_keyframes_offset"
    bl_label = "Apply Keyframe Offset"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.selected_objects:
            return True
        cls.poll_message_set("Select the objects whose keys were offset")
        return False

    def execute(self, context):
        remove_offset_property(context)
        context.scene.animtoolbox.keyframes_offset = 0
                
        return {'FINISHED'}

class SelectKeyframesOffset(bpy.types.Operator):
    """Select every object and bone that has a keyframe offset"""
    bl_idname = "anim.select_keyframes_offset"
    bl_label = "Select Offset Keys"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        for obj in bpy.data.objects:
            if obj.animtoolbox.keyframes_offset:
                obj.select_set(True)
            if obj.type == 'ARMATURE':
                posemode = False
                for bone in obj.pose.bones:
                    if 'keyframes_offset' in bone:
                        #check if there are bones with an offset
                        posemode = True
                        bone.select = True
                if posemode and obj.mode != 'POSE':
                    context.view_layer.objects.active = obj
                    bpy.ops.object.mode_set(mode = 'POSE')
                    
        return {'FINISHED'}

def sharekeys_add_missing_fcurves(obj, attr_index, fcurves):
    transformations = ["rotation_quaternion","rotation_euler", "rotation_axis_angle", "location", "scale"]
    
    #creating a set of tuple pairs with the data path and indexes
    datapaths_arrays = {(fcu.data_path, fcu.array_index) for fcu in fcurves}

    for attr, index in attr_index:
        if not hasattr(obj, attr):
            continue
        if (attr, index) in datapaths_arrays:
            continue
        if attr not in transformations and bpy.context.scene.animtoolbox.filter_custom_props:
            continue
        
        #check filter attributes, and continue if it's filtered
        f_transform = 'filter_rotation' if 'rotation' in attr else 'filter_' + attr
        if hasattr(bpy.context.scene.animtoolbox, f_transform):
            f_attr = getattr(bpy.context.scene.animtoolbox, f_transform)
            if index < len(f_attr):
                if f_attr[index]:
                    continue
        
        if type(obj) == bpy.types.PoseBone:
            #obj in this case is actually a bone
            group = obj.name
            path = obj.path_from_id() + '.' + attr if attr in transformations else obj.path_from_id() + attr
        else:
            group = 'Object Transforms' if attr in transformations else ''
            path = attr
            
        #The channelbag that holds the F-curves of the object the bone belongs to
        owner = obj.id_data
        fcurves_container = animdata.channelbag_of(owner, animdata.assigned_action(owner), ensure=True)

        if 'rotation' in attr:
            #converting the rotation depending on the rotation mode
            mode = 'euler' if len(obj.rotation_mode) == 3 else obj.rotation_mode.lower()
            path_index = path.find('rotation_')
            rot = 'rotation_' + mode
            path = path[:path_index] + rot
                        
            if rot == 'rotation_euler' and index == 3:
                #skipping the last index for euler rotation
                continue
            elif rot != 'rotation_euler' and (path, 3) not in datapaths_arrays:
                #adding an extra curve for quaternion or axis_angle
                extra_fcu = fcurves_container.fcurves.new(data_path = path, index = 3, group_name = group)
                fcurves.append(extra_fcu)
                datapaths_arrays.add((extra_fcu.data_path, extra_fcu.array_index))
        
        if (path, index) in datapaths_arrays:
            continue
        
        fcu = fcurves_container.fcurves.new(data_path = path, index = index, group_name = group)
        fcurves.append(fcu)
        datapaths_arrays.add((fcu.data_path, fcu.array_index))
        
    return fcurves

def share_keyframes(fcu, frames, time = None):
    '''Add the scene frames on which the keys of the F-curve are played. Owners whose actions are timed
    differently in the NLA store the keys of one frame at other times'''
    for keyframe in fcu.keyframe_points:
        if bpy.context.scene.animtoolbox.filter_keyframes and not keyframe.select_control_point:
            continue
        frame = round(time.to_scene(keyframe.co[0]), 4) if time is not None else keyframe.co[0]
        if frame not in frames.keys():
            frames.update({frame : (keyframe.interpolation,  keyframe.handle_right_type, keyframe.handle_left_type)})

    return frames

def get_fcurves_frames(selection, fcurves, all_fcurves, frames, attr_index, time = None):

    #get all the paths from the bones
    bone_paths = {bone.path_from_id() for bone in selection if type(bone) == bpy.types.PoseBone}
    
    for fcu in fcurves:
        if not bone_paths and not fcu.data_path.startswith('pose.bones'):
            #in case it's just an object or data
            all_fcurves.append(fcu)
            frames = share_keyframes(fcu, frames, time)

            #update the dictionary with all the datapath and indeces
            attr_index.add((fcu.data_path, fcu.array_index))
            continue
        
        #check bones
        if not fcu.data_path.startswith('pose.bones'):
            continue
        if not '"]' in fcu.data_path:
            continue
        path = fcu.data_path.split('"]')[0] + '"]'
        if path not in bone_paths:
            continue
        
        #get the attribute from the data path
        attr = fcu.data_path.replace(path,'')
        if attr[0] == '.' : attr = attr[1:]
        attr_index.add((attr, fcu.array_index))
        
        all_fcurves.append(fcu)
        frames = share_keyframes(fcu, frames, time)

        
    return frames, attr_index

class ShareKeys(bpy.types.Operator):
    """Key every selected object and bone on every frame that one of them has a key on"""
    bl_idname = "anim.share_keyframes"
    bl_label = "Share Keyframes"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        if context.object is None:
            cls.poll_message_set("Select the objects or bones to share keys between")
            return False
        return library.poll(cls, context)
    
    def get_fcurves_set(self, obj_actions):
        fcurves = set()
        for obj, action in obj_actions.items():
            fcurves = fcurves.union(set(animdata.fcurves_of(obj, action)))
        return fcurves
    
    def add_get_action(self, obj):
        '''Adding action if it doesnt exist, can be used both for obj and obj.data'''
        if obj.animation_data is None:
            obj.animation_data_create()
        if obj.animation_data.action is None:
            obj.animation_data.action = bpy.data.actions.new(obj.name)
        action = obj.animation_data.action
        animdata.ensure_slot(obj, action)

        return action

    def execute(self, context):
        #Get the frames and fcurves
        all_fcurves =[]
        frames = dict()
        attr_index_bone = set()
        attr_index_obj = set()
        actions_data_types = set()
        selected_bones = [bone for bone in context.selected_pose_bones or [] if library.can_change(bone.id_data)]
        #the frames are those of the scene: rig by rig, as each one plays its action in time. Two rigs can have
        #bones of the same names
        for obj in dict.fromkeys(bone.id_data for bone in selected_bones):
            action = animdata.assigned_action(obj)
            fcurves = self.get_fcurves_set({obj : action})
            bones = [bone for bone in selected_bones if bone.id_data == obj]
            frames, attr_index_bone = get_fcurves_frames(bones, fcurves, all_fcurves, frames, attr_index_bone, animdata.time_map(obj, action))

        #Apply to objects that are not in pose mode or not armatures
        for obj in library.changeable(context.selected_objects):
            if obj.mode == 'POSE':
                continue
            #if there is no animation data or an action then create it
            action = self.add_get_action(obj)
            fcurves = animdata.fcurves_of(obj, action)
            frames, attr_index_obj = get_fcurves_frames([obj], fcurves, all_fcurves, frames, attr_index_obj, animdata.time_map(obj, action))

            #An empty has no data, and most data has no animation
            if animdata.assigned_action(obj.data) is None:
                continue
            #add the type of object if the data is also animated
            actions_data_types.add(obj.type)
            fcurves = animdata.assigned_fcurves(obj.data)
            frames, attr_index_obj = get_fcurves_frames([obj],  fcurves, all_fcurves, frames, attr_index_obj,
                                                        animdata.time_map(obj.data, animdata.assigned_action(obj.data)))

        #Getting all the available transforms and array index
        attr_index_bone = sorted(attr_index_bone, key=lambda x: (x[0], x[1]))
        attr_index_obj = sorted(attr_index_obj, key=lambda x: (x[0], x[1]))
        
        ####add missing fcurves to objects####
        obj_fcurves = dict()
        if selected_bones and attr_index_bone:
            for bone in selected_bones:
                action_bone = self.add_get_action(bone.id_data)
                bone_path = bone.path_from_id()
                bone_fcurves = [fcu for fcu in all_fcurves if fcu.id_data == action_bone and bone_path in fcu.data_path]
                obj_fcurves.update({bone: bone_fcurves})
                obj_fcurves[bone] = sharekeys_add_missing_fcurves(bone, attr_index_bone, obj_fcurves[bone])
        
        if attr_index_obj:
            for obj in library.changeable(context.selected_objects):
                if obj.mode == 'POSE':
                    continue
                action = self.add_get_action(obj)
                obj_fcurves.update({obj: [fcu for fcu in all_fcurves if fcu.id_data == action]})
                obj_fcurves[obj] = sharekeys_add_missing_fcurves(obj, attr_index_obj, obj_fcurves[obj])
                
                #add animation to data if exists in other same type of objects
                if obj.data is not None and obj.type in actions_data_types and library.can_change(obj.data):
                    action_data = self.add_get_action(obj.data)
                    
                    obj_fcurves.update({obj.data: [fcu for fcu in all_fcurves if fcu.id_data == action_data]})
                    obj_fcurves[obj.data] = sharekeys_add_missing_fcurves(obj.data, attr_index_obj, obj_fcurves[obj.data])
        
        ####write all the keyframes####
        for obj, fcurves in obj_fcurves.items():
            #the object that plays the F-curves, and how it plays them in time
            owner = obj.id_data if type(obj) == bpy.types.PoseBone else obj
            for fcu in fcurves:
                if filter_properties(context.scene.animtoolbox, fcu):
                    continue
                time = animdata.time_map(owner, fcu.id_data)
                found_frames = [keyframe.co[0] for keyframe in fcu.keyframe_points]
                for scene_frame, interpolation in frames.items():
                    #a strip that repeats its action has one cycle that can be keyed
                    if time.repeats is not None and not time.plays_key_on(scene_frame):
                        continue
                    frame = time.to_keys(scene_frame)
                    if any(abs(frame - found) < 1e-3 for found in found_frames):
                        continue

                    if len(fcu.keyframe_points):
                        keyframe = fcu.keyframe_points.insert(frame = frame, value = fcu.evaluate(frame))
                    else:
                        #Get the value from the bone or object
                        if type(obj) == bpy.types.PoseBone:
                            #Removing the bones path from the data path
                            attr = fcu.data_path.replace(obj.path_from_id(),'')
                            if attr[0] == '.' : attr = attr[1:]
                            value = getattr(obj, attr)
                        else: 
                            value = getattr(obj, fcu.data_path)
                        if not isinstance(value, (int, float)):
                            value = value[fcu.array_index]
                        keyframe = fcu.keyframe_points.insert(frame = frame, value = value)
                        keyframe.interpolation = interpolation[0]
                        
                fcu.update()
                
        redraw_areas({'DOPESHEET_EDITOR', 'GRAPH_EDITOR'})
        return {'FINISHED'}
