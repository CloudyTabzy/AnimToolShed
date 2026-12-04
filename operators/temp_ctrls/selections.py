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

"""Select the controllers or the bones they control."""

import bpy
from ...core import selection

class BtcSelections(bpy.types.Operator):
    """Select all the bones that are constrained to the empty"""
    bl_idname = "anim.btc_selections"
    bl_label = "Selections"
    bl_options = {'REGISTER', 'UNDO'}

    # @classmethod
    # def poll(cls, context):
    #     return context.object.type == 'ARMATURE'

    def execute(self, context):
        obj = context.object
        scene = context.scene
        objs = [(item.controller, item.controlled) for item in scene.btc.ctrl_items]
        if len(objs) < 1:
            return {'CANCELLED'}

        scene_ctrl_objs, scene_constrained_objs = zip(*objs)
        scene_constrained_objs = set(scene_constrained_objs)
        
        ctrl_objs = set()
        ctrl_bones = set()
        constrained_rigs = set()
        for obj in context.selected_objects:
            if scene.btc.selection in {'RELATIVE_CTRLS', 'CONTROLLERS'}:
                if obj in scene_constrained_objs and obj.type == 'ARMATURE':
                    #First collect the selected constrained bones and deselect them
                    for bone in obj.pose.bones:
                        if not bone.select and scene.btc.selection == 'RELATIVE_CTRLS':
                            continue
                        for con in bone.constraints:
                            if not '_to_Ctrl' in con.name:
                                continue
                            ctrl_objs.update({con.target})
                            ctrl_bones.update({con.subtarget})
                            bone.select = False
                    obj.select_set(False)
                    
                #if current selection is a controller then assign it as well
                elif obj in scene_ctrl_objs:
                    ctrl_objs.update({obj})
                    if scene.btc.selection == 'RELATIVE_CTRLS' and obj.type == 'ARMATURE':
                        for bone in obj.pose.bones:
                            if bone.select:
                                ctrl_bones.update({bone.name})
                
            elif scene.btc.selection in {'RELATIVE_CONSTRAINED', 'CONSTRAINED'}:
                if obj in scene_ctrl_objs:
                    #First collect the control empties or bones and deselect them
                    ctrl_objs.update({obj})
                    if obj.type == 'ARMATURE':
                        for bone in obj.pose.bones:
                            if bone.select:
                                ctrl_bones.update({bone.name})
                                bone.select = False
                    obj.select_set(False)

                    constrained_rigs.update({obj.animtoolbox.controlled})
                    
                #if current selection is a controlled rig then assign it as well
                elif obj in scene_constrained_objs:
                    constrained_rigs.update({obj})
        
        if scene.btc.selection in {'RELATIVE_CTRLS', 'CONTROLLERS'}:
            #select the relative objects and bones
            for ctrl_obj in ctrl_objs:
                if ctrl_obj is None:
                    continue
                ctrl_obj.select_set(True)
                context.view_layer.objects.active = ctrl_obj
                if ctrl_obj.type != 'ARMATURE':
                    continue
                #select the bones if it's a control rig
                if context.mode != 'POSE':
                    bpy.ops.object.mode_set(mode = 'POSE')
                for ctrl_bone in ctrl_obj.pose.bones:
                    if scene.btc.selection == 'RELATIVE_CTRLS':
                        ctrl_bone.select = True if ctrl_bone.name in ctrl_bones else False
                    elif scene.btc.selection == 'CONTROLLERS':
                        ctrl_bone.select = True
                
                #Make the last selected controller the active bone
                selected_ctrls = [ctrl_bone for ctrl_bone in ctrl_obj.pose.bones if ctrl_bone.select]
                if selected_ctrls:
                    ctrl_obj.data.bones.active = selected_ctrls[-1].bone
                    
        elif scene.btc.selection in {'RELATIVE_CONSTRAINED', 'CONSTRAINED'}:
            for constrained_rig in constrained_rigs:
                #iterate over the constrained bones
                constrained_rig.select_set(True)
                context.view_layer.objects.active = constrained_rig
                if constrained_rig.mode != 'POSE':
                    bpy.ops.object.mode_set(mode = 'POSE')
                for bone in constrained_rig.pose.bones:
                    for con in bone.constraints:
                        if not '_to_Ctrl' in con.name:
                            continue
                        if con.target in ctrl_objs and scene.btc.selection == 'RELATIVE_CONSTRAINED':
                            #bone.select = True if not con.subtarget or con.subtarget in ctrl_bones else False
                            if not con.subtarget or con.subtarget in ctrl_bones:
                                bone.select = True
                        elif scene.btc.selection == 'CONSTRAINED':
                            bone.select = True
                            constrained_rig.data.bones.active = bone.bone
                        else:
                            bone.select = False
                            
                        if bone.select:
                            constrained_rig.data.bones.active = bone.bone
                            
        #Start the selection order again from the new selection
        selection.reset(context)
        return {'FINISHED'}
