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

"""The controller rig: its objects, bones and collections."""

import bpy
from ...addon import ADDON_PACKAGE
from mathutils import Matrix
import mathutils
from .state import session
from .registry import add_id, register_ctrl

def create_scene_collection(obj):
    #create a collection
    if 'Ctrl_Helpers' not in bpy.data.collections:
        collection = bpy.data.collections.new('Ctrl_Helpers')
        bpy.context.scene.collection.children.link(collection)
    else:
        collection = bpy.data.collections['Ctrl_Helpers']
    if obj not in collection.objects.values():
        collection.objects.link(obj)
        
    return collection

def add_empty(context, source=None, nameextension = 'Ctrl_'):
    
    scene = context.scene
    btc = scene.btc
    
    if source:
        empty = bpy.data.objects.new(nameextension + source.name, None)
    else:
        #If it's not assigned from bone or object then create a root at cursor
        empty = bpy.data.objects.new('Root', None)
        source = scene.cursor
    
    empty.empty_display_size = btc.shape_size * 0.5
    if hasattr(source, 'length'):
        empty.empty_display_size *= source.length
    empty.empty_display_type = btc.shape_type
    #bpy.context.btc.ctrl_items.controller = empty
    
    #for a bone or cursor assign matrix, for empty matrix world
    if hasattr(source, 'matrix'):
            empty.matrix_world = source.matrix.to_4x4()
    elif hasattr(source, 'matrix_world'):
        empty.matrix_world = source.matrix_world.to_4x4()
    
    temp_col = create_scene_collection(empty)

    return empty

def add_control_empties(self, context, bones):
    #Add an empty to the scene
    empties = []
    root_empty = None
    setup = 'EMPTY' if self.ws_type == 'COPY' else 'TRACK_TO_EMPTY'
    setup_ids = set()
    
    for bone in bones:
        empty = add_empty(context, bone)

        #add setup id
        setup_id = add_id(empty, setup)
        setup_ids.add(setup_id)
        empty.animtoolbox.setup_id = setup_id
        # bone.btc.setup = setup
        
        #define controller and controlled
        empty.animtoolbox.controlled = bone.id_data
        register_ctrl(empty, bone.id_data)
        
        if root_empty:
            empty.parent = root_empty
            
        empties.append(empty)
        
    return empties, root_empty, setup_ids

def ctrls_orientation(self, ctrls, child_names):
    if not self.orientation:
        return

    for i, ctrl in enumerate(ctrls):
        ctrl_edit = session.rig.data.edit_bones[ctrl.name]
        loc, rot, scale = ctrl_edit.matrix.decompose()
        new_rot = mathutils.Euler((0, 0, 0), 'XYZ').to_matrix()
        ctrl_edit.matrix = Matrix.LocRotScale(loc, new_rot, scale)
        
        if not self.child:
            continue
        child_edit = session.rig.data.edit_bones[child_names[i]]
        loc, rot, scale = child_edit.matrix.decompose()
        child_edit.matrix = Matrix.LocRotScale(loc, new_rot, scale)

def get_bone_matrix(bone):
    '''check for type of matrix, bone or object'''
    if hasattr(bone, 'matrix_local'):
        matrix = bone.matrix_local
    #Relevant for edit bones
    elif hasattr(bone, 'matrix'):
        matrix = bone.matrix
    #Relevant for object empties
    elif hasattr(bone, 'matrix_world'):
        matrix = bone.matrix_world

    # if type(bone.id_data) == bpy.types.Object:
    #     matrix = bone.id_data.matrix_world @ matrix
        
    return matrix

def add_ctrl_bone(rig, bone, parent_bone, nameextension = 'Ctrl_', length_factor = 1, orient_world = False):
    '''Add a new ctrl based on an existing bone or the cursor matrix'''
    ctrl_name = nameextension + bone.name if bone else nameextension + 'Empty'
    ctrl_bone = rig.data.edit_bones.new(ctrl_name)
    ctrl_bone.parent = parent_bone
    
    if bone is None:
        # ctrl_bone.matrix = Matrix()
        matrix = bpy.context.scene.cursor.matrix
        length = 1
    else:
        #get the source bone
        bone_rig = bone.id_data
        #check that the bone id data is object and not armature
        if type(bone_rig) == bpy.types.Object:
            bone_rig = bone_rig.data
        if bone.name in bone_rig.edit_bones:
            bone = bone_rig.edit_bones[bone.name]
        #in case the bone still doesn't exist in the edit bones then get it from data.bones,
        # usually when the object is linked
        elif bone.name in bone_rig.bones:
            bone = bone_rig.bones[bone.name]
    
        matrix = get_bone_matrix(bone)
        length = bone.length
    
    loc, rot, scale = matrix.decompose()
    # Create a rotation matrix to srotate 90 degrees around the X-axis (bone pointing upwards)
    if orient_world:
        # rot = mathutils.Euler((90 * (3.14159 / 180), 0, 0), 'XYZ').to_matrix()
        rot = mathutils.Euler((0, 0, 0), 'XYZ').to_matrix()

    matrix = Matrix.LocRotScale(loc, rot, scale)
    
    ctrl_bone.length = length * length_factor
    ctrl_bone.matrix = matrix

    return ctrl_bone

def add_ctrl_rig(bones):
    '''Adding the control rig bones'''
    if bones:
        org_obj = bones[0].id_data
    else:
        org_obj = bpy.context.object

    #In case the current object is already the control object, then assign it as the rig and quit
    if org_obj.animtoolbox.controlled:
        rig = org_obj
        col = create_scene_collection(rig)
        return rig, col
    
    rigname = 'Controller_' + org_obj.name

    #check if the rig object exists, if not add a new one
    if rigname not in bpy.data.objects:
        armature = bpy.data.armatures.new('Controller_' + org_obj.data.name)
        rig = bpy.data.objects.new(rigname, object_data = armature)
    else:
        rig = bpy.data.objects[rigname]
        
    col = create_scene_collection(rig)
    #stamp the rig with the addon module stamp
    #rig['bate'] = True
    rig.animtoolbox.controlled = org_obj
    org_obj.animtoolbox.controller = rig
    bpy.context.view_layer.objects.active = rig
    rig.show_in_front =  bpy.context.preferences.addons[ADDON_PACKAGE].preferences.in_front
    #register the controller and what is being controlled in the scene btc properties
    register_ctrl(rig, org_obj)
    
    return rig, col

def move_root_editbone(root_bone):
    scene = bpy.context.scene
    btc = scene.btc
     
    #if There's no object applied as a reference for the root then use the cursor
    if not btc.root_object:
        root_bone.matrix = Matrix.Identity(4)
        root_bone.matrix.translation = scene.cursor.matrix.translation
        root_bone.length = 1
        return
        
    #get the matrix from the original bone that is used as a root
    if btc.root_object.type == 'ARMATURE' and btc.root_bone in btc.root_object.data.bones:
        root_bone.head = btc.root_object.data.bones[btc.root_bone].head
        root_bone.tail = btc.root_object.data.bones[btc.root_bone].tail
        root_bone.matrix = btc.root_object.data.bones[btc.root_bone].matrix_local
        root_bone.length = btc.root_object.data.bones[btc.root_bone].length
        
    elif btc.root_object:
        root_bone.length = 1
        root_bone.matrix = btc.root_object.matrix_world

def add_root_bone(rig):
    scene = bpy.context.scene
    btc = scene.btc
    if not btc.root:
        return None
    
    #return only the root bone, otherwise it will return empty
    root_bone = None
    root_org_bone = None
    found_root = False
     
    #check if the root bone is already in the rig, and if yes then return
    for posebone in rig.pose.bones:
        if posebone.btc.setup != 'ROOT':
            continue

        #if nothing is used as a ref for the root then use the existing root
        if not btc.root_object:
            found_root = True
            root_bone = rig.data.edit_bones[posebone.name]
            break

        if btc.root_bone == '':
            #if the current root is in the same matrix of the ref object then use it
            if btc.root_object.matrix_world != posebone.matrix:
                continue
        else:
            org_id = posebone.btc.org_id
            if org_id != btc.root_object.pose.bones[btc.root_bone].btc.org_id:
                continue
            
        found_root = True
        root_bone = rig.data.edit_bones[posebone.name]
        root_org_bone = posebone

    #add a new root bone
    if not root_bone:
        root_bone = rig.data.edit_bones.new(btc.root_bone)
        root_bone.name = 'Temp_Root'
        root_bone.select = True
    
    if not found_root:
        move_root_editbone(root_bone)
    
    if not btc.root_bone:
        root_bone.select = False    
    add_bone_to_collection(rig, root_bone, col_name = 'Root', visible = True)
    
    
    return root_bone

def add_control_bones(self, bones, rig, root_ctrl, child = False, orient_world = False, prefix = 'Ctrl_'):
    
    '''Adding all the control bones, ctrl childs and override transform bones during edit mode'''
    for bone in bones:
        bone.select = False
    #deselect the original rig in case it's linked
    if rig.mode != 'EDIT':
        bpy.ops.object.mode_set(mode = 'EDIT')
    ctrls = []
    child_ctrls = []
    
    #root_bone = add_root_bone(rig)
    for bone in bones:
        ctrl_bone = add_ctrl_bone(rig, bone, root_ctrl, prefix, orient_world = orient_world)
        ctrls.append(ctrl_bone)
        # add_bone_to_collection(rig, ctrl_bone, col_name = 'Org', visible = True)
        
        #add bone in case it's using transform from another bone
        if self.shape_type == 'ORIGINAL' and bone.custom_shape_transform is not None:
            bone_shape_transform = add_ctrl_bone(rig, bone.custom_shape_transform, root_ctrl, '')
            add_bone_to_collection(rig, bone_shape_transform)
        
        #add child controls
        if child:
            child_ctrl = add_ctrl_bone(rig, bone, ctrl_bone, 'Child_' + prefix, 0.5, orient_world = orient_world)
            child_ctrls.append(child_ctrl)
            add_bone_to_collection(rig, child_ctrl, col_name = 'Child Ctrls', visible = True)
            
        ctrl_bone.select = True
        
    return ctrls, child_ctrls

def remove_collection():
    for col in bpy.data.collections:
        if 'Ctrl_Helpers' in col.name and not len(col.objects):
            bpy.data.collections.remove(col)

def find_temp_ctrl_collection(scene, controllers):
    '''Find the Temp Ctrl collection'''
    for ctrl in controllers:
        for temp_col in scene.collection.children:
            if ctrl in temp_col.objects.values():
                return temp_col
    return None

def exclude_collections(temp_col, context, objs):
    '''Excluding all collections during bake except 
    for the control rig and controlled object collection.
    Controlled object is moved temporarly to temp ctrl collection during bake'''

    if not temp_col:
        return
    #set of collection that were still turned on
    included_collections = set()
    scene_collections = context.scene.collection.children
    view_collections = context.view_layer.layer_collection.children

    #Add the controlled object to the temp ctrl collection
    for obj in objs:
        if obj not in temp_col.objects.values():
            temp_col.objects.link(obj)

    #iterating parallel to scene and view collection because of different options
    for scene_col, view_col in zip(scene_collections, view_collections):
        #if it's temp ctrl, or temp ctrls are child collection then skip to avoid disable it
        if scene_col == temp_col or temp_col in scene_col.children_recursive:
            view_col.exclude = False
            continue

        elif not view_col.exclude:
            included_collections.add(view_col)
            view_col.exclude = True
    
    return included_collections

def include_collections(included_collections, hidden_objs, temp_col, org_objs):
    '''Resume collections to initial setup after bake'''
    if not temp_col:
        return
    
    for col in included_collections:
        col.exclude = False
    for obj in hidden_objs:
        if not obj.hide_viewport:
            obj.hide_set(True)

    #controlled object was included in the temp ctrl collection and now is being unlinked
    for obj in org_objs:
        if obj in temp_col.objects.values():
            temp_col.objects.unlink(obj)
            
            #In case the object is not available in any collection anymore then link it to the main collection
            bpy.context.view_layer.update()
            if obj not in bpy.context.view_layer.objects.values():
                bpy.context.scene.collection.objects.link(obj)

def add_bone_to_collection(rig, bone, col_name = 'MCH', visible = False):
    '''Add bone to a collection'''
    
    collections = rig.data.collections
    if col_name in collections:
        col = rig.data.collections[col_name]
    else:
        col = rig.data.collections.new(col_name)
    col.assign(bone)
    col.is_visible = visible

def get_children(root, selected_bones):
    '''Get all the childrens within a selection chain'''
    children = []
    for child in root.children_recursive:
        if child not in selected_bones:
            continue
        parents = set(child.parent_recursive[:child.parent_index(root)])
        if not parents.issubset(selected_bones):
            continue
        children.append(child)
    return set(children)

def get_hierarchies(selected_bones):
    '''Get the all the hierarchial chains from all the selected bones'''
    
    # selected_bones = set(bpy.context.selected_pose_bones)
    selected_bones = set(selected_bones)
    root_bones = [bone for bone in selected_bones if bone.parent not in selected_bones]
    hierarchies = []
    for root in root_bones:
        end_chains = []
        #check for separate selections with children recursive
        children = get_children(root, selected_bones)
        #if there is no end chains, in case of just one bone then append the root as a chain
        if not children:
            hierarchies.append([root])
            continue
        
        #find the end chain from all the childrens    
        for child in children:
            grandchildren = get_children(child, selected_bones)
            #check if the children of the children are still part of the hierarchy or the end of the chain
            if len(grandchildren) and grandchildren.issubset(children):
                continue
            end_chains.append(child)
        end_chains = set(end_chains)
       
        #start from the end of the chain and go up until the root
        for end_chain in end_chains:
            chain = [end_chain]
            bone = end_chain
            while bone.parent in selected_bones:
                chain.append(bone.parent)
                bone = bone.parent
            #make sure the last parent bone is the root bone of the chain
            if chain[-1] == root:
                hierarchies.append(chain)
    return hierarchies

def find_pole_vector(base_bone, ik_tip, pole_bone):
    # Get the vector bisecting each FK control (object space)
    PV_normal = ((ik_tip.vector.normalized() + base_bone.vector.normalized() * -1)).normalized()
    offset = bpy.context.scene.btc.pole_offset
    # We push the pole control in the opposite direction of the FK bisecting vector (object space)
    PV_matrix_loc = ik_tip.matrix.to_translation() + (PV_normal * -1) * offset
    PV_matrix = Matrix.LocRotScale(PV_matrix_loc, pole_bone.matrix.to_quaternion(), None)
    return PV_matrix
