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

"""Proportional editing, the smooth brush and the selection brush."""

from .notifications import remove_notification
from .editing import add_distance_on_mouse_change, initialize_prop_edit_coord2d
from .drawing import update_circle_radius

def update_prop_edit(self, context, event, emp):
    # Use hotkey to toggle
    if event.type == 'O' and event.value == 'PRESS':
        emp.prop_edit = not emp.prop_edit


        if emp.prop_edit and any((self.press, self.rotate, self.scale)):
            key, frame = self.current_hover_frame
            obj_bonename, frame = next(iter(self.hover_bone_frame[key].items()))
            initialize_prop_edit_coord2d(self, context, obj_bonename)


    if not emp.prop_edit:
        if hasattr(self, 'text') and self.text == "Proportional Editing Mode":
            remove_notification(self, context, text = "Proportional Editing Mode")
        return False

    if update_circle_radius(self, context, event, emp):
        if any((self.press, self.rotate, self.scale)):  
            add_distance_on_mouse_change(self, context, event)   
        # else:
        #     self.area.tag_redraw()
        return True
    
    return False

def update_smooth(self, context, event, emp):
    if self.hover_bone_frame["keyframe"]:    
        if self.shift and event.type == 'S' and event.value == 'PRESS':
            emp.smooth = not emp.smooth
            return True
    
    if not emp.smooth:
        return False

    if update_circle_radius(self, context, event, emp):
        # self.update = True
        # context.region.tag_redraw()
        return True        

    return False

def update_select_circle(self, context, event, emp):
    if self.hover_bone_frame["keyframe"]:    
        if event.type == 'C' and event.value == 'PRESS':
            emp.select_circle = not emp.select_circle
            return True
        
    if not emp.select_circle:
        if hasattr(self, 'text') and self.text == "Select Brush Mode":
            remove_notification(self, context, text = "Select Brush Mode")
        return False
    
    if update_circle_radius(self, context, event, emp):
        return True        

    return False
