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

"""Editable Motion Path: a motion path in the viewport whose keys and handles can be moved."""

import bpy
from .state import deserialize_dict, flags
from .channels import get_bone_keyframes
from .points import get_mp_points
from .drawing import remove_draw_circle
from .settings import EditableMotionPathSettings, GoToKeyframe
from .operator import MotionPathOperator, remove_app_handlers

# What the rest of the add-on uses from this package
__all__ = (
    "deserialize_dict", "flags", "get_bone_keyframes", "get_mp_points", "remove_app_handlers",
    "remove_draw_circle",
)

classes = (MotionPathOperator, EditableMotionPathSettings, GoToKeyframe)

def register():
    
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)
    bpy.types.Scene.emp = bpy.props.PointerProperty(type = EditableMotionPathSettings, override = {'LIBRARY_OVERRIDABLE'})

def unregister():
    #A motion path that is still running must not leave its handlers behind
    remove_app_handlers()
    dns = bpy.app.driver_namespace
    for key in ('mp_dh', 'mp_df'):
        if key in dns:
            bpy.types.SpaceView3D.draw_handler_remove(dns.pop(key), 'WINDOW')
    remove_draw_circle()

    from bpy.utils import unregister_class
    for cls in classes:
        unregister_class(cls)
    del bpy.types.Scene.emp
