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

"""Add-on preferences, in tabs: where the panels show and how big their buttons are, what new Temp Ctrls setups
start with, the colors and sizes of the motion path, the shortcuts of the tools, and the extras. Every setting has a
tooltip."""

import sys

import bpy
from bpy.utils import register_class
from bpy.utils import unregister_class

from . import extras
from . import keymaps
from . import ui
from .addon import ADDON_PACKAGE

# The colors of the motion path before and after the current frame, for the presets. The color-blind safe pair is the
# orange and the sky blue of the Okabe-Ito palette, which stay apart with every common kind of color blindness
PATH_COLORS = {
    'PATH_ORIGINAL': ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    'PATH_COLORBLIND': ((0.902, 0.624, 0.0), (0.337, 0.706, 0.914)),
}

# The colors of keys, handles, selections and brushes on the motion path, which Reset sets back to their defaults
INTERACTION_COLORS = ('mp_keyframe_color', 'mp_handle_color', 'mp_remove_color', 'mp_hover_color', 'mp_key_selection_color',
                      'mp_handle_selection_color', 'mp_brush_disabled', 'mp_brush_hover', 'mp_brush_active')

# The tabs, with the add-on's own icon where it has one for the subject and Blender's otherwise
TABS = (('INTERFACE', "Interface", "Where the panels show, how big their buttons are, and the menu in the header", 'display'),
        ('TEMP_CTRLS', "Temp Ctrls", "What new Temp Ctrls setups start with", 'puppet'),
        ('MOTION_PATH', "Motion Path", "The colors, sizes and reach of the editable motion path", 'mt'),
        ('KEYMAP', "Keymap", "Shortcuts of the tools: give a tool a key, change a key or switch it off", 'KEYINGSET'),
        ('EXTRAS', "Extras", "Multikey and the Rigger Toolbox, switched on when you need them", 'PLUGIN'))

# Blender keeps only a pointer to the strings an items function returns: they are kept here
_tab_items = []

def tab_items(self, context):
    icons = ui.icons.preview_collections.get("main")
    _tab_items.clear()
    for number, (identifier, name, description, icon) in enumerate(TABS):
        if icons is not None and icon in icons:
            _tab_items.append((identifier, name, description, icons[icon].icon_id, number))
        else:
            _tab_items.append((identifier, name, description, icon, number))
    return _tab_items

class AnimToolBoxPreferences(bpy.types.AddonPreferences):
    # this must match the name of the add-on's root package
    bl_idname = ADDON_PACKAGE

    pref_tab: bpy.props.EnumProperty(name = "Section", description = "The section of the preferences to show", items = tab_items, default = 0)

    #Interface
    category: bpy.props.StringProperty(
        name="Sidebar Tab",
        description="The sidebar tab of the 3D viewport that shows the AnimToolShed panels: its own tab by default, or the name of another tab to share it, such as Animation",
        default="AnimToolShed",
        update=ui.update_panel
    )
    show_summary: bpy.props.BoolProperty(name = "Selection Summary", description = "Show at the top of the sidebar what the tools work on: the active object and bone, how many bones are selected, the Temp Ctrls in the scene and a running motion path", default = True)
    button_scale: bpy.props.FloatProperty(name = "Button Height", description = "Make the buttons and fields of the AnimToolShed panels taller, so that they are easier to see and to hit. 1 is Blender's own size; Blender's Resolution Scale changes text and buttons of every editor", default = 1.0, min = 1.0, max = 2.0, step = 10, precision = 2)
    show_header_menu: bpy.props.BoolProperty(name = "Header Menu", description = "Show the AnimToolShed menu in the header of the 3D viewport, in Object and Pose Mode", default = True)
    quick_menu: bpy.props.BoolProperty(name = "Header Icons", description = "Also show the most used tools as icon buttons beside the header menu", default = False)

    #Extras
    riggertoolbox: bpy.props.BoolProperty(name = "Rigger Toolbox", description = "Tools that add B-Bone widgets and chain controls to an armature, and merge rigs (experimental). Shows a Rigger Toolbox panel in the sidebar", default = False, update = extras.add_riggertoolbox)
    multikey: bpy.props.BoolProperty(name = "Multikey", description = "Add the change of a pose to many selected keys at once, and scale or randomize them. Shows a Multikey panel under Animation Tools and a menu in the header", default = False,  update = extras.add_multikey)

    #Temp Ctrls properties
    in_front: bpy.props.BoolProperty(name = "Controllers In Front", description = "Draw the controllers of new Temp Ctrls setups in front of everything, so that the mesh does not hide them", default = True)
    clear_setup : bpy.props.BoolProperty(name = "Replace an Existing Setup", description = "A new setup on bones that already have one removes the old setup first. Off: the new setup is not made on those bones", default = False)
    setup_smartbake: bpy.props.BoolProperty(name = "Smart Bake New Setups", description = "World Space, Temp FK, Temp IK and Empties start with Smart Bake on: the controllers get keys only on the key frames of the animation instead of on every frame, so that an edit on one frame blends with the frames around it. You can still change it in the dialog of each setup", default = False)
    setup_margin: bpy.props.FloatProperty(name = "Error Margin of New Setups", description = "The Error Margin new setups start with: with Smart Bake, a key (key type Generated) is added where the curve between the keys misses the motion by more than this", default = 0.0, min = 0.0, max = 0.1, step = 1, precision = 4)

    #Editable motion path
    keyframes_range: bpy.props.IntProperty(name = "Hover Distance", description = "How close, in pixels, the mouse has to come to a key or a handle of the motion path to take it", min = 5, max = 100, default = 15)
    mp_color_before: bpy.props.FloatVectorProperty(name = "Path Before", subtype = 'COLOR', default = (1.0, 0.0, 0.0), size = 3, min = 0.0, max = 1.0, description = "The color of the motion path before the current frame, in scenes that have not set their own")
    mp_color_after: bpy.props.FloatVectorProperty(name = "Path After", subtype = 'COLOR', default = (0.0, 1.0, 0.0), size = 3, min = 0.0, max = 1.0, description = "The color of the motion path after the current frame, in scenes that have not set their own")
    mp_thickness: bpy.props.FloatProperty(name = "Line Thickness", description = "The width of the line of the motion path, in scenes that have not set their own", min = 0.1, max = 10.0, default = 1.0)
    mp_keyframe_size: bpy.props.FloatProperty(name = "Key Size", description = "The size of the key points of the motion path, in scenes that have not set their own", min = 1.0, max = 40.0, default = 8.0)
    mp_frame_size: bpy.props.FloatProperty(name = "Frame Size", description = "The size of the frame points of the motion path, in scenes that have not set their own", min = 1.0, max = 40.0, default = 6.0)
    mp_pref: bpy.props.BoolProperty(name = "Interaction Colors", description = "Show the colors of keys, handles, selections and brushes on the motion path", default = False)
    mp_keyframe_color: bpy.props.FloatVectorProperty(name="Keyframes", subtype='COLOR', default=(1.0, 1.0, 0.0, 1.0), size=4, min=0.0, max=1.0, description="The color of the keys on the motion path")
    mp_handle_color: bpy.props.FloatVectorProperty(name="Handles", subtype='COLOR', default=(1.0, 0.8, 0.2, 1.0), size=4, min=0.0, max=1.0, description="The color of the handles of the selected keys")
    mp_remove_color: bpy.props.FloatVectorProperty(name="Remove Keyframes", subtype='COLOR', default=(0.0, 0.5, 1.0, 1.0), size=4, min=0.0, max=1.0, description="The color of a key that is about to be removed")
    mp_hover_color: bpy.props.FloatVectorProperty(name="Hover", subtype='COLOR', default=(1.0, 0.4, 0.2, 1.0), size=4, min=0.0, max=1.0, description="The color of the key or handle under the mouse")
    mp_handle_selection_color: bpy.props.FloatVectorProperty(name="Handles Selection", subtype='COLOR', default=(0.8, 0.65, 0.6, 0.8), size=4, min=0.0, max=1.0, description="The color around the selected handles")
    mp_key_selection_color: bpy.props.FloatVectorProperty(name="Keyframe Selection", subtype='COLOR', default=(0.8, 0.8, 0.6, 0.8), size=4, min=0.0, max=1.0, description="The color around the selected keys")

    # Motion Path brush colors
    mp_brush_disabled: bpy.props.FloatVectorProperty(name="Disabled", subtype='COLOR', default=(0.7, 0.7, 0.9, 0.75), size=4, min=0.0, max=1.0, description="The brush while it has no effect")
    mp_brush_hover: bpy.props.FloatVectorProperty(name="Hover", subtype='COLOR', default=(0.8, 0.7, 0.2, 0.8), size=4, min=0.0, max=1.0, description="The brush while it is over the path and can start")
    mp_brush_active: bpy.props.FloatVectorProperty(name="Active", subtype='COLOR', default=(1.0, 1.0, 1.0, 0.9), size=4, min=0.0, max=1.0, description="The brush while it works")

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.scale_y = 1.3
        row.prop(self, "pref_tab", expand = True)
        layout.separator()
        draw_preferences(self, layout.column(), context, self.pref_tab)
        layout.separator(type = 'LINE')
        module = sys.modules.get(ADDON_PACKAGE)
        version = ".".join(str(number) for number in getattr(module, "bl_info", {}).get("version", ()))
        layout.label(text = "AnimToolShed %s, a fork of AnimToolBox by Tal Hershkovich" % version, **icon_options('animtoolshed'))

def settings_column(layout):
    '''Labels on the left, values on the right, as in Blender's own preferences'''
    col = layout.column()
    col.use_property_split = True
    col.use_property_decorate = False
    return col

def labelled_row(layout, text):
    '''A row of buttons under the values of a settings_column, with a label on the left like a setting's'''
    split = layout.split(factor = 0.4, align = True)
    split.use_property_split = False
    label = split.row()
    label.alignment = 'RIGHT'
    label.label(text = text)
    return split.row(align = True)

def note(layout, text, icon = 'INFO'):
    '''A short explanation under a group of settings'''
    row = layout.row()
    row.active = False
    row.label(text = text, icon = icon)

def draw_interface(prefs, layout, context):
    col = settings_column(layout)
    col.prop(prefs, "category")
    col.prop(prefs, "show_summary")
    col.prop(prefs, "button_scale", slider = True)
    sub = col.column(heading = "Header")
    sub.prop(prefs, "show_header_menu", text = "Menu")
    icons = sub.row()
    icons.active = prefs.show_header_menu
    icons.prop(prefs, "quick_menu", text = "Tool Icons")

    layout.separator()
    box = layout.box()
    box.label(text = "Blender's own settings, for every editor", icon = 'PREFERENCES')
    col = settings_column(box)
    view = context.preferences.view
    col.prop(view, "ui_scale", text = "Resolution Scale")
    sub = col.column(heading = "Tooltips")
    sub.prop(view, "show_tooltips", text = "User Tooltips")
    python = sub.row()
    python.active = view.show_tooltips
    python.prop(view, "show_tooltips_python", text = "Python Tooltips")

def draw_temp_ctrls(prefs, layout, context):
    col = settings_column(layout)
    sub = col.column(heading = "New Setups")
    sub.prop(prefs, "setup_smartbake", text = "Smart Bake")
    margin = sub.column()
    margin.active = prefs.setup_smartbake
    margin.prop(prefs, "setup_margin", text = "Error Margin")
    sub.prop(prefs, "in_front")
    sub.prop(prefs, "clear_setup")
    note(layout, "The dialog of each setup still lets you change Smart Bake and its Error Margin")

def draw_motion_path(prefs, layout, context):
    col = settings_column(layout)
    col.prop(prefs, "keyframes_range")
    sub = col.column(heading = "Path Colors")
    sub.prop(prefs, "mp_color_before", text = "Before")
    sub.prop(prefs, "mp_color_after", text = "After")
    row = labelled_row(col, "Presets")
    row.operator("anim.atb_preferences_preset", text = "Original").preset = 'PATH_ORIGINAL'
    row.operator("anim.atb_preferences_preset", text = "Color-Blind Safe", icon = 'HIDE_OFF').preset = 'PATH_COLORBLIND'
    sub = col.column(align = True)
    sub.prop(prefs, "mp_thickness")
    sub.prop(prefs, "mp_keyframe_size")
    sub.prop(prefs, "mp_frame_size")
    note(layout, "A scene takes these when its motion path starts, unless it has set its own in the sidebar")

    header, body = layout.panel_prop(prefs, "mp_pref")
    header.label(text = "Interaction Colors", icon = 'COLOR')
    if body:
        col = settings_column(body)
        for name in INTERACTION_COLORS[:6]:
            col.prop(prefs, name)
        sub = col.column(heading = "Brush")
        sub.prop(prefs, "mp_brush_disabled")
        sub.prop(prefs, "mp_brush_hover")
        sub.prop(prefs, "mp_brush_active")
        row = body.row()
        row.alignment = 'RIGHT'
        row.operator("anim.atb_preferences_preset", text = "Reset Colors", icon = 'LOOP_BACK').preset = 'RESET_INTERACTION'

# The icon of each shortcut in the Keymap tab: the add-on's own where the sidebar uses it for the tool
SHORTCUT_ICONS = {"Gizmo Bigger": 'ADD', "Gizmo Smaller": 'REMOVE', "AnimToolShed Menu": 'animtoolshed', "Temp Ctrls Menu": 'puppet',
                  "Bake Temp Ctrls": 'oven', "Smart Bake to Keys": 'smart_bake_keys', "Editable Motion Path": 'mt',
                  "Copy Matrix": 'copy_matrix', "Paste Matrix": 'PASTEDOWN'}

def icon_options(name):
    '''The options of a label or button for an icon: one of the add-on's own by its name, or one of Blender's'''
    icons = ui.icons.preview_collections.get("main")
    if icons is not None and name in icons:
        return {"icon_value": icons[name].icon_id}
    return {"icon": name}

def draw_keymap(prefs, layout, context):
    kc = context.window_manager.keyconfigs.user
    items = keymaps.user_items(kc)
    if not items:
        note(layout, "The shortcuts are available while Blender runs with a window")
        return
    col = layout.column(align = True)
    for label, kmi in items:
        row = col.row(align = True)
        row.prop(kmi, "active", text = "")
        sub = row.row(align = True)
        sub.active = kmi.active
        split = sub.split(factor = 0.45, align = True)
        name = split.row(align = True)
        name.label(text = label, **icon_options(SHORTCUT_ICONS.get(label, 'BLANK1')))
        if kmi.type == 'NONE':
            hint = name.row()
            hint.active = False
            hint.alignment = 'RIGHT'
            hint.label(text = "no key")
        split.prop(kmi, "type", text = "", full_event = True)
    layout.separator()
    note(layout, "Click a key field and press the keys to give a tool a shortcut; the checkbox switches one off")
    note(layout, "The shortcuts work in the 3D viewport. Blender's Keymap preferences list them under 3D View too", icon = 'BLANK1')

# The extras: (preference, icon, what switching it on adds)
EXTRAS = (("multikey", "multikey", "A Multikey panel under Animation Tools and a menu in the header"),
          ("riggertoolbox", 'MOD_ARMATURE', "A Rigger Toolbox panel: B-Bone widgets, chain controls, merging rigs"))

def draw_extras(prefs, layout, context):
    for name, icon, text in EXTRAS:
        box = layout.box()
        box.row().prop(prefs, name, **icon_options(icon))
        note(box, text, icon = 'BLANK1')

DRAW_TABS = {'INTERFACE': draw_interface, 'TEMP_CTRLS': draw_temp_ctrls, 'MOTION_PATH': draw_motion_path,
             'KEYMAP': draw_keymap, 'EXTRAS': draw_extras}

def draw_preferences(prefs, layout, context, tab):
    '''One tab of the preferences, into any layout: the preferences editor, or a panel in a test'''
    DRAW_TABS[tab](prefs, layout, context)

class PreferencesPreset(bpy.types.Operator):
    """Set the colors of the motion path to a preset, or set its interaction colors back to their defaults"""
    bl_idname = "anim.atb_preferences_preset"
    bl_label = "AnimToolShed Preferences Preset"
    bl_options = {'INTERNAL'}

    preset: bpy.props.EnumProperty(name = "Preset", items = [
        ('PATH_ORIGINAL', "Original", "Red before the current frame and green after it, as in the original add-on"),
        ('PATH_COLORBLIND', "Color-Blind Safe", "Orange before the current frame and sky blue after it: they stay apart with every common kind of color blindness"),
        ('RESET_INTERACTION', "Reset Colors", "Set the colors of keys, handles, selections and brushes on the motion path back to their defaults")])

    @classmethod
    def description(cls, context, properties):
        return next(item.description for item in cls.bl_rna.properties["preset"].enum_items if item.identifier == properties.preset)

    def execute(self, context):
        prefs = context.preferences.addons[ADDON_PACKAGE].preferences
        if self.preset in PATH_COLORS:
            prefs.mp_color_before, prefs.mp_color_after = PATH_COLORS[self.preset]
        else:
            for name in INTERACTION_COLORS:
                prefs.property_unset(name)
        return {'FINISHED'}

classes = (PreferencesPreset, AnimToolBoxPreferences)

def register():
    for cls in classes:
        register_class(cls)

def unregister():
    for cls in reversed(classes):
        unregister_class(cls)
