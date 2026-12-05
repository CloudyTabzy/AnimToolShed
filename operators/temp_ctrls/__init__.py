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

"""Temp Ctrls: temporary controllers that take over an animation and hand it back."""

from .state import SetupSession, session
from .registry import repair_override_setups
from .shapes import (
    ctrl_shape_items, get_bone_color_sets, tempctrl_shape_type, tempctrl_shapesize,
    update_bone_color,
)
from .selections import BtcSelections
from .fcurves import filter_transform, update_bake_range, update_range_type
from .removal import BakeTempCtrls, Cleanup
from .smart_keys import SmartBakeToKeys
from .chains import LinkTempChains, UnlinkChains
from .setup import child_prop, root_prop, root_update
from .fk import TempFK
from .world_space import WorldSpaceCtrls
from .empties import AddEmpties, AddEmptyCtrls, BakeToEmpties
from .ik import TempIK, add_ik_prop, pole_offset, pole_prop

# What the rest of the add-on uses from this package
__all__ = (
    "SetupSession", "add_ik_prop", "child_prop", "ctrl_shape_items", "filter_transform",
    "get_bone_color_sets", "pole_offset", "pole_prop", "repair_override_setups", "root_prop", "root_update", "session",
    "tempctrl_shape_type", "tempctrl_shapesize", "update_bake_range", "update_bone_color",
    "update_range_type",
)

classes = (WorldSpaceCtrls, AddEmptyCtrls, TempFK, TempIK, BakeToEmpties, AddEmpties, LinkTempChains, UnlinkChains,
           BtcSelections, Cleanup, BakeTempCtrls, SmartBakeToKeys)

def register():
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)

def unregister():
    from bpy.utils import unregister_class
    for cls in classes:
        unregister_class(cls)
