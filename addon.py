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

"""Identifiers and paths shared by every module of the add-on."""

import os

import bpy

# Name the add-on is registered under in Blender's preferences. Modules inside
# sub-packages must use this instead of their own __package__.
ADDON_PACKAGE = __package__

ICONS_DIR = os.path.join(os.path.dirname(__file__), "icons")


def get_preferences(context=None):
    """The add-on preferences, None while the add-on is being switched off."""
    if context is None:
        context = bpy.context
    return context.preferences.addons[ADDON_PACKAGE].preferences
