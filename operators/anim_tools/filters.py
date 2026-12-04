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

"""Which transform channels a tool works on."""

import bpy
from mathutils import Matrix
from .common import redraw_areas

def filter_matrix_properties(context, original_matrix, new_matrix):
    '''Filter Matrix Values'''
    scene = context.scene
    atb = scene.animtoolbox
    if not any(list(atb.filter_location) + list(atb.filter_rotation)[1:] + list(atb.filter_scale)):
        return new_matrix
    
    org_location, org_rotation, org_scale = original_matrix.decompose()
    new_location, new_rotation, new_scale = new_matrix.decompose()
    org_rotation = original_matrix.to_euler()
    new_rotation = new_matrix.to_euler()
    
    for transform in ('location', 'rotation', 'scale'):
        filter_attr = getattr(atb, 'filter_' + transform)
        #in case of rotation use only xyz, instead of the W
        if transform == 'rotation':
            filter_attr = filter_attr[1:]
        for i in range(len(filter_attr)):
            if not filter_attr[i]:
                continue
            #Get the original value into the new variable
            locals()['new_' + transform][i] = locals()['org_' + transform][i]
    
    return Matrix.LocRotScale(new_location, new_rotation, new_scale)

def filter_properties(context, fcu):
    'Filter the W X Y Z attributes of the transform properties for fcurves'
    
    transformations = ["rotation_quaternion","rotation_euler", "rotation_axis_angle", "location", "scale"]
    #check if the fcurve data path ends with any of the transformations
    if not any(fcu.data_path.endswith(transform) for transform in transformations):
        return True if context.filter_custom_props else False
    
    transform = fcu.data_path.split('"].')[1] if '"].' in fcu.data_path else fcu.data_path
    
    index = fcu.array_index

    if 'rotation' in transform :
        transform = 'rotation'
    
    f_transform = 'filter_' + transform
    
    #in case of channels like bbone_scalein that are no included then return
    if not hasattr(context, f_transform):
        return True
    
    attr = getattr(context, f_transform)
    
    if 'rotation' in transform:
        #when baking to ctrls it is using only 3 arrays in the constraints
        if not fcu.data_path.endswith('rotation_euler') and len(attr) == 3:
            index -= 1
        elif fcu.data_path.endswith('rotation_euler') and len(attr) == 4:
            index += 1
    
    if index >= len(attr):
        return True
    
    return True if attr[index] else False

def filter_draw_ui(self, attr, titel = True):
    layout = self.layout
    if titel:
        split = layout.split(factor = 0.41)
        split.label(text = 'Filter :')
        split.label(text = 'W     X     Y     Z')
    
    box = layout.box()
    row = box.row()
    row.label(text = 'Location')
    row.prop(attr, 'filter_location', text = '')
    row = box.row()
    row.label(text = 'Rotation')
    row.prop(attr, 'filter_rotation', text = '')
    row = box.row()
    row.label(text = 'Scale')
    row.prop(attr, 'filter_scale', text = '')
    
    if hasattr(attr, 'filter_custom_props'):
        row = layout.row(align  = True)
        row.alignment = 'CENTER'
        row.label(text = 'Custom Properties    ')
        row.prop(attr, 'filter_custom_props', text = '')

    if hasattr(attr, 'filter_keyframes'):
        row = layout.row(align  = True)
        row.alignment = 'CENTER'
        row.label(text = 'Selected Keyframes ')
        row.prop(attr, 'filter_keyframes', text = '')

class FilterUI(bpy.types.Operator):
    """Filter Location Rotation and Scale Properties"""
    bl_idname = "fcurves.filter_ui"
    bl_label = "Filter              W     X     Y     Z"
    bl_options = {'REGISTER', 'UNDO'}
    
    def invoke(self, context, event):
        wm = context.window_manager
        return wm.invoke_popup(self, width = 150)
    
    def draw(self, context):
        filter_draw_ui(self, context.scene.animtoolbox)
    
    def execute(self, context):
        return {'CANCELLED'}

def filter_name_update(self, context):
    '''The name displayed on the filter button'''
    scene = context.scene
    atb = scene.animtoolbox
    atb.filter_name = ''
    if not any(list(atb.filter_location) + list(atb.filter_rotation) + list(atb.filter_scale)):
        return
    
    #Write the name of the transforms and array that are being used
    array_dict = {0 : 'x', 1 : 'y', 2 : 'z'}
    array_rot_dict = {0 : 'w', 1 : 'x', 2 : 'y', 3 : 'z'}
    for transform in ('location', 'rotation', 'scale'):
        filter_attr = getattr(atb, 'filter_' + transform)
        if not any(list(filter_attr)):
            continue
        if atb.filter_name != '':
            atb.filter_name = atb.filter_name + ' / '
            
        atb.filter_name += transform[0].upper() + ' ('
        
        array_count = 0
        for i in range(len(filter_attr)):
            if not filter_attr[i]:
                continue
            if array_count:
                atb.filter_name += '.'
                
            if transform == 'rotation':
                atb.filter_name += array_rot_dict[i]
            else:
                atb.filter_name += array_dict[i]
            
            array_count +=1
            # if i != len(filter_attr)-1:
            #     atb.filter_name += '.'
                
        atb.filter_name += ')'
    #remove the last point
    #atb.filter_name = atb.filter_name[:-1]
    redraw_areas(['VIEW_3D'])
