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

"""What the setup operators share: the two-step operator, and the root, child and flip options."""

import bpy
from mathutils import Matrix
import math
import mathutils
from ...addon import get_preferences
from .. import anim_tools
from ...core import library
from ...core import quiet
from .state import session, smartbake_fit
from .registry import (
    add_bone_setup_id, add_id, get_controllers_controlled, register_ctrl, remove_empty_item,
    remove_id, remove_org_bone_id,
)
from .constraints import constraint_add
from .rig import (
    add_bone_to_collection, add_ctrl_bone, add_empty, add_root_bone, get_bone_matrix,
    remove_collection,
)
from .shapes import tempctrl_shape_type
from .fcurves import get_bone_fcurves
from .removal import remove_selected, switch_to_original_obj

def keep_on_overrides():
    '''What a setup stores on a library override is only saved when the linked rig has the property groups too.
    The handler before a save sees to that (handlers.keep_override_properties), but Blender writes an autosave
    without running it: a setup sees to it as well, before its undo step, which is what an autosave writes'''
    library.keep_override_groups(bpy.data.objects, ('animtoolbox',), ('btc',))

def other_rigs_bones(context):
    '''The other armatures with selected bones, by name, with the names of those bones'''
    obj = context.object
    rigs = dict()
    for bone in context.selected_pose_bones or []:
        if bone.id_data != obj:
            rigs.setdefault(bone.id_data.name, []).append(bone.name)
    return list(rigs.items())

def poll_pose_bones(cls, context):
    '''The poll of the setups: they work on the bones of a rig that can be changed'''
    obj = context.object
    if not context.selected_objects or obj is None or obj.mode != 'POSE':
        cls.poll_message_set("Needs a rig in Pose Mode, with the bones to control selected")
        return False
    return library.poll(cls, context)

class SetupOperator:
    '''Shared by the operators that create a Temp Ctrls setup.

    prepare() creates the controllers and finish() bakes the animation to them
    and constrains the bones. From the interface the options dialog is shown
    in between, so the options can be seen on the controllers before the bake.
    From a script, or when Blender repeats the operator, both run in one go.'''

    dialog_width = 200
    interactive = False

    def invoke(self, context, event):
        #from the interface a setup starts with the Smart Bake of the preferences; its dialog can still change it
        prefs = get_preferences(context)
        self.smartbake = prefs.setup_smartbake
        self.smartbake_margin = prefs.setup_margin
        self.other_rigs = other_rigs_bones(context)
        result = self.begin(context, interactive = True)
        if result is not None:
            return result
        return context.window_manager.invoke_props_dialog(self, width = self.dialog_width)

    def execute(self, context):
        if not session.active:
            self.other_rigs = other_rigs_bones(context)
            result = self.begin(context, interactive = False)
            if result is not None:
                return result
        try:
            with anim_tools.unreached.collecting(), smartbake_fit.collecting():
                result = self.finish(context)
                session.clear()
                if result == {'FINISHED'}:
                    self.setup_other_rigs(context, getattr(self, 'other_rigs', None) or [])
                    keep_on_overrides()
            smartbake_fit.report(self)
            anim_tools.unreached.report(self, ("its baked pose", "their baked pose"))
            return result
        finally:
            session.clear()

    def setup_other_rigs(self, context, rigs):
        '''Make the same setup, with the same options, on the selected bones of each other armature: one rig at a
        time, each with a controller of its own, as if it was the only one selected. A setup over several rigs at
        once mixed up their bones, and only one of them could be baked back'''
        done = []
        if context.object is not None:
            done.append(context.object.animtoolbox.controlled or context.object)
        for rig_name, bone_names in rigs:
            rig = bpy.data.objects.get(rig_name)
            if rig is None or not library.can_change(rig):
                continue
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode = 'OBJECT')
            for obj in context.selected_objects:
                obj.select_set(False)
            rig.select_set(True)
            context.view_layer.objects.active = rig
            bpy.ops.object.mode_set(mode = 'POSE')
            for bone in rig.pose.bones:
                bone.select = bone.name in bone_names
            try:
                if self.begin(context, interactive = False) is None:
                    if self.finish(context) == {'FINISHED'}:
                        done.append(rig)
            finally:
                session.clear()
        if len(done) < 2:
            return
        #every rig and its controllers selected, the controller rigs in pose mode with their controls selected, as
        #one setup leaves them: one bake back then finds all of them
        done = [rig for rig in done if rig is not None and rig.name in context.view_layer.objects]
        ctrls = [item.controller for item in context.scene.btc.ctrl_items
                 if item.controller is not None and item.controlled in done and item.controller.name in context.view_layer.objects]
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode = 'OBJECT')
        for obj in done + ctrls:
            obj.select_set(True)
        armature_ctrls = [ctrl for ctrl in ctrls if ctrl.type == 'ARMATURE']
        if armature_ctrls:
            context.view_layer.objects.active = armature_ctrls[-1]
            bpy.ops.object.mode_set(mode = 'POSE')
        elif ctrls:
            context.view_layer.objects.active = ctrls[-1]

    def begin(self, context, interactive):
        '''Create the controllers. Returns None when they are ready, otherwise the result the operator ends with'''
        session.clear()
        self.interactive = interactive
        try:
            result = self.prepare(context)
        except Exception:
            session.clear()
            raise
        if result is not None:
            session.clear()
        return result

    def suggest(self, name, value):
        '''Set an option to what suits the selection. Without the dialog, a value given by the caller is kept'''
        if self.interactive or not self.properties.is_property_set(name, ghost = False):
            setattr(self, name, value)

    def keep_twist(self, items):
        '''False, with a warning, when Track controls would twist bones of an armature with a negative scale: the
        twist is a rotation copied from the controller, which turns a mirrored bone half a turn about its axis.
        The controls only aim those bones then, which keeps their pose'''
        mirrored = sorted({item.id_data.name for item in items if item.id_data.matrix_world.determinant() < 0})
        if not mirrored:
            return True
        self.report({'WARNING'}, 'The Track controls do not twist the bones of "%s": it is mirrored by a negative scale' % '", "'.join(mirrored))
        return False

    def selected_bones(self, context):
        '''The selected bones of the active armature. A setup works on one rig: the bones of other armatures get a
        setup of their own afterwards (setup_other_rigs)'''
        obj = context.object
        return [bone for bone in context.selected_pose_bones or [] if bone.id_data == obj]

def target_bone_position(self, context):
    '''get the bone position for track constraint depending on the Axis'''
    if not session.active:
        return

    for ctrl, bone in zip(session.ctrls, session.selected):
        if session.child_names:
            #get the child before changing the ctrl to edit bone
            childname = session.child_names[session.ctrls.index(ctrl)]
        
        if session.rig.mode == 'EDIT':
            #Switch to edit bones using the posebone name
            ctrl =  session.rig.data.edit_bones[ctrl.name]
            org_rig = bone.id_data
            if bone.name in org_rig.data.edit_bones:
                bone = org_rig.data.edit_bones[bone.name]
            else:
                bone = org_rig.data.bones[bone.name]

        matrix = get_bone_matrix(bone)
        if type(bone.id_data) == bpy.types.Object:
            matrix = bone.id_data.matrix_world @ matrix
        ctrl.matrix = matrix

        if self.ws_type == 'CURSOR':
            ctrl.matrix.translation = context.scene.cursor.matrix.translation

        if self.ws_type != 'TRACK':
            continue
        dir = -1 if self.axis[0] == '-' else 1
        axis = self.axis[1]
        axes = {'X' : 0, 'Y' : 1, 'Z' :2}
        value = [0, 0, 0]
        value[axes[axis]] = ctrl.length * self.offset * dir
        local_translation = mathutils.Vector(value)
        if session.rig.mode == 'EDIT':
            world_translation = ctrl.matrix.to_3x3() @ local_translation
            ctrl.tail += world_translation
            ctrl.head += world_translation
        elif session.rig.mode == 'POSE':
            world_translation = ctrl.matrix_basis.to_3x3() @ local_translation
            ctrl.location += world_translation
            
        if not session.child_names:
            continue
        #apply the position to the children
        child = session.rig.data.edit_bones[childname] if session.rig.mode == 'EDIT' else session.rig.pose.bones[childname]
        child.matrix = ctrl.matrix

def remove_child_ctrls(rig, child_names):
    if not child_names:
        return
    for child_name in child_names:
        child = rig.data.edit_bones[child_name]
        rig.data.edit_bones.remove(child)
    return []

def child_prop_edit(self):

    child_ctrls = []
    
    if not self.child:# and child_names:
        #Remove child ctrls
        session.child_names = remove_child_ctrls(session.rig, session.child_names)
        return child_ctrls
    
    #Add child ctrls
    session.child_names = []
    for ctrl_posebone in session.ctrls:
        ctrl = session.rig.data.edit_bones[ctrl_posebone.name]
        child_ctrl = add_ctrl_bone(session.rig, ctrl, ctrl, 'Child_', 0.5, orient_world = self.orientation)
        child_ctrl.matrix = ctrl.matrix
        child_ctrls.append(child_ctrl)
        add_bone_to_collection(session.rig, child_ctrl, col_name = 'Child Ctrls', visible = True)
        session.child_names.append(child_ctrl.name)
        
    return child_ctrls

def child_prop_pose(context):
    #If there are new child bones then assign them the setup id and the shapes
    
    if not session.child_names:
        return
    for child_name, ctrl in zip(session.child_names, session.ctrls):
        child = session.rig.pose.bones[child_name]
        add_bone_setup_id(child, True, ctrl.btc.setup, 'CTRL', ctrl.btc.setup_id, ctrl.btc.org_id)
        child.rotation_mode = ctrl.rotation_mode
        child.color.palette = context.scene.btc.color_set
                
    tempctrl_shape_type(context.scene.btc, context)

def child_prop(self, context):
    '''Add or remove child ctrls using the property in the ui panel'''
    if not session.active:
        return
    
    if session.rig.mode != 'EDIT':
        bpy.ops.object.mode_set(mode = 'EDIT')
    
    child_prop_edit(self)
            
    bpy.ops.object.mode_set(mode = 'POSE')
    
    child_prop_pose(context)

def flip_prop(self, context):
    if not session.active:
        return

    
    if self.flip:
        bpy.ops.object.mode_set(mode = 'EDIT')
        for ctrl in session.ctrls:
            ctrl_edit = session.rig.data.edit_bones[ctrl.name]
            flip_editbone(self, ctrl_edit)
            if self.child:
                child_name = session.child_names[session.ctrls.index(ctrl)]
                #Flip only the head since the tail is in the middle
                child_edit = session.rig.data.edit_bones[child_name]
                child_edit.head = ctrl_edit.head
                
        bpy.ops.object.mode_set(mode = 'POSE')
        for ctrl, bone in zip(session.ctrls, session.selected):
            flip_posebone(context, ctrl, bone)
            
    else:
        bpy.ops.object.mode_set(mode = 'EDIT')
        for ctrl, bone in zip(session.ctrls, session.selected):
            ctrl_edit = session.rig.data.edit_bones[ctrl.name]
            bone_matrix = get_bone_matrix(bone.bone)
            ctrl_edit.matrix = bone_matrix
            if self.child:
                child_name = session.child_names[session.ctrls.index(ctrl)]
                #Flip only the head since the tail is in the middle
                child_edit = session.rig.data.edit_bones[child_name]
                child_edit.head = ctrl_edit.head
            
        bpy.ops.object.mode_set(mode = 'POSE')
        for ctrl, bone in zip(session.ctrls, session.selected):
            ctrl.matrix = bone.id_data.matrix_world @ bone.matrix

def flip_editbone(self, bone):
    if not self.flip:
        return
    bone_head, bone_tail = bone.head.copy(), bone.tail.copy()
    bone.tail, bone.head = bone_head, bone_tail

def flip_posebone(context, ctrl, bone):
    org_obj_mat = bone.id_data.matrix_world
    ctrl.matrix =  org_obj_mat @ bone.matrix
    context.view_layer.update()
    new_loc = ctrl.tail
    rotation_matrix = mathutils.Matrix.Rotation(math.pi, 4, 'Y')
    new_matrix = ctrl.matrix_basis @ rotation_matrix
    ctrl.matrix_basis = new_matrix
    ctrl.matrix.translation = new_loc


def reset_root_bone_ref(self):
    if not self.root_object:
        return True   
    if not hasattr(self.root_object, 'type'):
        return True
    if self.root_object.type != 'ARMATURE':
        return True
    if self.root_bone not in self.root_object.data.bones:
        return True
    
    return False

def root_update_edit():
    '''Breaking down properties during edit mode and pose mode
    to be able to use it during invoke without switching so often'''
    
    if not session.root_name:
        root_ctrl = add_root_bone(session.rig)
        if root_ctrl:
            session.root_name = root_ctrl.name
    else:
        root_ctrl= session.rig.data.edit_bones[session.root_name]
    
    return session.root_name

def root_update_pose(self, context):
    if reset_root_bone_ref(self):
        quiet.write(self, 'root_bone', '')
        
    if session.root_name not in session.rig.pose.bones:
        return
    
    root_ctrl = session.rig.pose.bones[session.root_name]
    obj = self.root_object
    #check if root ctrl already exists and connected to other bones
    if len(root_ctrl.children):
        return
    #selecting the bone for the shape to apply to it as well
    root_ctrl.select = True
    
    #if it doesn't have already setup id then add it in order to get the shape
    if not root_ctrl.btc.setup_id:
        root_id = assign_id_root(self, session.rig, root_ctrl)
        session.setup_ids.add(root_id)
        root_ctrl.color.palette = context.scene.btc.color_set
    
    if not obj:
        #get the cursor position also in pose mode
        root_ctrl.matrix = Matrix.Identity(4)
        root_ctrl.matrix.translation = context.scene.cursor.matrix.translation
        return
    
    if obj.type == 'ARMATURE' and self.root_bone in obj.data.bones:
        #get the bone ref position
        ref_bone = obj.pose.bones[self.root_bone]
        root_ctrl.matrix = obj.matrix_world @ ref_bone.matrix
        ref_bone.btc.setup_id = root_ctrl.btc.setup_id
        context.view_layer.update()
    else:
        #get the object position
        root_ctrl.matrix = obj.matrix_world

@quiet.update_callback
def root_update(self, context):
    '''checks if the previous selected bone is included in the current selected object'''
    if not session.active:
        return
    
    if not self.root:
        return
    
    #For empties run a different function
    if session.ctrls[0].id_data.type == 'EMPTY':
        empty_root_update(self, context)
        return
    
    bpy.ops.object.mode_set(mode = 'EDIT')
        
    if session.root_name:
        remove_root_ctrl()
        #switching to pose mode to regsiter the bone
        bpy.ops.object.mode_set(mode = 'POSE')
        bpy.ops.object.mode_set(mode = 'EDIT')
                
    session.root_name = None
    root_update_edit()
    
    bpy.ops.object.mode_set(mode = 'POSE')
    root_update_pose(self, context)
    
    tempctrl_shape_type(self, context)

def remove_root_ctrl():
    '''remove the root bone and the ids connected to it'''
    if session.root_name not in session.rig.data.edit_bones:
        return
    if session.rig.data.edit_bones[session.root_name].children:
        return
    root_id = session.rig.pose.bones[session.root_name].btc.setup_id
    remove_id(session.rig, session.rig.pose.bones[session.root_name].btc.setup_id)
    
    #remove the id from the original bone if it exist
    root_org = next((bone for bone in session.rig.animtoolbox.controlled.pose.bones if bone.btc.setup_id == root_id), None)
    if root_org:
        root_org.btc.setup_id = 0
        
    session.rig.data.edit_bones.remove(session.rig.data.edit_bones[session.root_name])

def root_prop(self, context):
    #Add or remove the root control using the property self.root
    if not session.active:
        return

    #For empties run a different function
    if session.ctrls[0].id_data.type == 'EMPTY':
        empty_root_prop(self, context)
        return
    
    #Adding or finiding a root bone
    if self.root:
        root_update(self, context)
        tempctrl_shape_type(self, context)
        return
    
    #elif not self.root then remove the root bone
    if context.mode != 'EDIT':
        bpy.ops.object.mode_set(mode = 'EDIT')
        
    root_ctrl = session.rig.data.edit_bones.get(session.root_name) if session.root_name else None
    
    if not root_ctrl: 
        session.root_name = None
        bpy.ops.object.mode_set(mode = 'POSE')
        return
        
    #if no one is using the root, then REMOVE it
    if session.root_name:
        remove_root_ctrl()

    bpy.ops.object.mode_set(mode = 'POSE')
    session.root_name = None

def assign_id_root(self, rig, root_ctrl):
    root_id = add_id(rig, 'ROOT')
    add_bone_setup_id(root_ctrl, False, 'ROOT', 'CTRL', setup_id = root_id)
    root_ctrl.btc.setup = 'ROOT'
    
    #add the org id to the root bone and the original bone
    if self.root_bone == '':
        return root_id
    
    org_id = 0
    org_bone = self.root_object.pose.bones[self.root_bone]
    if org_bone.btc.org_id:
        org_id = org_bone.btc.org_id
        #register the org id into the setup id
        new_org_id = rig.animtoolbox.ctrl_setups[str(root_id)].org_ids.add()
        new_org_id.name = str(org_id)
    else:
        org_id = add_id(rig, 'NONE', root_id)
    org_bone.btc.org_id = root_ctrl.btc.org_id = org_id
    org_bone.btc.setup = root_ctrl.btc.setup
    org_bone.btc.org = root_ctrl.btc.org

    return root_id

def copy_setup_properties(target, source):
    '''Copy all the setup properties between bones'''
    target.btc.setup = source.btc.setup
    target.btc.setup_id = source.btc.setup_id
    target.btc.org_id = source.btc.org_id

def assign_setup_ids(self, context, ctrls, selected, child_ctrls, setup, setup_id):
    '''Assign Ids and properties in Pose mode'''

    #Assign group, color, matrix and setup ids in pose mode
    for ctrl, bone in zip(ctrls, selected):
        obj_mat = bone.id_data.matrix_world
        ctrl.matrix = obj_mat @ bone.matrix
        #give the controller its color
        ctrl.color.palette = context.scene.btc.color_set
        add_bone_to_collection(session.rig, ctrl, col_name = 'World Space', visible = True)
        
        #Only WorldSpace controls need a new setup id on every iteration 
        # (since every iteration is a new chain)
        if setup in {'WORLDSPACE', 'TRACK_TO', 'WORLDSPACE_CURSOR'}: 
            setup_id = add_id(session.rig, setup)

        # Check if the original bone already has an org id if yes use it, if not then create one
        if bone.btc.org_id:
            org_id = bone.btc.org_id
            #register the org id into the setup id
            new_org_id = session.rig.animtoolbox.ctrl_setups[str(setup_id)].org_ids.add()
            new_org_id.name = str(org_id)
        else:
            org_id = add_id(session.rig, 'NONE', setup_id)
            # Assign the new org_id to the new bone
            bone.btc.org_id = org_id

        add_bone_setup_id(ctrl, False, setup, 'CTRL', setup_id , org_id)

        if self.child and child_ctrls:
            child_ctrl = child_ctrls[ctrls.index(ctrl)]
            child_ctrl.color.palette = context.scene.btc.color_set
            add_bone_setup_id(child_ctrl, True, setup, 'CTRL', setup_id, org_id)
            
        #get custom shape and assign the matrix
        if bone.custom_shape_transform and self.shape_type == 'ORIGINAL':
            ot_bone = bone.custom_shape_transform.name
            #Get the original override transform bone
            target = bone.id_data.pose.bones[ot_bone]
            ctrl.custom_shape_transform = target
            ctrl.custom_shape_transform.btc.setup_id = ctrl.btc.setup_id
            ctrl.custom_shape_transform.matrix = obj_mat @ bone.custom_shape_transform.matrix

def parent_ctrls_to_root(root_name, rig, ctrls):
    'parent the bones to root ctrl'
    if not root_name:
        return None
    if root_name not in rig.data.edit_bones:
        return None
    root_ctrl = rig.data.edit_bones[root_name]
    for ctrl in ctrls:
        rig.data.edit_bones[ctrl.name].parent = root_ctrl
    return root_ctrl

def filter_draw_ui(self):
    layout = self.layout
    
    box = layout.box()
    row = box.row()

    if self.ws_type != 'TRACK':
        row.label(text = 'Location')
        row.prop(self, 'filter_location', text = '')
    row = box.row()
    row.label(text = 'Rotation')
    row.prop(self, 'filter_rotation', text = '')
    row = box.row()
    if self.ws_type != 'TRACK':
        row.label(text = 'Scale')
        row.prop(self, 'filter_scale', text = '')

def cancel_tempctrls(context):
    #remove control rigs and empties
    controllers, controlled_objs = get_controllers_controlled(context)
    remove_selected(context, session.setup_ids, controllers)
    remove_org_bone_id(session.selected, session.setup_ids)
    remove_collection()
    switch_to_original_obj(context, controlled_objs)

def empty_root_update(self, context):
    if not session.active:
        return
        
    if not self.root_object:
        #get the cursor position also in pose mode
        session.root_ctrl.matrix_world = Matrix.Identity(4)
        session.root_ctrl.matrix_world.translation = context.scene.cursor.matrix.translation
        return
    
    if self.root_bone in self.root_object.data.bones:
        #get the bone ref position
        ref_bone = self.root_object.pose.bones[self.root_bone]
        session.root_ctrl.matrix_world = ref_bone.matrix
        ref_bone.btc.setup_id = session.root_ctrl.animtoolbox.setup_id
        context.view_layer.update()
    else:
        #get the object position
        session.root_ctrl.matrix_world = self.root_object.matrix_world

def empty_root_prop(self, context):
    '''add or remove root ctrl for worldspace empties'''
    if not session.active:
        return
    
    setup = 'EMPTY'
    btc = context.scene.btc
    obj = context.object
    root = None
    
    if btc.root:
        if btc.root_object:
            if btc.root_object.type == 'ARMATURE' and btc.root_bone:
                root = btc.root_object.pose.bones[btc.root_bone]
            else:
                root = btc.root_object
                
        session.root_ctrl = add_empty(context, root, nameextension = '')
        session.root_ctrl.empty_display_size *= 2
        session.root_ctrl.animtoolbox.controlled = obj
        session.root_ctrl.animtoolbox.root = True
        register_ctrl(session.root_ctrl, obj)
        
        if btc.root_bone:
            session.root_ctrl.select_set(True)
            
        setup_id = add_id(session.root_ctrl, setup)
        session.setup_ids.add(setup_id)
        session.root_ctrl.animtoolbox.setup_id = setup_id
        
        if root:
            if type(root) == bpy.types.PoseBone:
                root.btc.setup_id = setup_id
                root.btc.setup = setup
                
    elif session.root_ctrl:
        remove_empty_item(context, session.root_ctrl)
        session.root_ctrl = None

def get_org_action(obj, self):
    '''get the original action into self.org_action'''
    self.org_action = None
    if obj.animation_data is not None:
        if obj.animation_data.action:
            self.org_action = obj.animation_data.action

def add_root_to_bake(self, context, rig, root_name, ctrls, selected):
    '''Checking if root needs to be added to the bake'''
    if not root_name:
        return None, None
    root_ctrl = rig.pose.bones[root_name]
    if constrain_root(context, rig, self.org_obj, root_ctrl):
        root_org = self.org_obj.pose.bones[context.scene.btc.root_bone]
        ctrls.insert(0, root_ctrl)
        selected.insert(0, root_org)
    else:
        return None, None
            
    return root_ctrl, root_org

def check_root_fcurves(context, rig, obj, root_ctrl):
    '''Check if should be baked into root ctrl or not
    make sure there is not already animation data on the rig'''
    if context.scene.btc.root_bone not in obj.pose.bones:
        return False
    action = rig.animation_data.action if rig.animation_data is not None else None
    
    if action:
        root_fcus = get_bone_fcurves(root_ctrl)
        #If root ctrl already has animation then skip baking
        if root_fcus:
            return False
        
    # If the original root bone has no animation and nothing connected to it then skip
    root_bone = obj.pose.bones[context.scene.btc.root_bone]
    if not root_bone.parent and not get_bone_fcurves(root_bone):
        return False

    return True

def constrain_root(context, rig, obj, root_ctrl):
    #make sure there is not already animation data on the rig
    if not check_root_fcurves(context, rig, obj, root_ctrl):
        return False
    
    root_org = obj.pose.bones[context.scene.btc.root_bone]
    #constrain the root bone to the referenced root bone
    constraint_add(root_ctrl, root_org)
    
    return True
