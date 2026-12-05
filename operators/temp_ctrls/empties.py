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

"""Bake to Empties: empties as controllers."""

import bpy
import mathutils
from .. import anim_tools
from .state import session
from .registry import (
    add_bone_setup_id, add_id, register_ctrl, remove_empty_item, remove_org_bone_id,
)
from .constraints import add_enabled_driver, constraint_add, constraints_filter
from .rig import (
    add_control_bones, add_control_empties, add_ctrl_bone, add_ctrl_rig, add_empty,
    exclude_collections, find_temp_ctrl_collection, get_bone_matrix, include_collections,
    remove_collection,
)
from .shapes import tempctrl_shape_type
from .fcurves import bake_layers_default, create_anim_data_action
from .bake import smartbake_to_ctrls
from .removal import clean_bone_before_setup
from .setup import SetupOperator, empty_root_prop, get_org_action, keep_on_overrides, poll_pose_bones
from .world_space import WorldSpaceProperties

class AddEmptyCtrls(bpy.types.Operator):
    """Add a control bone to the Temp Ctrls rig at each selected bone, or at the 3D cursor when no bone is selected. It carries no animation: use it as an extra pivot"""
    bl_idname = "anim.add_empty_ctrl"
    bl_label = "Add Empty Control"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return poll_pose_bones(cls, context)

    def add_setup(self, ctrl, setup, color):
        setup_id = add_id(session.rig, setup)
        org_id = add_id(session.rig, 'NONE', setup_id)
        add_bone_setup_id(ctrl, False, setup, 'CTRL', setup_id, org_id)

        ctrl.color.palette = color
        
    def execute(self, context):
        #The session of the setups is only used on the way here. Left filled, it counted as a setup being built:
        #a setup run without its dialog then went straight to the bake with these controllers
        try:
            result = self.add_ctrls(context)
            keep_on_overrides()
            return result
        finally:
            session.clear()

    def add_ctrls(self, context):

        obj = context.object
        scene = context.scene
        if obj.type != 'ARMATURE':
            self.report({'ERROR'},'Currently works only with Armature objects')
            return {'CANCELLED'}
        
        session.selected = context.selected_pose_bones if obj.mode == 'POSE' else []
        
        session.setup_ids = set()
            
        self.shape_type = scene.btc.shape_type
        self.shape_size = scene.btc.shape_size

        # If there is no bone selected, make sure that the controlled rig is the active one in order to get the correct control rig
        if obj.animtoolbox.controlled:
            controlled_obj = obj.animtoolbox.controlled
            context.view_layer.objects.active = controlled_obj

        #getting the rig and its collection
        session.rig, self.temp_col = add_ctrl_rig(session.selected)
        
        bpy.ops.object.mode_set(mode = 'EDIT')

        if session.selected:
            session.ctrls, child_ctrls = add_control_bones(self, session.selected, session.rig, None, False)
            ctrl_names = [ctrl.name for ctrl in session.ctrls]
        else:
            #Adds an empty bone at the cursor position
            ctrl_bone = add_ctrl_bone(session.rig, None, None)
            ctrl_name = ctrl_bone.name
            ctrl_bone.select = True
        ###################################
        
        bpy.ops.object.mode_set(mode = 'POSE')

        color = context.scene.btc.color_set
        
        if session.selected:
            # Controls Based on Existing bones
            session.ctrls = [session.rig.pose.bones[name] for name in ctrl_names]
            for ctrl, bone in zip(session.ctrls, session.selected):
                matrix = get_bone_matrix(bone)
                matrix = bone.id_data.matrix_world @ matrix
                ctrl.matrix = matrix
                self.add_setup(ctrl, 'WORLDSPACE', color)
        else:
            # Control Based on Cursor
            ctrl = session.rig.pose.bones[ctrl_name]
            ctrl.matrix = scene.cursor.matrix.copy()
            self.add_setup(ctrl, 'WORLDSPACE_CURSOR', color)

        #deselect the original bones and set the new ctrls active
        for bone in session.selected:
            bone.select = False
        session.rig.data.bones.active = session.rig.data.bones[ctrl.name]

        tempctrl_shape_type(context.scene.btc, context)
        
        return {'FINISHED'}

def empty_child_prop(self, context):
    '''Add or remove EMPTY child ctrls using the property in the ui panel'''
    if not session.active:
        return
    
    if self.child:
        for ctrl in session.ctrls:
            child_empty = add_empty(context, ctrl, 'Child_')
            child_empty.parent = ctrl
            child_empty.matrix_parent_inverse = ctrl.matrix_world.inverted()
            child_empty.empty_display_size = ctrl.empty_display_size * 0.5
            child_empty.animtoolbox.setup_id = ctrl.animtoolbox.setup_id
            child_empty.animtoolbox.child = True
            
            #define controller and controlled
            child_empty.animtoolbox.controlled = ctrl.animtoolbox.controlled
            register_ctrl(child_empty, ctrl.animtoolbox.controlled)
        
            session.child_ctrls.append(child_empty)
            
    elif session.child_ctrls:
        for child in session.child_ctrls:
            remove_empty_item(context, child)

        session.child_ctrls = []

def target_empty_position(self, context):
    if not session.active:
        return
    
    for ctrl, bone in zip(session.ctrls, session.selected):
        
        #the matrix of a bone is in the space of its armature
        matrix = get_bone_matrix(bone)
        if isinstance(bone, bpy.types.PoseBone):
            matrix = bone.id_data.matrix_world @ matrix
        ctrl.matrix_world = matrix
        
        if self.ws_type != 'TRACK':
            continue
        dir = -1 if self.axis[0] == '-' else 1
        axis = self.axis[1]
        axes = {'X' : 0, 'Y' : 1, 'Z' :2}
        value = [0, 0, 0]
        value[axes[axis]] = bone.length * self.offset * dir
        local_translation = mathutils.Vector(value)
        bone_local_translation = matrix.to_3x3() @ local_translation
        ctrl.matrix_world.translation = matrix.translation + bone_local_translation

class BakeToEmpties(SetupOperator, bpy.types.Operator, WorldSpaceProperties):
    """Make an empty for each selected bone, bake the animation to it, and let the bone follow it. Bake Temp Ctrls hands the animation back"""
    bl_idname = "anim.bake_to_empties"
    bl_label = "World Space Empties"
    bl_options = {'REGISTER', 'UNDO'}

    ws_type: bpy.props.EnumProperty(name = 'Type', description="Select what type of constraints will be used", update = target_empty_position,
        items = [('COPY', 'Copy Transforms','Bake to the bones heads', 0), ('TRACK', 'Track Target', 'Track the bone to an axis', 1)])
    axis: bpy.props.EnumProperty(name = 'Axis', description="Which direction of the original bone the target should point", update = target_empty_position, default = 1,
        items = [('+X', '+X','Target Bone the +X Axis', 0), ('+Y', '+Y', 'Target Bone the +Y Axis', 1), ('+Z', '+Z', 'Target Bone the +Z Axis', 2),
                 ('-X', '-X','Target Bone the -X Axis', 3), ('-Y', '-Y', 'Target Bone the -Y Axis', 4), ('-Z', '-Z', 'Target Bone the -Z Axis', 5)])
    offset: bpy.props.FloatProperty(name="Offset", description="Offset the bone in the axis direction", default=1.0, update = target_empty_position)
    child: bpy.props.BoolProperty(name = 'Extra Child', description = "Add an child control for an overlay control", default = False, update = empty_child_prop)

    @classmethod
    def poll(cls, context):
        #It bakes the bones of an armature. In object mode it raised an error
        return poll_pose_bones(cls, context)
    
    def draw(self, context):
        layout = self.layout
        row = layout.row()
        btc = context.scene.btc
        row.prop(btc, 'shape_size', text = 'Size')
        row.prop(btc, 'shape_type', text = '')
        
        layout.separator()
        
        row = layout.row()
        row.label(text = 'Rotation Mode:')
        row.prop(self, 'rotation_mode', text = '')
        
        split = layout.split(factor = 0.4)
        split.label(text = 'Type: ')

        split.prop(self, 'ws_type', text = '')
        if self.ws_type == 'TRACK':
            split = layout.split(factor = 0.4)
            split.label(text = 'Axis: ')
            split.prop(self, 'axis', text = '')
            split.prop(self, 'offset', text = '')

            col = layout.column()
            col.prop(self, 'twist', text = 'Include Twist')

        layout.separator()
        col = layout.column()
        col.prop(self, 'smartbake')
        row = col.row()
        row.active = self.smartbake
        row.prop(self, 'smartbake_margin')
        split = layout.split(factor = 0.9)
        split.prop(self, 'con_back')
        split.prop(self, 'filter_bool', icon = 'FILTER')
        if self.filter_bool:
            split = layout.split(factor = 0.65)
            split.label(text = "Filter Properties")
            split.label(text = "X     Y     Z")
            anim_tools.filter_draw_ui(self, self, titel = False)
        
        layout.separator()
        row = layout.row()
        row.label(text = 'Add Hierarchy:')
        row = layout.row()
        row.prop(btc, 'root', text = 'Root Ctrl')
        row.prop(self, 'child')
        if btc.root:
            row = layout.row()
            row.prop(btc, 'root_object', text = '')
            if hasattr(btc.root_object, 'type'):
                if btc.root_object.type == 'ARMATURE':
                    row = layout.row()
                    row.prop_search(btc, 'root_bone', context.scene.btc.root_object.pose, 'bones', text = '')
                    
    def prepare(self, context):
        obj = context.object
        self.org_obj = obj
        if obj.type != 'ARMATURE':
            self.report({'ERROR'},'Currently works only with Armature objects')
            return {'CANCELLED'}
        
        if obj.animtoolbox.controlled:
            self.report({'ERROR'},'Selected object is already a control rig')
            return {'CANCELLED'}
        
        
        context.scene.btc.ctrl_type = 'EMPTY'
        session.selected = self.selected_bones(context) if obj.mode == 'POSE' else context.selected_objects
        session.child_ctrls = []
        
        bake_layers_default(obj, context.scene)
        get_org_action(obj, self)
        
        if not session.selected:
            return {'CANCELLED'}
        
        if self.con_back and clean_bone_before_setup(context, session.selected):
            self.suggest('con_back', False)
        
        if not context.active_object:
            #After cleaning the object is not active and set to object mode
            context.view_layer.objects.active = obj
            bpy.ops.object.mode_set(mode = 'OBJECT')

        session.setup_ids = set()
                
        session.ctrls, session.root_ctrl, session.setup_ids = add_control_empties(self, context, session.selected)
        self.temp_col = find_temp_ctrl_collection(context.scene, session.ctrls)
        
        target_empty_position(self, context)
        empty_root_prop(self, context)
        empty_child_prop(self, context)

        if not self.org_action:
            self.suggest('orientation', False)
        
        self.dialog_width = 200
        return None
    
    def finish(self, context):

        
        if self.con_back and clean_bone_before_setup(context, session.selected):
            #Clear setup is turned off, then cancelling this operator
            self.report({'ERROR'},'Selected bones are already connected to temp ctrls. Clear current ctrls before continuing')
            self.cancel(context)
            return {'CANCELLED'}
        
        objs = {bone.id_data for bone in session.selected}
        hidden_objs = {obj for obj in context.view_layer.objects if obj and obj.hide_get()}
        included_collections = exclude_collections(self.temp_col, context, objs)
        setup = 'EMPTY' if self.ws_type == 'COPY' else 'TRACK_TO_EMPTY'
        con_type = 'COPY_TRANSFORMS'
        obj = self.org_obj

        for ctrl, bone in zip(session.ctrls, session.selected):
            if self.con_back:
                bone.btc.setup_id = ctrl.animtoolbox.setup_id
                bone.btc.setup = setup
            if session.root_ctrl:
                matrix = ctrl.matrix_world.copy()
                ctrl.parent = session.root_ctrl
                ctrl.matrix_world = matrix
            ctrl.select_set(True)
            
            #apply Rotation Mode
            ctrl.rotation_mode = bone.rotation_mode if self.rotation_mode == 'PRESERVE' else self.rotation_mode
        
        #constrain the root bone
        if session.root_ctrl and context.scene.btc.root_bone:
                root_ref = obj.pose.bones[context.scene.btc.root_bone]
                constraint_add(session.root_ctrl, root_ref)
                #Assign the root setup to the original bone
                root_ref.btc.setup = 'ROOT'

        bpy.ops.object.mode_set(mode = 'OBJECT')
        
        obj.select_set(False)

        action = None
        for ctrl in session.ctrls:
            action = create_anim_data_action(ctrl, self.org_obj, action)
        
        if action:
            smartbake_to_ctrls(context, self, session.selected, session.ctrls, distance = True)
        
        include_collections(included_collections, hidden_objs, self.temp_col, objs)

        if not self.con_back:
            session.clear()
            return {'FINISHED'}
        
        #select which constraints are going to be added
        con_type = 'DAMPED_TRACK' if self.ws_type == 'TRACK' else 'COPY_TRANSFORMS'
        if self.ws_type == 'TRACK' and self.twist:
            self.twist = self.keep_twist(session.selected)
        for ctrl, bone in zip(session.ctrls, session.selected):
            #assigning also the setup
            if self.ws_type == 'TRACK':
                ctrl.animtoolbox.setup = bone.btc.setup = 'TRACK_TO_EMPTY'
            #switch to the child controling the original bone
            if self.child: 
                ctrl = ctrl.children[0]
                if self.ws_type == 'TRACK' : ctrl.animtoolbox.setup = 'TRACK_TO_EMPTY'

            constraints = constraints_filter(self, bone, ctrl, con_type)
            for constraint in constraints:
                if constraint.type == 'DAMPED_TRACK':
                    direction = 'NEGATIVE_' if '-' == self.axis[0] else ''
                    constraint.track_axis = 'TRACK_' + direction + self.axis[1]

                add_enabled_driver(bone.id_data, bone.id_data, constraint)
        
        context.view_layer.objects.active = ctrl
        session.clear()
        return {'FINISHED'}
    
    def cancel(self, context):
        
        #the children first, removing an empty also takes it off the list of controllers
        for child in session.child_ctrls or []:
            remove_empty_item(context, child)
        for ctrl in session.ctrls:
            remove_empty_item(context, ctrl)
        
        #remove all the setup ids
        remove_org_bone_id(self.org_obj.pose.bones, session.setup_ids)
        
        if session.root_ctrl:
            remove_empty_item(context, session.root_ctrl)
            
        remove_collection()
        session.clear()
        return None

class AddEmpties(bpy.types.Operator):
    """Add an empty object at each selected bone"""
    bl_idname = "anim.empties_to_bones"
    bl_label = "Add Empties at Bones"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        
        obj = context.object
        if obj.type != 'ARMATURE':
            self.report({'ERROR'},'Currently works only with Armature objects')
            return {'CANCELLED'}
        self.ws_type = 'COPY'
        context.scene.btc.ctrl_type = 'EMPTY'
        selected = context.selected_pose_bones if obj.mode == 'POSE' else context.selected_objects
        
        if not selected:
            return {'CANCELLED'}
                
        add_control_empties(self, context, selected)
        keep_on_overrides()
        
        return {'FINISHED'}
