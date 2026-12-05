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

# AnimToolShed is a fork of AnimToolBox, which was created by Tal Hershkovich.
# The fork is maintained by CloudyTabzy (forked from v0.1.6, December 2026).
# See README.md for the list of changes made in the fork.

bl_info = {
    "name": "AnimToolShed",
    "author": "CloudyTabzy, Tal Hershkovich (original author of AnimToolBox)",
    "version" : (1, 0, 0),
    "blender" : (5, 0, 0),
    "location": "3D Viewport > Sidebar > AnimToolShed",
    "description": "Temp controls, smart bakes, motion paths and keyframe tools (a fork of AnimToolBox)",
    "doc_url": "https://github.com/CloudyTabzy/AnimToolShed",
    "category": "Animation"}

# Reloading the scripts runs this file again while the modules of the previous
# run are still imported. Forget them, so the imports below load the new code.
if "operators" in locals():
    import sys
    for _name in [name for name in sys.modules if name.startswith(__package__ + ".")]:
        del sys.modules[_name]
        globals().pop(_name[len(__package__) + 1:], None)

from . import operators
from . import properties
from . import ui
from . import extras
from . import preferences
from . import handlers
from . import keymaps

def register():
    preferences.register()
    operators.register()
    properties.register()
    ui.register()
    extras.register()
    handlers.register()
    keymaps.register()

def unregister():
    keymaps.unregister()
    handlers.unregister()
    extras.unregister()
    ui.unregister()
    properties.unregister()
    operators.unregister()
    preferences.unregister()

if __name__ == "__main__":
    register()
