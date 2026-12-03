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

"""Menus of the add-on and its entry in the header of the 3D viewport."""

import bpy

from ..addon import ADDON_PACKAGE
from .icons import preview_collections

class ANIMTOOLBOX_MT_Copy_Paste_Matrix(bpy.types.Menu):
    bl_idname = 'ANIMTOOLBOX_MT_Copy_Paste_Matrix'
    bl_label = "Copy Paste Matrix"

    @classmethod
    def poll(cls, context):
        return True

    def draw(self, context):
        layout = self.layout
        layout.operator('anim.copy_matrix', text = 'Copy World Matrix', icon ='DUPLICATE')
        layout.operator('anim.paste_matrix', text = 'Paste World Matrix', icon ='PASTEDOWN')
        layout.separator()
        layout.operator('anim.copy_relative_matrix', text = 'Copy Relative Matrix', icon ='DUPLICATE')
        layout.operator('anim.paste_relative_matrix', text = 'Paste Relative Matrix', icon ='PASTEDOWN')
        layout.separator()
        layout.prop_menu_enum(context.scene.animtoolbox, 'range_type', text = 'Frame Range Type')
        if context.scene.animtoolbox.range_type == 'RANGE':
            # split = layout.split(factor = 0.3)
            # layout.prop(context.scene.animtoolbox, 'bake_frame_start', text = 'Start')
            # layout.prop(context.scene.animtoolbox, 'bake_frame_end', text = 'End')
            layout.operator("anim.markers_bakerange", icon = 'MARKER', text ='Frame Range Markers Widget', depress = context.scene.animtoolbox.bake_frame_range)

class ANIMTOOLBOX_MT_Temp_Ctrls(bpy.types.Menu):
    bl_idname = 'ANIMTOOLBOX_MT_Temp_Ctrls'
    bl_label = "Temp Ctrls"

    @classmethod
    def poll(cls, context):
        return True

    def draw(self, context):
        layout = self.layout
        custom_icons = preview_collections["main"]
        layout.operator('anim.bake_to_ctrl', text="World Space Ctrls", icon = 'WORLD')
        # layout.operator('anim.worldspace_cursor', text="World Space Cursor Ctrls", icon ='ORIENTATION_CURSOR')
        layout.operator('anim.bake_to_temp_fk', text="Temp FK Ctrls", icon = 'BONE_DATA')
        layout.operator('anim.bake_to_temp_ik', text="Temp IK Ctrls", icon = 'CON_KINEMATIC')
        layout.separator()
        layout.operator('anim.link_temp_chains', text="Link Temp Chains", icon = 'DECORATE_LINKED')
        layout.operator('anim.unlink_temp_chains', text="UnLink Temp Chains", icon = 'DECORATE_LINKED')
        layout.separator()
        layout.operator('anim.bake_temp_ctrls', text="Bake Temp Ctrls", icon_value = custom_icons["oven"].icon_id)
        layout.operator('anim.remove_bones_constraints', text="Cleanup", icon_value = custom_icons["trash"].icon_id)
        layout.prop_menu_enum(context.scene.btc, 'target', text = 'Bake To', icon = 'MOD_ARMATURE')
        layout.separator()
        
        obj = context.object
        if obj is not None:
            ctrl = obj.animtoolbox.controller if obj.animtoolbox.controller else obj
            layout.prop(ctrl.animtoolbox, 'ctrls_enabled', text ='Temp Ctrls On/Off')
            
        # layout.operator('anim.enable_tempctrls', text="On" , icon = 'HIDE_OFF')#icon = 'CONSTRAINT_BONE'
        # layout.operator('anim.disable_tempctrls', text="Off", icon = 'HIDE_ON')
        layout.separator()
        layout.prop_menu_enum(context.scene.btc, 'shape_type', icon = 'MESH_DATA')
        layout.prop(context.scene.btc, 'shape_size', slider = False, icon ='CON_SIZELIKE')
        layout.prop(context.scene.btc, 'color_set', text = '')
        # layout.prop(context.scene.btc, 'shape_type', icon = 'MESH_DATA', text ='')

class ANIMTOOLBOX_MT_Keyframe_Offset(bpy.types.Menu):
    bl_idname = 'ANIMTOOLBOX_MT_Keyframe_Offset'
    bl_label = "Interactive Keyframe Offset"

    def draw(self, context):
        layout = self.layout
        layout.prop(context.scene.animtoolbox, 'keyframes_offset', slider = False)
        layout.operator('anim.select_keyframes_offset', text="Select Offset Keyframes", icon ='RESTRICT_SELECT_OFF')
        layout.operator('anim.apply_keyframes_offset', text="Apply Offset", icon = 'ANIM')

class ANIMTOOLBOX_MT_Blendings(bpy.types.Menu):
    bl_idname = 'ANIMTOOLBOX_MT_Blendings'
    bl_label = "Blendings"

    def draw(self, context):
        layout = self.layout
        ui = context.window_manager.atb_ui
        layout.prop(ui, 'inbetween_worldmatrix', slider = True)
        layout.prop(context.scene.animtoolbox, 'inbetweener', slider = True)
        layout.prop(ui, 'blend_mirror', slider = True)

class ANIMTOOLBOX_MT_Multikey(bpy.types.Menu):
    bl_idname = 'ANIMTOOLBOX_MT_Multikey'
    bl_label = "Multikey"

    def draw(self, context):
        layout = self.layout
        ui = context.window_manager.atb_ui
        layout.operator("animtoolbox.multikey", icon = 'ACTION_TWEAK')
        layout.prop(ui.multikey, 'scale', slider = True)
        layout.prop(ui.multikey, 'randomness', slider = True)

class ANIMTOOLBOX_MT_Convert_Rotations(bpy.types.Menu):
    bl_idname = 'ANIMTOOLBOX_MT_Convert_Rotations'
    bl_label = "Convert Rotations"

    def draw(self, context):
        layout = self.layout       
        layout.operator("anim.convert_rotation_mode", icon = 'DRIVER_ROTATIONAL_DIFFERENCE', text = 'Convert Rotation To')
        layout.operator("anim.find_rotation_mode", icon = 'VIEWZOOM', text = 'Recommend Euler Rotation')
        layout.prop_menu_enum(context.scene.animtoolbox, 'rotation_mode', text = 'Convert To')

class ANIMTOOLBOX_MT_operators(bpy.types.Menu):
    bl_idname = 'ANIMTOOLBOX_MT_menu_operators'
    bl_label = "AnimToolBox"

    @classmethod
    def poll(cls, context):
        return True

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        ui = context.window_manager.atb_ui
        custom_icons = preview_collections["main"]
        
        if context.area.type == 'VIEW_3D':
            layout.menu('ANIMTOOLBOX_MT_Temp_Ctrls', text = 'Temp Ctrls', icon_value = custom_icons["puppet"].icon_id)
            layout.separator()
            layout.operator('anim.share_keyframes', text = 'Share Keyframes', icon_value = custom_icons["sharekeys"].icon_id)
            layout.operator('anim.relative_cursor', text = 'Relative Cursor Pivot', icon_value = custom_icons["relative_cursor"].icon_id, depress = ui.relative_cursor)
            layout.operator("anim.markers_retimer", icon_value = custom_icons["retime"].icon_id, text ='Markers Retimer', depress = ui.markers_retimer)
            layout.menu('ANIMTOOLBOX_MT_Convert_Rotations', text = 'Convert Rotations', icon = 'DRIVER_ROTATIONAL_DIFFERENCE')
            
            layout.separator()
            layout.menu('ANIMTOOLBOX_MT_Keyframe_Offset', text = 'Interactive Keyframe Offset', icon_value = custom_icons["keyframe_offset"].icon_id)
            layout.menu('ANIMTOOLBOX_MT_Blendings', text = 'Blendings and inbetweens', icon_value = custom_icons["sliders"].icon_id)
            layout.separator()
            layout.menu('ANIMTOOLBOX_MT_Copy_Paste_Matrix', text = 'Copy Paste Matrix',  icon_value = custom_icons["copy_matrix"].icon_id)
            
            if bpy.context.preferences.addons[ADDON_PACKAGE].preferences.multikey:
                layout.separator()
                layout.menu('ANIMTOOLBOX_MT_Multikey', text = 'Multikey',  icon_value = custom_icons["multikey"].icon_id)
            
            layout.separator(factor = 0.5)
            layout.operator('anim.switch_collections_visibility', icon = 'COLLECTION_COLOR_06', text = 'Animated Collections Visibilty')
            layout.operator('anim.isolate_pose_mode', icon_value = custom_icons["isolate"].icon_id, depress = scene.animtoolbox.isolate_pose_mode)
            layout.operator('object.motion_path_operator', text = 'Editable Motion Path', depress = scene.emp.motion_path, icon_value = custom_icons["mt"].icon_id)
            layout.separator()
            layout.prop(context.preferences.addons[ADDON_PACKAGE].preferences, 'quick_menu', text = 'Use Quick Icons Menu')
            # layout.prop(context.window_manager.atb_ui, 'quick_menu', text = 'Use Quick Icons Menu')
        # elif context.area.type == 'DOPESHEET_EDITOR':
        #     layout.operator('wm.call_menu_pie', text="Pie AnimOffset").name = 'ANIMAIDE_MT_pie_anim_offset'
        #     layout.menu('ANIMAIDE_MT_anim_offset')
        #     layout.menu('ANIMAIDE_MT_anim_offset_mask')

        # elif context.area.type == 'GRAPH_EDITOR':
        #     layout.menu('ANIMAIDE_MT_curve_tools_pie')

def draw_menu(self, context):
    if context.mode == 'OBJECT' or context.mode == 'POSE':
        layout = self.layout
        scene = context.scene
        ui = context.window_manager.atb_ui
        
        custom_icons = preview_collections["main"]
        layout.menu('ANIMTOOLBOX_MT_menu_operators') #, icon_value = custom_icons["toolbox"].icon_id, text =''
        
        if not context.preferences.addons[ADDON_PACKAGE].preferences.quick_menu:
            return
        #Only Icons Menu
        temp_ctrls = custom_icons["puppet"]
        layout.menu('ANIMTOOLBOX_MT_Temp_Ctrls' , icon_value = temp_ctrls.icon_id, text ='')
        # layout.separator()
        layout.menu('ANIMTOOLBOX_MT_Copy_Paste_Matrix' , icon_value = custom_icons["copy_matrix"].icon_id, text ='')
        
        layout.separator()
        layout.operator('anim.relative_cursor', text = '', depress = ui.relative_cursor, icon_value = custom_icons["relative_cursor"].icon_id)
        
        layout.separator()
        layout.operator('anim.markers_retimer', text = '', depress = ui.markers_retimer, icon_value = custom_icons["retime"].icon_id)
        
        layout.separator()
        layout.operator('anim.isolate_pose_mode', text = '', depress = scene.animtoolbox.isolate_pose_mode, icon_value = custom_icons["isolate"].icon_id)
        
        layout.separator()
        layout.operator('object.motion_path_operator', text = '', depress = scene.emp.motion_path, icon_value = custom_icons["mt"].icon_id)

# ANIMTOOLBOX_MT_Multikey is registered together with the Multikey extra
classes = (ANIMTOOLBOX_MT_Copy_Paste_Matrix, ANIMTOOLBOX_MT_Temp_Ctrls, ANIMTOOLBOX_MT_operators, ANIMTOOLBOX_MT_Keyframe_Offset,
           ANIMTOOLBOX_MT_Blendings, ANIMTOOLBOX_MT_Convert_Rotations)
