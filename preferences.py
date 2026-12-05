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

"""Add-on preferences."""

import bpy
from bpy.utils import register_class
from bpy.utils import unregister_class

from . import extras
from . import ui
from .addon import ADDON_PACKAGE

class AnimToolBoxPreferences(bpy.types.AddonPreferences):
    # this must match the name of the add-on's root package
    bl_idname = ADDON_PACKAGE

    category: bpy.props.StringProperty(
        name="Tab Category",
        description="The sidebar tab of the 3D viewport that shows the AnimToolShed panels: its own tab by default, or the name of another tab to share it, such as Animation",
        default="AnimToolShed",
        update=ui.update_panel
    )
    
    quick_menu: bpy.props.BoolProperty(name = "Use Quick Menu", description = "Opens header menu with only icon", default = False)
    riggertoolbox: bpy.props.BoolProperty(name = "RiggerToolBox", description = "Include RiggerToolbox (experimental)", default = False, update = extras.add_riggertoolbox)
    multikey: bpy.props.BoolProperty(name = "Multikey", description = "Include Multikey for adjusting multiply keyframes", default = False,  update = extras.add_multikey)
    
    #Temp Ctrls properties
    in_front: bpy.props.BoolProperty(name = "Always In Front", description = "Set Temp Ctrls to be always in front", default = True)
    clear_setup : bpy.props.BoolProperty(name = "Clear Selection Before Creating New Temp Ctrls", description = "Clear old setup when adding Temp ctrls to an existing chain", default = False)

    #Editable motion path
    keyframes_range: bpy.props.IntProperty(name = "Keyframe Range", description = "The range of distance from the keyframes while hovering over them", min = 5, max = 100, default = 15)
    mp_pref: bpy.props.BoolProperty(name = "Editable Motion Path Colors Theme", description = "Set the Color them of editable motion path visualization", default = False)
    mp_keyframe_color: bpy.props.FloatVectorProperty(name="Keyframes", subtype='COLOR', default=(1.0, 1.0, 0.0, 1.0), size=4, min=0.0, max=1.0, description="Handles selection color")
    mp_handle_color: bpy.props.FloatVectorProperty(name="Handles", subtype='COLOR', default=(1.0, 0.8, 0.2, 1.0), size=4, min=0.0, max=1.0, description="Handles selection color")
    mp_remove_color: bpy.props.FloatVectorProperty(name="Remove Keyframes", subtype='COLOR', default=(0.0, 0.5, 1.0, 1.0), size=4, min=0.0, max=1.0, description="Keyframe color displayed before removing")
    mp_hover_color: bpy.props.FloatVectorProperty(name="Hover", subtype='COLOR', default=(1.0, 0.4, 0.2, 1.0), size=4, min=0.0, max=1.0, description="Color during Hovering")
    mp_handle_selection_color: bpy.props.FloatVectorProperty(name="Handles Selection", subtype='COLOR', default=(0.8, 0.65, 0.6, 0.8), size=4, min=0.0, max=1.0, description="Handles selection color")
    mp_key_selection_color: bpy.props.FloatVectorProperty(name="Keyframe Selection", subtype='COLOR', default=(0.8, 0.8, 0.6, 0.8), size=4, min=0.0, max=1.0, description="Keyframe selection color")

    # Motion Path brush colors
    mp_brush_disabled: bpy.props.FloatVectorProperty(name="Disabled", subtype='COLOR', default=(0.7, 0.7, 0.9, 0.75), size=4, min=0.0, max=1.0, description="Brush is disabled and have no influence")
    mp_brush_hover: bpy.props.FloatVectorProperty(name="Hover", subtype='COLOR', default=(0.8, 0.7, 0.2, 0.8), size=4, min=0.0, max=1.0, description="Brush is hovering and can be activated")
    mp_brush_active: bpy.props.FloatVectorProperty(name="Active", subtype='COLOR', default=(1.0, 1.0, 1.0, 0.9), size=4, min=0.0, max=1.0, description="Brush is activated")

    #Draw the UI in the preferences
    def draw(self, context):
        layout = self.layout

        row = layout.row()
        col = row.column()

        col.label(text="Tab Category:")
        col.prop(self, "category", text="")
        
        layout.separator()
        col = layout.column()
        col.prop(self, "quick_menu", text="Use Quick Icons Menu")
        
        layout.separator()
        box = layout.box()
        row = box.row()
        row.label(text = 'Temp Ctrls: ')
        row = box.row()
        row.prop(self, 'clear_setup')
        row.prop(self, 'in_front')

        layout.separator()
        box = layout.box()
        col = box.column()
        col.prop(self, 'mp_pref', icon = 'DOWNARROW_HLT', text = 'Editable Motion Path Preferences')
        if self.mp_pref:
            col.prop(self, 'keyframes_range', text = 'Keyframe Distance Range')
            col.label(text = 'Colors Theme')
            row = box.row()
            row.prop(self, 'mp_keyframe_color')
            row.prop(self, 'mp_handle_color')
            row.prop(self, 'mp_remove_color')
            row = box.row()
            row.prop(self, 'mp_hover_color')
            row.prop(self, 'mp_key_selection_color')
            row.prop(self, 'mp_handle_selection_color')
            col = box.row()
            col.label(text = 'Brush Colors')
            row = box.row()
            row.prop(self, 'mp_brush_disabled')
            row.prop(self, 'mp_brush_hover')
            row.prop(self, 'mp_brush_active') 

        layout.separator()
        col = layout.column()
        col.label(text = 'Include Extras: ')
        row = layout.row()
        row.prop(self, "multikey", text="Multikey - Edit Multiply keyframes")
        row.prop(self, "riggertoolbox", text="RiggerToolBox (Experimental)")

def register():
    register_class(AnimToolBoxPreferences)

def unregister():
    unregister_class(AnimToolBoxPreferences)
