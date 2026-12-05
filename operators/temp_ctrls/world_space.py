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

"""World Space Ctrls: one controller bone for every selected bone."""

import bpy
from ...core import quiet
from ...core import selection
from .state import session
from .constraints import constraint_add, constraint_org_to_ctrl
from .rig import (
    add_bone_to_collection, add_control_bones, add_ctrl_bone, add_ctrl_rig, add_root_bone,
    ctrls_orientation, exclude_collections, include_collections,
)
from .shapes import tempctrl_shape_type
from .fcurves import bake_layers_default, create_anim_data_action, custom_range_switch
from .bake import smartbake_to_ctrls
from .removal import clean_bone_before_setup
from .setup import (
    poll_pose_bones,
    SetupOperator, assign_setup_ids, cancel_tempctrls, check_root_fcurves, child_prop,
    copy_setup_properties, filter_draw_ui, get_org_action, parent_ctrls_to_root, root_update_edit,
    root_update_pose, target_bone_position,
)

class WorldSpaceProperties:
    '''Shared properties between worldspace controls'''

    bake: bpy.props.BoolProperty(name = 'Bake Temp Ctrls', description = "Bakes Temp Ctrls, keeps them constrained when unchecked", default = True)
    smartbake: bpy.props.BoolProperty(name = 'Smart Bake', description = "Keeps keyframes count from selection and recalculate interpolation", default = False)
    smartbake_margin: bpy.props.FloatProperty(name = 'Error Margin', description = "Smart Bake adds a key (key type Generated) where the curve between the keys misses the baked motion by more than this: Blender units for location, radians for rotation (for a quaternion, the angle between the rotations), plain values for scale. 0 keeps only the keys", default = 0.0, min = 0.0, soft_max = 0.1, step = 1, precision = 4)
    
    twist: bpy.props.BoolProperty(name = 'Include Twist', description = "Use Track To constraint to include the twist rotation", default = True)

    con_back: bpy.props.BoolProperty(name = 'Constrain selected to Temp Ctrls', description = "Constraint the selected bones back to the Temp controls", default = True)
    orientation: bpy.props.BoolProperty(name = 'Use World Space Orientation', description = "Orient the bones to world space instead of to the original bones", default = True)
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

class WorldSpaceCtrls(SetupOperator, bpy.types.Operator, WorldSpaceProperties):

    """Make a control in world space for each selected bone, bake the animation to it, and let the bone follow it. Bake Temp Ctrls hands the animation back"""
    bl_idname = "anim.bake_to_ctrl"
    bl_label = "World Space Controls"
    bl_options = {'REGISTER', 'UNDO'}

    ws_type: bpy.props.EnumProperty(name = 'Type', description="Select what type of constraints will be used", update = target_bone_position,
        items = [('COPY', 'Copy Transforms','Bake the bones to standard world space ctrls', 0), 
                 ('TRACK', 'Track Target', 'Track the bones to ctrls on a specific axis', 1),
                 ('CURSOR', 'Cursor Pivot', 'Bake the bones to cursor space pivot ctrl', 2)])
    axis: bpy.props.EnumProperty(name = 'Axis', description="Which direction of the original bone the target should point", update = target_bone_position, default = 1,
        items = [('+X', '+X','Target Bone the +X Axis', 0), ('+Y', '+Y', 'Target Bone the +Y Axis', 1), ('+Z', '+Z', 'Target Bone the +Z Axis', 2),
                 ('-X', '-X','Target Bone the -X Axis', 3), ('-Y', '-Y', 'Target Bone the -Y Axis', 4), ('-Z', '-Z', 'Target Bone the -Z Axis', 5)])
    offset: bpy.props.FloatProperty(name="Offset", description="Offset the bone in the axis direction", default=1.0, update = target_bone_position)
    child: bpy.props.BoolProperty(name = 'Add Extra Child Ctrls', description = "Add an child control for an overlay control", default = False, update = child_prop)

    @classmethod
    def poll(cls, context):
        return poll_pose_bones(cls, context)

    def prepare(self, context):

        obj = context.object
        self.org_obj = obj
        scene = context.scene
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
        
        session.setup_ids = set()
        #if there are no display shapes then use the cube as the default
        if not any([bone.custom_shape for bone in session.selected]):
            quiet.write(scene.btc, 'shape_type', 'CUBE')
        
        session.root_name = None
        self.message = None
        #Connected bones get Track WS type by default since they can only rotate
        if any([posebone.bone.use_connect for posebone in session.selected]):
            self.suggest('ws_type', 'TRACK')
            self.message = 'Some of the bones are connected, using Type: Track by default.'

        bake_layers_default(obj, scene)
        

        get_org_action(obj, self)
        
        self.shape_type = scene.btc.shape_type
        self.shape_size = scene.btc.shape_size
        root_ctrl = None   
        #getting the rig and its collection
        session.rig, self.temp_col = add_ctrl_rig(session.selected)
        
        bpy.ops.object.mode_set(mode = 'EDIT')

        root_ctrl = add_root_bone(session.rig)
        if root_ctrl:
            session.root_name = root_ctrl.name
        
        session.ctrls, child_ctrls = add_control_bones(self, session.selected, session.rig, None, self.child)
        ctrl_names = [ctrl.name for ctrl in session.ctrls]
        session.child_names = [child.name for child in child_ctrls]
        
        if scene.btc.root:
            session.root_name = root_update_edit()
        ###################################
        
        bpy.ops.object.mode_set(mode = 'POSE')

        if scene.btc.root:
            root_update_pose(scene.btc, context)
        
        session.ctrls = [session.rig.pose.bones[name] for name in ctrl_names]
        child_ctrls = [session.rig.pose.bones[name] for name in session.child_names]

        self.setup_type = {'COPY' : 'WORLDSPACE', 'TRACK' : 'TRACK_TO', 'CURSOR' : 'WORLDSPACE_CURSOR'}

        setup = self.setup_type[self.ws_type]

        setup_id = None
        assign_setup_ids(self, context, session.ctrls, session.selected, child_ctrls, setup, setup_id)

        tempctrl_shape_type(self, context)
        
        target_bone_position(self, context)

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
        if context.object.mode == 'POSE':
            if self.message:
                box = layout.box()
                col = box.column(align = True)
                col.alignment = 'CENTER'
                col.label(text = self.message[:33])
                col.label(text = self.message[33:])
                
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
        col.prop(self, 'orientation')
        split = layout.split(factor = 0.9)
        split.prop(self, 'con_back')
        split.prop(self, 'filter_bool', icon = 'FILTER')
        if self.filter_bool:
            split = layout.split(factor = 0.75)
            split.label(text = "Filter Properties")
            split.label(text = "X     Y     Z")
            filter_draw_ui(self)
        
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
        
        if not session.selected:
            return {'CANCELLED'}

        objs = {bone.id_data for bone in session.selected}
        hidden_objs = {obj for obj in context.view_layer.objects if obj and obj.hide_get()}
        included_collections = exclude_collections(self.temp_col, context, objs)

        #store the matrices for the target ctrls before changing their position in edit mode. prepare() moved the
        #track targets along their bones through their location: without the dialog in between nothing evaluated
        #that yet, and the targets would be stored on the heads of the bones
        context.view_layer.update()
        ctrl_matrices = dict()
        for ctrl in session.ctrls:
            ctrl_matrices.update({ctrl: ctrl.matrix.copy()})
            
        if self.ws_type == 'TRACK' and self.twist:
            self.twist = self.keep_twist(session.selected)

        bpy.ops.object.mode_set(mode = 'EDIT')
        root_ctrl = parent_ctrls_to_root(session.root_name, session.rig, session.ctrls)

        if self.ws_type == 'TRACK':
            target_bone_position(self, context)

        elif self.ws_type == 'CURSOR':
            # In case of cursor pivot it's using extra org bones at the original bones position
            orgs, rest = add_control_bones(self, session.selected, session.rig, root_ctrl, False, prefix = 'ORG_')
            for ctrl, org in zip(session.ctrls, orgs):
                add_bone_to_collection(session.rig, org, col_name = 'ORG', visible = False)
                if self.child:
                    i = session.ctrls.index(ctrl)
                    #Assign the child ctrl bone as the parent of org
                    org.parent = session.rig.data.edit_bones[session.child_names[i]]
                else:
                    org.parent = session.rig.data.edit_bones[ctrl.name]

            org_names = [org.name for org in orgs]

        ctrls_orientation(self, session.ctrls, session.child_names)
        
        mch_names = add_twist_helpers(self, session.selected, session.root_name)

        ############################ POSE MODE ############################

        bpy.ops.object.mode_set(mode = 'POSE')

        mch_bones = [session.rig.pose.bones[name] for name in mch_names]
        
        #Getting the setup based on the dict inside invoke function
        setup = self.setup_type[self.ws_type]

        #Add the constraints to the ctrls
        for ctrl, bone in zip(session.ctrls, session.selected):            
            #update the setup in case it was changed to
            ctrl.btc.setup = setup

            #Rotation mode works only in Pose mode, Needs to be in execute and not invoke
            ctrl.rotation_mode = bone.rotation_mode if self.rotation_mode == 'PRESERVE' else self.rotation_mode

            ctrl.matrix = ctrl_matrices[ctrl]

            #Copy the setup ids to the original bone only if con back is checked
            if self.con_back:
                bone.btc.setup = setup
                bone.btc.setup_id = ctrl.btc.setup_id
                bone.btc.org_id = ctrl.btc.org_id

            #add constraint to the custom shape bones
            if ctrl.custom_shape_transform is None:
                continue
            if bone.custom_shape_transform and self.shape_type == 'ORIGINAL':
                ot_bone = bone.custom_shape_transform.name
                #Get the original override transform bone
                target = bone.id_data.pose.bones[ot_bone]
                ctrl.custom_shape_transform.btc.setup_id = ctrl.btc.setup_id
                constraint_add(ctrl.custom_shape_transform, target, 'COPY_TRANSFORMS')
            
        #apply the rotation mode to the childs
        if session.child_names:
            for ctrl, childname in zip(session.ctrls, session.child_names):
                session.rig.pose.bones[childname].rotation_mode = ctrl.rotation_mode
        
        context.view_layer.update()

        # Adding org bones in case of using Cursor pivot type
        if self.ws_type == 'CURSOR':
            orgs = setup_ws_cursor_posemode(org_names, session.ctrls, session.selected)

        setup_twist_helpers(mch_bones, session.selected, session.ctrls)

        #Add the root bone into the bake if necessery
        root_org = None
        if session.root_name and session.root_name in session.rig.pose.bones:
            root_ctrl = session.rig.pose.bones[session.root_name]
            if check_root_fcurves(context, session.rig, self.org_obj, root_ctrl):
                root_org = self.org_obj.pose.bones[context.scene.btc.root_bone]
                root_ctrl.rotation_mode = root_org.rotation_mode
                session.ctrls.insert(0, root_ctrl)
                session.selected.insert(0, root_org)

        action = create_anim_data_action(session.rig, self.org_obj)
        
        if action is not None:
            smartbake_to_ctrls(context, self, session.selected, session.ctrls, distance = True)
                
        include_collections(included_collections, hidden_objs, self.temp_col, objs)
        
        #Constrains the selected bones back to the controls
        if not self.con_back:
            session.clear()
            return {'FINISHED'}

        #if it's using root ctrl reference then remove them from ctrls and selected
        if root_org:
            session.ctrls.remove(root_ctrl)
            session.selected.remove(root_org)
        
        if self.ws_type == 'CURSOR':
            constraint_org_to_ctrl(self, orgs, session.selected)
        else:
            constraint_org_to_ctrl(self, session.ctrls, session.selected)
            
        session.rig.select_set(True)
        context.view_layer.objects.active = session.rig
        session.rig.data.bones.active = session.rig.data.bones[ctrl.name]
        if session.root_name:
            if session.root_name in session.rig.pose.bones:
                session.rig.pose.bones[session.root_name].select = False
        
        custom_range_switch(context.scene, action, session.rig)

        #Start the selection order again from the new selection
        selection.reset(context)
        
        session.clear()
        return {'FINISHED'}
    
    def cancel(self, context):
        cancel_tempctrls(context)
        session.clear()
        return None

def setup_ws_cursor_posemode(org_names, ctrls, selected):
    
    orgs = [session.rig.pose.bones[name] for name in org_names]
    for ctrl, org, bone in zip(ctrls, orgs, selected):
        #copy the ids to the helper bones
        org.btc.org_id = ctrl.btc.org_id 
        org.btc.setup_id = ctrl.btc.setup_id
        ctrl.btc.org = 'CTRL'
        org.btc.org = 'ORG'
        org.btc.setup = ctrl.btc.setup
        org.custom_shape = None
        org.matrix = bone.matrix

    return orgs

def add_twist_helpers(self, selected, root_name):
    '''In EDIT MODE adding helper MCH and ORG bones for twisting world space controls'''

    #First check if we need twist at all
    #Cancel twist if using only copy transforms
    if self.ws_type != 'TRACK': 
        self.twist = False

    if not self.twist:
        return []

    attr_dict = {'x' : 0, 'y' : 1, 'z' : 2}
    index = attr_dict[self.axis[1].lower()]
    if self.filter_rotation[index]:
        self.twist = False
        self.filter_rotation[index] = False

    ####Adding track helpers in EDIT mode###

    mch_bones = []
    #Making sure there is no double parent
    mch_parents = dict()
    #Get the root in case there is no parent
    edit_root = None if not root_name else session.rig.data.edit_bones[root_name]
    #In case there is no parent add the root
    mch_parent = edit_root

    for bone in selected:
        if bone.parent:
            if bone.parent in mch_parents:
                mch_parent = mch_parents[bone.parent]
            else:
                mch_parent = add_ctrl_bone(session.rig, bone.parent, edit_root, 'MCH_', orient_world = False)
                mch_parents.update({bone.parent : mch_parent})

            add_bone_to_collection(session.rig, mch_parent, col_name = 'MCH', visible = False)

        mch_bone = add_ctrl_bone(session.rig, bone, mch_parent, 'ORG_ROT_', orient_world = False)
        #the twist is copied from the local rotation of this helper to that of the bone: their local spaces only
        #match when the helper inherits from its parent as the bone does
        mch_bone.use_inherit_rotation = bone.bone.use_inherit_rotation
        mch_bone.inherit_scale = bone.bone.inherit_scale
        add_bone_to_collection(session.rig, mch_bone, col_name = 'MCH', visible = False)
        mch_bones.append(mch_bone)

    return [bone.name for bone in mch_bones]

def setup_twist_helpers(mch_bones, selected, ctrls):
    '''In Pose Mode Setup the twist helper bones with constraints'''
    if not mch_bones:
        return
    
    for mch, bone in zip(mch_bones, selected):
        copy_setup_properties(mch, bone)
        mch.btc.org = 'ORG'
        
        #Constraint the parent of the helper bone to the original parent of the bone
        if mch.parent:
            copy_setup_properties(mch.parent, bone)
            mch.parent.btc.org = 'MCH'
            constraint_add(mch.parent, bone.parent, 'COPY_TRANSFORMS')
