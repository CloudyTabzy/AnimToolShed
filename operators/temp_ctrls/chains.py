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

"""Link and unlink Temp FK chains."""

import bpy
from .registry import clean_empty_ctrl_items
from .rig import (
    exclude_collections, find_temp_ctrl_collection, get_hierarchies, include_collections,
)
from .removal import rebake_connection_ctrls

def poll_chains(cls, context):
    '''The poll of linking and unlinking: the chains are selected in Pose Mode'''
    if context.selected_objects and context.object is not None and context.object.mode == 'POSE':
        return True
    cls.poll_message_set("Select the Temp Ctrls chains in Pose Mode")
    return False

class UnlinkChains(bpy.types.Operator):
    """Unparent Temp Ctrl chains while keeping the original animation"""
    bl_idname = "anim.unlink_temp_chains"
    bl_label = "Unlink Temp Chains"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return poll_chains(cls, context)

    def execute(self, context):
        clean_empty_ctrl_items(context.scene)
        controllers  = {item.controller for item in context.scene.btc.ctrl_items if item.controller}
        controlled_objs = {item.controlled for item in context.scene.btc.ctrl_items if item.controlled}
        if not controllers:
            return {'CANCELLED'} 
        self.smartbake = True
        
        #get all the setup ids from the selected bones
        setup_ids_types = {(bone.btc.setup_id, bone.btc.setup) for bone in context.selected_pose_bones}
        
        #create a dictionary with the setup ids and a list of the bone for each chain
        id_chains = dict()
        for obj in controllers:
            if obj is None:
                continue
            controlled_selected = obj.animtoolbox.controlled.select_get()
            for bone in obj.pose.bones:
                if bone.id_data not in controllers:
                    continue
                setup_id_type = (bone.btc.setup_id, bone.btc.setup)
                if setup_id_type not in setup_ids_types:
                    continue
                if bone.btc.org == 'MCH' and bone.btc.setup != 'TEMPIK':
                    continue
                if bone.btc.org == 'ORG':
                    continue

                if setup_id_type not in id_chains:
                    id_chains.update({setup_id_type : [bone]})
                else:
                    id_chains[setup_id_type].append(bone)
            
        if not len(id_chains):
            return {'CANCELLED'}
        
        temp_col = find_temp_ctrl_collection(context.scene, controllers)
        hidden_objs = {obj for obj in context.view_layer.objects if obj and obj.hide_get()}
        included_collections = exclude_collections(temp_col, context, controlled_objs)

        #get the bones that need to be parented
        bones_to_link = []
        for bones in id_chains.values():
            
            hierarchies = get_hierarchies(bones)
            hierarchy = [bone for hierarchy in hierarchies for bone in hierarchy]
            
            if hierarchy[-1].parent is None:
                continue
            if not hierarchy[-1].parent.btc.setup_id:
                continue
            bones_to_link.append(hierarchy[-1])

        rebake_connection_ctrls(self, context, obj, bones_to_link, None)
        
        if obj.animtoolbox.controlled:
            obj.animtoolbox.controlled.select_set(controlled_selected)
        
        include_collections(included_collections, hidden_objs, temp_col, controlled_objs)

        return {'FINISHED'}

class LinkTempChains(bpy.types.Operator):
    """Connect different chains of temp ctrls connected with each other while keeping the original animation"""
    bl_idname = "anim.link_temp_chains"
    bl_label = "Link Temp Chains"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return poll_chains(cls, context)
    
    def execute(self, context):
        clean_empty_ctrl_items(context.scene)
        controllers  = {item.controller for item in context.scene.btc.ctrl_items if item.controller}
        controlled_objs = {item.controlled for item in context.scene.btc.ctrl_items if item.controlled}
        if not controllers:
            return {'CANCELLED'}
        
        #If bones that are not part of temp ctrls being linked then cancel the operation
        objs = {bone.id_data for bone in context.selected_pose_bones}
        if not objs.issubset(controllers):
            self.report({'INFO'},'Link Temp Chains works only with Temp Ctrls')
            return {'CANCELLED'}

        self.smartbake = True
        
        temp_col = find_temp_ctrl_collection(context.scene, controllers)
        hidden_objs = {obj for obj in context.view_layer.objects if obj and obj.hide_get()}
        included_collections = exclude_collections(temp_col, context, controlled_objs)
         
        # get all the setup ids and setup type from the selected bones
        # Using both setup id and setup type in case of linking Pole Ctrl and Temp IK ctrl separatly
        setup_ids_types = {(bone.btc.setup_id, bone.btc.setup) for bone in context.selected_pose_bones}
        
        root_bone_name = None

        #create a dictionary with the setup ids and a list of the bone for each chain
        id_chains = dict()
        for obj in controllers:
            if obj is None:
                continue
            controlled_selected = obj.animtoolbox.controlled.select_get()
            for bone in obj.pose.bones:
                if bone.id_data not in controllers:
                    continue
                setup_id_type = (bone.btc.setup_id, bone.btc.setup)
                if setup_id_type not in setup_ids_types:
                    continue
                if bone.btc.org == 'MCH' and bone.btc.setup != 'TEMPIK':
                    continue
                if bone.btc.org == 'ORG':
                    continue
                if bone.btc.setup == 'ROOT':
                    root_bone_name = bone.name

                if setup_id_type not in id_chains:
                    id_chains.update({setup_id_type : [bone]})
                else:
                    id_chains[setup_id_type].append(bone)
            
            if len(id_chains) < 2:
                include_collections(included_collections, hidden_objs, temp_col, controlled_objs)
                return {'CANCELLED'}
            
            #Get the parent of the active chain
            active_bone = obj.data.bones.active.name
            parent_posebone = obj.pose.bones[active_bone]
            parent_chain_id = (parent_posebone.btc.setup_id, parent_posebone.btc.setup)
            parent_chain = id_chains[parent_chain_id]
            hierarchies = get_hierarchies(parent_chain)
                        
            if parent_posebone.btc.setup == 'TEMPIK' and context.scene.btc.link_to == 'BASE':
                #get hierarchy only from Mechanical bones in case of TempIK
                hierarchy = [bone for hierarchy in hierarchies for bone in hierarchy if bone.btc.org =='MCH']
            else:
                #normally get the hierarchy only from the ctrl bones
                hierarchy = [bone for hierarchy in hierarchies for bone in hierarchy if bone.btc.org =='CTRL']
                
            #parent chains to the head or the tip of 
            parent_bone = hierarchy[0] if context.scene.btc.link_to == 'TIP' else hierarchy[-1]
            if parent_bone.name not in obj.pose.bones:
                continue
                            
            #get the bones that need to be parented
            bones_to_link = []
            base_parent_name = None

            for setup_id_type, bones in id_chains.items():
                
                setup_id, setup = setup_id_type
                hierarchies = get_hierarchies(bones)
                hierarchy = [bone for hierarchy in hierarchies for bone in hierarchy]
                if setup_id == parent_chain_id:
                    if not hierarchy[-1].parent:
                        continue
                    #
                    if hierarchy[-1].parent.btc.setup_id not in id_chains:
                        continue
                    base_parent_name = hierarchy[-1].name

                #Get the base bone of the hierarchy, unless it's ik setup than get the IK Ctrl
                if hierarchy[-1].btc.setup == 'TEMPIK':
                    bone_to_link = hierarchy[-1] if hierarchy[-1].btc.org == 'CTRL' else hierarchy[0]
                    # Connect only direct ik ctrl and not the child
                    if bone_to_link.btc.child:
                        bone_to_link = bone_to_link.parent
                else:
                    bone_to_link = hierarchy[-1]

                bones_to_link.append(bone_to_link)

            rebake_connection_ctrls(self, context, obj, bones_to_link, parent_bone, root_bone_name, base_parent_name)
            
            if obj.animtoolbox.controlled:
                obj.animtoolbox.controlled.select_set(controlled_selected)

        include_collections(included_collections, hidden_objs, temp_col, controlled_objs)

        return {'FINISHED'}
