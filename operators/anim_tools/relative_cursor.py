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

"""Relative Cursor: the 3D cursor follows the selection, as a temporary pivot."""

import bpy
import numpy as np
import mathutils
from mathutils import Matrix
from ...core import idprops
from ...core import selection

class RelativeCursorState:
    '''What the Relative Cursor remembers while it is switched on'''

    def __init__(self):
        self.clear()

    def clear(self):
        self.cursor_matrix = None           # where the tool left the cursor, to notice when the user moves it
        self.last_matrices = []             # matrices of the selection at the last update, to notice when it moves
        self.transform_pivot_point = None   # the pivot point to give back when the tool is switched off

cursor_state = RelativeCursorState()

def relative_cursor_frame(self, context):
    '''updating the cursor matrix after every frame change'''
    context = bpy.context
    obj = context.object
    if context.selected_pose_bones:
        selected_items = context.selected_pose_bones
        attr = 'matrix'
    else:
        selected_items = context.selected_objects
        attr = 'matrix_world'
    update_cursor_matrix(context)
    cursor_state.last_matrices = [getattr(item, attr).copy() for item in selected_items]

def cursor_change_post(self, context):
    '''Depsgraph Handler to update cursor matrix if it was moved'''
    context = bpy.context
    
    if context.selected_pose_bones:
        new_matrices = [bone.matrix.copy() for bone in context.selected_pose_bones]
    else:
        new_matrices = [obj.matrix_world.copy() for obj in context.selected_objects or []]
    if not new_matrices:
        return
        
    #checking if the selection was moving and have different matrix
    if cursor_state.last_matrices != new_matrices:
        update_cursor_matrix(context)
        cursor_state.last_matrices = new_matrices
        
    #check if the cursor was moved
    if cursor_state.cursor_matrix is None:
        cursor_state.cursor_matrix = context.scene.cursor.matrix.copy()
    if context.scene.cursor.matrix == cursor_state.cursor_matrix:
        return
    assign_relative_cursor_prop(context)
    cursor_state.cursor_matrix = context.scene.cursor.matrix.copy()

def cursor_change_pre(self, context):
    '''Depsgraph Handler to update cursor matrix if it was changed'''
    context = bpy.context

    #check if selection was changed    
    if context.selected_pose_bones:
        selected_items = context.selected_pose_bones
        item_selection = selection.tracked_bones()
    else:
        selected_items = context.selected_objects
        item_selection = selection.tracked_objects()
        
    if set(selected_items) != set(item_selection):
        if len(selected_items) > 1 or len(selected_items) < len(item_selection):
            assign_relative_cursor_prop(context)
            return
        
        item = selected_items[0]
        if 'relative_cursor' in item:
            update_cursor_matrix(context)
        else:
            assign_relative_cursor_prop(context)           
        return

def get_matrix_avg(selected_items):
    '''get the average between the matrices of all the selected items'''
    if hasattr(selected_items[0], 'matrix'):
        locs, rots, scales = zip(*(bone.matrix.decompose() for bone in selected_items))
    else:
        locs, rots, scales = zip(*(obj.matrix_world.decompose() for obj in selected_items))

    translations = np.array(locs)
    rotations = np.array(rots)

    loc_avg = translations.mean(axis = 0)
    rot_avg = rotations.mean(axis = 0)
    rot_avg = mathutils.Quaternion(rot_avg)
  
    return Matrix.LocRotScale(loc_avg, rot_avg, scales[0])

def update_cursor_matrix(context):
    '''updating the new position of the Cursor'''
    selected_bones = context.selected_pose_bones
    cursor = context.scene.cursor
    if selected_bones:
        item = selected_bones[0]
        selected_items = selected_bones
    else:
        item = context.object
        selected_items = context.selected_objects
        
    # for bone in selected_bones:
    if len(selected_items) > 1:
        #multiple selection cursor is relative to the center of all the selections
        item_matrix = get_matrix_avg(selected_items)
    else:
        if hasattr(item, 'matrix'):
            item_matrix = item.id_data.matrix_world @ item.matrix
        else:
            item_matrix = item.matrix_world
    
    #apply the new cursor position based on previous cursor
    relative_matrix = idprops.read_matrix(item, 'relative_cursor')
    if relative_matrix is None:
        return
    cursor.matrix = item_matrix  @ relative_matrix.inverted()
    cursor_state.cursor_matrix = cursor.matrix.copy()

def assign_relative_matrix(context, items, prop = 'relative_cursor'):
    '''get the cursor relative matrices either from object or bones'''
    cursor_matrix = context.scene.cursor.matrix
    matrix_avg = get_matrix_avg(items)
    
    for item in items:
        item_matrix = item.id_data.matrix_world @ item.matrix if hasattr(item, 'matrix') else item.matrix_world
        #check if it's a bone or object
        if hasattr(item, 'matrix'):
            item_matrix = item.id_data.matrix_world @ item.matrix
            cursor_state.last_matrices.append(item.matrix.copy())
        else:
            item_matrix = item.matrix_world
            cursor_state.last_matrices.append(item.matrix_world.copy())
        
        item_matrix = matrix_avg if len(items) > 1 else item_matrix
        matrix_dist = cursor_matrix.inverted() @ item_matrix
        item[prop] = matrix_dist
        
    return matrix_dist

def assign_relative_cursor_prop(context):
    '''Updating the matrix property of the cursor distance on the bone'''
    
    cursor_state.last_matrices = []
    
    if context.selected_pose_bones:
        selected_items = context.selected_pose_bones
        item_selection = selection.tracked_bones()
    else:
        selected_items = context.selected_objects
        item_selection = selection.tracked_objects()
        
    # cursor_matrix = context.scene.cursor.matrix
    #Assigning the Matrix property
    if selected_items:
        assign_relative_matrix(context, selected_items)
        
    if len(selected_items) >= len(item_selection):
        return
    
    #In case of Multiple controls, if controls are deselected, then apply the relative matrix also the previous selected controls
    prev_items = set(item_selection) - set(selected_items)
    assign_relative_matrix(context, list(prev_items))

def relative_cursor_handlers(add):
    '''Install or remove the handlers that keep the cursor relative to the selection'''
    handlers = bpy.app.handlers
    for handler_list, function in ((handlers.frame_change_post, relative_cursor_frame),
                                   (handlers.depsgraph_update_pre, cursor_change_pre),
                                   (handlers.depsgraph_update_post, cursor_change_post)):
        if add and function not in handler_list:
            handler_list.append(function)
        while not add and function in handler_list:
            handler_list.remove(function)

class RelativeCursor(bpy.types.Operator):
    """Cursor moves relative to the selection to use as a Temp Pivot"""
    bl_idname = "anim.relative_cursor"
    bl_label = "Relative Cursor"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        # atb = context.scene.animtoolbox
        ui = context.window_manager.atb_ui
        # relative_cursor = ui.relative_cursor
        # obj = context.object
        # selected_bones = context.selected_pose_bones
        
        
        #Turn off, remove the handlers
        if ui.relative_cursor:
            relative_cursor_handlers(add = False)
            if cursor_state.transform_pivot_point is not None:
                context.scene.tool_settings.transform_pivot_point = cursor_state.transform_pivot_point
            cursor_state.clear()
            ui.relative_cursor = False
            return {'FINISHED'}
        
        #Turning on
        ui.relative_cursor = True
        cursor_state.clear()
        cursor_state.transform_pivot_point = context.scene.tool_settings.transform_pivot_point
        cursor_state.cursor_matrix = context.scene.cursor.matrix.copy()
        context.scene.tool_settings.transform_pivot_point = 'CURSOR'
        
        items = context.selected_pose_bones if context.selected_pose_bones else context.selected_objects
        
        if items:
            #if it's a single selection and already has a cursor assigned then don't re-assign
            if len(items) != 1 or 'relative_cursor' not in items[0]:
                assign_relative_cursor_prop(context)

        relative_cursor_handlers(add = True)
            
        return {'FINISHED'}
