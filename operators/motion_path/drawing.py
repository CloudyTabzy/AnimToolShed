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

"""Drawing the path, its keys, handles, frame numbers and the brush circle."""

import bpy
from ...addon import ADDON_PACKAGE
import gpu
from gpu_extras.batch import batch_for_shader
import bpy_extras.view3d_utils
import math
import numpy as np
import blf
from .notifications import check_notification, get_notification_text
from .points import check_frame_change

def draw_frames_callback_px(self, context):
    '''Drawing keyframe numbers'''
    
    font_id = 0  # XXX, need to find out how best to get this.
    alpha = 0.75
    emp = context.scene.emp
    try:
        if context.area != self.area:
            return
        for obj_bonename, keyframes_coords in self.bones_keyframes_coords.items():
            for frame, coord_3d in keyframes_coords.items():
                if frame < self.frame_start[obj_bonename]:
                    continue

                # Checking if it's currently out of range when using around frame range
                if emp.frame_range == 'AROUND':
                    current_frame = context.scene.frame_current_final
                    before = current_frame - emp.before
                    after = current_frame + emp.after
                    if frame < before or frame > after-1:
                        continue

                coords2d = bpy_extras.view3d_utils.location_3d_to_region_2d(self.region, self.region.data, coord_3d)
                blf.position(font_id, coords2d[0],coords2d[1] + 10 ,0)
                blf.size(font_id, 15)
                blf.color(0, 1, 1, 0, alpha)
                blf.draw(font_id, str(int(round(frame))) )

    except ReferenceError:
        return

def gpu_array(values):
    '''Values for a vertex buffer. Blender copies the bytes of an array as they are, so it has to be float32 and
    contiguous, and an empty array has to be an empty list: Blender takes its size from the first value'''
    if not len(values):
        return []
    return np.ascontiguousarray(values, dtype = np.float32)

# Function to draw the motion path
def draw_motionpath_callback_px(self, context):
    '''draw the motion path'''
    emp = context.scene.emp

    check_frame_change(self, context)

    if self.update or emp.update:
        #Reset  the lines and points
        self.batch_handles_points = []
        self.batch_handles_lines = []
        handles_vertices = []
        col_handles_points = []

    handles_shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    pref = context.preferences.addons[ADDON_PACKAGE].preferences

    def set_alternate_vis_type(col_lines, col_points, frame):
        '''Setting the Alternating colors for the motion path'''
        if not frame % 2:
            col_lines.append(emp.color_after)
            col_points.append(emp.color_after)
        else:
            col_lines.append(emp.color_before)
            col_points.append(emp.color_before)
            
    def set_before_after_vis_type(col_lines, col_points, frame):
        '''Setting the colors for the motion path based on before and after current frame'''
        if frame > self.frame_current:
            col_lines.append(emp.color_after)
            col_points.append(emp.color_after)
        elif frame < self.frame_current:
            col_lines.append(emp.color_before)
            col_points.append(emp.color_before)
        else:
            col_lines.append((emp.color_after + emp.color_before) * 0.5)
            col_points.append((1.0, 1.0, 1.0))

    def set_velocity_vis_type(col_lines, col_points, frame):
        '''Applying the velocity colors'''
        col_lines.append(self.bones_interpolated_colors[obj_bonename][frame])
        col_points.append(self.bones_interpolated_colors[obj_bonename][frame])
    
    def update_handles(frame, coords, hover_handle_r, hover_handle_l):
        # Add the handles selection points
        if not emp.handles or not self.bones_handles_right:
            return
        #Add the handles to the selected keyframes
        if frame not in self.bones_handles_right[obj_bonename]:
            return
        handles_vertices.append(self.bones_handles_right[obj_bonename][frame])
        if hover_handle_r == frame:
            # Orange-red color when hovering over the handle points
            col_handles_points.append(pref.mp_hover_color)
        else:
            # Orange light color when not hovering
            col_handles_points.append(pref.mp_handle_color)
        
        #add the control points to the right handles
        if obj_bonename in self.bones_selected_handles_r:
            if frame in self.bones_selected_handles_r[obj_bonename]:
                col_sel_keys.append(pref.mp_handle_selection_color)
                sel_vertices.append(self.bones_handles_right[obj_bonename][frame])
                
        handles_vertices.append(self.bones_handles_left[obj_bonename][frame])
        if hover_handle_l == frame:
            # Orange-red color when hovering over the handle points
            col_handles_points.append(pref.mp_hover_color) # (1.0, 0.4, 0.2, 1.0)
        else:
            # Orange light color when not hovering
            col_handles_points.append(pref.mp_handle_color) # (1.0, 0.8, 0.2, 1.0)
            
        #add the control cage to the left handles
        if obj_bonename in self.bones_selected_handles_l:
            if frame in self.bones_selected_handles_l[obj_bonename]:
                # Adding color to selected handles
                col_sel_keys.append(pref.mp_handle_selection_color)
                sel_vertices.append(self.bones_handles_left[obj_bonename][frame])                
        #draw the line of the handles
        handles_line = [self.bones_handles_right[obj_bonename][frame]] + [coords] + [self.bones_handles_left[obj_bonename][frame]]
        self.batch_handles_lines.append(batch_for_shader(handles_shader, 'LINE_STRIP', {"pos": handles_line}))
    
        
    def update_lines_points():
        '''Updating the vertex and color information of the motion path. All the points are worked out at once
        with numpy, and the settings are read once: a Python loop over the points made every redraw slow on a
        long path'''
        nonlocal vertices, key_vertices, col_lines, col_points, col_keys
        #a path that has no batches under its name yet (a bone renamed while the tool runs) is built as well
        missing = (obj_bonename not in self.batch_keyframes or (emp.lines and obj_bonename not in self.batch_line)
                   or (emp.points and obj_bonename not in self.batch_points))
        if not self.update and not emp.update and not missing:
            return
        #setup the hover attribute with the frame value. Either hover_keyframe, hover_handle_r or hover_handle_l
        hover_keyframe = None
        hover_handle_r = None
        hover_handle_l = None
        for key, value in self.hover_bone_frame.items():
            if value is None:
                continue
            if obj_bonename in value:
                if key == 'keyframe':
                    hover_keyframe = value[obj_bonename]
                elif key == 'handle_r':
                    hover_handle_r = value[obj_bonename]
                elif key == 'handle_l':
                    hover_handle_l = value[obj_bonename]

        frame_current = self.frame_current
        #the frame of every point, skipping frames that are previous to the visual frames
        frames = np.arange(len(points)) + self.avz_frame_start[obj_bonename]
        drawn = frames >= self.frame_start[obj_bonename]
        if emp.frame_range == 'AROUND':
            before = frame_current - emp.before
            after = frame_current + emp.after-1
            drawn &= (frames >= before) & (frames <= after)
        frames = frames[drawn]
        vertices = points[drawn]

        #keyframes get a separate shader
        is_key = np.isin(frames, keyframes)
        if hover_keyframe is not None:
            is_key |= frames == hover_keyframe
        key_frames = frames[is_key]
        key_vertices = vertices[is_key]
        col_keys = np.empty((len(key_frames), 4))
        col_keys[:] = pref.mp_keyframe_color
        #paint the current frame white
        col_keys[key_frames == frame_current] = (1.0, 1.0, 1.0, 1.0)
        if hover_keyframe is not None:
            if hover_keyframe in keyframes and self.ctrl:
                #color the keyframe blue for removal
                col_keys[key_frames == hover_keyframe] = pref.mp_remove_color
            else:
                #color the frame that is going to be added or selected as orange using hover color
                col_keys[key_frames == hover_keyframe] = pref.mp_hover_color

        # Add the keyframe selection points, and the handles of the selected keyframes
        if obj_bonename in self.bones_selected_keyframes:
            key_selection_color = pref.mp_key_selection_color
            for i in np.flatnonzero(np.isin(frames, self.bones_selected_keyframes[obj_bonename])):
                coords = tuple(vertices[i])
                col_sel_keys.append(key_selection_color)
                sel_vertices.append(coords)
                update_handles(frames[i].item(), coords, hover_handle_r, hover_handle_l)

        #the colors for the motion path lines and points
        color_after = np.array(emp.color_after)
        color_before = np.array(emp.color_before)
        if emp.vis_type == 'ALTERNATE':
            col_lines = np.where((frames % 2 == 0)[:, None], color_after, color_before)
            col_points = col_lines
        elif emp.vis_type == 'BEFORE_AFTER':
            col_lines = np.empty((len(frames), 3))
            col_lines[frames > frame_current] = color_after
            col_lines[frames < frame_current] = color_before
            on_current = frames == frame_current
            col_lines[on_current] = (color_after + color_before) * 0.5
            col_points = col_lines.copy()
            col_points[on_current] = (1.0, 1.0, 1.0)
        elif emp.vis_type == 'VELOCITY':
            interpolated_colors = self.bones_interpolated_colors[obj_bonename]
            col_lines = np.array([interpolated_colors[frame] for frame in frames.tolist()]).reshape(-1, 3)
            col_points = col_lines

    def update_shaders():
        if not self.update and not emp.update:
            return
        if emp.lines:
            self.batch_line[obj_bonename] = batch_for_shader(shader, 'LINE_STRIP', {"pos": gpu_array(vertices), "color": gpu_array(col_lines)})
        if emp.points:
            self.batch_points[obj_bonename] = batch_for_shader(shader_points, 'POINTS', {"pos": gpu_array(vertices), "color": gpu_array(col_points)})
        
        self.batch_keyframes[obj_bonename] = batch_for_shader(shader_points, 'POINTS', {"pos": gpu_array(key_vertices), "color": gpu_array(col_keys)})
        self.batch_selected[obj_bonename] = batch_for_shader(shader_points, 'POINTS', {"pos": sel_vertices, "color": col_sel_keys})
        if handles_vertices:
            self.batch_handles_points = batch_for_shader(shader_points, 'POINTS', {"pos": handles_vertices, "color": col_handles_points})
        

    for obj_bonename, points in self.bones_points.items():
        #get the set of the keyframes frame numbers
        keyframes = self.mp_bones_keys[obj_bonename]
        vertices = key_vertices = None
        sel_vertices = []
        
        col_lines = col_points = col_keys = None
        
        col_sel_keys = []

        update_lines_points()
        
        # Make the motion path occluding object or not using the infront option
        if emp.infront:
            gpu.state.depth_test_set('NONE')
        else:
            gpu.state.depth_test_set('LESS_EQUAL')

        #Create all the shaders
        if emp.vis_type == 'BEFORE_AFTER':
            shader = gpu.shader.from_builtin("POLYLINE_SMOOTH_COLOR")
        else:
            shader = gpu.shader.from_builtin("POLYLINE_FLAT_COLOR")

        shader_points = gpu.shader.from_builtin("POINT_FLAT_COLOR")

        update_shaders()

        #draw the path and lines
        shader.bind()
        shader_points.bind()
        gpu.state.point_size_set(emp.frame_size)
        region = self.region
        viewport_size = (region.width, region.height)
        # Set width of the lines
        shader.uniform_float("viewportSize", viewport_size)
        shader.uniform_float("lineWidth", emp.thickness)

        if emp.lines:
            self.batch_line[obj_bonename].draw(shader)
        if emp.points:
            self.batch_points[obj_bonename].draw(shader_points)
        
        gpu.state.point_size_set(emp.keyframe_size*2)
        self.batch_selected[obj_bonename].draw(shader_points)

        gpu.state.point_size_set(emp.keyframe_size)
        self.batch_keyframes[obj_bonename].draw(shader_points)

        #draw selected keyframes box controller and handles
        handles_shader.bind()
        handles_shader.uniform_float("viewportSize", viewport_size)
        handles_shader.uniform_float("color", (1, 1, 1, 1))
        handles_shader.uniform_float("lineWidth", 1.0)
        
    if self.batch_handles_lines:
        for batch_handle in self.batch_handles_lines:
            batch_handle.draw(handles_shader)
            
    # draw the points of the handles
    if self.batch_handles_points:
        self.batch_handles_points.draw(shader_points)

    self.update = emp.update = False
    
def update_circle_radius(self, context, event, emp):
    '''Updating radius when F hotkey is pressed'''

    self.middlemouse = event.type
    region = self.region
    if self.mouse_x != (event.mouse_x - region.x) or self.mouse_y != (event.mouse_y - region.y):
        self.region.tag_redraw()

    if event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
        if any((self.press, self.rotate, self.scale, self.smooth)):    
            if event.type == 'WHEELUPMOUSE':
                emp.radius -= 2
                return True
            elif event.type == 'WHEELDOWNMOUSE':
                emp.radius += 2

                return True

    if event.type == 'F' and event.value == 'PRESS' and not self.change_radius:
        # Entering change radius mode
        self.prev_mouse_x = event.mouse_x
        # In case of cancelling
        self.init_radius = emp.radius
        self.change_radius = True
    elif event.type == self.select_mouse and event.value == 'RELEASE' and self.change_radius:
        # Confirm the Radius size
        self.change_radius = False
        del self.prev_mouse_x
        del self.init_radius
        self.area.tag_redraw()
    elif event.type == self.cancel_mouse and event.value == 'RELEASE' and self.change_radius:
        # Cancel the Radius size
        emp.radius = self.init_radius
        self.change_radius = False
        del self.prev_mouse_x
        del self.init_radius
        self.update = True
        self.region.tag_redraw()

    if not self.change_radius:
        return False

    if self.prev_mouse_x > event.mouse_x:
        emp.radius -= 2
        
    if self.prev_mouse_x < event.mouse_x:
        emp.radius += 2

    self.prev_mouse_x = event.mouse_x
    

    return True

def draw_circle(self, context):
    """Create a 2D circle batch"""
    # Drawing only during keyframe operation
    try:
        emp = context.scene.emp
        if not any({emp.prop_edit, emp.smooth, emp.select_circle}):
            return
        
        if self.middlemouse == 'MIDDLEMOUSE':
            return

        if emp.prop_edit and any((self.press, self.rotate, self.scale)):
            circle_x = self.prop_edit_mouse[0]
            circle_y =self.prop_edit_mouse[1]              
        else:
            circle_x = self.mouse_x
            circle_y = self.mouse_y

        pref = context.preferences.addons[ADDON_PACKAGE].preferences
        if any((self.press, self.rotate, self.scale, self.smooth, self.change_radius)):
            color = pref.mp_brush_active
        elif self.hover_bone_frame.get('keyframe') is not None:
            color = pref.mp_brush_hover
        else:
            color = pref.mp_brush_disabled

        segments=16

        vertices = []
        for i in range(segments+1):
            angle = 2.0 * math.pi * i / segments
            x = circle_x + emp.radius * math.cos(angle)
            y = circle_y + emp.radius * math.sin(angle)
            vertices.append((x, y))
        
        self.circle_shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        self.circle_batch = batch_for_shader(self.circle_shader, 'LINE_LOOP', {"pos": vertices})

        # Enable blending and set line width
        gpu.state.blend_set('ALPHA')
        gpu.state.line_width_set(2.0)
        
        # Draw circle
        self.circle_shader.bind()
        self.circle_shader.uniform_float("color", color)
        self.circle_batch.draw(self.circle_shader)

    except ReferenceError:
        remove_draw_circle()
        return

def remove_draw_circle():
    dns = bpy.app.driver_namespace
    if 'emp_draw_circle' in dns:
        draw_prop_edit_handler = dns['emp_draw_circle']
        bpy.types.SpaceView3D.draw_handler_remove(draw_prop_edit_handler, 'WINDOW')
        dns.pop('emp_draw_circle')

def add_remove_draw_circle(self, context):
    """Start the mouse circle drawing"""
    emp = context.scene.emp
    dns = bpy.app.driver_namespace

    should_draw = any({emp.prop_edit, emp.smooth, emp.select_circle})
    if self.draw_circle is None and should_draw:
        remove_draw_circle()
        # Add draw handler for 2D drawing
        self.draw_circle = bpy.types.SpaceView3D.draw_handler_add(
            draw_circle, (self, context, ), 'WINDOW', 'POST_PIXEL'
        )
        check_notification(self, text = get_notification_text(self, emp), size = 20)
        dns['emp_draw_circle'] = self.draw_circle
        self.area.tag_redraw()

    elif self.draw_circle is not None and not should_draw:
        remove_draw_circle()
        self.draw_circle = None
        self.area.tag_redraw()
        if not emp.smooth:
            self.smooth = False



def remove_draw_handlers(self):
    '''Remove motion path drawing and frames drawing'''
    dns = bpy.app.driver_namespace
    if hasattr(self, '_handle'):
        bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
        del self._handle
    if hasattr(self, 'draw_frames'):
        bpy.types.SpaceView3D.draw_handler_remove(self.draw_frames, 'WINDOW')
        del self.draw_frames

    if 'mp_dh' in bpy.app.driver_namespace:
        dns.pop('mp_dh')
    if 'mp_df' in bpy.app.driver_namespace:
        dns.pop('mp_df')

    remove_draw_circle()

    self.mp_vis = False
