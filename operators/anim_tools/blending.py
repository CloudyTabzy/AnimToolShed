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
from ...core import lookup
from ...core import quiet
from .common import redraw_areas
from .filters import filter_matrix_properties
from .matrices import reverse_childof_constraint
from .keyframes import add_keyframe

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
    
    if not self.inbetween_worldmatrix:
        return
    
    if obj.mode == 'POSE' and not context.selected_pose_bones:
        quiet.write(self, 'inbetween_worldmatrix', 0.0)
        return
    bpy.ops.anim.inbetween_world_matrix('INVOKE_DEFAULT')

def item_matrix(item):
    '''The matrix the inbetween blends: the pose matrix of a bone, the world matrix of an object'''
    return item.matrix.copy() if isinstance(item, bpy.types.PoseBone) else item.matrix_world.copy()

def get_matrix_other(self, context):
    '''The matrices of the items on their previous and on their next key.
    An item with a key on one side only gets a matrix for that side only.'''
    scene = context.scene
    #the items by the frame they need, so that every frame is evaluated once
    prev_frame_items = dict()
    next_frame_items = dict()
    for key, frames in self.items_frames.items():
        prev_frames = [frame for frame in frames if frame < self.frame]
        if prev_frames:
            prev_frame_items.setdefault(prev_frames[-1], []).append(key)
        next_frames = [frame for frame in frames if frame > self.frame]
        if next_frames:
            next_frame_items.setdefault(next_frames[0], []).append(key)

    try:
        for frame_items, matrices in ((prev_frame_items, self.items_matrix_prev), (next_frame_items, self.items_matrix_next)):
            for frame, keys in frame_items.items():
                scene.frame_set(int(frame), subframe = frame % 1)
                for key in keys:
                    matrices[key] = item_matrix(lookup.find_item(key))
    finally:
        #going back to the original current frame
        scene.frame_set(int(self.frame), subframe = self.frame % 1)

class InbetweenWorldMatrix(bpy.types.Operator):
    """Modal operator used while inbetween world matrix is running before release"""
    bl_idname = "anim.inbetween_world_matrix"
    bl_label = "Inbetween World Matrix"
    bl_options = {'REGISTER', 'UNDO'}
    
    def invoke(self, context, event):
        #reset the values for dragging
        self.stop = False
        ui = context.window_manager.atb_ui
        ui.is_dragging = True
        try:
            self.collect(context)
        except Exception:
            #a slider that stays marked as dragged would block every slider of the add-on
            ui.is_dragging = False
            quiet.write(ui, 'inbetween_worldmatrix', 0.0)
            raise
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def collect(self, context):
        '''The items to blend with their matrices now and on their previous and next keys.
        Items are kept by name (core/lookup.py) and found again on every step of the drag.'''
        self.frame = round(context.scene.frame_current, 2)
        self.inbetween_worldmatrix = context.window_manager.atb_ui.inbetween_worldmatrix

        #naming them as items because it is being used both for bones and objs
        self.items_matrix_prev = dict()
        self.items_matrix_next = dict()

        self.items_matrix_org = dict()
        self.items_frames = dict()

        selected_bones = context.selected_pose_bones or []
        #objects without animation have no keys to blend between, linked ones cannot be changed
        for obj in library.changeable(context.selected_objects):
            action = animdata.assigned_action(obj)
            if action is None:
                continue
            if obj.mode == 'POSE':
                #the selected bones of this object, by the start of their data paths
                items = {bone.path_from_id(): bone for bone in selected_bones if bone.id_data == obj}
            else:
                items = {'': obj}
            if not items:
                continue
            #the frames on which the keys are played, which is not where they are stored for a strip edited in tweak mode
            time = animdata.time_map(obj, action)
            for fcu in animdata.fcurves_of(obj, action):
                if obj.mode == 'POSE':
                    path = fcu.data_path.split('].')[0] + ']'
                    item = items.get(path)
                    if item is None:
                        continue
                else:
                    item = obj
                key = lookup.item_key(item)
                if key not in self.items_matrix_org:
                    self.items_matrix_org[key] = item_matrix(item)

                #get all the frames from the fcurve
                keyframes = np.zeros(len(fcu.keyframe_points) * 2)
                fcu.keyframe_points.foreach_get('co', keyframes)
                frames = [round(time.to_scene(frame), 2) for frame in keyframes[::2]]
                self.items_frames[key] = sorted(set(self.items_frames.get(key, [])).union(frames))

        get_matrix_other(self, context)

    def modal(self, context, event):
        scene = context.scene
        ui = context.window_manager.atb_ui
        if self.stop:
            ui.is_dragging = False
            if scene.tool_settings.use_keyframe_insert_auto:
                #the items the slider moved, not other selected objects that have no keys to blend between
                for key in self.items_matrix_org:
                    item = lookup.find_item(key)
                    if item is not None:
                        add_keyframe(item)
            quiet.write(ui, 'inbetween_worldmatrix', 0.0)
            redraw_areas(['PROPERTIES'])
            #modal is being cancelled because of undo issue with the modal running through the property
            return {'FINISHED'}

        if event.value == 'RELEASE':  # Stop the modal on next frame. Don't block the event since we want to exit the field dragging
            self.stop = True

        if self.inbetween_worldmatrix != ui.inbetween_worldmatrix:
            self.inbetween_worldmatrix = ui.inbetween_worldmatrix

        #Add the inbetween value that was calculated during the invoke
        if self.inbetween_worldmatrix > 0:
            items_matrix_other = self.items_matrix_next
        elif self.inbetween_worldmatrix < 0:
            items_matrix_other = self.items_matrix_prev
        else:
            #back at zero, also when the drag was cancelled: every item gets the matrix it started with
            items_matrix_other = self.items_matrix_org

        for key, matrix_other in items_matrix_other.items():
            item = lookup.find_item(key)
            if item is None:
                continue
            matrix = set_inbetween_matrix(self, item, self.items_matrix_org[key], matrix_other)
            matrix = filter_matrix_properties(context, self.items_matrix_org[key], matrix)
            if isinstance(item, bpy.types.PoseBone):
                item.matrix = matrix
            else:
                item.matrix_world = matrix

            if scene.tool_settings.use_keyframe_insert_auto:
                add_keyframe(item)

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
        
        return {'PASS_THROUGH'}
