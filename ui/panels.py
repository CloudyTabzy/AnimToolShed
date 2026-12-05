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

"""Sidebar panels of the 3D viewport.

The panels follow Blender's own layout: actions as buttons with an icon and a label, settings in columns with the
label on the left (use_property_split), and settings that are not needed all the time in sections that fold
(layout.panel_prop, whose open state is one of the add-on's existing booleans). The icons are Blender's own, so they
follow the theme. Every button and setting has a tooltip; an operator that cannot run says why in its tooltip."""

import bpy
from bpy.utils import register_class
from bpy.utils import unregister_class

from ..addon import ADDON_PACKAGE
from .icons import preview_collections

def settings_layout(layout):
    '''A column for settings: labels on the left, values on the right, no animation decorators'''
    col = layout.column()
    col.use_property_split = True
    col.use_property_decorate = False
    return col

def section(layout, data, prop, text, icon):
    '''A section that folds, kept open or closed by the boolean data.prop. Returns its body, None while closed'''
    header, body = layout.panel_prop(data, prop)
    header.label(text = text, icon = icon)
    return body

def object_icon(obj):
    return {'ARMATURE' : 'OUTLINER_OB_ARMATURE', 'EMPTY' : 'OUTLINER_OB_EMPTY', 'CAMERA' : 'OUTLINER_OB_CAMERA',
            'MESH' : 'OUTLINER_OB_MESH', 'CURVE' : 'OUTLINER_OB_CURVE'}.get(obj.type, 'OBJECT_DATA')

class ANIMTOOLBOX_PT_Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AnimToolShed"

    @classmethod
    def poll(cls, context):
        return context.object is not None

class ANIMTOOLBOX_PT_MainPanel(ANIMTOOLBOX_PT_Panel, bpy.types.Panel):
    bl_label = "AnimToolShed"
    bl_idname = "ANIMTOOLBOX_PT_MainPanel"

    @classmethod
    def poll(cls, context):
        return True

    def draw_header(self, context):
        custom_icons = preview_collections["main"]
        self.layout.label(text = '', icon_value = custom_icons["animtoolbox"].icon_id)

    def draw(self, context):
        '''What the tools will work on, and what to do when there is nothing yet'''
        layout = self.layout
        obj = context.object
        scene = context.scene
        col = layout.column(align = True)
        if obj is None:
            col.label(text = "Select an object to animate", icon = 'INFO')
            return
        row = col.row(align = True)
        row.label(text = obj.name, icon = object_icon(obj))
        if obj.mode == 'POSE':
            bone = context.active_pose_bone
            row.label(text = bone.name if bone else "No active bone", icon = 'BONE_DATA')
            count = len(context.selected_pose_bones or [])
            col.label(text = "%d bone%s selected" % (count, '' if count == 1 else 's'), icon = 'RESTRICT_SELECT_OFF')
        elif obj.type == 'ARMATURE':
            col.label(text = "Pose Mode gives the bone tools", icon = 'INFO')
        setups = len(scene.btc.ctrl_items)
        if setups:
            col.label(text = "%d Temp Ctrls controller%s in the scene" % (setups, '' if setups == 1 else 's'), icon = 'CON_ARMATURE')
        if scene.emp.motion_path:
            col.label(text = "Editable motion path is on", icon = 'CURVE_PATH')

class TEMPCTRLS_PT_Panel(ANIMTOOLBOX_PT_Panel, bpy.types.Panel):
    bl_label = "Temp Controls"
    bl_idname = "TEMPCTRLS_PT_Panel"
    bl_parent_id = 'ANIMTOOLBOX_PT_MainPanel'

    def draw_header(self, context):
        self.layout.label(text = "", icon = 'CON_ARMATURE')

    def draw(self, context):
        obj = context.object
        if obj is None:
            return
        scene = context.scene
        btc = scene.btc
        ui = context.window_manager.atb_ui
        layout = self.layout

        if obj.mode != 'POSE':
            layout.label(text = "Select bones in Pose Mode to make controls", icon = 'INFO')

        #making controls: the four setups, then the two extras
        grid = layout.grid_flow(row_major = True, columns = 2, even_columns = True, align = True)
        grid.scale_y = 1.3
        grid.operator('anim.bake_to_ctrl', text = "World Space", icon = 'WORLD')
        grid.operator('anim.bake_to_temp_fk', text = "Temp FK", icon = 'BONE_DATA')
        grid.operator('anim.bake_to_temp_ik', text = "Temp IK", icon = 'CON_KINEMATIC')
        grid.operator('anim.bake_to_empties', text = "Empties", icon = 'OUTLINER_OB_EMPTY')
        row = layout.row(align = True)
        row.operator('anim.add_empty_ctrl', text = "Empty Control", icon = 'EMPTY_AXIS')
        row.operator('anim.empties_to_bones', text = "Empties at Bones", icon = 'EMPTY_DATA')

        #handing the animation back
        layout.separator(type = 'LINE')
        row = layout.row(align = True)
        row.scale_y = 1.4
        row.operator('anim.bake_temp_ctrls', text = "Bake Temp Ctrls", icon = 'KEYTYPE_KEYFRAME_VEC')
        row.operator('anim.remove_bones_constraints', text = "Cleanup", icon = 'TRASH')

        body = section(layout, btc, 'bakesettings', "Bake & Cleanup Settings", 'SETTINGS')
        if body:
            col = settings_layout(body)
            row = col.row(align = True)
            row.prop(btc, 'target', text = "Affect")
            atb = scene.animtoolbox
            row.operator('fcurves.filter_ui', text = "", icon = 'FILTER', depress = bool(atb.filter_name))
            col.prop(btc, 'bake_range_type', text = "Range")
            if btc.bake_range_type == 'CUSTOM':
                col.prop(btc, 'bake_range', text = "Frames")
            elif btc.bake_range_type == 'KEYFRAMES':
                sub = col.column(heading = "Keyframes")
                sub.prop(btc, 'smartbake', text = "Smart Bake")
                margin = sub.column()
                margin.active = btc.smartbake
                margin.prop(btc, 'smartbake_margin', text = "Error Margin")
                sub.prop(btc, 'bake_layers', text = "All Layers")
                sub = col.column(heading = "Keys From")
                sub.prop(btc, 'from_origin', text = "Original Bones")
                sub.prop(btc, 'from_ctrl', text = "Controllers")
            sub = col.column(heading = "Remove")
            sub.prop(btc, 'clean_constraints', text = "Constraints")
            ctrls = sub.column()
            ctrls.active = btc.clean_constraints
            ctrls.prop(btc, 'clean_ctrls', text = "Controllers")
            if btc.target == 'SELECTED':
                sub = col.column(heading = "Linked Chains")
                sub.active = btc.clean_constraints and btc.clean_ctrls
                sub.prop(btc, 'rebake_to_org', text = "Rebake to Bones")

        body = section(layout, btc, 'linksettings', "Chains", 'DECORATE_LINKED')
        if body:
            row = body.row(align = True)
            row.operator('anim.link_temp_chains', text = "Link", icon = 'LINKED')
            row.operator('anim.unlink_temp_chains', text = "Unlink", icon = 'UNLINKED')
            settings_layout(body).prop(btc, 'link_to', text = "Link To")

        body = section(layout, ui, 'temp_ctrls_shapes', "Controllers", 'MESH_DATA')
        if body:
            ctrl = obj.animtoolbox.controller if obj.animtoolbox.controller else obj
            enabled = ctrl.animtoolbox.ctrls_enabled
            body.prop(ctrl.animtoolbox, 'ctrls_enabled', text = "Controllers Drive the Bones" if enabled else "Controllers Switched Off",
                      icon = 'HIDE_OFF' if enabled else 'HIDE_ON', toggle = True)
            col = settings_layout(body)
            col.prop(btc, 'shape_type', text = "Shape")
            col.prop(btc, 'shape_size', text = "Size")
            col.prop(btc, 'color_set', text = "Color")
            col.prop(btc, 'target', text = "Affect")

        row = layout.row(align = True)
        row.prop(btc, 'selection', text = "")
        row.operator('anim.btc_selections', text = "Select", icon = 'RESTRICT_SELECT_OFF')

class ANIMTOOLBOX_PT_Tools(ANIMTOOLBOX_PT_Panel, bpy.types.Panel):
    bl_label = "Animation Tools"
    bl_idname = "ANIMTOOLBOX_PT_Tools"
    bl_parent_id = 'ANIMTOOLBOX_PT_MainPanel'

    def draw_header(self, context):
        self.layout.label(text = "", icon = 'ACTION')

    def draw(self, context):
        obj = context.object
        if obj is None:
            return
        scene = context.scene
        atb = scene.animtoolbox
        ui = context.window_manager.atb_ui
        layout = self.layout

        row = layout.row()
        row.operator('fcurves.filter_ui', icon = 'FILTER', depress = bool(atb.filter_name),
                     text = "Channels: " + atb.filter_name if atb.filter_name else "Channels: All")

        col = layout.column(align = True)
        col.prop(atb, 'keyframes_offset', text = "Keyframe Offset", slider = True)
        row = col.row(align = True)
        row.operator('anim.apply_keyframes_offset', text = "Apply", icon = 'CHECKMARK')
        row.operator('anim.select_keyframes_offset', text = "Select Keys", icon = 'RESTRICT_SELECT_OFF')

        col = layout.column(align = True)
        col.scale_y = 1.15
        col.operator('anim.share_keyframes', text = "Share Keyframes", icon = 'KEYFRAME')
        col.operator('anim.smart_bake_to_keys', text = "Smart Bake to Keys", icon = 'KEYTYPE_GENERATED_VEC')
        col.operator('anim.relative_cursor', icon = 'PIVOT_CURSOR', depress = ui.relative_cursor,
                     text = "Relative Cursor Pivot: On" if ui.relative_cursor else "Relative Cursor Pivot")
        col.operator('anim.markers_retimer', icon = 'MARKER_HLT', depress = ui.markers_retimer,
                     text = "Markers Retimer: On" if ui.markers_retimer else "Markers Retimer")

        body = section(layout, ui, 'copy_paste_matrix', "Copy & Paste Matrix", 'COPYDOWN')
        if body:
            for text, icon, copy, paste in (("World", 'WORLD', 'anim.copy_matrix', 'anim.paste_matrix'),
                                            ("Relative", 'LINKED', 'anim.copy_relative_matrix', 'anim.paste_relative_matrix')):
                split = body.split(factor = 0.36, align = True)
                split.label(text = text, icon = icon)
                row = split.row(align = True)
                row.operator(copy, text = "Copy", icon = 'COPYDOWN')
                row.operator(paste, text = "Paste", icon = 'PASTEDOWN')
            col = settings_layout(body)
            col.prop(atb, 'range_type', text = "Paste To")
            if atb.range_type == 'RANGE':
                row = col.row(align = True)
                row.prop(atb, 'bake_frame_start', text = "Start")
                row.prop(atb, 'bake_frame_end', text = "End")
                row.operator('anim.markers_bakerange', text = "", icon = 'MARKER', depress = atb.bake_frame_range)

        body = section(layout, ui, 'Inbetweens', "Inbetweens", 'IPO_EASE_IN_OUT')
        if body:
            col = body.column()
            col.prop(ui, 'inbetween_worldmatrix', text = "World Matrix", slider = True)
            col.prop(atb, 'inbetweener', text = "Keyframe", slider = True)
            col.prop(ui, 'blend_mirror', text = "Mirror", slider = True)

        layout.separator(type = 'LINE')
        col = settings_layout(layout)
        col.prop(atb, 'rotation_mode', text = "Rotation Mode")
        row = col.row(align = True)
        row.operator('anim.convert_rotation_mode', text = "Convert", icon = 'DRIVER_ROTATIONAL_DIFFERENCE')
        row.operator('anim.find_rotation_mode', text = "Suggest", icon = 'VIEWZOOM')

class MULTIKEY_PT_Panel(ANIMTOOLBOX_PT_Panel, bpy.types.Panel):
    """Change many keyframes at once"""
    bl_label = "Multikey"
    bl_idname = "MULTIKEY_PT_Panel"
    bl_parent_id = 'ANIMTOOLBOX_PT_Tools'
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text = "", icon = 'KEYINGSET')

    def draw(self, context):
        layout = self.layout
        ui = context.window_manager.atb_ui
        row = layout.row(align = True)
        row.scale_y = 1.2
        row.operator("animtoolbox.multikey", icon = 'ACTION_TWEAK')
        row.prop(ui.multikey, 'selectedbones', text = "", icon = 'RESTRICT_SELECT_OFF')
        col = settings_layout(layout)
        col.prop(ui.multikey, 'scale', text = "Scale")
        col.prop(ui.multikey, 'randomness', text = "Randomness", slider = True)

class ANIMTOOLBOX_PT_MotionPath(ANIMTOOLBOX_PT_Panel, bpy.types.Panel):
    bl_label = "Motion Path"
    bl_idname = "ANIMTOOLBOX_PT_MotionPath"
    bl_parent_id = 'ANIMTOOLBOX_PT_MainPanel'
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text = "", icon = 'CURVE_PATH')

    def draw(self, context):
        layout = self.layout
        emp = context.scene.emp
        running = emp.motion_path

        row = layout.row()
        row.scale_y = 1.4
        row.operator('object.motion_path_operator', depress = running, icon = 'PAUSE' if running else 'PLAY',
                     text = "Stop Motion Path" if running else "Start Editable Motion Path")

        col = settings_layout(layout)
        col.prop(emp, 'channels', text = "Channel")
        row = layout.row(align = True)
        row.prop(emp, 'camera_space', text = "Camera Space", icon = 'CON_CAMERASOLVER', toggle = True)
        row.prop(emp, 'cursor_offset', text = "Cursor Offset", icon = 'PIVOT_CURSOR', toggle = True)

        header, body = layout.panel("ANIMTOOLSHED_motion_path_editing", default_closed = False)
        header.label(text = "Editing", icon = 'TOOL_SETTINGS')
        if body:
            body.prop(emp, 'select_circle', text = "Selection Brush", icon = 'MESH_CIRCLE', toggle = True)
            row = body.row(align = True)
            row.prop(emp, 'prop_edit', text = "Proportional", icon = 'PROP_ON' if emp.prop_edit else 'PROP_OFF', toggle = True)
            row.prop(emp, 'smooth', text = "Smooth", icon = 'MOD_SMOOTH', toggle = True)
            if emp.prop_edit or emp.smooth:
                col = settings_layout(body)
                if emp.prop_edit:
                    col.prop(emp, 'prop_edit_falloff', text = "Falloff")
                else:
                    col.prop(emp, 'smooth_strength', text = "Strength")
                col.prop(emp, 'radius', text = "Radius")
            body.operator('anim.go_to_keyframe', icon = 'NEXT_KEYFRAME')

        body = section(layout, emp, 'settings', "Display", 'OVERLAY')
        if body:
            col = settings_layout(body)
            col.prop(emp, 'frame_range', text = "Frame Range")
            if emp.frame_range == 'MANUAL':
                sub = col.column(align = True)
                sub.prop(emp, 'frame_start', text = "Start")
                sub.prop(emp, 'frame_end', text = "End")
            elif emp.frame_range == 'AROUND':
                sub = col.column(align = True)
                sub.prop(emp, 'before', text = "Before")
                sub.prop(emp, 'after', text = "After")
            col.prop(emp, 'vis_type', text = "Colors")
            if emp.vis_type == 'VELOCITY':
                col.prop(emp, 'velocity_factor', text = "Blending")
                sub = col.column(align = True)
                sub.prop(emp, 'clamp_min', text = "Clamp Min")
                sub.prop(emp, 'clamp_max', text = "Max")
            col.prop(emp, 'color_before', text = "Before")
            col.prop(emp, 'color_after', text = "After")
            sub = col.column(heading = "Show")
            sub.prop(emp, 'points', text = "Points")
            sub.prop(emp, 'lines', text = "Lines")
            sub.prop(emp, 'handles', text = "Handles")
            sub.prop(emp, 'display_frames', text = "Frame Numbers")
            sub.prop(emp, 'infront', text = "In Front")
            sizes = section(body, emp, 'display_size', "Sizes", 'FULLSCREEN_ENTER')
            if sizes:
                col = settings_layout(sizes)
                col.prop(emp, 'thickness', text = "Line Thickness")
                col.prop(emp, 'keyframe_size', text = "Keyframes")
                col.prop(emp, 'frame_size', text = "Frames")

class ANIMTOOLBOX_PT_Display(ANIMTOOLBOX_PT_Panel, bpy.types.Panel):
    bl_label = "Viewport"
    bl_idname = "ANIMTOOLBOX_PT_Display"
    bl_parent_id = 'ANIMTOOLBOX_PT_MainPanel'
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text = "", icon = 'RESTRICT_VIEW_OFF')

    def draw(self, context):
        scene = context.scene
        atb = scene.animtoolbox
        layout = self.layout
        col = layout.column(align = True)
        col.scale_y = 1.15
        col.operator('anim.isolate_pose_mode', icon = 'POSE_HLT', depress = atb.isolate_pose_mode,
                     text = "Isolate Pose Mode: On" if atb.isolate_pose_mode else "Isolate Pose Mode")
        col.operator('anim.switch_collections_visibility', icon = 'HIDE_OFF', depress = atb.col_vis,
                     text = "All Bone Collections Shown" if atb.col_vis else "Show All Bone Collections")
        split = layout.split(factor = 0.4, align = True)
        split.label(text = "Gizmo Size")
        row = split.row(align = True)
        row.prop(atb, 'gizmo_size', text = "")
        row.operator('view3d.gizmo_size_down', text = "", icon = 'REMOVE')
        row.operator('view3d.gizmo_size_up', text = "", icon = 'ADD')

class RIGGERTOOLBOX_PT_Panel(ANIMTOOLBOX_PT_Panel, bpy.types.Panel):
    bl_label = "Rigger Toolbox"
    bl_idname = "RIGGERTOOLBOX_PT_Panel"
    bl_parent_id = 'ANIMTOOLBOX_PT_MainPanel'
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text = "", icon = 'MOD_ARMATURE')

    def draw(self, context):
        obj = context.object
        if obj is None:
            return
        col = self.layout.column(align = True)
        col.scale_y = 1.15
        col.operator("armature.add_bbone_widgets", text = "Add B-Bone Widgets", icon = 'IPO_BEZIER')
        col.operator("armature.add_chain_ctrls", text = "Add Chain Controls", icon = 'OUTLINER_DATA_ARMATURE')
        col.operator("armature.merge", text = "Merge Rigs", icon = 'AUTOMERGE_ON')

# Panels that move to the tab chosen in the add-on preferences. The panels of
# the optional extras are added to the list while the extras are switched on.
panels = [ANIMTOOLBOX_PT_MainPanel, TEMPCTRLS_PT_Panel, ANIMTOOLBOX_PT_Tools, ANIMTOOLBOX_PT_MotionPath, ANIMTOOLBOX_PT_Display]

def update_panel(self, context):
    message = "AnimToolShed: moving the panels to the chosen tab failed"
    try:
        for panel in panels:
            if "bl_rna" in panel.__dict__:
                unregister_class(panel)

        for panel in panels:
            panel.bl_category = context.preferences.addons[ADDON_PACKAGE].preferences.category
            register_class(panel)

    except Exception as e:
        print("\n[{}]\n{}\n\nError:\n{}".format(ADDON_PACKAGE, message, e))
        pass
