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

"""User interface: icons, menus, panels and toolbar tools."""

import bpy
from bpy.utils import register_class
from bpy.utils import unregister_class

from . import icons
from . import menus
from . import panels
from . import workspace_tools
from .panels import update_panel

def register():
    icons.register()

    for cls in menus.classes:
        register_class(cls)
    for cls in panels.panels:
        register_class(cls)
    #move the panels to the tab chosen in the preferences
    update_panel(None, bpy.context)

    #Add Tools to the Toolbar
    bpy.utils.register_tool(workspace_tools.KeyframeOffsetTool, separator=True)

    #Add tools to the menu
    bpy.types.VIEW3D_MT_editor_menus.append(menus.draw_menu)

def unregister():
    #Remove the header menu ui
    bpy.types.VIEW3D_MT_editor_menus.remove(menus.draw_menu)

    bpy.utils.unregister_tool(workspace_tools.KeyframeOffsetTool)

    for cls in reversed(panels.panels):
        unregister_class(cls)
    for cls in reversed(menus.classes):
        unregister_class(cls)

    icons.unregister()
