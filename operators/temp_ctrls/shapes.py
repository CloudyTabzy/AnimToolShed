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

"""Shapes, sizes and colors of the controllers."""

import bpy
import mathutils
import numpy as np
from ...core import quiet
from .state import session
from .registry import get_bone_ids, get_controllers_controlled
from .constraints import constraint_add
from .rig import add_bone_to_collection, add_ctrl_bone

def draw_wgt(scale, bone, shape = 'sphere'):
    if shape == 'BONE': 
        return None
    if shape == 'ORIGINAL':
        
        return bone.custom_shape
    shape_obj_name = 'WGTB_' + bone.name
    shape_name = 'WGTB_' + shape.lower() + '_' + bone.name

    #check if the object and shape already exists
    if shape_obj_name in bpy.data.objects:
        shape_obj = bpy.data.objects[shape_obj_name]
        #check if the shape exists
        if shape_obj.data.name == shape_name:
            return shape_obj
        elif shape_name in bpy.data.meshes:
            mesh = bpy.data.meshes[shape_name]
            shape_obj.data = mesh
            return shape_obj
        else:
            mesh = bpy.data.meshes.new(shape_name)
            shape_obj.data = mesh
    else:
        if shape_name in bpy.data.meshes:
            bpy.data.meshes.remove(bpy.data.meshes[shape_name])
        mesh = bpy.data.meshes.new(shape_name)
        shape_obj = bpy.data.objects.new(shape_obj_name, mesh)
    
    #coordinates of the different widget shape
    arrows = {'vertices': [(0.0, 0.0, -1.1981923897508295e-08), (0.0, 0.0, 0.40204665064811707), (0.0, 0.40204665064811707, -1.1981923897508295e-08), (0.40204665064811707, 0.0, -1.1981923897508295e-08), (-0.008419156074523926, 0.008419156074523926, 0.39362743496894836), (-0.008419156074523926, 0.008419156074523926, 0.4104657769203186), (-0.008419185876846313, -0.008419156074523926, 0.39362743496894836), (-0.008419156074523926, -0.008419156074523926, 0.4104657769203186), (0.008419156074523926, 0.008419156074523926, 0.39362743496894836), (0.008419156074523926, 0.008419156074523926, 0.4104657769203186), (0.008419156074523926, -0.008419156074523926, 0.39362743496894836), (0.008419156074523926, -0.008419156074523926, 0.4104657769203186), (0.39362743496894836, 0.008419156074523926, -0.008419156074523926), (0.39362743496894836, 0.008419156074523926, 0.008419156074523926), (0.39362743496894836, -0.008419156074523926, -0.008419156074523926), (0.39362743496894836, -0.008419156074523926, 0.008419156074523926), (0.4104657769203186, 0.008419156074523926, -0.008419156074523926), (0.4104657769203186, 0.008419156074523926, 0.008419156074523926), (0.4104657769203186, -0.008419156074523926, -0.008419156074523926), (0.4104657769203186, -0.008419156074523926, 0.008419156074523926), (-0.008419156074523926, 0.4104657769203186, -0.008419167250394821), (-0.008419156074523926, 0.4104657769203186, 0.008419143967330456), (-0.008419156074523926, 0.39362743496894836, -0.008419167250394821), (-0.008419156074523926, 0.39362743496894836, 0.008419143967330456), (0.008419156074523926, 0.4104657769203186, -0.008419167250394821), (0.008419156074523926, 0.4104657769203186, 0.008419143967330456), (0.008419156074523926, 0.39362743496894836, -0.008419167250394821), (0.008419156074523926, 0.39362743496894836, 0.008419143967330456)], 'edges': [[2, 0], [0, 1], [0, 3], [6, 4], [4, 5], [5, 7], [7, 6], [10, 6], [7, 11], [11, 10], [8, 10], [11, 9], [9, 8], [4, 8], [9, 5], [14, 12], [12, 13], [13, 15], [15, 14], [18, 14], [15, 19], [19, 18], [16, 18], [19, 17], [17, 16], [12, 16], [17, 13], [22, 20], [20, 21], [21, 23], [23, 22], [26, 22], [23, 27], [27, 26], [24, 26], [27, 25], [25, 24], [20, 24], [25, 21]], 'faces': []}
    plain_axes = {'vertices': [(0.0, 0.0, 0.40140801668167114), (0.0, 0.0, -0.40140801668167114), (0.40140801668167114, 0.0, 0.0), (-0.40140801668167114, 0.0, 0.0), (0.0, -0.40140801668167114, 0.0), (0.0, 0.40140801668167114, 0.0), (0.0, 0.0, 0.0)], 'edges': [[6, 5], [4, 6], [6, 1], [6, 3], [0, 6], [2, 6]], 'faces': []}
    single_arrow = {'vertices': [(0.0, 1.3104262563956581e-08, 0.2997905910015106), (0.0, 0.0, 0.0), (0.011538410559296608, 0.013322020880877972, 0.29990124702453613), (0.011538410559296608, -0.013321994803845882, 0.29990124702453613), (0.0, 1.7448547495746425e-08, 0.3991762399673462), (-0.011538410559296608, 0.013322020880877972, 0.29990124702453613), (-0.011538410559296608, -0.013321994803845882, 0.29990124702453613)], 'edges': [[0, 1], [2, 4], [2, 3], [5, 2], [3, 6], [5, 6], [6, 4], [4, 5], [4, 3]], 'faces': []}
    circle = {'vertices': [(1.3969838619232178e-09, -1.7606295088512525e-08, -0.4027850925922394), (-0.1541391760110855, -1.6266094249317575e-08, -0.37212488055229187), (-0.2848120629787445, -1.2449531183733598e-08, -0.2848120629787445), (-0.37212488055229187, -6.737637558984488e-09, -0.1541391760110855), (-0.4027850925922394, 5.551115123125783e-17, 0.0), (-0.37212488055229187, 6.737637558984488e-09, 0.1541391760110855), (-0.2848120629787445, 1.2449531183733598e-08, 0.2848120629787445), (-0.1541391760110855, 1.6266094249317575e-08, 0.37212488055229187), (1.3969838619232178e-09, 1.7606295088512525e-08, 0.4027850925922394), (0.1541391760110855, 1.6266094249317575e-08, 0.37212488055229187), (0.2848120629787445, 1.2449531183733598e-08, 0.2848120629787445), (0.37212488055229187, 6.737637558984488e-09, 0.1541391760110855), (0.4027850925922394, 5.551115123125783e-17, 0.0), (0.37212488055229187, -6.737637558984488e-09, -0.1541391760110855), (0.2848120629787445, -1.2449531183733598e-08, -0.2848120629787445), (0.1541391760110855, -1.6266094249317575e-08, -0.37212488055229187)], 'edges': [[1, 0], [2, 1], [3, 2], [4, 3], [5, 4], [6, 5], [7, 6], [8, 7], [9, 8], [10, 9], [11, 10], [12, 11], [13, 12], [14, 13], [15, 14], [0, 15]], 'faces': []}
    cube = {'vertices': [(-0.4013901352882385, -0.4013901352882385, -0.4013901352882385), (-0.4013901352882385, -0.4013901352882385, 0.4013901352882385), (-0.4013901352882385, 0.4013901352882385, 0.4013901352882385), (-0.4013901352882385, 0.4013901352882385, -0.4013901352882385), (0.4013901352882385, -0.4013901352882385, -0.4013901352882385), (0.4013901352882385, -0.4013901352882385, 0.4013901352882385), (0.4013901352882385, 0.4013901352882385, 0.4013901352882385), (0.4013901352882385, 0.4013901352882385, -0.4013901352882385)], 'edges': [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]], 'faces': []}
    sphere = {'vertices': [(0.0, 0.40137654542922974, 0.0), (-0.10388384014368057, 0.3876999318599701, 0.0), (-0.20068827271461487, 0.34760206937789917, 0.0), (-0.2838158905506134, 0.2838158905506134, 0.0), (-0.34760230779647827, 0.20068813860416412, 0.0), (-0.3876999318599701, 0.10388384014368057, 0.0), (-0.40137654542922974, 3.030309159157696e-08, 0.0), (-0.3876999318599701, -0.10388379544019699, 0.0), (-0.34760230779647827, -0.20068813860416412, 0.0), (-0.2838161289691925, -0.2838158905506134, 0.0), (-0.20068827271461487, -0.34760206937789917, 0.0), (-0.10388395935297012, -0.3876999318599701, 0.0), (-1.5630175198566576e-07, -0.40137654542922974, 0.0), (0.10388367623090744, -0.3876999318599701, 0.0), (0.20068803429603577, -0.34760230779647827, 0.0), (0.2838158905506134, -0.2838161289691925, 0.0), (0.34760206937789917, -0.20068837702274323, 0.0), (0.387699693441391, -0.10388403385877609, 0.0), (0.40137654542922974, -1.8660485068267008e-07, 0.0), (0.3876999318599701, 0.10388367623090744, 0.0), (0.34760230779647827, 0.20068803429603577, 0.0), (0.2838161289691925, 0.2838158905506134, 0.0), (0.20068851113319397, 0.34760206937789917, 0.0), (0.10388415306806564, 0.387699693441391, 0.0), (0.0, 2.990487502074757e-08, 0.40137654542922974), (-0.10388384014368057, 2.990487502074757e-08, 0.3876999318599701), (-0.20068827271461487, 2.990487502074757e-08, 0.34760206937789917), (-0.2838158905506134, 2.990487502074757e-08, 0.2838158905506134), (-0.34760230779647827, 1.4952437510373784e-08, 0.20068813860416412), (-0.3876999318599701, 7.476218755186892e-09, 0.10388384014368057), (-0.40137654542922974, 3.564938905328222e-15, 3.030309159157696e-08), (-0.3876999318599701, -7.476218755186892e-09, -0.10388379544019699), (-0.34760230779647827, -1.4952437510373784e-08, -0.20068813860416412), (-0.2838161289691925, -2.990487502074757e-08, -0.2838158905506134), (-0.20068827271461487, -2.990487502074757e-08, -0.34760206937789917), (-0.10388395935297012, -2.990487502074757e-08, -0.3876999318599701), (-1.5630175198566576e-07, -2.990487502074757e-08, -0.40137654542922974), (0.10388367623090744, -2.990487502074757e-08, -0.3876999318599701), (0.20068803429603577, -2.990487502074757e-08, -0.34760230779647827), (0.2838158905506134, -2.990487502074757e-08, -0.2838161289691925), (0.34760206937789917, -1.4952437510373784e-08, -0.20068837702274323), (0.387699693441391, -7.476218755186892e-09, -0.10388403385877609), (0.40137654542922974, -1.425975562131289e-14, -1.8660485068267008e-07), (0.3876999318599701, 7.476218755186892e-09, 0.10388367623090744), (0.34760230779647827, 1.4952437510373784e-08, 0.20068803429603577), (0.2838161289691925, 2.990487502074757e-08, 0.2838158905506134), (0.20068851113319397, 2.990487502074757e-08, 0.34760206937789917), (0.10388415306806564, 2.990487502074757e-08, 0.387699693441391), (-2.990487502074757e-08, 1.782469452664111e-15, 0.40137654542922974), (-3.738109199957762e-08, -0.10388384014368057, 0.3876999318599701), (-4.485731253112135e-08, -0.20068827271461487, 0.34760206937789917), (-5.980975004149514e-08, -0.2838158905506134, 0.2838158905506134), (-2.990487502074757e-08, -0.34760230779647827, 0.20068813860416412), (-2.990487502074757e-08, -0.3876999318599701, 0.10388384014368057), (-2.990487502074757e-08, -0.40137654542922974, 3.030309159157696e-08), (-2.990487502074757e-08, -0.3876999318599701, -0.10388379544019699), (0.0, -0.34760230779647827, -0.20068813860416412), (0.0, -0.2838161289691925, -0.2838158905506134), (1.4952437510373784e-08, -0.20068827271461487, -0.34760206937789917), (2.2428656265560676e-08, -0.10388395935297012, -0.3876999318599701), (2.990486080989285e-08, -1.5630175198566576e-07, -0.40137654542922974), (3.738109199957762e-08, 0.10388367623090744, -0.3876999318599701), (4.485731253112135e-08, 0.20068803429603577, -0.34760230779647827), (5.980975004149514e-08, 0.2838158905506134, -0.2838161289691925), (2.990487502074757e-08, 0.34760206937789917, -0.20068837702274323), (2.990487502074757e-08, 0.387699693441391, -0.10388403385877609), (2.990487502074757e-08, 0.40137654542922974, -1.8660485068267008e-07), (2.990487502074757e-08, 0.3876999318599701, 0.10388367623090744), (0.0, 0.34760230779647827, 0.20068803429603577), (0.0, 0.2838161289691925, 0.2838158905506134), (-1.4952437510373784e-08, 0.20068851113319397, 0.34760206937789917), (-2.2428656265560676e-08, 0.10388415306806564, 0.387699693441391), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)], 'edges': [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 8], [8, 9], [9, 10], [10, 11], [11, 12], [12, 13], [13, 14], [14, 15], [15, 16], [16, 17], [17, 18], [18, 19], [19, 20], [20, 21], [21, 22], [22, 23], [0, 23], [24, 25], [25, 26], [26, 27], [27, 28], [28, 29], [29, 30], [30, 31], [31, 32], [32, 33], [33, 34], [34, 35], [35, 36], [36, 37], [37, 38], [38, 39], [39, 40], [40, 41], [41, 42], [42, 43], [43, 44], [44, 45], [45, 46], [46, 47], [24, 47], [48, 49], [49, 50], [50, 51], [51, 52], [52, 53], [53, 54], [54, 55], [55, 56], [56, 57], [57, 58], [58, 59], [59, 60], [60, 61], [61, 62], [62, 63], [63, 64], [64, 65], [65, 66], [66, 67], [67, 68], [68, 69], [69, 70], [70, 71], [48, 71]], 'faces': []}
    cone = {'vertices': [(-3.0009825735533013e-09, 0.402785062789917, 1.7763568394002505e-15), (0.2848120331764221, 0.2848120331764221, 0.0), (0.402785062789917, 0.0, 0.0), (0.2848120331764221, -0.2848120331764221, 0.0), (-3.0009825735533013e-09, -0.402785062789917, -1.7763568394002505e-15), (-0.2848120331764221, -0.2848120331764221, 0.0), (-0.402785062789917, 0.0, 0.0), (-0.2848120331764221, 0.2848120331764221, 0.0), (-3.0009825735533013e-09, -3.552713678800501e-15, 0.805570125579834)], 'edges': [[0, 1], [0, 8], [8, 1], [1, 2], [8, 2], [2, 3], [8, 3], [3, 4], [8, 4], [4, 5], [8, 5], [5, 6], [8, 6], [6, 7], [8, 7], [7, 0]], 'faces': []}

    shapes = {'arrows':arrows, 'plain_axes':plain_axes,'single_arrow':single_arrow, 'cube':cube, 'sphere' : sphere , 'circle' : circle, 'cone' : cone}
    shape = shape.lower()
    
    mesh.from_pydata(np.array(shapes[shape]['vertices'])*scale , shapes[shape]['edges'], shapes[shape]['faces'])
    shape_obj['WGT_TempCtrl'] = True
    return shape_obj

def original_shape_properties(ctrl, posebone, size):
    '''copy all the properties from the original bone shape'''
    for prop in dir(posebone):
        if ctrl.btc.setup == 'POLE' and prop == 'custom_shape_transform':
            continue
        #iterate only over custom shape properties
        if 'custom_shape' not in prop:
            continue
        if not hasattr(ctrl, prop):
            continue
        value = getattr(posebone, prop)
        if 'scale' in prop:
            value = tuple(value * size)
        setattr(ctrl, prop, value)

def get_ctrls_from_selection(scene, ids, controllers, id_type = 'org_id'):
    '''choose which bones are relevant based on the enum selection properties'''
    
    #if setup_ids is in globals then it is running the operator and should be using selected
    select_filter = 'SELECTED' if session.setup_ids is not None else scene.btc.target
    ctrls = []

    #get the relevant bones
    for rig in controllers:
        if rig.type == 'ARMATURE':
            for ctrl in rig.pose.bones:
                #Filter out Helper bones
                if ctrl.btc.org in {'MCH', 'ORG'}:
                    continue
                id = getattr(ctrl.btc, id_type)
                #filter the bones using btc.target
                if select_filter == 'SELECTED':
                    if id not in ids:
                        continue
                else:
                    if not id:
                        continue
                ctrls.append(ctrl)
                
        elif rig.type == 'EMPTY':
            id = getattr(rig.animtoolbox, 'setup_id')
            # filter the bones using btc.target
            if select_filter == 'SELECTED':
                if id not in ids:
                    continue
            else:
                if not id:
                    continue
            ctrls.append(rig)
            
    return ctrls

def tempctrl_shapesize(self, context):
    '''multiple the size of the controller shapes'''
    
    scene = context.scene
    org_ids = get_bone_ids(context, id = 'org_id')
    setup_ids = get_bone_ids(context, id = 'setup_id')
    controllers, controlled_objs = get_controllers_controlled(context)
    ctrls = get_ctrls_from_selection(scene, setup_ids, controllers, id_type = 'setup_id')
    ctrl_org_bones = map_ctrl_org_bones(org_ids, controllers, controlled_objs, id_type = 'org_id')

    if any([ctrl.type == 'EMPTY' for ctrl in controllers]):
        empty_org_bones = map_ctrl_org_bones(setup_ids, controllers, controlled_objs, id_type = 'setup_id')
        
    for ctrl in ctrls:
        if ctrl.id_data.type == 'ARMATURE':
            scale = mathutils.Vector([self.shape_size]*3)
            
            if ctrl in ctrl_org_bones:
                org_bone = ctrl_org_bones[ctrl]
                if ctrl.custom_shape == org_bone.custom_shape:
                    #Multiple the scale with the scale from the original bone
                    scale = mathutils.Vector(np.array(org_bone.custom_shape_scale_xyz) * tuple([self.shape_size]*3))

            #child bones that have the same bone length get half of the size
            if ctrl.btc.child and round(ctrl.id_data.data.bones[ctrl.name].length, 2) == round(ctrl.id_data.data.bones[ctrl.parent.name].length, 2):
                scale *= 0.5
            ctrl.custom_shape_scale_xyz = scale
            
        elif ctrl.id_data.type == 'EMPTY':
            org_bone = empty_org_bones[ctrl]
            ctrl.empty_display_size = self.shape_size * org_bone.length * 0.5
            #if it's a child then make it smaller
            if ctrl.animtoolbox.child : ctrl.empty_display_size *= 0.5

@quiet.update_callback
def tempctrl_shape_type(self, context):
    '''change the display type of the ctrl bone'''
    scene = context.scene

    # setup_ids = get_bone_ids(context, id = 'setup_id')
    org_ids = get_bone_ids(context, id = 'org_id')

    controllers, controlled_objs = get_controllers_controlled(context)
    # ctrls = get_ctrls_from_selection(scene, setup_ids, controllers, id_type = 'setup_id')
    ctrls = get_ctrls_from_selection(scene, org_ids, controllers, id_type = 'org_id')
    if not ctrls:
        return
    
    #map bone and ctrls
    ctrl_org_bones = map_ctrl_org_bones(org_ids, controllers, controlled_objs, id_type = 'org_id')
    
    # if not len(ctrl_org_bones.values()):
    #     return
    if len(ctrl_org_bones.values()):
        length_avg = sum([ctrl.id_data.data.bones[ctrl.name].length for ctrl in ctrl_org_bones.values()]) / len(ctrl_org_bones.values())
    else:
        length_avg = 1

    for ctrl in ctrls:
        if ctrl.id_data.type == 'EMPTY':
            ctrl.empty_display_type = self.shape_type
            continue
    
        if self.shape_type == 'ORIGINAL':
            if ctrl not in ctrl_org_bones:
                continue
            org_bone = ctrl_org_bones[ctrl]
            original_shape_properties(ctrl, org_bone , self.shape_size)
            
            if ctrl.btc.setup == 'POLE':
                continue
            if org_bone.custom_shape_transform is not None and ctrl.custom_shape_transform is None:
                #check if the transform bone shape already exists
                transform_bonename = org_bone.custom_shape_transform.name
                if transform_bonename in ctrl.id_data.pose.bones:
                    ctrl.custom_shape_transform = ctrl.id_data.pose.bones[transform_bonename]
                    continue
                #add an extra transform bone, if it doesnt exist
                rig = ctrl.id_data
                bpy.ops.object.mode_set(mode = 'EDIT')
                boneshape = add_ctrl_bone(rig, org_bone.custom_shape_transform, rig.data.edit_bones[ctrl.name].parent, '')
                bone_name = boneshape.name
                add_bone_to_collection(rig, boneshape)
                bpy.ops.object.mode_set(mode = 'POSE')
                posebone = rig.pose.bones[bone_name]
                constraint_add(posebone, org_bone.custom_shape_transform, 'COPY_TRANSFORMS')
                ctrl.custom_shape_transform = posebone
        else:
            length =  (length_avg / ctrl.length)*0.4 + 0.4
            ctrl.custom_shape = draw_wgt(length, ctrl, shape = self.shape_type)
            ctrl.custom_shape_scale_xyz = tuple([self.shape_size]*3)
            ctrl.custom_shape_transform = None
            
    #If it's a child then assign the parent shape
    for ctrl in ctrls:
        if ctrl.id_data.type == 'EMPTY':
            continue
        if not ctrl.parent and not ctrl.btc.child:
            continue
        if ctrl.parent in ctrls and ctrl.btc.org_id == ctrl.parent.btc.org_id:
            ctrl.custom_shape = ctrl.parent.custom_shape
            ctrl.custom_shape_transform = ctrl.parent.custom_shape_transform
            
            #Get the scale from the parent, if they are the same length then get half of it
            scale = ctrl.parent.custom_shape_scale_xyz.copy()
            rig = ctrl.id_data
            if round(rig.data.bones[ctrl.name].length, 2) == round(rig.data.bones[ctrl.parent.name].length, 2):
                scale *= 0.5
            ctrl.custom_shape_scale_xyz = scale

def map_ctrl_org_bones(ids, controllers, controlled_objs, id_type = 'setup_id'):
    '''returns a dictionary of the ctrls and original bones'''
    
    ctrl_org_bones = dict()
    ids_org_bone = dict()
    #get the original bones and their ids in a dictionary
    for org_rig in controlled_objs:
        ids_org_bone = {getattr(bone.btc, id_type) : bone for bone in org_rig.pose.bones if getattr(bone.btc, id_type) in ids}
        
    for ctrl_rig in controllers:
        if ctrl_rig.type == 'ARMATURE':
            for ctrl_bone in ctrl_rig.pose.bones:
                id = getattr(ctrl_bone.btc, id_type)
                if id not in ids:
                    continue
                if id not in ids_org_bone:
                    continue
                ctrl_org_bones.update({ctrl_bone : ids_org_bone[id]})
                
        elif ctrl_rig.type == 'EMPTY':
            id = getattr(ctrl_rig.animtoolbox, 'setup_id')
            if id not in ids:
                continue
            if id not in ids_org_bone:
                continue
            ctrl_org_bones.update({ctrl_rig : ids_org_bone[id]})
            
    return ctrl_org_bones

def get_bone_color_sets(context, self):
    # Get the current theme
    theme = bpy.context.preferences.themes[0]

    # Get all bone color sets from the theme
    color_sets = []
    for i, color_set in enumerate(theme.bone_color_sets, start=1):
        if color_set.normal:  # Check if the color set is not empty
            i_str = str(i).zfill(2)
            color_icon_name = "COLORSET_{}_VEC".format(i_str)
            color_set_name = "THEME"+i_str
            text = i_str + ' - Theme Color Set'
            color_sets.append((color_set_name, text, text, color_icon_name, i))
            
    return color_sets

def update_bone_color(context, self):
    
    context = bpy.context
    scene = context.scene
    color_set = scene.btc.color_set
    # org_ids = get_bone_ids(context, id = 'org_id')
    setup_ids = get_bone_ids(context, id = 'setup_id')
    controllers, controlled_objs = get_controllers_controlled(context)
    
    ctrls = get_ctrls_from_selection(scene, setup_ids, controllers, id_type = 'setup_id')
    
    # ctrl_org_bones = map_ctrl_org_bones(setup_ids, controllers, controlled_objs, id_type = 'setup_id')
    for ctrl in ctrls:
        if ctrl.id_data.type == 'EMPTY':
            continue
        ctrl.color.palette = color_set

def ctrl_shape_items(self, context):
    '''Add all the display items for bones and empties'''
    shapes = ['Cube','Sphere','Circle','Arrows','Plain_Axes','Single_Arrow','Cone']
    if context.scene.btc.ctrl_type == 'BONE':
        shapes.insert(0, 'Original')
        shapes.append('Bone')
    #create an item similiar to ('CIRCLE', 'Circle', 'Circle display type', 1)
    items = [(shape.upper(), shape, shape + ' display type', i) for i, shape in enumerate(shapes)]

    return items
