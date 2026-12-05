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

"""Application handlers that are installed for as long as the add-on is enabled."""

import bpy
from bpy.app.handlers import persistent

from .core import library
from .core import selection
from .operators import display
from .operators import motion_path
from .operators import temp_ctrls

@persistent
def record_selection(scene, depsgraph):
    if not selection.is_paused():
        selection.record(bpy.context)

@persistent
def keep_override_properties(*args):
    '''What a Temp Ctrls setup stores on a library override is only saved when the linked rig has the property groups too'''
    library.keep_override_groups(bpy.data.objects, ('animtoolbox',), ('btc',))

@persistent
def loadanimtoolbox_pre(self, context):
    scene = bpy.context.scene
    dns = bpy.app.driver_namespace
    if scene.animtoolbox.bake_frame_range:
        scene.animtoolbox.bake_frame_range = False
    
    if scene.emp.motion_path:
        scene.emp.motion_path = False
        bpy.context.workspace.status_text_set(None)
        if 'mp_dh' in dns:
            bpy.types.SpaceView3D.draw_handler_remove(dns['mp_dh'], 'WINDOW')
            bpy.app.driver_namespace.pop('mp_dh')
        motion_path.remove_draw_circle()

    bpy.context.scene.emp.selected_keyframes = '{}'

    if 'markers_retimer_dh' in dns:
            bpy.types.SpaceView3D.draw_handler_remove(dns['markers_retimer_dh'], 'WINDOW')
            bpy.app.driver_namespace.pop('markers_retimer_dh')
    
    #remove the motion path app handlers if they are still inside
    motion_path.remove_app_handlers()

@persistent
def loadanimtoolbox_post(self, context):
    scene = bpy.context.scene
    dns = bpy.app.driver_namespace
    if scene.animtoolbox.isolate_pose_mode:
        if display.isolate_pose_mode not in bpy.app.handlers.depsgraph_update_pre:
            bpy.app.handlers.depsgraph_update_pre.append(display.isolate_pose_mode)
            
    if scene.emp.motion_path:
        scene.emp.motion_path = False
        bpy.context.workspace.status_text_set(None)
        if 'mp_dh' in dns:
            bpy.types.SpaceView3D.draw_handler_remove(dns['mp_dh'], 'WINDOW')
            bpy.app.driver_namespace.pop('mp_dh')
    # Reset keyframe selection for motion paths it is not used in window manager
    # Because it is used for undo
    bpy.context.scene.emp.selected_keyframes = '{}'

    selection.reset(bpy.context)
    #the linked rigs were read again, without the property groups of the add-on
    keep_override_properties()
    #a setup on an override whose ids the file lost (saved with the add-on switched off)
    for scene in bpy.data.scenes:
        if scene.library is None:
            temp_ctrls.repair_override_setups(scene)

def register():
    if loadanimtoolbox_pre not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(loadanimtoolbox_pre)
    if loadanimtoolbox_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(loadanimtoolbox_post)
    if keep_override_properties not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(keep_override_properties)

    if record_selection not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(record_selection)

def unregister():
    if loadanimtoolbox_pre in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(loadanimtoolbox_pre)
    if loadanimtoolbox_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(loadanimtoolbox_post)
    if keep_override_properties in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(keep_override_properties)
    if record_selection in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(record_selection)
    selection.clear()
