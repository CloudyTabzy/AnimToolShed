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

"""Which controller controls what: the list of controllers on the scene and the ids that tie a setup together."""

import bpy
import random
from ...core import library
from .state import session

def register_ctrl(controller, controlled):
    
    ctrl_items = bpy.context.scene.btc.ctrl_items
    #check if it's already registered
    controllers = [item.controller for item in ctrl_items]
    if controller in controllers:
        return
    #register the controller in the scene
    ctrl_item = ctrl_items.add()
    ctrl_item.controller = controller
    ctrl_item.controlled = controlled

def repair_override_setups(scene):
    '''Give back what a setup stored on a library override when the file lost it: saved while the add-on was
    switched off, Blender keeps the add-on's groups on an override only as something it cannot read back. What stays
    is local to the file: the scene's list of controllers and the constraints the setup put on the bones, which
    target a controller whose bones (or which empty) hold the setup id. A bone with no setup id that follows a
    registered controller takes the id from there, and the rig its controller'''
    for item in scene.btc.ctrl_items:
        controller, controlled = item.controller, item.controlled
        if controller is None or controlled is None or controlled.type != 'ARMATURE' or controlled.override_library is None:
            continue
        if not library.can_change(controlled):
            continue
        if controller.type == 'ARMATURE' and controlled.animtoolbox.controller is None:
            controlled.animtoolbox.controller = controller
        for bone in controlled.pose.bones:
            if bone.btc.setup_id:
                continue
            for constraint in bone.constraints:
                target = getattr(constraint, 'target', None)
                if target is None:
                    continue
                if controller.type == 'ARMATURE' and target == controller:
                    source = controller.pose.bones.get(constraint.subtarget)
                    if source is None or not source.btc.setup_id:
                        continue
                    bone.btc.setup_id = source.btc.setup_id
                    bone.btc.setup = source.btc.setup
                    break
                #an empty controller, or the child empty that follows it
                if controller.type == 'EMPTY' and target in (controller, *controller.children) and target.animtoolbox.setup_id:
                    bone.btc.setup_id = target.animtoolbox.setup_id
                    bone.btc.setup = 'TRACK_TO_EMPTY' if constraint.type == 'DAMPED_TRACK' else 'EMPTY'
                    break

def find_empty_ctrl(context, posebone):
    #Get all the empty ctrls
    empty_ctrls = [ctrl.controller for ctrl in context.scene.btc.ctrl_items if ctrl.controller.type == 'EMPTY']
    for empty in empty_ctrls:
        if posebone.btc.setup_id == empty.animtoolbox.setup_id:
            return empty

def add_bone_setup_id(bone, child = False, setup = 'NONE', org ='CTRL', setup_id = 0, org_id = 0):
    #add the properties to the bone
    bone.btc.setup_id = setup_id
    bone.btc.org_id = org_id
    bone.btc.setup = setup
    bone.btc.org = org
    bone.btc.child = child

def add_id(rig, setup = 'NONE', setup_id = None):
    '''check if the id already exists, add a unique setup_id or org_id and return it'''

    id_nr = random.randint(10**8, (10**9)-1)

    #Get all the existing ids either from all the ctrl setup_ids or all the org_ids
    if setup_id is None:
        # Getting the ids for the setup ids
        ids = rig.animtoolbox.ctrl_setups
    else:
        # Getting all the ids for the org ids to make sure the org id is unique through all setups
        ids = [org_id.name for setup in rig.animtoolbox.ctrl_setups for org_id in setup.org_ids]

    # Get the id number as long as it doesnt exist already
    while str(id_nr) in ids:
        id_nr = random.randint(10**8, (10**9)-1)

    # Registering the ids
    if setup != 'NONE' and setup_id is None:
        # In case new setup id was added then give it the description of the setup
        new_id = ids.add()
        new_id.setup = setup
    elif setup_id and str(setup_id) in rig.animtoolbox.ctrl_setups:
        # New org id added into the new setup (id)
        new_id = rig.animtoolbox.ctrl_setups[str(setup_id)].org_ids.add()
    
    new_id.name = str(id_nr)
    
    return id_nr

def get_relative_selected_objects(context):
    #get the selected object from the bones or empties
    selected_objects = set()
    if context.selected_pose_bones:
        selected_objects = {bone.id_data for bone in context.selected_pose_bones}
    if context.selected_objects:
        #get selected objects with empties
        selected_objects = selected_objects.union({obj for obj in context.selected_objects if obj.animtoolbox.setup_id})
        for obj in selected_objects.copy():
            if obj.animtoolbox.controller:
                selected_objects.add(obj.animtoolbox.controller)
            elif obj.animtoolbox.controlled:
                selected_objects.add(obj.animtoolbox.controlled)
        
    for item in context.scene.btc.ctrl_items:
        if item.controlled in selected_objects:
            selected_objects.add(item.controller)
        if item.controller in selected_objects:
            selected_objects.add(item.controlled)
    
    return selected_objects

def add_empty_controller(obj, controllers):
    '''add the related empty controllers such as a parent or a child controller'''
    if obj.type != 'EMPTY':
        return controllers.add(obj)
    if obj.animtoolbox.child:
        if obj.animtoolbox.setup_id == obj.parent.animtoolbox.setup_id:
            return controllers.add(obj.parent)
    elif obj.children:
        for child in obj.children:
            if not child.animtoolbox.child:
                continue
            if child.animtoolbox.setup_id == obj.animtoolbox.setup_id:
                return controllers.add(child)
            
    return controllers.add(obj)

def get_controllers_controlled(context):
    #get all the selected control and controlled rigs
    #if it's during invoke and using setup ids then use it always as selected
    select_filter = 'SELECTED' if session.setup_ids is not None else context.scene.btc.target
    
    controllers = set()
    controlled_objs = set()
    scene = context.scene
    if select_filter in ['RELATIVE', 'SELECTED']:
        
        clean_empty_ctrl_items(context.scene)
        selected_objects = get_relative_selected_objects(context) if select_filter =='RELATIVE' else context.selected_objects
        for obj in selected_objects:
            if obj is None:
                continue
            if obj.animtoolbox.controller:
                #skip the root empty controller
                if obj.animtoolbox.controller.animtoolbox.root:
                    continue
                #if it has a controller then it's controlled object
                controlled_objs.add(obj)
                controllers.add(obj.animtoolbox.controller)
                add_empty_controller(obj.animtoolbox.controller, controllers)
            elif obj.animtoolbox.controlled:
                #skip the root empty controller
                if obj.animtoolbox.root:
                    continue
                controlled_objs.add(obj.animtoolbox.controlled)
                controllers.add(obj)
                #check if it's a child empty selected, then add also it's parent
                add_empty_controller(obj, controllers)
             
        if not context.selected_pose_bones:
            return controllers, controlled_objs
       
        #in case it is using EMPTIES and the bones are selected. then check for related controls using setup ids
        for bone in context.selected_pose_bones:
            if bone.btc.setup not in {'EMPTY', 'TRACK_TO_EMPTY'} or not bone.btc.setup_id:
                continue
            id = bone.btc.setup_id
            for ctrl_item in scene.btc.ctrl_items:
                if not ctrl_item.controller:
                    continue
                if ctrl_item.controlled not in selected_objects:
                    continue
                if id == ctrl_item.controller.animtoolbox.setup_id:
                    add_empty_controller(ctrl_item.controller, controllers)
                    controlled_objs.add(ctrl_item.controlled)
    else:
        #collect all the controlled objects
        controlled_objs = {item.controlled for item in scene.btc.ctrl_items if item.controlled}
        controllers = {item.controller for item in scene.btc.ctrl_items if item.controller}
    
    #In case controlled objs are not found and there are still bones with ids
    #The add the object of this bones to reset them
    if not controlled_objs and context.selected_pose_bones:
        for bone in context.selected_pose_bones:
            if bone.btc.setup_id or bone.btc.org_id:
                controlled_objs.add(bone.id_data)

    return controllers, controlled_objs

def clean_empty_ctrl_items(scene):
    '''If there are ctrl items that are missing controller or controlled then remove them'''
    i=0
    while i < len(scene.btc.ctrl_items):
        ctrl_item = scene.btc.ctrl_items[i]
        if not ctrl_item.controller or not ctrl_item.controlled:
            scene.btc.ctrl_items.remove(i)
        else:
            i += 1


def remove_id(rig, id):
    '''remove the ids from the ctrl setups'''
    #find the index 
    index = rig.animtoolbox.ctrl_setups.find(str(id))
    if index is None:
        return
    rig.animtoolbox.ctrl_setups.remove(index)

def get_bone_ids(context, id = 'setup_id'):
    
    select_filter = 'SELECTED' if session.setup_ids is not None else context.scene.btc.target
    
    scene = context.scene
    ids = set()
    
    if select_filter == 'ALL':
        #get ids from All the controller rigs and bones
        for obj in scene.objects:
            if not obj.animtoolbox.controlled and obj not in context.selected_objects:
                #still checking selected objects in case animtoolbox.controlled is empty
                continue
            if obj.type == 'ARMATURE':
                for bone in obj.pose.bones:
                    if getattr(bone.btc, id):
                        ids.add(getattr(bone.btc, id))
            elif obj.type == 'EMPTY' and id == 'setup_id':
                if getattr(obj.animtoolbox, id):
                    ids.add(getattr(obj.animtoolbox, id))
            
        return ids
    
    if not context.selected_objects:
        return ids
    
    selected_objects = get_relative_selected_objects(context)
    if select_filter == 'RELATIVE':
        clean_empty_ctrl_items(context.scene)
        #get all controlled or controller objects
        clean_empty_ctrl_items(context.scene)
        objs = [obj for item in scene.btc.ctrl_items for obj in (item.controlled, item.controller)]
        #get all bones from the object that are selected and are ctrl or controlled
        ids = set()
        for obj in objs:
            if obj not in selected_objects:
                continue
            if obj is None:
                continue
            if obj.type =='ARMATURE':
                for bone in obj.pose.bones:
                    if getattr(bone.btc, id):
                        ids.add(getattr(bone.btc, id))
            elif getattr(obj.animtoolbox, id):
                ids.add(getattr(obj.animtoolbox, id))
                
        return ids
        
    if select_filter == 'SELECTED':
        
        if context.selected_pose_bones: #context.object.type == 'ARMATURE' and 
            ids = {getattr(bone.btc, id) for bone in context.selected_pose_bones if getattr(bone.btc, id)}
        else:
            ids = {getattr(obj.animtoolbox, 'setup_id') for obj in selected_objects if obj and getattr(obj.animtoolbox, 'setup_id')}
    return ids

def remove_empty_item(context, empty):
    '''remove empty from objects and from ctrl items'''
    btc = context.scene.btc
    
    empty_index = next((i for i, item in enumerate(btc.ctrl_items) if empty == item.controller), None)
    if empty_index != None:
        btc.ctrl_items.remove(empty_index)
    bpy.data.objects.remove(empty)

def remove_org_bone_id(bones, setup_ids):
    '''removing the ids from the original bones'''
    for bone in bones:
        if bone.btc.setup_id not in setup_ids:
            continue
        remove_id(bone.id_data, bone.btc.setup_id)
        bone.btc.setup_id = 0
        bone.btc.org_id = 0
        bone.btc.setup = bone.btc.org = 'NONE'
