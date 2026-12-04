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

"""Temp IK: an IK chain with an optional pole target."""

import bpy
from mathutils import Matrix
import mathutils
from ...core import quiet
from .state import session
from .registry import add_bone_setup_id, add_id
from .constraints import (
    add_enabled_driver, constraint_add, constraint_ctrl_to_bone, constraints_clear,
)
from .rig import (
    add_bone_to_collection, add_control_bones, add_ctrl_bone, add_ctrl_rig, ctrls_orientation,
    exclude_collections, find_pole_vector, get_hierarchies, include_collections,
)
from .shapes import tempctrl_shape_type
from .fcurves import bake_layers_default, create_anim_data_action, custom_range_switch
from .bake import smartbake_to_ctrls, smartbake_to_ik
from .removal import clean_bone_before_setup
from .setup import (
    poll_pose_bones,
    SetupOperator, cancel_tempctrls, child_prop, constrain_root, get_org_action,
    parent_ctrls_to_root, remove_child_ctrls, root_update_edit, root_update_pose,
)

#### Pole Angle Functions ####
def signed_angle(vector_u, vector_v, normal):
    # Normal specifies orientation
    if vector_v == mathutils.Vector((0, 0, 0)):
        #put some random number, because 0 will give an error for the angle
        vector_v = mathutils.Vector((0, -2, 0))
    angle = vector_u.angle(vector_v)
    if vector_u.cross(vector_v).angle(normal) < 1:
        angle = -angle
    return angle

def get_pole_angle(base_bone, ik_bone, pole_location):
    pole_normal = (ik_bone.tail - base_bone.head).cross(pole_location - base_bone.head)
    projected_pole_axis = pole_normal.cross(base_bone.tail - base_bone.head)
    if projected_pole_axis ==  mathutils.Vector((0,0,0)):
        return None
    return signed_angle(base_bone.x_axis, projected_pole_axis, base_bone.tail - base_bone.head)

def pole_prop_edit(self, context):
    btc = context.scene.btc
    for chain in session.ik_chains:
        #add pole target only for more then 2 bones
        if btc.pole_target:
            add_pole_bone(self, context, session.rig, chain)
        else:
            add_bone_to_collection(session.rig, session.rig.data.edit_bones[chain.base_bone.name], col_name = 'IK Ctrls', visible = True)
            #remove the pole bone and switch to base bone
            if not hasattr(chain, 'pole_bone'):
                continue
            session.rig.data.edit_bones.remove(session.rig.data.edit_bones[chain.pole_bone_name])
            #remove from ctrls and append base bone instead
            if chain.pole_bone in session.ctrls:
                session.ctrls.remove(chain.pole_bone)
                session.ctrls.append(chain.base_bone)
            del chain.pole_bone, chain.pole_bone_name
            
        #Remove child ctrls    
        if btc.child:
            session.child_names = remove_child_ctrls(session.rig, session.child_names)

def pole_prop_pose(self, context):
    btc = context.scene.btc
    for chain in session.ik_chains:
        if not btc.pole_target:
            chain.base_bone.btc.org = 'CTRL'
            
            if not hasattr(chain, 'pole_bone'):
                continue 
            
            del chain.pole_bone
            if hasattr(chain,'pole_bone_name'):
                chain.pole_bone_name
            continue
        
        pole_posebone_update(chain, session.ctrls)
        if chain.base_bone in session.ctrls:
            session.ctrls.remove(chain.base_bone)

@quiet.update_callback
def pole_prop(self, context):
    if not session.active or session.ik_chains is None:
        return
    bpy.ops.object.mode_set(mode = 'EDIT')
    
    pole_prop_edit(self, context)
            
    bpy.ops.object.mode_set(mode = 'POSE')
    
    pole_prop_pose(self, context)
    
    if self.child:
        child_prop(self, context)
    
    tempctrl_shape_type(context.scene.btc, context)
    
    # update_bone_color(context.scene.btc, self)

def pole_posebone_update(chain, ctrls):
    '''update pole bone properties in the pole prop and add ik prop'''
    if not hasattr(chain, 'pole_bone_name'):
        return
    chain.pole_bone = session.rig.pose.bones[chain.pole_bone_name] 
    add_bone_setup_id(chain.pole_bone , False, 'POLE', 'CTRL', setup_id = chain.setup_id, org_id = chain.ik_ctrl.btc.org_id)
    chain.pole_bone.matrix = find_pole_vector(chain.base_bone, chain.ik_tip, chain.pole_bone)
    # chain.pole_bone.scale = chain.ik_ctrl.scale
    chain.pole_bone.color.palette = bpy.context.scene.btc.color_set
    
    if chain.pole_bone not in ctrls:
        ctrls.append(chain.pole_bone)

def add_pole_bone(self, context, rig, chain):
    '''Add the pole bone if it's possible'''
    btc = context.scene.btc
    base_bone = rig.data.edit_bones[chain.base_bone_name]
    ik_tip = rig.data.edit_bones[chain.ik_tip_name]

    #If the angle between the bones is 0 then move a bit in the Y direction to be able to get a pole vector
    if not base_bone.vector.angle(ik_tip.vector):
        base_bone.tail += mathutils.Vector((0, 0.001, 0))
        ik_tip.head += mathutils.Vector((0, 0.001, 0))

    pole_matrix = find_pole_vector(base_bone, ik_tip, ik_tip)
    
    #pole matrix orientation to world by default
    loc, rot, scale = pole_matrix.decompose()
    new_rot = mathutils.Euler((0, 0, 0), 'XYZ')
    pole_matrix = Matrix.LocRotScale(loc, new_rot, scale)
    
    #In case of a flat IK skip adding a pole bone and use base bone instead
    if pole_matrix.translation == chain.ik_tip.matrix.translation:
        self.report({'ERROR'}, "Can't add Pole Ctrl because of a flat IK chain")
        chain.pole_bone = None
        add_bone_to_collection(rig, chain.base_bone, col_name = 'IK Ctrls', visible = True)
        quiet.write(btc, 'pole_target', False)
        return
    
    pole_bone_name = chain.org_bones[-2].name + '_Pole' if len(chain.org_bones) > 1 else chain.org_bones[0].name + '_Pole'
    chain.pole_bone = rig.data.edit_bones.new(pole_bone_name)

    #get always the original length when it's using ik_ctrl posebone or editbone
    length = chain.ik_ctrl.bone.length if hasattr(chain.ik_ctrl, 'bone') else chain.ik_ctrl.length
    chain.pole_bone.length = length
    chain.pole_bone.matrix = pole_matrix
    chain.pole_angle = get_pole_angle(base_bone, ik_tip, pole_matrix.translation)
    
    chain.pole_bone_name = chain.pole_bone.name
    chain.pole_bone.select = True

    add_bone_to_collection(rig, base_bone)
    rig.data.collections['IK Ctrls'].unassign(base_bone)
    add_bone_to_collection(rig, chain.pole_bone, col_name = 'IK Ctrls', visible = True)

def pole_offset(self, context):
    if not session.active or session.ik_chains is None:
        return

    for chain in session.ik_chains:
        if not hasattr(chain, 'pole_bone_name'):
            continue
        chain.pole_bone = session.rig.pose.bones[chain.pole_bone_name] 
        chain.pole_bone.matrix = find_pole_vector(chain.base_bone, chain.ik_tip, chain.pole_bone)
        # chain.pole_bone.scale = chain.ik_ctrl.scale

def add_ik_prop_edit(self, context):
    btc = context.scene.btc
    root_ctrl = None
    if session.root_name:
        if session.root_name in session.rig.data.edit_bones:
            root_ctrl = session.rig.data.edit_bones[session.root_name]

    for chain in session.ik_chains:
        if btc.add_ik_ctrl:
            #Add an extra ik ctrl bone to the tip of the chain
            chain.ik_tip = chain.ctrls[0]
            chain.ik_tip_name = chain.ik_tip.name
            ik_tip_edit = session.rig.data.edit_bones[chain.ik_tip_name]
            chain.ik_ctrl = session.rig.data.edit_bones.new(chain.org_bones[0].name + '_IK_Ctrl')
            chain.ik_ctrl.head = ik_tip_edit.tail
            chain.ik_ctrl.length = ik_tip_edit.length * 0.5
            chain.ik_ctrl.align_orientation(ik_tip_edit)
            chain.ik_ctrl.parent = root_ctrl
            chain.ik_ctrl.select = True  
            chain.ik_ctrl_name = chain.ik_ctrl.name
        else:
            #remove the extra ik control
            if chain.ik_ctrl not in chain.ctrls:
                session.ctrls.remove(chain.ik_ctrl)
                session.rig.data.edit_bones.remove(session.rig.data.edit_bones[chain.ik_ctrl_name])
                chain.ik_ctrl = chain.ctrls[0]
                chain.ik_tip = chain.ctrls[1] if len(chain.ctrls) > 1 else chain.ctrls[0]
                session.ctrls.append(chain.ik_ctrl)
                chain.ik_ctrl_name = chain.ik_ctrl.name
                chain.ik_tip_name = chain.ik_tip.name
                
        #remove the pole bone
        if btc.pole_target and hasattr(chain, 'pole_bone_name'):
            #removing and adding the pole_target without calling the whole pole prop update
            session.ctrls.remove(chain.pole_bone)
            session.rig.data.edit_bones.remove(session.rig.data.edit_bones[chain.pole_bone_name])
            add_pole_bone(self, context, session.rig, chain)

def add_ik_prop_pose(self, context):
    btc = context.scene.btc
    
    for chain in session.ik_chains:
        if btc.add_ik_ctrl:
            #assign the ik ctrl to the ctrls
            chain.ik_ctrl = session.rig.pose.bones[chain.ik_ctrl_name]
            if chain.ik_ctrl not in session.ctrls:
                session.ctrls.append(chain.ik_ctrl)
            if chain.ik_tip in session.ctrls:
                session.ctrls.remove(chain.ik_tip)
            add_bone_setup_id(chain.ik_ctrl, False, 'TEMPIK', 'CTRL', setup_id = chain.ik_tip.btc.setup_id, org_id = chain.ik_tip.btc.org_id)
            
            session.rig.data.collections['IK Ctrls'].unassign(chain.ik_tip)
            add_bone_to_collection(session.rig, chain.ik_tip)
            
            chain.ik_tip.btc.org = 'ORG'
            chain.ik_ctrl.btc.org = 'CTRL'
            chain.ik_tip.custom_shape = None
            chain.ik_tip.color.palette = 'DEFAULT'
            chain.ik_ctrl.matrix = chain.ik_tip.matrix
            context.view_layer.update()
            chain.ik_ctrl.matrix.translation = chain.ik_tip.tail
        else:
            chain.ik_ctrl.btc.org = 'CTRL'
        
        chain.ik_ctrl.color.palette = context.scene.btc.color_set
        if btc.pole_target and hasattr(chain, 'pole_bone_name'):
            pole_posebone_update(chain, session.ctrls)
            
        add_bone_to_collection(session.rig, chain.ik_ctrl, col_name = 'IK Ctrls', visible = True)

@quiet.update_callback
def add_ik_prop(self, context):
    '''add an extra ik bone, normally for chains with only 2 bones selected'''
    if not session.active or session.ik_chains is None:
        return

    bpy.ops.object.mode_set(mode = 'EDIT')
    
    add_ik_prop_edit(self, context)
    
    #Remove child ctrls    
    if self.child:
        session.child_names = remove_child_ctrls(session.rig, session.child_names)
                    
    bpy.ops.object.mode_set(mode = 'POSE')
    
    add_ik_prop_pose(self, context)
    
    if self.child:
        child_prop(self, context)
        
    tempctrl_shape_type(context.scene.btc, context)
    # update_bone_color(context.scene.btc, self)

class TempIK(SetupOperator, bpy.types.Operator):
    """Copy and bake the animation to temporary controls"""
    bl_idname = "anim.bake_to_temp_ik"
    bl_label = "Bake_To_Temp_IK"
    bl_options = {'REGISTER', 'UNDO'}

    # frame_start: bpy.props.IntProperty(name = 'Start', description="The start frame for the bake")
    # frame_end: bpy.props.IntProperty(name = 'End', description="The end frame for the bake")
    # ws_type: bpy.props.EnumProperty(name = 'Bake Location', description="Select which point on the bone to bake to", items = [('HEAD', 'Heads','Bake to the bones heads', 0), ('TAIL', 'Tails', 'Bake to the bones tails', 1)])
    con_back: bpy.props.BoolProperty(name = 'Constraint bones to Ctrls', description = "Constraint the selected bones back to the controls", default = True)
    
    use_hierarchies: bpy.props.BoolProperty(name = 'Keep Separate Hierarchies', description = "Use all the different hierarchies included in the selection", default = False)
    
    smartbake: bpy.props.BoolProperty(name = 'Smart Bake', description = "Keeps keyframes count from selection and recalculate interpolation", default = False)
    
    rotation_mode: bpy.props.EnumProperty(name = 'Rotation Mode', description="Describes what kind of setup the bone is part of", override = {'LIBRARY_OVERRIDABLE'}, 
        items = [('PRESERVE', 'Preserve','Keep Rotation Order from the original selected bones', 0),
            ('QUATERNION', 'Quaternion','Quaternion Rotation Order - No Gimbal Lock', 1),
            ('XYZ', 'XYZ', 'XYZ Rotation Order', 2), ('XZY', 'XZY','XZY Rotation Order', 3),
            ('YXZ', 'YXZ','YXZ Rotation Order', 4), ('YZX', 'YZX', 'YZX Rotation Order', 5),
            ('ZXY', 'ZXY', 'ZXY Rotation Order', 6), ('ZYX', 'ZYX', 'ZYX Rotation Order', 7),
            ('AXIS_ANGLE', 'AXIS_ANGLE', 'Axis Angle Rotation Order', 8)])
    
    bake_org: bpy.props.BoolProperty(name = 'Bake Org Bones', description = "Keeps original bones exactly as they were but slower bake", default = False)
    
    @classmethod
    def poll(cls, context):
        return poll_pose_bones(cls, context)
        
    def prepare(self, context):
        # sec = time.time()
        obj = context.object
        
        if obj.type != 'ARMATURE':
            self.report({'ERROR'},'Currently works only with Armature objects')
            return {'CANCELLED'}
        
        if obj.animtoolbox.controlled:
            self.report({'ERROR'},'Selected object is already a control rig')
            return {'CANCELLED'}
        
        context.scene.btc.ctrl_type = 'BONE'

        session.selected = context.selected_pose_bones if obj.mode == 'POSE' else []
        if not session.selected:
            return {'CANCELLED'}
        
        if clean_bone_before_setup(context, session.selected):
            #Clear setup is turned off, then cancelling this operator
            self.report({'ERROR'},'Selected bones are already connected to temp ctrls. Clean the current ctrls before proceeding')
            return {'CANCELLED'}

        btc = context.scene.btc
        #if there are no display shapes then use the cube as the default
        if not any([bone.custom_shape for bone in session.selected]):
            quiet.write(btc, 'shape_type', 'CUBE')

        self.hierarchies = get_hierarchies(session.selected)
        #check if there is multiple hierarchies that are also longer then one bone
        self.suggest('use_hierarchies', any(len(hierarchy) > 1 for hierarchy in self.hierarchies) and len(self.hierarchies) > 1 and len(session.selected) > 3)
        
        # If less then two bones add ik ctrl checked by default
        if self.use_hierarchies:
            add_ik_ctrl = any(len(hierarchy) < 3 for hierarchy in self.hierarchies)
        else:
            add_ik_ctrl = len(session.selected) < 3
            
        bake_layers_default(obj, context.scene)
        ########################

        get_org_action(obj, self)
        self.org_obj = obj
        self.shape_type = btc.shape_type
        self.shape_size = btc.shape_size
  
        session.root_name = None
        root_ctrl = None    
        #add separate hierachies within the selection or one entire hierarchy from the selection
        hierarchies = self.hierarchies if self.use_hierarchies else [list(reversed(session.selected))]
        
        session.ik_chains = []
        session.rig, self.temp_col = add_ctrl_rig(session.selected)
        
        bpy.ops.object.mode_set(mode = 'EDIT')
  
        for hierarchy in hierarchies:
            session.ctrls, child_ctrls = add_control_bones(self, hierarchy, session.rig, root_ctrl) #, orient_world = self.orientation
            session.child_names = []
            # for ctrl in ctrls:
            #     add_bone_to_collection(rig, ctrl, col_name = 'ORG', visible = True)
            chain = IK_Chain(hierarchy, session.ctrls, root_ctrl)
            
            #if only one bone is selected in the chain then add an extra control automatically
            if len(hierarchy) == 1:
                add_ik_ctrl = True
            
            #setup t tail to head in edit mode
            for i, ctrl in enumerate(session.ctrls[:-1]):
                session.ctrls[i+1].tail = ctrl.head
            context.view_layer.update()

            add_bone_to_collection(session.rig, chain.ik_tip)
            add_bone_to_collection(session.rig, chain.ik_ctrl, col_name = 'IK Ctrls', visible = True)
            
            session.ik_chains.append(chain)
            
        quiet.write(btc, 'add_ik_ctrl', add_ik_ctrl)
        if add_ik_ctrl:
            add_ik_prop_edit(self, context)
            
        pole_prop_edit(self, context)
        
        #updating the ctrls (with either base bone or pole)before adding the children
        ctrl_names = []
        for chain in session.ik_chains:
            ctrl_names += [chain.ik_ctrl.name, chain.base_bone.name] if not btc.pole_target else [chain.ik_ctrl.name, chain.pole_bone.name]
        # ctrl_names = [ctrl.name for ctrl in ctrls]
        
        if btc.root:
            session.root_name = root_update_edit()
        ####################################################################
        
        bpy.ops.object.mode_set(mode = 'POSE')
        
        session.setup_ids = set()
        
        if btc.root:
            root_update_pose(btc, context)
        
        #converting ctrls to posebones
        session.ctrls = [session.rig.pose.bones[ctrlname] for ctrlname in ctrl_names]
        
        for chain in session.ik_chains:
            setup_id = add_id(session.rig, 'TEMPIK')
            setup = 'TEMPIK'
            chain.setup_id = setup_id
            # Adding to the global setups ids
            session.setup_ids.add(setup_id)
            
            chain.bonenames_to_posebones(session.rig)
            
            context.view_layer.update()
            #setup the IDs and current frame matrix
            for ctrl, bone in zip(reversed(chain.ctrls), reversed(chain.org_bones)):
                org_id = add_id(session.rig, 'NONE', setup_id)
                #Assign ID and setup to the ctrls
                add_bone_setup_id(ctrl, False, setup, 'MCH', setup_id, org_id)
                add_bone_setup_id(bone, False, 'NONE','NONE', setup_id, org_id)
                
                # #assign the matrix
                ctrl.matrix =  bone.id_data.matrix_world @ bone.matrix
                ctrl.color.palette = btc.color_set

            add_bone_setup_id(chain.ik_ctrl, False, setup, 'CTRL', setup_id, org_id = chain.ik_ctrl.btc.org_id)
            
            
        if add_ik_ctrl:
            add_ik_prop_pose(self, context)
        context.view_layer.update()
        pole_prop_pose(self, context)
        
        # child_prop_pose(context)
        if context.scene.btc.child:
            child_prop(context.scene.btc, context)
        
        self.ik_chains = session.ik_chains
        tempctrl_shape_type(self, context)
        self.dialog_width = 200
        return None

    def finish(self, context):
        # sec = time.time()
        btc = context.scene.btc
        controlled_objs = {item.controlled for item in context.scene.btc.ctrl_items if item.controlled}
        hidden_objs = {obj for obj in context.view_layer.objects if obj and obj.hide_get()}
        included_collections = exclude_collections(self.temp_col, context, controlled_objs)
        
        bpy.ops.object.mode_set(mode = 'EDIT')
        
        #Add root control to all ctrls and parent bones
        bones_to_root = session.ctrls + [chain.parent for chain in session.ik_chains if hasattr(chain, 'parent')]
        root_ctrl = parent_ctrls_to_root(session.root_name, session.rig, bones_to_root) 
        
        child_names_to_orient = None
        if session.child_names:
            #creating ctrl child relation dictionary  
            ctrls_childs = {ctrl.name : childname for ctrl, childname in zip(session.ctrls, session.child_names)}
            
            #Only the IK Ctrl gets the World orientation
            #Exclude base bone from orientation, pole bone is anyway always world orientation
            child_names_to_orient = [ctrls_childs[chain.ik_ctrl.name] for chain in session.ik_chains]
        
        #update to world orientation if necessery
        ctrls_to_orient = [chain.ik_ctrl for chain in session.ik_chains]
        ctrls_orientation(btc, ctrls_to_orient, child_names_to_orient)
        
        #Create the IK chain parenting
        for chain in session.ik_chains:
            
            if chain.org_bones[-1].parent:
                chain_parent = add_ctrl_bone(session.rig, chain.org_bones[-1].parent, root_ctrl, nameextension = '')
                chain.parent = chain_parent
                chain.parent_name = chain.parent.name
                #parent the base bone to the chain parent
                session.rig.data.edit_bones[chain.base_bone_name].parent = chain.parent
                add_bone_to_collection(session.rig, chain.parent)
            else:
                chain.parent = None
            
            #adding the original bones again as reference bones in case they are not orientated in IK setup direction
            chain.ref_org_names = []
            for ctrl, org in zip(chain.ctrls, chain.org_bones):
                #Adding the reference bones that are aligned with org bones and parenting them to the ctrl bones of the IK
                if session.child_names and ctrl.name in ctrls_childs:
                    parent_org = session.rig.data.edit_bones[ctrls_childs[ctrl.name]]
                else:
                    parent_org = session.rig.data.edit_bones[ctrl.name]
                ref_org = add_ctrl_bone(session.rig, org, parent_org , 'ORG_', orient_world = False) #rig.data.edit_bones[ctrl.name]
                add_bone_to_collection(session.rig, ref_org, col_name = 'ORG', visible = False)
                chain.ref_org_names.append(ref_org.name)

            for i, ctrl in enumerate(chain.ctrls[:-1]):
                #skip parenting for the first ik control bone
                if ctrl == chain.base_bone and hasattr(chain, 'parent'):
                    session.rig.data.edit_bones[ctrl.name].parent = session.rig.data.edit_bones[chain.ctrls[i+1].name]
                    continue
                if ctrl == chain.ik_ctrl:
                    continue
                #get the parent from the next bone but in edit bones
                session.rig.data.edit_bones[ctrl.name].parent = session.rig.data.edit_bones[chain.ctrls[i+1].name]

            #updating the polebone position with the offset
            if btc.pole_target and hasattr(chain, 'pole_bone_name'):
                pole_bone = session.rig.data.edit_bones[chain.pole_bone_name]
                base_bone = session.rig.data.edit_bones[chain.base_bone_name]
                ik_tip = session.rig.data.edit_bones[chain.ik_tip_name]
                pole_bone.matrix = find_pole_vector(base_bone, ik_tip, pole_bone)
                if session.child_names:
                    pole_child = session.rig.data.edit_bones[ctrls_childs[pole_bone.name]]
                    #somehow assigning the matrix here didnt work so I use head and tail
                    pole_length = pole_child.tail - pole_child.head
                    pole_child.head = pole_bone.head
                    pole_child.tail = pole_bone.head + pole_length

        # ik_chains = self.ik_chains
        constraints = []
        ################################## Switching to Pose Mode ##################################
        
        con_type = 'COPY_TRANSFORMS'
        bpy.ops.object.mode_set(mode = 'POSE')
        
        #Iterate over all the ctrl bones in pose mode
        for chain in session.ik_chains:
            chain.bonenames_to_posebones(session.rig)
            chain.ctrls_to_bake = [chain.ik_ctrl, chain.base_bone] if not btc.pole_target else [chain.ik_ctrl, chain.pole_bone, chain.base_bone]

            setup_id = chain.ik_ctrl.btc.setup_id
            # org_id = chain.ik_ctrl.btc.org_id
            
            #assigning the bone setup
            if chain.parent:
                org_obj = chain.ik_ctrl.id_data
                org_id = add_id(session.rig, 'NONE', setup_id)
                add_bone_setup_id(chain.parent, False, 'TEMPIK', 'MCH', setup_id, org_id)
                chain.parent.matrix = org_obj.matrix_world @ chain.org_bones[-1].parent.matrix
            
            if session.child_names:
                chain.assign_child_ctrls(session.rig, ctrls_childs)
            
            #constrain all the ctrls to the original bones
            for ctrl, ref_org, bone in zip(reversed(chain.ctrls), reversed(chain.ref_orgs), reversed(chain.org_bones)):

                #reset all bones pose position
                ctrl.location.zero()
                ctrl.rotation_euler.zero()
                ctrl.rotation_quaternion.identity()
                ctrl.scale = bone.scale

                #Rotation mode works only in Pose mode
                ctrl.rotation_mode = bone.rotation_mode if self.rotation_mode == 'PRESERVE' else self.rotation_mode
                ref_org.rotation_mode = ctrl.rotation_mode

                #switch to the child controling the original bone
                if btc.child and ctrl == chain.ik_ctrl:
                    chain.ik_child_ctrl.rotation_mode = ctrl.rotation_mode

                constraint_add(ctrl, bone, con_type)
                if self.bake_org:
                    #Attaching the ref org bones to the original for extra precision
                    constraint_add(ref_org, bone, con_type)

                if ctrl.btc.setup == 'POLE':
                    continue
                
                # #constraint custom_shape_transform to original rig bone
                if bone.custom_shape_transform and self.shape_type == 'ORIGINAL':
                    ot_bone = bone.custom_shape_transform.name
                    ctrl.custom_shape_transform = ctrl.id_data.pose.bones[ot_bone]
                    #Get the original override transform bone
                    target = bone.id_data.pose.bones[ot_bone]
                    ctrl.custom_shape_transform.btc.setup_id = ctrl.btc.setup_id
                    constraint_add(ctrl.custom_shape_transform, target, con_type)

            #if an ik control was added, constrain it and include in the chain class
            if btc.add_ik_ctrl:
                constraint_ctrl_to_bone(chain.ik_ctrl, chain.ctrls[0], 'TAIL', con_type, constraints)
                   
            if chain.parent:
                constraint_ctrl_to_bone(chain.parent, chain.org_bones[-1].parent, 'HEAD', con_type, constraints)

        root_to_bake = False
        if session.root_name:
            root_ctrl = session.rig.pose.bones[session.root_name]
            #if the root is constrained then add it to the bake
            root_to_bake = constrain_root(context, session.rig, self.org_obj, root_ctrl)

        action = create_anim_data_action(session.rig, self.org_obj)
        
        if root_to_bake:
            org_root = btc.root_object.pose.bones[btc.root_bone]
            if action is not None:
                smartbake_to_ctrls(context, self, [org_root], [root_ctrl])
            constraints_clear([root_ctrl])

        for chain in session.ik_chains:
            if action is not None:
                smartbake_to_ik(context, session.selected, chain, self.smartbake)
            #remove the constraints from the temp ctrls
            constraints_clear(set(chain.ctrls_to_bake + chain.ctrls))

        custom_range_switch(context.scene, action, session.rig)

        # constraining the original bones to the temp ik control bones
        for chain in session.ik_chains:
            #add the ik constraint to the ctrls
            ik_con = constraint_add(chain.ik_tip, chain.ik_ctrl if not btc.child else chain.ik_child_ctrl, 'IK')

            ik_con.chain_count = chain.length(btc.add_ik_ctrl)
            #setup the ik constraint
            if btc.pole_target and len(chain.ctrls) > 1:
                ik_con.pole_target = session.rig
                ik_con.pole_subtarget = chain.pole_bone_name if not btc.child else chain.pole_child_ctrl_name
                if chain.pole_angle:
                    ik_con.pole_angle = chain.pole_angle
            
            #Need to refresh evaluation so that the ref org bones match the org bones
            context.view_layer.update()

            #### Assigning the org id to the org ref bones and baking them to match the original bones####
            for bone, ref_org in zip(chain.org_bones, chain.ref_orgs):
                add_bone_setup_id(ref_org, False, 'TEMPIK', 'ORG', bone.btc.setup_id, bone.btc.org_id)
                if not self.bake_org:
                    #Aligning the reference bones to the original bones and assigning them to the chain id
                    ref_org.matrix = bone.id_data.matrix_world @ bone.matrix.copy()

            if self.bake_org:
                smartbake_to_ctrls(context, self, chain.org_bones, chain.ref_orgs, session.rig)
                constraints_clear(chain.ref_orgs)

            #add the transform constraints and driver to the original bones to match the temp ik
            for bone, ref_org in zip(chain.org_bones, chain.ref_orgs):
                constraint = constraint_add(bone, ref_org, con_type)
                add_enabled_driver(bone.id_data, session.rig, constraint)

        include_collections(included_collections, hidden_objs, self.temp_col, controlled_objs)

        session.clear()
        # print('\nseconds\n', time.time() - sec)
        return {'FINISHED'}
    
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
        row.prop(context.scene.btc, 'shape_size', text = 'Size')
        row.prop(context.scene.btc, 'shape_type', text = '')
        
        layout.separator()
        row = layout.row()
        row.label(text = 'Rotation Mode:')
        row.prop(self, 'rotation_mode', text = '')
        
        layout.separator()
        col = layout.column()
        col.prop(self, 'smartbake')
        col.prop(self, 'bake_org')
        col.prop(btc, 'add_ik_ctrl')
        split = layout.split(factor=0.58, align = True)
        split.prop(btc, 'pole_target')
        if btc.pole_target:
            split.prop(btc, 'pole_offset', text = '')

        col.prop(btc, 'orientation')
        # col.prop(self, 'use_hierarchies')
        #col.prop(self, 'con_back')
        #row = layout.row()
        layout.separator()
        row = layout.row()
        row.label(text = 'Add Hierarchy:')
        row = layout.row()
        row.prop(context.scene.btc, 'root', text = 'Root Ctrl')
        row.prop(btc, 'child', text = 'Extra Child Ctrl')
        if context.scene.btc.root:
            # row = box.row(align = True)
            row = layout.row()
            row.prop(context.scene.btc, 'root_object', text = '')
            if hasattr(context.scene.btc.root_object, 'type'):
                if context.scene.btc.root_object.type == 'ARMATURE':
                    # row = box.row(align = True)
                    row = layout.row()
                    row.prop_search(context.scene.btc, 'root_bone', context.scene.btc.root_object.pose, 'bones', text = '')
          
    def cancel(self, context):
        cancel_tempctrls(context)
        
        session.clear()
        return None

class IK_Chain:

    def __init__(self, hierarchy, ctrls, root):
        # self.ctrls = ctrls
        self.org_bones = hierarchy
        self.base_bone = ctrls[-1]
        self.ik_tip = ctrls[1] if len(ctrls) > 1 else ctrls[0]   
        self.ik_ctrl = ctrls[0]
        #need to check if I still have any use for chain.root_ctrl
        self.root_ctrl = root
        self.ctrls = ctrls  
        
        #Add all the names for converting to between edit and pose bones
        self.ctrl_names = [ctrl.name for ctrl in ctrls]
        if self.root_ctrl:
            self.root_name = self.root_ctrl.name
        self.ik_ctrl_name = self.ik_ctrl.name
        self.base_bone_name = self.base_bone.name
        self.ik_tip_name = self.ik_tip.name

    def length(self, added_ik_ctrl):
        return len(self.ctrls)-1 if not added_ik_ctrl else len(self.ctrls)
    
    def bonenames_to_posebones(self, rig):
        '''converting bone names to pose bones'''
        self.ik_ctrl = rig.pose.bones[self.ik_ctrl_name]
        self.base_bone = rig.pose.bones[self.base_bone_name]
        self.ik_tip = rig.pose.bones[self.ik_tip_name]
        if hasattr(self, 'parent_name'):
            self.parent = rig.pose.bones[self.parent_name]
        if hasattr(self, 'root_name'):
            self.root_ctrl = rig.pose.bones[self.root_name]
        if hasattr(self, 'pole_bone_name'):
            self.pole_bone = rig.pose.bones[self.pole_bone_name]
        # if hasattr(self, 'pole_bone_ref_name'):
        #     self.pole_bone_ref = rig.pose.bones[self.pole_bone_ref_name]
        if hasattr(self, 'ik_child_ctrl_name'):
            self.ik_child_ctrl = rig.pose.bones[self.ik_child_ctrl_name]
        if hasattr(self, 'pole_child_ctrl_name'):
            self.pole_child_ctrl = rig.pose.bones[self.pole_child_ctrl_name]
        if hasattr(self, 'base_child_name'):
            self.base_child_ctrl = rig.pose.bones[self.base_child_name]
        if hasattr(self, 'ref_org_names'):
            self.ref_orgs = [rig.pose.bones[name] for name in self.ref_org_names if type(name) == str]
            
        self.ctrls = [rig.pose.bones[name] for name in self.ctrl_names if type(name) == str]

    def assign_child_ctrls(self, rig, ctrls_childs):
        '''assign all the child bones to the chain class'''
        posebones = rig.pose.bones
        btc = bpy.context.scene.btc
        if self.ik_ctrl.name in ctrls_childs:
            self.ik_child_ctrl = posebones[ctrls_childs[self.ik_ctrl.name]]
            self.ik_child_ctrl_name = ctrls_childs[self.ik_ctrl.name]
        if self.base_bone.name in ctrls_childs:
            self.base_child_ctrl = posebones[ctrls_childs[self.base_bone.name]]
            self.base_child_name = ctrls_childs[self.base_bone.name]
        if not hasattr(self, 'pole_bone'):
            return
        if self.pole_bone.name in ctrls_childs:
            self.pole_child_ctrl = posebones[ctrls_childs[self.pole_bone.name]]
            self.pole_child_ctrl_name = ctrls_childs[self.pole_bone.name]
