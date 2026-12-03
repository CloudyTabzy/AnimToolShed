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

"""Optional features that are switched on and off from the add-on preferences."""

from bpy.utils import register_class
from bpy.utils import unregister_class

from .addon import get_preferences
from .operators import multikey
from .operators import rigger_toolbox
from .ui import menus
from .ui import panels

# Name of the preference that switches the extra on: its operators module,
# its menus and its panels
EXTRAS = {
    'multikey': (multikey, (menus.ANIMTOOLBOX_MT_Multikey,), (panels.MULTIKEY_PT_Panel,)),
    'riggertoolbox': (rigger_toolbox, (), (panels.RIGGERTOOLBOX_PT_Panel,)),
}

#the extras that are currently registered
active = set()

def enable(name):
    if name in active:
        return
    module, extra_menus, extra_panels = EXTRAS[name]
    module.register()
    for cls in extra_panels + extra_menus:
        register_class(cls)
    #listed with the other panels to follow them when the tab category changes
    panels.panels.extend(extra_panels)
    active.add(name)

def disable(name):
    if name not in active:
        return
    module, extra_menus, extra_panels = EXTRAS[name]
    module.unregister()
    for cls in extra_panels:
        panels.panels.remove(cls)
    for cls in extra_panels + extra_menus:
        unregister_class(cls)
    active.discard(name)

def update(name, context):
    preferences = get_preferences(context)
    if preferences is None:
        return
    if getattr(preferences, name):
        enable(name)
    else:
        disable(name)

def add_multikey(self, context):
    update('multikey', context)

def add_riggertoolbox(self, context):
    update('riggertoolbox', context)

def register():
    for name in EXTRAS:
        update(name, None)

def unregister():
    for name in tuple(active):
        disable(name)
