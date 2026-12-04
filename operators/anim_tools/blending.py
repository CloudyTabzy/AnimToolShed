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

"""Blend the pose: towards the neighbouring keys in world space, or towards the mirrored pose."""

import bpy
import numpy as np
from mathutils import Matrix
from ...core import animdata
from ...core import library
from ...core import quiet
from .common import find_bone_in_datapath, redraw_areas
from .filters import filter_matrix_properties
from .matrices import reverse_childof_constraint
from .keyframes import add_keyframe

def get_matrix(obj, bone = None):
    #get either matrix from bone or matrix world from object
    if obj.mode == 'POSE':
        matrix = bone.matrix.copy()
    else:
        matrix = obj.matrix_world.copy()
        
    return matrix

def set_inbetween_matrix(self, source, matrix, matrix_other):
    
    if self.inbetween_worldmatrix > 0:
        matrix = matrix.copy().lerp(matrix_other, self.inbetween_worldmatrix)
    elif self.inbetween_worldmatrix < 0:
        matrix = matrix.copy().lerp(matrix_other, self.inbetween_worldmatrix*-1)
    
    matrix = reverse_childof_constraint(source, matrix)
    
    return matrix

@quiet.update_callback
def add_inbetween_worldmatrix(self, context):
    '''Adding a Breakdown keyframe that works also in Layers'''
    obj = context.object
    if context.window_manager.atb_ui.is_dragging:
        return
    if obj is None or obj.animation_data is None or not library.can_change(obj):
        quiet.write(self, 'inbetween_worldmatrix', 0.0)
        return
    action = obj.animation_data.action
    if action is None:
        quiet.write(self, 'inbetween_worldmatrix', 0.0)
        return
    # frame = round(context.scene.frame_current, 2)
    
    if not self.inbetween_worldmatrix:
        # scene.frame_set(frame)
        return
    
    if obj.mode == 'POSE' and not context.selected_pose_bones:
        quiet.write(self, 'inbetween_worldmatrix', 0.0)
        return
    bpy.ops.anim.inbetween_world_matrix('INVOKE_DEFAULT')

def get_matrix_other(self, context):
    '''Get the matrix from the other frame, either previous or the next'''
    
    scene = context.scene
    for item, frames in self.items_frames.items():
        #get the next and previous frames
        next_frames = [frame for frame in frames if frame > self.frame]
        if next_frames:
            next_frame = next_frames[0]    
            
        prev_frames = [frame for frame in frames if frame < self.frame]
        if prev_frames:
            prev_frame = prev_frames[-1]    
        if not prev_frame and not next_frame:
            continue
            
        #get all the list of the frames from the different channels for each bone
        #rest of the code is only for posebones
        #creating a new dict to avoid frame_set at the same frame multiple times. It will get the matrix of multiple bones from each frame
        #This is done just to avoid extra scene evaluation using frame_set
        #adding the bone to the new flipped dict key using the frame number
        prev_frame_bones = dict()                   
        if prev_frame in prev_frame_bones:
            prev_frame_bones[prev_frame].append(item)
        else:
            prev_frame_bones.update({prev_frame : [item]})
            
        #the bones that are on the next frame
        next_frame_bones = dict()
        if next_frame in next_frame_bones:
            next_frame_bones[next_frame].append(item)
        else:
            next_frame_bones.update({next_frame : [item]})
                
        #if item.id_data.mode == 'POSE':
            
        #Iterating the flipped dict with the frame as the key        
        for prev_frame, bones in prev_frame_bones.items():
            # go to the frame
            scene.frame_set(int(prev_frame), subframe = prev_frame % 1)
            for bone in bones:
                matrix_prev = get_matrix(bone.id_data, bone)
                self.items_matrix_prev.update({bone : matrix_prev})
        for next_frame, bones in next_frame_bones.items():
            # go to the frame
            scene.frame_set(int(next_frame), subframe = next_frame % 1)
            for bone in bones:
                matrix_next = get_matrix(bone.id_data, bone)
                self.items_matrix_next.update({bone : matrix_next})
                
    #going back to the original current frame
    scene.frame_set(self.frame)

class InbetweenWorldMatrix(bpy.types.Operator):
    """Modal operator used while inbetween world matrix is running before release"""
    bl_idname = "anim.inbetween_world_matrix"
    bl_label = "Inbetween World Matrix"
    bl_options = {'REGISTER', 'UNDO'}
    
    def invoke(self, context, event):
        #reset the values for dragging
        self.stop = False
        context.window_manager.atb_ui.is_dragging = True
        if context.selected_pose_bones:
            paths = [bone.path_from_id() for bone in context.selected_pose_bones]
        
        self.atb = context.window_manager.atb_ui
        self.frame = round(context.scene.frame_current, 2)
        self.inbetween_worldmatrix = self.atb.inbetween_worldmatrix
        
        #naming them as items because it is being used both for bones and objs
        self.items_matrix_prev = dict() 
        self.items_matrix_next = dict()
        
        self.items_matrix_org = dict()
        # self.bones_other_frame = dict()
        self.items_frames = dict()
        
        for obj in context.selected_objects:
            action = obj.animation_data.action
            
            bone = None
            
            fcurves = animdata.fcurves_of(obj, action)
            for fcu in fcurves:
                #filter selected bones
                if obj.mode == 'POSE': #apply only to selected bones
                    if fcu.data_path.split('].')[0]+']' not in paths:
                        continue
                    else:
                        #get the related bone
                        bone = find_bone_in_datapath(fcu.data_path, context)
                        bonename = fcu.data_path.split('"')[1]
                        if bonename in obj.pose.bones:
                            bone = obj.pose.bones[bonename]
                            
                        if bone not in self.items_matrix_org:
                            self.items_matrix_org.update({bone : bone.matrix.copy()})
                            
                else:
                    if obj not in self.items_matrix_org:
                        self.items_matrix_org.update({obj : obj.matrix_world.copy()})
                    bone = obj
                
                #get all the frames from the fcurve
                length = len(fcu.keyframe_points) * 2
                keyframes = np.zeros(length)
                fcu.keyframe_points.foreach_get('co', keyframes)
                #the frames on which the keys are played, which is not where they are stored for a strip edited in tweak mode
                time = animdata.time_map(obj, action)
                frames = sorted([round(time.to_scene(frame), 2) for frame in keyframes[::2]])
                #record all the frames
                if bone in self.items_frames:
                    self.items_frames[bone] += frames
                    self.items_frames[bone] = sorted(set(self.items_frames[bone]))
                else:
                    self.items_frames.update({bone : frames})
                    
        get_matrix_other(self, context)    
                
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
        
    def modal(self, context, event):
        scene = context.scene
        if self.stop:
            context.window_manager.atb_ui.is_dragging = False
            selected_items = context.selected_pose_bones if context.selected_pose_bones else context.selected_objects
            for item in selected_items:
                if scene.tool_settings.use_keyframe_insert_auto:
                    add_keyframe(item)
            quiet.write(self.atb, 'inbetween_worldmatrix', 0.0)
            redraw_areas(['PROPERTIES'])
            #modal is being cancelled because of undo issue with the modal running through the property
            return {'FINISHED'}
        
        if event.value == 'RELEASE':  # Stop the modal on next frame. Don't block the event since we want to exit the field dragging
            self.stop = True

        if self.inbetween_worldmatrix != self.atb.inbetween_worldmatrix:
            self.inbetween_worldmatrix = self.atb.inbetween_worldmatrix

        #Add the inbetween value that was calculated during the invoke
        if self.inbetween_worldmatrix > 0:
            items_matrix_other = self.items_matrix_next
        elif self.inbetween_worldmatrix < 0:
            items_matrix_other = self.items_matrix_prev
        else:
            return {'PASS_THROUGH'}

        for bone, matrix_other in items_matrix_other.items():
            matrix = set_inbetween_matrix(self, bone, self.items_matrix_org[bone], matrix_other)
            matrix = filter_matrix_properties(context, self.items_matrix_org[bone], matrix)
            if bone.id_data.mode == 'POSE':
                bone.matrix = matrix
            else:
                bone.matrix_world = matrix
            
            if scene.tool_settings.use_keyframe_insert_auto:
                add_keyframe(bone)
                        
        return {'PASS_THROUGH'}

def find_mirror_bone(bone):
    #Blender's own naming rules first: suffixes and prefixes such as .L, _R, Left, right
    flipped_name = bpy.utils.flip_name(bone.name)
    if flipped_name != bone.name and flipped_name in bone.id_data.pose.bones:
        return bone.id_data.pose.bones[flipped_name]

    digit = ''
    name = bone.name
    #find if there is a digit number in the end of the name and separate it
    if name.split('.')[-1].isdigit():
        digit = '.' + name.split('.')[-1]
        name = ''.join(name.split('.')[:-1])
    
    #All the conventions and separators
    mirror_conventions = {'L' : 'R', 'R' : 'L', 'l' : 'r', 'r' : 'l', 'Right':'Left', 'Left':'Right', 'right' : 'left', 'left' : 'right', 'LEFT' : 'RIGHT', 'RIGHT' : 'LEFT'}
    indexes = (0, -1)
    separators = ('.', '_', '-', ' ')
    rig = bone.id_data
    
    for separator in separators:
        for i in indexes:
            if name.split(separator)[i] in mirror_conventions:
                side = name.split(separator)[i]
                mirror_side = mirror_conventions[side]
                mirror_name = name.replace(side, mirror_side)
                if mirror_name + digit in rig.pose.bones:
                    return rig.pose.bones[mirror_name + digit]
    
    startend = {'Right':'Left', 'Left':'Right', 'right' : 'left', 'left' : 'right', 'LEFT' : 'RIGHT', 'RIGHT' : 'LEFT'}
    for side, mirror_side in startend.items():
        if name.endswith(side) or name.startswith(side):
            mirror_name = name.replace(side, mirror_side)
            if mirror_name + digit in rig.pose.bones:
                return rig.pose.bones[mirror_name + digit]
            
    return None

@quiet.update_callback
def blend_to_mirror(self, context):
    '''blend to mirrored pose'''
    
    if context.window_manager.atb_ui.is_dragging:
        return
    else:
        bpy.ops.anim.blend_to_mirror('INVOKE_DEFAULT')

class BlendToMirroModal(bpy.types.Operator):
    """Modal operator used while blend to mirror is running before release"""
    bl_idname = "anim.blend_to_mirror"
    bl_label = "Blend_To_Mirror"
    bl_options = {'REGISTER', 'UNDO'}
    
    #stop: bpy.props.BoolProperty()  # This is used so we don't end up in an infinite loop because we blocked the release event

    def invoke(self, context, event):
        self.stop = False
        self.ui = context.window_manager.atb_ui
        context.window_manager.atb_ui.is_dragging = True
        #keep the initial matrix of each bone, by object and bone name
        self.start_matrices = {(bone.id_data.name, bone.name) : bone.matrix_basis.copy() for bone in context.selected_pose_bones or []}
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    
    def modal(self, context, event):
        scene = context.scene
        #finishing after release
        if self.stop:
            context.window_manager.atb_ui.is_dragging = False
            for bone in context.selected_pose_bones or []:
                if scene.tool_settings.use_keyframe_insert_auto:
                    add_keyframe(bone)
            quiet.write(self.ui, 'blend_mirror', 0.0)
            redraw_areas(['PROPERTIES'])
            #modal is being cancelled because of undo issue with the modal running through the property
            return {'FINISHED'}
        
        if event.value == 'RELEASE':  # Stop the modal on next frame. Don't block the event since we want to exit the field dragging
            self.stop = True
            
        for bone in context.selected_pose_bones or []:
            start_matrix = self.start_matrices.get((bone.id_data.name, bone.name))
            mirror_bone = find_mirror_bone(bone)
            if mirror_bone is None or start_matrix is None:
                continue
            mirror_bone_matrix = mirror_bone.matrix_basis.copy()
            mirror_plane = Matrix.Scale(-1, 4, (1, 0, 0))
            mirrored_matrix = mirror_plane @ mirror_bone_matrix @ mirror_plane
            matrix = start_matrix.lerp(mirrored_matrix, self.ui.blend_mirror)
            matrix = filter_matrix_properties(context, bone.matrix_basis, matrix)
            bone.matrix_basis = matrix
        
        #self['blend_mirror'] = 0
        return {'PASS_THROUGH'}
