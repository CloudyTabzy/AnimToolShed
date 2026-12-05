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

"""Temp FK: an FK chain of controllers."""

import bpy
from .. import anim_tools
from ...core import quiet
from ...core import selection
from .state import session
from .registry import add_id
from .constraints import constraint_add, constraint_org_to_ctrl, constraints_clear
from .rig import (
    add_bone_to_collection, add_control_bones, add_ctrl_rig, ctrls_orientation,
    exclude_collections, include_collections,
)
from .shapes import tempctrl_shape_type
from .fcurves import bake_layers_default, create_anim_data_action, custom_range_switch
from .bake import set_ctrl_matrix, smartbake_to_ctrls
from .removal import clean_bone_before_setup
from .setup import (
    poll_pose_bones,
    SetupOperator, add_root_to_bake, assign_setup_ids, cancel_tempctrls, child_prop,
    copy_setup_properties, flip_editbone, flip_prop, get_org_action, parent_ctrls_to_root,
    root_update_edit, root_update_pose,
)

class TempFK(SetupOperator, bpy.types.Operator):
    """Make a temporary FK chain for the selected bones, bake the animation to it, and let the bones follow it. Bake Temp Ctrls hands the animation back"""
    bl_idname = "anim.bake_to_temp_fk"
    bl_label = "Temp FK Controls"
    bl_options = {'REGISTER', 'UNDO'}
    
    bake: bpy.props.BoolProperty(name = 'Bake Temp Ctrls', description = "Bakes Temp Ctrls, keeps them constrained when unchecked", default = True)
    smartbake: bpy.props.BoolProperty(name = 'Smart Bake', description = "Keeps keyframes count from selection and recalculate interpolation", default = False)
    smartbake_margin: bpy.props.FloatProperty(name = 'Error Margin', description = "Smart Bake adds a key (key type Generated) where the curve between the keys misses the baked motion by more than this: Blender units for location, radians for rotation (for a quaternion, the angle between the rotations), plain values for scale. 0 keeps only the keys", default = 0.0, min = 0.0, soft_max = 0.1, step = 1, precision = 4)
    ws_type: bpy.props.EnumProperty(name = 'Type', description="Select what type of constraints will be used", default = 'COPY',
        items = [('COPY', 'Copy Transforms','Bake to the bones heads', 0), ('TRACK', 'Track Target', 'Track the bone to an axis', 1)])
    child: bpy.props.BoolProperty(name = 'Add Extra Child Ctrls', description = "Add an child control for an overlay control", default = False, update = child_prop)
    con_back: bpy.props.BoolProperty(name = 'Constrain selected to Temp Ctrls', description = "Constraint the selected bones back to the Temp controls", default = True)
    orientation: bpy.props.BoolProperty(name = 'Use World Space Orientation', description = "Orient the bones to world space instead of to the original bones", default = False)
    flip: bpy.props.BoolProperty(name = 'Flip Temp Ctrls', description = "Flipping chain bones when using reversed hierarchy", default = False, update = flip_prop)
    
    rotation_mode: bpy.props.EnumProperty(name = 'Rotation Mode', description="Describes what kind of setup the bone is part of", override = {'LIBRARY_OVERRIDABLE'}, 
        items = [('PRESERVE', 'Preserve','Keep Rotation Order from the original selected bones', 0),
            ('QUATERNION', 'Quaternion','Quaternion Rotation Order - No Gimbal Lock', 1),
            ('XYZ', 'XYZ', 'XYZ Rotation Order', 2), ('XZY', 'XZY','XZY Rotation Order', 3),
            ('YXZ', 'YXZ','YXZ Rotation Order', 4), ('YZX', 'YZX', 'YZX Rotation Order', 5),
            ('ZXY', 'ZXY', 'ZXY Rotation Order', 6), ('ZYX', 'ZYX', 'ZYX Rotation Order', 7),
            ('AXIS_ANGLE', 'AXIS_ANGLE', 'Axis Angle Rotation Order', 8)])
    
    filter_bool: bpy.props.BoolProperty(name = 'Filter Properties', description = "Extend all the filter elements", default = False)
    filter_location: bpy.props.BoolVectorProperty(name="Location", description="Filter Location properties", default=(False, False, False), size = 3, options={'HIDDEN'})
    filter_rotation: bpy.props.BoolVectorProperty(name="Rotation", description="Filter Rotation properties", default=(False, False, False), size = 3, options={'HIDDEN'})
    filter_scale: bpy.props.BoolVectorProperty(name="Scale", description="Filter Scale properties", default=(False, False, False), size = 3, options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return poll_pose_bones(cls, context)
    
    def prepare(self, context):
        obj = context.object
        self.org_obj = obj
        if obj.type != 'ARMATURE':
            self.report({'ERROR'},'Currently works only with Armature objects')
            return {'CANCELLED'}
        
        if obj.animtoolbox.controlled:
            self.report({'ERROR'},'Selected object is already a control rig')
            return {'CANCELLED'}
        
        context.scene.btc.ctrl_type = 'BONE'
        
        session.selected = self.selected_bones(context) if obj.mode == 'POSE' else []
        if not session.selected:
            return {'CANCELLED'}
        
        if self.con_back and clean_bone_before_setup(context, session.selected):
            self.suggest('con_back', False)
        
        self.bone_selection = selection.ordered_bones(context)

        #check if bones need to flipped
        flip = False
        for i, bone in enumerate(self.bone_selection[:-1]):
            bone_next = self.bone_selection[i+1]
            head_dist = (bone.bone.head_local - bone_next.bone.tail_local).length
            tail_dist = (bone.bone.tail_local - bone_next.bone.head_local).length
            
            if head_dist < tail_dist:
                flip = True
                break
        
        session.root_name = None

        #if there are no display shapes then use the cube as the default
        if not any([bone.custom_shape for bone in session.selected]):
            #without running tempctrl_shape_type, it is too early for it
            quiet.write(context.scene.btc, 'shape_type', 'CUBE')
            
        
        bake_layers_default(obj, context.scene)
        get_org_action(obj, self)
        
        ########################################
        if not session.selected:
            return {'CANCELLED'}
        
        self.shape_type = context.scene.btc.shape_type
        self.shape_size = context.scene.btc.shape_size
            
        session.rig, self.temp_col = add_ctrl_rig(session.selected)
        
        bpy.ops.object.mode_set(mode = 'EDIT')
        
        root_update_edit()
        
        session.ctrls, child_ctrls = add_control_bones(self, session.selected, session.rig, None, self.child)
        ctrl_names = [ctrl.name for ctrl in session.ctrls]
        session.child_names = [child.name for child in child_ctrls]
        
        for ctrl in session.ctrls:
            add_bone_to_collection(session.rig, ctrl, col_name = 'FK Ctrls', visible = True)
            if self.child:
                child_ctrl = child_ctrls[session.ctrls.index(ctrl)]
                #Flip only the head since the tail is in the middle
                child_ctrl.head = ctrl.head
                                        
        ctrl_names = [ctrl.name for ctrl in session.ctrls]
        session.child_names = [child.name for child in child_ctrls]
        
        ###################################
        
        bpy.ops.object.mode_set(mode = 'POSE')
        
        session.ctrls = [session.rig.pose.bones[name] for name in ctrl_names]
        child_ctrls = [session.rig.pose.bones[name] for name in session.child_names]
        
        setup = 'TEMPFK'
        session.setup_ids = set()
        #assign id to root control and the position
        
        if context.scene.btc.root:
            root_update_pose(context.scene.btc, context)

        setup_id = add_id(session.rig, setup)
        session.setup_ids.add(setup_id)
        
        assign_setup_ids(self, context, session.ctrls, session.selected, child_ctrls, setup, setup_id)
        
        self.suggest('flip', flip)

        tempctrl_shape_type(self, context)
        
        if not self.org_action:
            self.suggest('orientation', False)
            self.dialog_width = 200
        else:
            self.dialog_width = 250
        return None

    def draw(self, context):
        layout = self.layout
        btc = context.scene.btc
        
        #Frame Range
        split = layout.split(factor=0.5, align = True)
        split.prop(btc, 'bake_range_type', text = '')
        split.prop(btc, 'bake_layers', text = 'Include All Layers')
        if btc.bake_range_type == 'CUSTOM':
            row = layout.row()
            row.prop(btc, 'bake_range', text = '')
        layout.separator()  
        
        row = layout.row()
        row.prop(btc, 'shape_size', text = 'Size')
        row.prop(btc, 'shape_type', text = '')

        layout.separator()

        row = layout.row()
        row.label(text = 'Rotation Mode:')
        row.prop(self, 'rotation_mode', text = '')
        layout.separator()
        col = layout.column()
        col.prop(self, 'smartbake')
        row = col.row()
        row.active = self.smartbake
        row.prop(self, 'smartbake_margin')
        if not self.flip:
            col.prop(self, 'orientation')
        col.prop(self, 'flip')
        split = layout.split(factor = 0.9)
        split.prop(self, 'con_back')
        split.prop(self, 'filter_bool', icon = 'FILTER')
        if self.filter_bool:
            split = layout.split(factor = 0.75)
            split.label(text = "Filter Properties")
            split.label(text = "X     Y     Z")
            anim_tools.filter_draw_ui(self, self, titel = False)
        
        layout.separator()
        row = layout.row()
        row.label(text = 'Add Hierarchy:')
        row = layout.row()
        row.prop(btc, 'root', text = 'Root Ctrl')
        row.prop(self, 'child', text = 'Extra Child Ctrl')
        if btc.root:
            row = layout.row()
            row.prop(btc, 'root_object', text = '')
            if hasattr(btc.root_object, 'type'):
                if btc.root_object.type == 'ARMATURE':
                    row = layout.row()
                    row.prop_search(btc, 'root_bone', btc.root_object.pose, 'bones', text = '')
 
    def finish(self, context):
        
        
        if self.con_back and clean_bone_before_setup(context, session.selected):
            #Clear setup is turned off, then cancelling this operator
            self.report({'ERROR'},'Selected bones are already connected to temp ctrls. Clear current ctrls before continuing')
            self.cancel(context)
            return {'CANCELLED'}
        
        objs = {bone.id_data for bone in session.selected}
        hidden_objs = {obj for obj in context.view_layer.objects if obj and obj.hide_get()}
        included_collections = exclude_collections(self.temp_col, context, objs)

        #create dictionary between selected bones and the temp ctrls
        selected_ctrls = dict(zip(session.selected, session.ctrls))
        
        if not context.active_object:
            context.view_layer.objects.active = session.rig
        bpy.ops.object.mode_set(mode = 'EDIT')
        
        root_ctrl = parent_ctrls_to_root(session.root_name, session.rig, session.ctrls)
        if not self.flip:
            ctrls_orientation(self, session.ctrls, session.child_names)
        
        #setup hierarchies    
        self.create_hierarchy(session.selected, selected_ctrls, session.rig)
          
        #adding helper bones
        if self.flip:
            orgs, rest = add_control_bones(self, session.selected, session.rig, root_ctrl, False, prefix = 'ORG_')
            mchs, rest = add_control_bones(self, session.selected, session.rig, root_ctrl, False, prefix = 'MCH_')
            
            #adding the new bones to bone collections
            for ctrl, mch, org in zip(session.ctrls, mchs, orgs):
                add_bone_to_collection(session.rig, mch, col_name = 'MCH', visible = False)
                add_bone_to_collection(session.rig, org, col_name = 'ORG', visible = False)
                flip_editbone(self, mch)
                mch.parent = org

            org_names = [org.name for org in orgs]
            mch_names = [mch.name for mch in mchs]
        
        ##################################
        bpy.ops.object.mode_set(mode = 'POSE')
        con_type = 'COPY_TRANSFORMS'
        
        #Assigning rotation modes
        for ctrl, bone in zip(session.ctrls, session.selected):
            ctrl.rotation_mode = bone.rotation_mode if self.rotation_mode == 'PRESERVE' else self.rotation_mode

        #apply the rotation mode to the childs
        if session.child_names:
            for ctrl, childname in zip(session.ctrls, session.child_names):
                session.rig.pose.bones[childname].rotation_mode = ctrl.rotation_mode

        #if it's not a flipped fk then just bake and finish
        if not self.flip:
            if self.con_back:
                for ctrl, bone in zip(session.ctrls, session.selected):
                    copy_setup_properties(bone, ctrl)
            
            root_ctrl, root_org = add_root_to_bake(self, context, session.rig, session.root_name, session.ctrls, session.selected)
            
            action = create_anim_data_action(session.rig, self.org_obj)
            if action is not None:
                smartbake_to_ctrls(context, self, session.selected, session.ctrls, distance = True)
            else:
                set_ctrl_matrix(session.selected, session.ctrls)
            
            custom_range_switch(context.scene, action, session.rig)
            #if it's using root ctrl reference then remove them from ctrls and selected, to not include anymore in the bake
            if root_org:
                session.ctrls.remove(root_ctrl)
                session.selected.remove(root_org)
            
            constraint_org_to_ctrl(self, session.ctrls, session.selected)
            
            include_collections(included_collections, hidden_objs, self.temp_col, objs)

            session.clear()
            return {'FINISHED'}
        
        
        orgs = [session.rig.pose.bones[name] for name in org_names]
        mchs = [session.rig.pose.bones[name] for name in mch_names]
         
        for ctrl, mch, org, bone in zip(session.ctrls, mchs, orgs, session.selected):
            #copy the ids to the helper bones
            mch.btc.org_id = org.btc.org_id = ctrl.btc.org_id 
            mch.btc.setup_id = org.btc.setup_id = ctrl.btc.setup_id
            mch.rotation_mode = org.rotation_mode = ctrl.rotation_mode
            ctrl.btc.org = 'CTRL'
            org.btc.org = 'ORG'
            mch.btc.org = 'MCH'
            ctrl.btc.setup = org.btc.setup = mch.btc.setup = 'TEMPFK_FLIP'
            ctrl.color.palette = context.scene.btc.color_set
            org.custom_shape = None
            copy_setup_properties(bone, ctrl)
            
            #constraining the ctrls to the flipped mechanical bones that are parented to the org bones
            constraint_add(org, bone, con_type)
            constraint_add(ctrl, mch, con_type)

        
        #add the root to a copy of the ctrls and selected
        root_ctrl, root_org =  add_root_to_bake(self, context, session.rig, session.root_name, session.ctrls, session.selected)
        
        action = create_anim_data_action(session.rig, self.org_obj)
        
        if action is not None:
            smartbake_to_ctrls(context, self, session.selected, session.ctrls)
        else:
            #If there is no action then just set the bones matrices
            set_ctrl_matrix(session.selected, session.ctrls)

        constraints_clear(orgs)
        constraints_clear(session.ctrls)

        custom_range_switch(context.scene, action, session.rig)
        #if it's using root ctrl reference then remove them from ctrls and selected
        if root_org:
            session.ctrls.remove(root_ctrl)
            session.selected.remove(root_org)
        
        #reseting values of the org
        for org in orgs:
            org.location = (0,0,0)
            org.rotation_euler = (0.0, 0.0, 0.0)
            org.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            org.scale = (1,1,1)
            
        bpy.ops.object.mode_set(mode = 'EDIT')
        child_ctrls = [session.rig.data.edit_bones[name] for name in session.child_names]
        #switch to the child controling the original bone and reparenting the original to the child ctrl
        
        #In this case the hierarchy and relations with the org bones
        for ctrl, org, bone in zip(session.ctrls, orgs, session.selected):
            ctrl_edit = session.rig.data.edit_bones[ctrl.name]
            org_edit = session.rig.data.edit_bones[org.name]
            if self.child and child_ctrls: 
                ctrl_edit = child_ctrls[session.ctrls.index(ctrl)]
            org_edit.parent = ctrl_edit
            
        bpy.ops.object.mode_set(mode = 'POSE')

        include_collections(included_collections, hidden_objs, self.temp_col, objs)
        
        constraint_org_to_ctrl(self, orgs, session.selected)
           
        session.clear()
        return {'FINISHED'}

    def cancel(self, context):
        cancel_tempctrls(context)
        session.clear()
        return None
    
    def create_hierarchy(self, bone_selection, selected_ctrls, rig):
        #Create hierachy from the selection order
        selection_order = bone_selection if self.flip else list(reversed(bone_selection))

        for i, bone in enumerate(selection_order[:-1]):
            if bone not in selected_ctrls:
                continue
            #use selected ctrls dictionary to find the ctrl
            ctrl = selected_ctrls[bone]
            parent_bone = selection_order[i+1]
            parent_ctrl = selected_ctrls[parent_bone]
            if self.child:
                child = selected_ctrls[parent_bone].children[0]
                parent_ctrl = child
            rig.data.edit_bones[ctrl.name].parent = rig.data.edit_bones[parent_ctrl.name]
