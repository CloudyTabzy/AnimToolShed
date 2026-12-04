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

"""Rotation modes: conversion, euler continuity and the search for the best euler order."""

import bpy
import numpy as np
import mathutils
from math import pi
from .. import motion_path
from ...core import animdata
from ...core import library

def compatible_rotation(bone, bones_prevrot):
    '''Make sure the bone is not flipping and is compatible with previous frame rotation'''
    rotation_channel = rot_mode_to_channel(bone.rotation_mode)
    if rotation_channel == 'rotation_axis_angle':
        return
    previous = bones_prevrot.get(bone)
    if previous is not None:
        if rotation_channel == 'rotation_euler':
            #A rotation has two euler solutions and Blender picks one for each frame on its own.
            #Take the one that is closest to the previous frame, otherwise the curves jump between them
            bone.rotation_euler = bone.rotation_euler.to_matrix().to_euler(bone.rotation_mode, previous)
        else:
            getattr(bone, rotation_channel).make_compatible(previous)
    bones_prevrot[bone] = getattr(bone, rotation_channel).copy()

def rot_mode_to_channel(to_rot_mode):
    '''convert rotation mode to fcurve path transform'''
    if len(to_rot_mode) == 3:
        to_rot_mode_fcu = 'rotation_euler'
    elif to_rot_mode == 'QUATERNION':
        to_rot_mode_fcu = 'rotation_quaternion'
    else:
        to_rot_mode_fcu = 'rotation_axis_angle'
        
    return to_rot_mode_fcu

#################################################
# actual euler filter

def euler_to_string(e):
    return "%.2f, %.2f, %.2f" % (r(e[0]), r(e[1]), r(e[2]))

def degrees(a):
    return a / 360.0 * 2 * pi

def d(a):
    return degrees(a)

def r(a):
    return a / (2 * pi) * 360.0

def wrap_angle(a):
    return (a + pi) % (2 * pi) - pi

def euler_distance(e1, e2):
    return abs(e1[0] - e2[0]) + abs(e1[1] - e2[1]) + abs(e1[2] - e2[2])

def euler_axis_index(axis):
    if axis == 'X':
        return 0
    if axis == 'Y':
        return 1
    if axis == 'Z':
        return 2
    return None

def flip_euler(euler, rotation_mode):
    ret = euler.copy()
    inner_axis = rotation_mode[0]
    outer_axis = rotation_mode[2]
    middle_axis = rotation_mode[1]

    ret[euler_axis_index(inner_axis)] += pi
    ret[euler_axis_index(outer_axis)] += pi
    ret[euler_axis_index(middle_axis)] *= -1
    ret[euler_axis_index(middle_axis)] += pi
    return ret

def naive_flip_diff(a1, a2):
    while abs(a1 - a2) > pi:
        if a1 < a2:
            a2 -= 2 * pi
        else:
            a2 += 2 * pi

    return a2

def euler_filter(kfs, rotation_mode):
    if len(kfs) <= 1:
        return kfs
    # prev = kfs[0]["rotation_euler"]
    # ret = [{"key": kfs[0]["key"],
    #         "rotation_euler": prev.copy()}]
    prev = kfs[0]
    ret = [prev.copy()]
    for i in range(1, len(kfs)):
        e = kfs[i].copy()
        e[0] = naive_flip_diff(prev[0], e[0])
        e[1] = naive_flip_diff(prev[1], e[1])
        e[2] = naive_flip_diff(prev[2], e[2])

        fe = flip_euler(e, rotation_mode)
        fe[0] = naive_flip_diff(prev[0], fe[0])
        fe[1] = naive_flip_diff(prev[1], fe[1])
        fe[2] = naive_flip_diff(prev[2], fe[2])

        de = euler_distance(prev, e)
        dfe = euler_distance(prev, fe)
        # print("distance: %s, flipped distance: %s Euler %s frame %s" % (de, dfe, kfs[i], i))

        if dfe < de:
            e = fe
        prev = e
        ret.append(e)
        # ret += [{"key": kfs[i]["key"],
        #          "rotation_euler": e}]
    return ret


#################################################

def add_inbetweens(smartframes):
    inbetweens = []
    for i, frame in enumerate(smartframes[:-1]):
        # if (smartframes[i+1] - frame) <= 1:
        #     continue
        if (smartframes[i+1] - frame) <= 1:
            continue
            
        inbetweens.append(round(frame + (smartframes[i+1] - frame)*1/3, 2)) 
        inbetweens.append(round(frame + (smartframes[i+1] - frame)*2/3, 2))    
    inbetweens.sort()

    # all_frames = sorted(self.frames + self.inbetweens)
    return inbetweens

def set_auto_handles(fcurves, frame_range, time = None):
    '''frame_range holds scene frames. time tells where the keys are played, when that is not where they are stored'''

    for fcu in fcurves:
        for keyframe in fcu.keyframe_points:
            frame = keyframe.co[0] if time is None or time.same else round(time.to_scene(keyframe.co[0]), 2)
            if frame in frame_range:
                keyframe.handle_right_type = 'AUTO'
                keyframe.handle_left_type = 'AUTO'
        fcu.update()

def add_interpolations(fcurves, fcu_inbetweens, frames = None, time = None):
    '''Turn the values that were sampled between the keys into handles.

    fcu_inbetweens holds for an F-curve the values on the frames a third and two thirds into the gaps
    between its keys (it may hold other frames as well). A gap that lacks one of the two keeps its handles.
    frames limits the work to the gaps that start on one of these frames.
    time tells where the keys are played, when that is not where they are stored: frames and the frames
    of fcu_inbetweens are frames of the scene'''

    if time is None:
        time = animdata.SAME_TIME

    for fcu in fcurves:
        samples = fcu_inbetweens.get(fcu)
        if not samples:
            continue
        fcu.update()
        keys = fcu.keyframe_points

        for i in range(len(keys) - 1):
            #the gap between the two keys as it is played. A reversed strip plays the second key first
            played = round(time.to_scene(keys[i].co[0]), 2)
            next_played = round(time.to_scene(keys[i+1].co[0]), 2)
            gap_start, gap_end = min(played, next_played), max(played, next_played)
            if frames:
                if gap_start not in frames:
                    continue

            if gap_end - gap_start <= 1:
                keys[i].handle_right_type = 'AUTO'
                keys[i+1].handle_left_type = 'AUTO'
                fcu.update() 
                continue
            
            if keys[i].interpolation != 'BEZIER':
                continue

            #the same frames that add_inbetweens made
            first = samples.get(round(gap_start + (gap_end - gap_start)*1/3, 2))
            second = samples.get(round(gap_start + (gap_end - gap_start)*2/3, 2))
            if first is None or second is None:
                continue
            
            P0 = keys[i].co[1]
            P3 = keys[i+1].co[1]
            P1, P2 = (first, second) if played <= next_played else (second, first)
                        
            cp1 = (1/6)*( -5*P0 + 18*P1 - 9*P2 + 2*P3)
            cp2 = (1/6)*(  2*P0 -  9*P1 +18*P2 - 5*P3)

            #apply handle types
            keys[i].handle_right_type = 'FREE'
            keys[i].handle_left_type = 'FREE'
            keys[i+1].handle_right_type = 'FREE'
            keys[i+1].handle_left_type = 'FREE'

            #handles on a third of the gap make the curve a plain cubic over time, which is what was fitted
            key_gap = keys[i+1].co[0] - keys[i].co[0]
            keys[i].handle_right = [keys[i].co[0] + key_gap / 3, cp1]
            keys[i+1].handle_left = [keys[i].co[0] + key_gap * 2 / 3, cp2]

        fcu.update()

class FindRotationMode(bpy.types.Operator):
    """Recommend an euler rotation to avoid gimbal lock"""
    bl_idname = "anim.find_rotation_mode"
    bl_label = "Find an Euler Rotation Mode"
    bl_options = {'REGISTER', 'UNDO'}

    
    def invoke(self, context, event):
        selected_bones = context.selected_pose_bones
        if not selected_bones:
            return {'CANCELLED'}
        
        smartframes = set()
        rotation_modes = ('XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX')
        axis_index = {'X' : 0, 'Y' : 1, 'Z' : 2}
        self.bone_rot_modes = dict()
        
        for posebone in selected_bones:
            if not posebone.id_data.animation_data:
                continue
            if not posebone.id_data.animation_data.action:
                continue
            #get the transform from the original rot mode
            transform = rot_mode_to_channel(posebone.rotation_mode)
            # data_path = posebone.path_from_id() + '.' + transform
            keyframes = motion_path.get_bone_keyframes(posebone, transform)
            smartframes = sorted(set(map(lambda x: round(x, 2), keyframes[::2])))
            #store all the euler rotations of all the different options
            mid_axis_values = dict()
            axis_eulers = dict()
            for to_rot_mode in rotation_modes:
                rot_mode = posebone.rotation_mode
                obj = posebone.id_data
                # fcurves = obj.animation_data.action.fcurves
                fcurves = animdata.assigned_fcurves(obj)
                new_rot_eulers = []
                
                #get the values from the original rotation
                for frame in smartframes:
                    new_rot = convert_rotation(posebone, fcurves, frame, to_rot_mode)                         
                    new_rot_eulers.append(new_rot)
                    
                #apply Euler filter
                # new_rot_eulers = euler_filter(new_rot_eulers, to_rot_mode)
                
                axis_eulers.update({to_rot_mode : new_rot_eulers})
                #get a dictionary with only the mid axis values
                mix_axis_index = axis_index[to_rot_mode[1]]
                mid_axis_values.update({to_rot_mode : [abs(rot[mix_axis_index]) for rot in new_rot_eulers]})
                                
            # get the axis that has the least 90 degrees on the mid axis
            self.rotation_90_counts = dict()
            for rot_mode, values in mid_axis_values.items():
                avg_diff = average_difference(values, 1.57)
                self.rotation_90_counts.update({rot_mode : avg_diff})
            #sort the dictionary using the values from of the  avg_diff
            self.rotation_90_counts = dict(sorted(self.rotation_90_counts.items(), key=lambda item: item[1], reverse=True))
            self.bone_rot_modes.update({posebone.name : self.rotation_90_counts})
            
            context.scene.animtoolbox.rotation_mode = list(self.rotation_90_counts.keys())[0]

        if not self.bone_rot_modes:
            return {'CANCELLED'}
        wm = context.window_manager
        return wm.invoke_props_dialog(self, width=300) #+ max([len(bone.name) for bone in selected_bones])

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.alignment = 'CENTER'
        row.label(text = 'Avoid gimbal locks!')
        row = layout.row()
        row.alignment = 'CENTER'
        row.label(text = 'Rotation modes listed from best to worst')
        for bonename, rot_modes in self.bone_rot_modes.items():
            row = layout.split(factor = 0.4)
            # row.alignment = 'CENTER'
            row.label(text = 'bone' + bonename + ':', icon = 'BONE_DATA')
            # row = layout.row()
            # row.alignment = 'CENTER'
            rot_list = ''.join([rot + ', ' for rot in rot_modes])
            row.label(text = rot_list)

        
    def execute(self, context):
        return {'CANCELLED'}

def average_difference(lst, target):
    return np.mean(np.abs(np.array(lst) - target))

def convert_rotation(posebone, fcurves, frame, to_rot_mode):
    
    #get the transform from the original rot mode
    transform = rot_mode_to_channel(posebone.rotation_mode)
    data_path = posebone.path_from_id() + '.' + transform
    # to_rot_mode = context.scene.animtoolbox.rotation_mode
    to_rot_mode_fcu = rot_mode_to_channel(to_rot_mode)
    
    #define array length
    from_rot_range = 3 if len(posebone.rotation_mode) == 3 else 4
    
    #Get the original rotation
    rot = []
    for i in range(from_rot_range):
        #get the original fcurve
        fcu = fcurves.find(data_path, index = i)
        if fcu is None:
            continue
        rot.append(fcu.evaluate(frame))
    if len(posebone.rotation_mode) == 3:
        org_rot = mathutils.Euler(rot, posebone.rotation_mode)
    else:
        org_rot = mathutils.Quaternion(rot)

    #get the new value as Euler or quaternions
    if transform == 'rotation_euler':
        if to_rot_mode_fcu != 'rotation_euler':
            new_rot = org_rot.to_quaternion()
        else:
            matrix = org_rot.to_matrix()
            new_rot = matrix.to_euler(to_rot_mode)
            
    elif transform == 'rotation_quaternion':
        if to_rot_mode_fcu == 'rotation_euler':
            new_rot = org_rot.to_euler(to_rot_mode)
        elif to_rot_mode_fcu == 'rotation_axis_angle':
            new_rot = org_rot.to_euler(to_rot_mode)
            
    elif transform == 'rotation_axis_angle':
        if to_rot_mode_fcu == 'rotation_euler':
            new_rot = org_rot.to_euler(to_rot_mode)
        elif to_rot_mode_fcu == 'rotation_quaternion':
            new_rot = org_rot.to_quaternion()
        
    return new_rot

class ConvertRotationMode(bpy.types.Operator):
    """Convert the rotation keyframes to a new rotation mode using smartbake"""
    bl_idname = "anim.convert_rotation_mode"
    bl_label = "Convert Rotation Mode"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(context.selected_pose_bones) and library.poll(cls, context)

    def switch_rot_mode_keyframes(self, obj, posebone):
        # Switching any rotation mode keyframes to the new rotation mode value using to_rot_mode_index
        bone_path = posebone.path_from_id() + '.' if type(posebone) == bpy.types.PoseBone else ''
        fcurves = animdata.assigned_fcurves(obj)
        fcu_rotation_mode = fcurves.find(data_path = bone_path + 'rotation_mode', index = 0)
        if fcu_rotation_mode:
            for keyframe in fcu_rotation_mode.keyframe_points:
                keyframe.co[1] = self.to_rot_mode_index

    def execute(self, context):
        scene = context.scene
        selected_bones = context.selected_pose_bones
        # smartframes = set()
        
        to_rot_mode = scene.animtoolbox.rotation_mode
        to_rot_mode_fcu = rot_mode_to_channel(to_rot_mode)
        #Getting the index of the rotation mode we want to convert to
        self.to_rot_mode_index = list(scene.animtoolbox.bl_rna.properties['rotation_mode'].enum_items.keys()).index(to_rot_mode)
        #get the keyframes from the bones
        for posebone in selected_bones:
            
            if to_rot_mode == posebone.rotation_mode:
                continue
            obj = posebone.id_data
            if not library.can_change(obj):
                continue
            action = animdata.assigned_action(obj)
            if action is None:
                #nothing to convert, only the mode changes
                posebone.rotation_mode = to_rot_mode
                continue
            fcurves = animdata.fcurves_of(obj, action, ensure = True)
            fcu_inbetweens = dict()
            fcu_keyframes = dict()
            #get the transform from the original rot mode
            transform = rot_mode_to_channel(posebone.rotation_mode)
            # data_path = posebone.path_from_id() + '.' + transform

            keyframes = motion_path.get_bone_keyframes(posebone, transform)
            
            # rotation_mode_keyframes = emp.get_bone_keyframes(posebone, 'rotation_mode')
            self.switch_rot_mode_keyframes(obj, posebone)

            inbetweens = []
            smartframes = sorted(set(map(lambda x: round(x, 2), keyframes[::2])))
            #get all interpolations and handle types of the keyframes
            if len(smartframes) > 1:
                handle_types = motion_path.get_bone_keyframes(posebone, transform, property = 'interpolation')
                interpolations = handle_types[::3]
                handle_left_type = handle_types[1::3]
                handle_right_type = handle_types[2::3]
 
                inbetweens = add_inbetweens(smartframes)
            
            all_frames = sorted(smartframes + inbetweens)
            new_path = posebone.path_from_id() + '.' + to_rot_mode_fcu
            
            #define array length
            to_rot_range = 3 if to_rot_mode_fcu == 'rotation_euler' else 4
            # from_rot_range = 3 if len(posebone.rotation_mode) == 3 else 4
            
            #create or find he fcurves
            new_fcurves = []
            group = None

            for i in range(to_rot_range):
                #find the target fcurve or create a new one
                fcu_new = fcurves.find(data_path = new_path, index = i)
                
                #start fresh
                if fcu_new is None:
                    fcu_new = fcurves.new(data_path = new_path, index = i)
                    if group is None:
                        group = animdata.group_fcurve(obj, fcu_new, posebone.name)
                    else:
                        fcu_new.group = group
                new_fcurves.append(fcu_new)
            
            new_rot_eulers = []
            
            #get all the rotations in a list
            for frame in all_frames:
                new_rot = convert_rotation(posebone, fcurves, frame, to_rot_mode)
                new_rot_eulers.append(new_rot)
            
            #apply Euler filter
            if to_rot_mode_fcu == 'rotation_euler':
                new_rot_eulers = euler_filter(new_rot_eulers, to_rot_mode)
            
            #get the values from the original rotation
            for frame, new_rot in zip(all_frames, new_rot_eulers):

                for i in range(to_rot_range):
                    new_fcu = new_fcurves[i]
                    
                    if frame in smartframes:
                        if new_fcu in fcu_keyframes:
                            frame_new_rot = fcu_keyframes[new_fcu]
                            frame_new_rot.update({frame : new_rot[i]})
                            fcu_keyframes[new_fcu].update(frame_new_rot)
                        else:
                            fcu_keyframes.update({new_fcu : {frame : new_rot[i]}})
                            
                    # Storing the inbetween values in dictionaries
                    elif frame in inbetweens:
                        if new_fcu in fcu_inbetweens:
                            frame_new_rot = fcu_inbetweens[new_fcu]
                            frame_new_rot.update({frame : new_rot[i]})
                            fcu_inbetweens[new_fcu].update(frame_new_rot)
                        else:
                            fcu_inbetweens.update({new_fcu : {frame : new_rot[i]}})
                                                    
            #write the keyframes
            for i in range(to_rot_range):
                new_fcu = new_fcurves[i]
                for frame_index, frame in enumerate(smartframes):
                    found_key = False
                    #find the keyframe
                    for keyframe in new_fcu.keyframe_points:
                        if keyframe.co[0] == frame:
                            found_key = True
                            break
                    
                    #if not found add a new one    
                    if not found_key:
                        new_fcu.keyframe_points.add(1)
                        keyframe = new_fcu.keyframe_points[-1]
                        
                    keyframe.co = (frame, fcu_keyframes[new_fcu][frame])
                    if inbetweens:
                        keyframe.interpolation = interpolations[frame_index] 
                        keyframe.handle_left_type = handle_left_type[frame_index]
                        keyframe.handle_right_type = handle_right_type[frame_index]
                    
                new_fcu.update()
            
            if inbetweens:
                add_interpolations(new_fcurves, fcu_inbetweens)
            
            posebone.rotation_mode = to_rot_mode
            
        return {'FINISHED'}
