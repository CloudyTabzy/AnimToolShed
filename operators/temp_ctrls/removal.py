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

"""Bake the animation back to the original bones and remove the controllers."""

import bpy
from ...addon import ADDON_PACKAGE
from ...core import animdata
from .registry import (
    clean_empty_ctrl_items, get_bone_ids, get_controllers_controlled,
    get_relative_selected_objects, remove_empty_item, remove_id,
)
from .constraints import constraint_add, constraints_clear
from .rig import (
    add_ctrl_bone, exclude_collections, find_temp_ctrl_collection, include_collections,
    remove_collection,
)
from .fcurves import check_for_actions, deselect_all_fcurves
from .bake import smartbake, smartbake_to_ctrls

class BakeTempCtrls(bpy.types.Operator):
    """Bake all the bones with constraints to the Temp Ctrls"""
    bl_idname = "anim.bake_temp_ctrls"
    bl_label = "Bake Temp Ctrls"
    bl_options = {'REGISTER', 'UNDO'}

    # @classmethod
    # def poll(cls, context):
    #     return context.object.type == 'ARMATURE'
    
    def execute(self, context):
        # sec = time.time()
        self.report({'INFO'}, 'Baked Temp Ctrls')
        scene = context.scene
        ids = get_bone_ids(context)
        controllers, controlled_objs = get_controllers_controlled(context)
                
        #in case the controllers are empties
        for ctrl in controllers:
            if not ctrl.animtoolbox.setup_id:
                continue
            ids.add(ctrl.animtoolbox.setup_id)
            # controllers_remove_child(ctrl, controllers) <-- ?

        if not ids:
            return {'CANCELLED'}
        
        temp_col = find_temp_ctrl_collection(scene, controllers)
        hidden_objs = {obj for obj in context.view_layer.objects if obj and obj.hide_get()}
        included_collections = exclude_collections(temp_col, context, controlled_objs)
        
        #Select only the bones with the constraints
        for obj in controlled_objs:
            if obj.type != 'ARMATURE':
                continue

            #Relevant only for temp ctrls and not empties
            if obj.animtoolbox.controller:
                if not check_for_actions(obj.animtoolbox.controller):
                    continue
            
            obj.select_set(True)
            context.view_layer.objects.active = obj
            obj_vis, obj_hide = unhide_org(obj)
            if obj.mode != 'POSE':
                bpy.ops.object.mode_set(mode = 'POSE')
 
            baked_bones = []
            #get all the bones that should be baked via id
            for posebone in obj.pose.bones:
                #Disabling root from bake
                if posebone.btc.setup == 'ROOT':
                    continue
                #check if selected if it has any of selected ids
                if scene.btc.target == 'SELECTED' and posebone.btc.setup_id in ids: 
                    baked_bones.append(posebone)
                #if not only selected check if it has any setup_id
                elif scene.btc.target != 'SELECTED' and posebone.btc.setup_id:
                    baked_bones.append(posebone)

            #ctrl_rig = obj.animtoolbox.controller
            if not obj.animation_data:
                obj.animation_data_create()
            if not obj.animation_data.action:
                action = bpy.data.actions.new(obj.name)
                obj.animation_data.action = action
                animdata.ensure_slot(obj, action)

            else:
                action = obj.animation_data.action

            fcurves = animdata.fcurves_of(obj, action)
            deselect_all_fcurves(fcurves)

            smartbake(context, action, baked_bones, ids)

            if obj_vis: obj.hide_set(True)
            if obj_hide: obj.hide_viewport = True

        include_collections(included_collections, hidden_objs, temp_col, controlled_objs)

        if not scene.btc.clean_constraints:
            return {'FINISHED'}
        
        remove_constraints(context, ids, controllers, controlled_objs)
        
        if not scene.btc.clean_ctrls:
            return {'FINISHED'}
        
        remove_tempctrls(context, self, controllers, controlled_objs, ids)
        # print('\nseconds\n', time.time() - sec)

        return {'FINISHED'}

def remove_tempctrls(context, self, controllers, controlled_objs, ids):
    '''reusing these sequence of rebake and remove ctrls both for cleanup and during bake'''

    scene = context.scene
    if scene.btc.target == 'SELECTED':
        self.smartbake = context.scene.btc.smartbake
        for rig in controllers:
            if rig.type != 'ARMATURE':
                continue
            
            #Hide non relevant collections for a faster bake
            temp_col = find_temp_ctrl_collection(scene, controllers)
            hidden_objs = {obj for obj in context.view_layer.objects if obj and obj.hide_get()}
            included_collections = exclude_collections(temp_col, context, controlled_objs)

            rebake_bones, root_bone = get_rebake_bones(rig, ids)

            if context.scene.btc.rebake_to_org:
                rebake_connection_to_org(self, context, ids, rebake_bones, root_bone)
            else:
                rebake_connection_ctrls(self, context, rig, rebake_bones, root_bone, ids = ids)

            include_collections(included_collections, hidden_objs, temp_col, controlled_objs)
            
        # rebake_connection_to_org(self, context, controllers, ids)
        remove_selected(context, ids, controllers)
    else:
        remove_ctrls(context)
        remove_collection()
    
    switch_to_original_obj(context,  controlled_objs)

def remove_empty(btc, empty, ctrl_rig_bones):
    '''Remove worldspace empty, and it's action or slot and registration from ctrl items'''

    action = None
    if empty.animation_data:
        action = empty.animation_data.action
        
    empty_index = next((i for i, item in enumerate(btc.ctrl_items) if empty == item.controller), None)
    if empty_index != None:
        btc.ctrl_items.remove(empty_index)
    
    if empty.children:
        child_index = next((i for i, item in enumerate(btc.ctrl_items) if empty.children[0] == item.controller), None)
        btc.ctrl_items.remove(child_index)
        bpy.data.objects.remove(empty.children[0])
        
    ctrl_rig_bones.pop(empty)
    bpy.data.objects.remove(empty)

    if action:
        if hasattr(action, 'slots'):
            animdata.remove_unused_slots(action)
            if len(action.slots):
                return
        bpy.data.actions.remove(action)

def remove_ctrls(context, selected = None):
    scene = context.scene
    i = 0
    selected_objects = get_relative_selected_objects(context)
    
    #for ctrl in bpy.data.objects:
    while i < len(scene.btc.ctrl_items):
        ctrl_item = scene.btc.ctrl_items[i]
        if selected:
            if ctrl_item.controller != selected:
                i += 1
                continue
        if ctrl_item.controller is None:
            i += 1
            continue
                
        if scene.btc.target == 'RELATIVE':
            if ctrl_item.controller not in selected_objects and ctrl_item.controlled not in selected_objects:
                i += 1
                continue
         
        ctrl_rig = ctrl_item.controller
        if ctrl_rig is not None:
            org_rig = ctrl_item.controlled
            all_ids = ctrl_rig.animtoolbox.ctrl_setups.keys()
        
        #remove the controller from the scene btc list
        scene.btc.ctrl_items.remove(i)
        if ctrl_rig is None:
            continue

        #remove the related action
        if ctrl_rig.animation_data is not None:
            if ctrl_rig.animation_data.action is not None:
                bpy.data.actions.remove(ctrl_rig.animation_data.action)
        
        if ctrl_rig.type == 'ARMATURE':
            bpy.data.armatures.remove(ctrl_rig.data)
        else:
            bpy.data.objects.remove(ctrl_rig)
        
        #Reset all the org_ids from the original objects
        if org_rig is None:
            continue
        if org_rig.type != 'ARMATURE':
            continue
        
        for bone in org_rig.pose.bones:
            if bone is None:
                continue
            #This is done also during remove constraints, need to double check this..
            if str(bone.btc.org_id) in all_ids:
                bone.btc.org_id = 0
            if str(bone.btc.setup_id) in all_ids:
                bone.btc.setup_id = 0
            bone.btc.setup = 'NONE'
            bone.btc.org = 'NONE'

def remove_constraints(context, ids, controllers, controlled_objs):
    
    #add children to controllers
    ctrls = list(controllers) + [ctrl.children[0] for ctrl in controllers if ctrl.children]
    
    scene = context.scene
    
    for obj in controlled_objs:
        if obj.type != 'ARMATURE':
            continue
        for bone in obj.pose.bones:
            if scene.btc.target == 'SELECTED':
                if bone.btc.setup_id not in ids:
                    continue
            elif not bone.btc.setup_id:
                #check if the bone has anything assigned to it
                continue

            # reset the setup_id
            bone.btc.setup_id = 0 
            bone.btc.org_id = 0 
            bone.btc.org = bone.btc.setup ='NONE'

            for con in bone.constraints:
                if not hasattr(con, 'target'):
                    continue
                if con.target not in ctrls:
                    continue
                con_path = con.path_from_id()
                #Removing target because of a bug in Blender 4.4, otherwise it crashes when switching mode
                con.target = None
                bone.constraints.remove(con)
                #select the original bone
                bone.select = True
                #remove any fcurve channels of the constraints
                if obj.animation_data is None:
                    continue
                if obj.animation_data.action is None:
                    continue
                
                #remove fcurves related to the constraint
                fcurves = animdata.assigned_fcurves(obj)
                con_fcu = fcurves.find(con_path)
                if con_fcu is not None:
                    fcurves.remove(con_fcu)
                    
                # remove drivers connected to the constraint
                for drv in obj.animation_data.drivers:
                    if con_path in drv.data_path:
                        obj.animation_data.drivers.remove(drv)

def unhide_org(obj):
    #Make sure the original armature is not hidden
    obj_vis = obj.hide_get()
    obj_hide = obj.hide_viewport
    if obj_vis or obj_hide:
        obj.hide_set(False)
        obj.hide_viewport = False

    return obj_vis, obj_hide

def switch_to_original_obj(context, objs):
    '''Switching back to the original object posemode after cleanup or bake'''
    for obj in objs:
        if obj is None:
            continue
        if obj not in context.view_layer.objects.values():
            continue
        unhide_org(obj)
        obj.select_set(True)
        context.view_layer.objects.active = obj
            
        if obj.animtoolbox.controller:
            controller_obj = obj.animtoolbox.controller
            obj_vis, obj_hide = unhide_org(controller_obj)
            if obj_vis or obj_hide:
                if context.scene.animtoolbox.isolate_pose_mode:
                    context.scene.animtoolbox.isolate_pose_mode = False

    bpy.ops.object.mode_set(mode = 'POSE')

def remove_selected(context, ids, controllers):
    '''Remove selected temp ctrls'''
    btc = context.scene.btc
    #dictionary of all the ctrl rigs with a list of the selected bones for converting to edit bones
    ctrl_rig_bones = {ctrl_item.controller : set() for ctrl_item in btc.ctrl_items}
    rig = None
    
    selected = context.selected_pose_bones if context.selected_pose_bones else []
    
    #Get all the empty controls to remove the root control in case it is the only control left
    clean_empty_ctrl_items(context.scene)
    empty_ctrls = [ctrl.controller for ctrl in context.scene.btc.ctrl_items if ctrl.controller.type == 'EMPTY' and not ctrl.controller.animtoolbox.child]
    
    for rig in controllers:
        #check if the rig is actually an empty with setup id
        if rig is None:
            continue
        if rig.animtoolbox.setup_id in ids and rig.type =='EMPTY': #hasattr(rig, 'animtoolbox') and
            remove_empty(btc, rig, ctrl_rig_bones)
            if rig in empty_ctrls:
                empty_ctrls.remove(rig)

            #check if only the root is left
            if len(empty_ctrls) == 1:
                if empty_ctrls[0] is None:
                    continue
                if empty_ctrls[0].animtoolbox.root:
                    remove_empty_item(context, empty_ctrls[0])
                    remove_collection()
            continue

        #get the rest of the selected ctrl bones and ids
        for posebone in rig.pose.bones:
            if posebone.btc.setup_id not in ids and posebone not in selected:
                continue
            ids.add(posebone.btc.setup_id)
            ids.add(posebone.btc.org_id)
            ctrl_rig_bones[rig].add(posebone.name)    

    #check if there is still controllers (in case they were already removed)
    if not any(len(value) > 0 for value in ctrl_rig_bones.values()):
        return {'CANCELLED'}

    if rig is None:
        return {'CANCELLED'}

    #assign the last control rig as active object for going to edit mode
    if rig in context.view_layer.objects.values():
        context.view_layer.objects.active = rig

    #remove channels of the control bones from the action
    for rig, bonenames in ctrl_rig_bones.items():
        # if rig.type != 'ARMATURE':
        #     continue
        if rig not in context.view_layer.objects.values():
            continue
        # rig.select_set(True)
        if not rig.animation_data:
            continue
        if not rig.animation_data.action:
            continue

        fcurves = animdata.assigned_fcurves(rig)
        for fcu in fcurves:
            if len(fcu.data_path.split('"')) < 2:
                continue
            if fcu.data_path.split('"')[1] in bonenames:
                fcurves.remove(fcu)

    bpy.ops.object.mode_set(mode = 'EDIT')
    #remove the bones in edit mode
    for rig in controllers:
        for bone_name in ctrl_rig_bones[rig]:
            if bone_name not in rig.data.edit_bones:
                continue
            edit_bone = rig.data.edit_bones[bone_name]
            rig.data.edit_bones.remove(edit_bone)
        
        # if the rig is empty or has only root left then remove it completly
        if not len(rig.data.edit_bones) or (len(rig.data.edit_bones) == 1 and rig.pose.bones[0].btc.setup == 'ROOT'):
            remove_ctrls(context, rig)
            remove_collection()
            continue
        
        #remove the ctrl setups from the object
        for id in ids:
            remove_id(rig, id)

    #Switch controller back to posemode
    if context.active_object in controllers:
        bpy.ops.object.mode_set(mode = 'POSE')

def clean_bone_before_setup(context, bones):
    '''Cleaning old setups before creating new setup on a bone'''

    ids = {bone.btc.setup_id for bone in bones}
    if not any(ids):
        return False
    
    if context.preferences.addons[ADDON_PACKAGE].preferences.clear_setup:
        controllers, controlled_objs = get_controllers_controlled(context)
        remove_constraints(context, ids, controllers, controlled_objs)
        remove_selected(context, ids, controllers)
        return False
    else:
        #Return True to just cancel the operator instead of clearing the old setup
        return True

def rebake_connection_ctrls(self, context, obj, rebake_bones, parent, root_name = None, base_parent_name = None, ids = None):
    #reconnecting to a new parent while constrained in world space
    # print('rebake_connection_ctrls')
    if not rebake_bones:
        return
    bones_ctrl = dict()
    restore_selection = set()
    # print('bones ', [bone.name for bone in rebake_bones])
    #deselect objects and keep only controllers, to be able to go into edit mode when the org object is linked
    for obj in context.selected_objects:
        if obj.animtoolbox.controller:
            #select the object back after finished rebaking
            if obj.select_get: restore_selection.add(obj)
            obj.select_set(False)
        elif obj.animtoolbox.controlled:
            context.view_layer.objects.active = obj
            obj.select_set(True)
    
    #if there is no active controller selected, then get from the controlled.
    if not context.view_layer.objects.active and restore_selection:
        controlled = next(iter(restore_selection))
        ctrl_obj = controlled.animtoolbox.controller
        if not ctrl_obj:
            return
        context.view_layer.objects.active = ctrl_obj
        ctrl_obj.select_set(True)
    bpy.ops.object.mode_set(mode = 'EDIT')
    
    #Bones in this case are the original Temp ctrls, adding a duplicate as a new ctrl
    for bone in rebake_bones:
        obj = bone.id_data
        edit_bone = obj.data.edit_bones[bone.name]
        # TEMPIK connection has an exception because of the linking mch bone
        if bone.btc.org == 'MCH' and bone.btc.setup == 'TEMPIK' and parent:
            edit_bone.parent = obj.data.edit_bones[parent.name]
            continue
        if obj.pose.bones[bone.name].btc.child:
            continue
        ctrl = add_ctrl_bone(obj, edit_bone, None)
        bones_ctrl.update({bone : ctrl.name})

    bpy.ops.object.mode_set(mode = 'POSE')
    if not bones_ctrl:
        for obj in restore_selection:
            obj.select_set(True)
        return
    
    #constraining the duplicate ctrl to the original ctrl to copy animation in worldspace
    for bone, ctrlname in bones_ctrl.items():
        ctrl = obj.pose.bones[ctrlname]
        constraint_add(ctrl, bone)
        #Adding all the ids for the smartbake to work
        ctrl.btc.org_id = bone.btc.org_id
        ctrl.btc.setup_id = bone.btc.setup_id
        ctrl.rotation_mode = bone.rotation_mode
        bones_ctrl.update({bone : ctrl})
                    
    bones, ctrls = zip(*bones_ctrl.items())
    # print('bones ', [bone.name for bone in bones])
    #Bake the new temporary ctrls of the connection ctrl
    
    smartbake_to_ctrls(context, self, bones, ctrls, obj)
    constraints_clear(ctrls)
    
    #setup the new parent for the original connection bone
    bpy.ops.object.mode_set(mode = 'EDIT')
    if parent:
        parent_editbone = obj.data.edit_bones[parent.name]        

    if root_name:
        #assign root to the base bone
        if root_name in obj.data.edit_bones:
            root_bone = obj.data.edit_bones[root_name]

        #remove parent from base bone
        if base_parent_name:
            if base_parent_name in obj.data.edit_bones:
                edit_bone = obj.data.edit_bones[base_parent_name]
                edit_bone.parent = root_bone

    for bone in bones:
        edit_bone = obj.data.edit_bones[bone.name]
        # print('bone ', bone.name)
        if parent:
            #if the root parent is being removed
            if ids and parent.btc.setup_id in ids:
                edit_bone.parent = None
                continue
            if edit_bone == parent_editbone:
                continue
            # print('assign parent ', parent_editbone.name)
            edit_bone.parent = parent_editbone
        else:
            edit_bone.parent = None

    bpy.ops.object.mode_set(mode = 'POSE')
    #constrain back to the temporary temporary ctrls
    for bone, ctrl in bones_ctrl.items():
        constraint_add(bone, ctrl)
        #Adding all the ids for the smartbake to work

    smartbake_to_ctrls(context, self, ctrls, bones, obj)
    #remove only the constraints with the duplicated ctrls included inside
    for bone, ctrl in zip(bones, ctrls):
        for con in bone.constraints:
            if ctrl.id_data == con.target and ctrl.name == con.subtarget:
                bone.constraints.remove(con)
            
    # constraints_clear(ctrls)
    
    remove_tempctrls_channels(obj, ctrls)
    
    #removing the temporary ctrls
    bpy.ops.object.mode_set(mode = 'EDIT')
    for ctrl in ctrls:
        edit_ctrl = obj.data.edit_bones[ctrl.name]
        obj.data.edit_bones.remove(edit_ctrl)
        
    if obj.animtoolbox.controlled:
        obj.animtoolbox.controlled.select_set(True)

    bpy.ops.object.mode_set(mode = 'POSE')
    
    #restoring unselected objects
    for obj in restore_selection:
        obj.select_set(True)
    
    return

def remove_tempctrls_channels(obj, ctrls):

    #remove extra channels from the temporary ctrls before removing them
    if not obj.animation_data:
        return
    if not obj.animation_data.action:
        return
    
    action = obj.animation_data.action
    ctrl_paths = [ctrl.path_from_id() for ctrl in ctrls]
    fcurves = animdata.fcurves_of(obj, action)
    for fcu in fcurves:
        path = fcu.data_path.split('"].')[0] + ('"]')
        if path in ctrl_paths:
            fcurves.remove(fcu)

def get_rebake_bones(rig, ids):
    #get all the bones with connection (Ctrls and their children)
    rebake_bones = []
    root_bone = None
    
    # for rig in controllers:
    for ctrlbone in rig.pose.bones:
        if ctrlbone.btc.setup == 'ROOT':
            root_bone = ctrlbone
        if ctrlbone.btc.setup_id in ids:
            continue
        if not ctrlbone.btc.setup_id:
            continue
        if not ctrlbone.parent:
            continue
        if ctrlbone.parent.btc.setup_id in ids:
            rebake_bones.append(ctrlbone)
            
            # get child bones with the same org_id
            for child in ctrlbone.children:
                if child.btc.org_id == ctrlbone.btc.org_id and child.btc.child:
                    rebake_bones.append(child)

    return rebake_bones, root_bone

def rebake_connection_to_org(self, context, ids, rebake_bones, root_bone):
    #checking for bones that need to be baked in case they are connected to a removed chain
    
    #get the bone that is directly connected
    # get_rebake_bones(controllers, ids)
    if not rebake_bones:
        return
    self.smartbake = context.scene.btc.smartbake
    #Relink rebaked bones to the world or root
    for ctrlbone in rebake_bones:
        if not ctrlbone.parent:
            continue
        if ctrlbone.parent.btc.setup_id == ctrlbone.btc.setup_id:
            continue
        rig = ctrlbone.id_data
        if context.mode != 'EDIT':
            bpy.ops.object.mode_set(mode = 'EDIT')
            if root_bone:
                root_editbone = rig.data.edit_bones[root_bone.name]
        
        ctrl_editbone = rig.data.edit_bones[ctrlbone.name]
        if root_bone:
            ctrl_editbone.parent = root_editbone if root_bone.btc.setup_id not in ids else None
        

    if context.mode != 'POSE':
        bpy.ops.object.mode_set(mode = 'POSE')
        
    #relations between bones that are contrained to bones
    con_bones_to_ctrls = {}
    #Relations between ctrls that are baked from a certain bone
    bake_bones_to_ctrl = {}
    #Find the relative bones and constrain the ctrls back to the original armature bones

    for ctrlbone in rebake_bones:
        org_id = ctrlbone.btc.org_id
        setup_id = ctrlbone.btc.setup_id
        rig = ctrlbone.id_data
        org_obj = rig.animtoolbox.controlled
        found_org_bone = False
        #find the original bone from the original armature
        for org_bone in org_obj.pose.bones:
            if org_bone.btc.org_id == org_id and org_bone.btc.setup_id == setup_id:
                found_org_bone = True
                break
        if not found_org_bone:
            continue
        
        #remove constraints from the original bone
        for con in org_bone.constraints:
            if con.subtarget == ctrlbone.name and con.target == rig:
                org_bone.constraints.remove(con)
                con_bones_to_ctrls.update({org_bone : ctrlbone})
        
        #constrain the control back to the bone
        if ctrlbone.btc.setup == 'TEMPIK':
            if ctrlbone.btc.org == 'MCH':
                con = constraint_add(ctrlbone, org_bone)
        
        #for flipped fk constrain the org bones to the original armature bones
        elif ctrlbone.btc.setup == 'TEMPFK_FLIP':
            if ctrlbone.btc.org == 'ORG':
                con = constraint_add(ctrlbone, org_bone)
        else:             
            if not ctrlbone.btc.child:
                con = constraint_add(ctrlbone, org_bone)
                bake_bones_to_ctrl.update({org_bone : ctrlbone})
    
    if not con_bones_to_ctrls:
        return
    smartbake_to_ctrls(context, self, bake_bones_to_ctrl.keys(), bake_bones_to_ctrl.values())
    
    # remove constraint from the ctrls and constraint the original bones back
    for ctrlbone in bake_bones_to_ctrl.values():
        for con in ctrlbone.constraints:
            ctrlbone.constraints.remove(con)
    for org_bone, ctrlbone in con_bones_to_ctrls.items():
        con = constraint_add(org_bone, ctrlbone)

def controllers_remove_child(ctrl, controllers):
    #If both child and parent are inside then keep only the parent
    if not ctrl.parent:
        return controllers
    if ctrl.parent.animtoolbox.root:
        return controllers
    if ctrl.parent in controllers:
        controllers.remove(ctrl)
    
    return controllers

class Cleanup(bpy.types.Operator):
    """Select all the bones that are constrained to the empty"""
    bl_idname = "anim.remove_bones_constraints"
    bl_label = "Remove_Constrains_from_Bones"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        
        ids = get_bone_ids(context)
        controllers, controlled_objs = get_controllers_controlled(context)

        if not ids and scene.btc.target == 'SELECTED':
            return {'CANCELLED'}
        
        if not scene.btc.clean_constraints:
            return {'FINISHED'}

        #in case the controllers are empties add their ids and if the root is selected
        for ctrl in list(controllers):
            if not ctrl.animtoolbox.setup_id:
                continue
            ids.add(ctrl.animtoolbox.setup_id)
            controllers_remove_child(ctrl, controllers)

        remove_constraints(context, ids, controllers, controlled_objs)
        
        if not scene.btc.clean_ctrls:
            return {'FINISHED'}
        remove_tempctrls(context, self, controllers, controlled_objs, ids)

        return {'FINISHED'}
