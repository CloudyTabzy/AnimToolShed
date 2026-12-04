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

"""The animation tools: markers, relative cursor, keyframes, matrices and rotation modes."""

import bpy
from .common import asset_shelf_height, redraw_areas
from .filters import FilterUI, filter_draw_ui, filter_name_update, filter_properties
from .markers import Markers_BakeRange, Markers_FrameRange, Markers_Retimer, draw_func
from .relative_cursor import RelativeCursor, cursor_state, relative_cursor_handlers
from .rotations import (
    ConvertRotationMode, FindRotationMode, compatible_rotation, rot_mode_to_channel,
)
from .matrices import (
    CopyMatrix, CopyRelativeMatrix, PasteMatrix, PasteRelativeMatrix, bake_frame_end_limit,
    bake_frame_start_limit, bake_range_type, clipboard, copy_paste_relative_update,
    copy_paste_world_update, paste_bone_matrix, paste_bones_matrices, reorder_bones_matrices,
    reverse_childof_constraint,
)
from .keyframes import (
    ApplyKeyframesOffset, Keyframe_Offset, SelectKeyframesOffset, ShareKeys, add_inbetween_key,
    keyed_values, keyframes_offset_slider,
)
from .blending import (
    BlendToMirroModal, InbetweenWorldMatrix, add_inbetween_worldmatrix, blend_to_mirror,
)

# What the rest of the add-on uses from this package
__all__ = (
    "add_inbetween_key", "add_inbetween_worldmatrix", "asset_shelf_height", "bake_frame_end_limit",
    "bake_frame_start_limit", "bake_range_type", "blend_to_mirror", "clipboard",
    "compatible_rotation", "copy_paste_relative_update", "copy_paste_world_update", "cursor_state",
    "filter_draw_ui", "filter_name_update", "filter_properties", "keyed_values",
    "keyframes_offset_slider",
    "paste_bone_matrix", "paste_bones_matrices", "redraw_areas", "reorder_bones_matrices",
    "reverse_childof_constraint", "rot_mode_to_channel",
)

classes = (ApplyKeyframesOffset, SelectKeyframesOffset, CopyMatrix, PasteMatrix, CopyRelativeMatrix, PasteRelativeMatrix, FilterUI,  
           ShareKeys, Markers_FrameRange, Markers_BakeRange, Markers_Retimer, BlendToMirroModal, InbetweenWorldMatrix, ConvertRotationMode, FindRotationMode,
           Keyframe_Offset, RelativeCursor)

def register():
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)
    # bpy.types.Scene.marker_frame_range = bpy.props.BoolProperty(name = "Marker Frame Range", description = "Flag when marker frame range turned on", default = False, override = {'LIBRARY_OVERRIDABLE'})
    bpy.types.DOPESHEET_HT_header.append(draw_func)

def unregister():
    from bpy.utils import unregister_class
    for cls in classes:
        unregister_class(cls)
    bpy.types.DOPESHEET_HT_header.remove(draw_func)
    #A relative cursor that is still switched on must not leave its handlers behind
    relative_cursor_handlers(add = False)
    cursor_state.clear()
