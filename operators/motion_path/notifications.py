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

"""The name of the active mode, shown in the viewport."""

import bpy
from .. import anim_tools
import blf

def draw_notification_callback(self, context):
    '''Write a text notification during modal operators'''

    font_id = 0  #  need to find out how best to get this.
    as_height = anim_tools.asset_shelf_height(context)
    # draw some text
    blf.position(font_id, 70, 20 + as_height, 0)
    blf.size(font_id, self.size)
    blf.color(0, 1, 1, 0, 1)
    
    blf.draw(font_id, self.text)

def remove_notification(self, context, text = None):
    ''' Check if notification was on and remove it '''
    if not hasattr(self, 'draw_notification'):
        return
    emp = context.scene.emp
    # Instead of removing switch to a new mode
    if any({emp.prop_edit, emp.smooth, emp.select_circle}) and emp.motion_path:
        self.text = get_notification_text(self, emp)
        self.size = 20
        self.area.tag_redraw()
        return

    if not hasattr(self, 'text'):
        return
    if text is None or self.text == text:
        bpy.types.SpaceView3D.draw_handler_remove(self.draw_notification, 'WINDOW')
        del self.draw_notification, self.text, self.size
        self.area.tag_redraw()

def check_notification(self, text, size = 15):
    '''Check if notification already exist, if yes then just update text'''
    self.text = text
    self.size = size

    if not hasattr(self, 'draw_notification') or not hasattr(self, 'text'):
        self.draw_notification = bpy.types.SpaceView3D.draw_handler_add(draw_notification_callback, (self, bpy.context), 'WINDOW', 'POST_PIXEL')
    
    #self.area.tag_redraw()

def get_notification_text(self,emp):
    # print('get notification text')

    mapping = {
    "Move Keyframes ": self.press,
    "Rotate Keyframes ": self.rotate,
    "Scale Keyframes ": self.scale,
    "Proportional Editing Mode": emp.prop_edit,
    "Smooth Brush Mode": emp.smooth,
    "Select Brush Mode": emp.select_circle
    }

    text = next(key for key, value in mapping.items() if value)

    return text
