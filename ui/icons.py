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

"""Custom icons, loaded from the icons folder of the add-on."""

import os

import bpy.utils.previews

from ..addon import ICONS_DIR

preview_collections = {}
#list of all the custom icons
icons_list = {'relative_cursor' : 'relative_cursor.png', 'puppet' : 'puppet.png', 'animtoolshed' : 'animtoolshed.png',
              'isolate' : 'isolation.png',
              'mt' : 'curve.png', 'toolbox' : 'tools.png', 'oven' : 'oven.png', 'retime' : 'retime.png', 'copy_matrix' : 'copy_world.png',
              'sharekeys' : 'sharekeys.png', 'sliders' : 'sliders.png', 'keyframe_offset' : 'keyframes_offset.png', 'display' : 'display.png',
              'trash' : 'trash.png', 'apply' : 'apply.png', 'select' : 'select.png',
              'multikey' : 'multikey.png', 'selected_bones' : 'selected_bones.png',
              #added by the fork, drawn in the style of the original icons
              'smart_bake_keys' : 'smart_bake_keys.png', 'bake_settings' : 'bake_settings.png', 'error_margin' : 'error_margin.png',
              'chains' : 'chains.png', 'controllers' : 'controllers.png', 'path_edit' : 'path_edit.png', 'path_colors' : 'path_colors.png'}

def register():
    # Note that preview collections returned by bpy.utils.previews
    # are regular py objects - you can use them to store custom data.
    custom_icons = bpy.utils.previews.new()
    # load a preview thumbnail of a file and store in the previews collection
    for iconname, icon_file in icons_list.items():
        custom_icons.load(iconname, os.path.join(ICONS_DIR, icon_file), 'IMAGE')
    preview_collections["main"] = custom_icons

def unregister():
    for pcoll in preview_collections.values():
        bpy.utils.previews.remove(pcoll)
    preview_collections.clear()
