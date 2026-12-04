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

"""Helpers that several tools share: redraws and on-screen notifications."""

import bpy
import blf

def asset_shelf_height(context):
    '''Get the height of the asset shelf to always draw notification on top of it'''
    if context.area.type != 'VIEW_3D':
        return 0
    if context.area.regions[2].type != 'ASSET_SHELF':
        return 0
    as_height = context.area.regions[2].height
    return as_height

def draw_text_callback_px(self, context):
    '''Write a text notification during modal operators'''
    font_id = 0  # XXX, need to find out how best to get this.
    #fade in
    factor = 0.5
    # print('drawing text ', self.text)
    try:
        if not self.fade_out_start:
            alpha = (self.timer.time_duration / self.fade_duration) * factor if not self.no_timer else factor
        else:
            timer = self.timer.time_duration - self.fade_out_start
            alpha = (1 * factor) - ((timer / self.fade_duration ) * factor)
    except ReferenceError:
        return
    
    as_height = asset_shelf_height(context)
    # draw some text
    blf.position(font_id, 70, 50 + as_height, 0)
    blf.size(font_id, self.size)
    blf.color(0, 1, 1, 0, alpha)
    
    blf.draw(font_id, self.text)

def is_writable(drv, attr):
    try:
        setattr(drv, attr, getattr(drv, attr))
        return True
    except:
        return False

def find_bone_in_datapath(datapath, context):
    #iterating over the bones path from id
    for bone in context.selected_pose_bones:
        if bone.path_from_id() in datapath:
            return bone

def notification_invoke(self, context, text = 'Copy Matrix', size = 20.0):
    '''get ready and lauch the notification'''
    
    wm = context.window_manager
    self.timer = wm.event_timer_add(0.1, window=context.window)
    self.no_timer = False
    self.fade_duration = 1.0
    self.max_duration = 3
    self.text = text
    self.size = size
    self.fade_out_start = 0
    self.draw_handle = bpy.types.SpaceView3D.draw_handler_add(draw_text_callback_px, (self, context), 'WINDOW', 'POST_PIXEL')
    redraw_areas(['VIEW_3D'])

def update_notification(self, context, event, esc = False, fade_out = True):
    '''notify with a modal operator that the matrix was being copied'''
    if not hasattr(self, 'draw_handle'):
        return {'FINISHED'}
    print('update_notification')
    
    #Quit from the notification
    if event.type in {'ESC'} or esc:
        print('removing notification')
        bpy.types.SpaceView3D.draw_handler_remove(self.draw_handle, 'WINDOW')

        if context.area is not None:
            context.area.tag_redraw()
        elif hasattr(self, 'area'):
            self.area.tag_redraw()
        
        context.window_manager.event_timer_remove(self.timer)
        del self.draw_handle
        return {'FINISHED'}
    
    if event.type == 'TIMER':
        # print('timer running in the bg', self.scale, self.rotate)
        #check if the fade in finished and remove the timer
        if self.timer.time_duration >= self.fade_duration:
            self.no_timer = True
        
        redraw_areas(['VIEW_3D'])
        if fade_out:
            if self.timer.time_duration > self.max_duration and fade_out:
                bpy.types.SpaceView3D.draw_handler_remove(self.draw_handle, 'WINDOW')
                
                context.window_manager.event_timer_remove(self.timer)
                return {'FINISHED'}
            # else:
            #     redraw_areas(['VIEW_3D'])
            
            if (self.max_duration - self.timer.time_duration) <= self.fade_duration and not self.fade_out_start and fade_out:
                self.fade_out_start = self.timer.time_duration + 0.001
            
        # if self.timer.time_duration >= self.fade_duration and not self.fade_out_start:
        #     self.fade_out_start = self.timer.time_duration + 0.001
    
    return {'PASS_THROUGH'}

def redraw_areas(areas):
    for area in  bpy.context.window.screen.areas:
        if area.type in areas:
            area.tag_redraw()
