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
from mathutils import Vector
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

                # for region in self.regions:
                coords2d = bpy_extras.view3d_utils.location_3d_to_region_2d(self.region, self.region.data, coord_3d)
                blf.position(font_id, coords2d[0],coords2d[1] + 10 ,0)
                blf.size(font_id, 15)
                blf.color(0, 1, 1, 0, alpha)
                blf.draw(font_id, str(int(round(frame))) )

        # self.area.tag_redraw()

    except ReferenceError:
        return

# Function to draw the motion path
def draw_motionpath_callback_px(self, context):
    '''draw the motion path'''
    # start_time = time.perf_counter()
    emp = context.scene.emp

    check_frame_change(self, context)

    if self.update or emp.update:
        #Reset  the lines and points
        # for k, v in self.batch_handles_points.items():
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
        '''Updating the vertex and color information of motion path during iteration'''
        if not self.update and not emp.update:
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

        #iterate every 3 points, since every point has a 3 coordinate system
        for i in range(len(points)):

            #every 3 points are a vector of a frame
            frame = i + self.avz_frame_start[obj_bonename]
            #skip frames that are previous to the visual frames
            if frame < self.frame_start[obj_bonename]:
                continue
            
            if emp.frame_range == 'AROUND':
                before = self.frame_current - emp.before
                after = self.frame_current + emp.after-1
                if frame < before or frame > after:
                    continue
            
            coords = tuple(points[i])
            vertices.append(coords)
            #append keyframes for a separate shader
            if frame in keyframes or frame == hover_keyframe:
                key_vertices.append(coords)
                #paint the current frame white
                if frame == self.frame_current:
                    keyframe_color = (1.0, 1.0, 1.0, 1.0)
                else:
                    keyframe_color = pref.mp_keyframe_color #(1.0, 1.0, 0.0, 1.0)

                if hover_keyframe == frame:
                    if frame in keyframes and self.ctrl:
                        #color the keyframe blue for removal
                        keyframe_color = pref.mp_remove_color # (0.0, 0.5, 1.0, 1.0)
                    else:
                        #color the frame that is going to be added or selected as orange using hover color
                        keyframe_color = pref.mp_hover_color # (1.0, 0.4, 0.0, 1.0)
                col_keys.append(keyframe_color)
                
            # Add the keyframe selection points
            if obj_bonename in self.bones_selected_keyframes:
                if frame in self.bones_selected_keyframes[obj_bonename]:
                    # Color of the points of the selected keyframes
                    col_sel_keys.append(pref.mp_key_selection_color)
                    # col_sel_keys.append(emp.key_selection_color)
                    sel_vertices.append(coords)
                    # Add the handles selection points
                    update_handles(frame, coords, hover_handle_r, hover_handle_l)
                    
            #add the colors for the motion path lines and points
            if emp.vis_type == 'ALTERNATE':
                set_alternate_vis_type(col_lines, col_points, frame)
            elif emp.vis_type == 'BEFORE_AFTER':
                set_before_after_vis_type(col_lines, col_points, frame)
            elif emp.vis_type == 'VELOCITY':
                set_velocity_vis_type(col_lines, col_points, frame)

    def update_shaders():
        if not self.update and not emp.update:
            return
        if emp.lines:
            self.batch_line[obj_bonename] = batch_for_shader(shader, 'LINE_STRIP', {"pos": vertices, "color": col_lines})
        if emp.points:
            self.batch_points[obj_bonename] = batch_for_shader(shader_points, 'POINTS', {"pos": vertices, "color": col_points})
        
        self.batch_keyframes[obj_bonename] = batch_for_shader(shader_points, 'POINTS', {"pos": key_vertices, "color": col_keys})
        self.batch_selected[obj_bonename] = batch_for_shader(shader_points, 'POINTS', {"pos": sel_vertices, "color": col_sel_keys})
        if handles_vertices:
            self.batch_handles_points = batch_for_shader(shader_points, 'POINTS', {"pos": handles_vertices, "color": col_handles_points})
        

    for obj_bonename, points in self.bones_points.items():
        #get the set of the keyframes frame numbers
        keyframes = self.mp_bones_keys[obj_bonename]
        vertices = []
        key_vertices = []
        sel_vertices = []
        
        # keyframes_coords = dict()
        
        col_lines = []
        col_points = []
        col_keys = []
        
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
        # gpu.state.line_width_set(10)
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
        
        # if obj_bonename in self.bones_selected_keyframes:
            # for batch_selection in batch_selected_keyframes:
            #     batch_selection.draw(selected_shader)
    if self.batch_handles_lines:
        for batch_handle in self.batch_handles_lines:
            batch_handle.draw(handles_shader)
            
    # draw the points of the handles
    if self.batch_handles_points:
        self.batch_handles_points.draw(shader_points)

    self.update = emp.update = False
    
    # end_time = time.perf_counter()
    # draw_time = (end_time - start_time) * 1000  # Convert to milliseconds
    # print(f"Draw function took: {draw_time:.2f}ms")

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
        # Tools.notification_invoke(self, context, text = get_notification_text(emp), size = 20)
        dns['emp_draw_circle'] = self.draw_circle
        self.area.tag_redraw()

    elif self.draw_circle is not None and not should_draw:
        remove_draw_circle()
        self.draw_circle = None
        self.area.tag_redraw()
        if not emp.smooth:
            self.smooth = False

def draw_cube(coords, size):
    # size = (sum(context.view_layer.objects[self.obj_name].dimensions) / 3) * 0.1
    selected_coords = (
        (coords[0]-size, coords[1]-size, coords[2]-size), (coords[0]+size, coords[1]-size, coords[2]-size),
        (coords[0]-size, coords[1]+size, coords[2]-size), (coords[0]+size, coords[1]+size, coords[2]-size),
        (coords[0]-size, coords[1]-size, coords[2]+size), (coords[0]+size, coords[1]-size, coords[2]+size),
        (coords[0]-size, coords[1]+size, coords[2]+size), (coords[0]+size, coords[1]+size, coords[2]+size))
    indices = (
        (0, 1), (0, 2), (1, 3), (2, 3),
        (4, 5), (4, 6), (5, 7), (6, 7),
        (0, 4), (1, 5), (2, 6), (3, 7))
    
    return selected_coords, indices

def draw_sphere(coords, size):
    
    vertices = ((0.0, 0.40137654542922974, 0.0), (-0.10388384014368057, 0.3876999318599701, 0.0), (-0.20068827271461487, 0.34760206937789917, 0.0), (-0.2838158905506134, 0.2838158905506134, 0.0), 
    (-0.34760230779647827, 0.20068813860416412, 0.0), (-0.3876999318599701, 0.10388384014368057, 0.0), (-0.40137654542922974, 3.030309159157696e-08, 0.0), (-0.3876999318599701, -0.10388379544019699, 0.0),
    (-0.34760230779647827, -0.20068813860416412, 0.0), (-0.2838161289691925, -0.2838158905506134, 0.0), (-0.20068827271461487, -0.34760206937789917, 0.0), (-0.10388395935297012, -0.3876999318599701, 0.0), 
    (-1.5630175198566576e-07, -0.40137654542922974, 0.0), (0.10388367623090744, -0.3876999318599701, 0.0), (0.20068803429603577, -0.34760230779647827, 0.0), (0.2838158905506134, -0.2838161289691925, 0.0), 
    (0.34760206937789917, -0.20068837702274323, 0.0), (0.387699693441391, -0.10388403385877609, 0.0), (0.40137654542922974, -1.8660485068267008e-07, 0.0), (0.3876999318599701, 0.10388367623090744, 0.0), 
    (0.34760230779647827, 0.20068803429603577, 0.0), (0.2838161289691925, 0.2838158905506134, 0.0), (0.20068851113319397, 0.34760206937789917, 0.0), (0.10388415306806564, 0.387699693441391, 0.0), 
    (0.0, 2.990487502074757e-08, 0.40137654542922974), (-0.10388384014368057, 2.990487502074757e-08, 0.3876999318599701), (-0.20068827271461487, 2.990487502074757e-08, 0.34760206937789917), 
    (-0.2838158905506134, 2.990487502074757e-08, 0.2838158905506134), (-0.34760230779647827, 1.4952437510373784e-08, 0.20068813860416412), (-0.3876999318599701, 7.476218755186892e-09, 0.10388384014368057), 
    (-0.40137654542922974, 3.564938905328222e-15, 3.030309159157696e-08), (-0.3876999318599701, -7.476218755186892e-09, -0.10388379544019699), (-0.34760230779647827, -1.4952437510373784e-08, -0.20068813860416412), 
    (-0.2838161289691925, -2.990487502074757e-08, -0.2838158905506134), (-0.20068827271461487, -2.990487502074757e-08, -0.34760206937789917), (-0.10388395935297012, -2.990487502074757e-08, -0.3876999318599701),
    (-1.5630175198566576e-07, -2.990487502074757e-08, -0.40137654542922974), (0.10388367623090744, -2.990487502074757e-08, -0.3876999318599701), (0.20068803429603577, -2.990487502074757e-08, -0.34760230779647827), 
    (0.2838158905506134, -2.990487502074757e-08, -0.2838161289691925), (0.34760206937789917, -1.4952437510373784e-08, -0.20068837702274323), (0.387699693441391, -7.476218755186892e-09, -0.10388403385877609), 
    (0.40137654542922974, -1.425975562131289e-14, -1.8660485068267008e-07), (0.3876999318599701, 7.476218755186892e-09, 0.10388367623090744), (0.34760230779647827, 1.4952437510373784e-08, 0.20068803429603577), 
    (0.2838161289691925, 2.990487502074757e-08, 0.2838158905506134), (0.20068851113319397, 2.990487502074757e-08, 0.34760206937789917), (0.10388415306806564, 2.990487502074757e-08, 0.387699693441391), 
    (-2.990487502074757e-08, 1.782469452664111e-15, 0.40137654542922974), (-3.738109199957762e-08, -0.10388384014368057, 0.3876999318599701), (-4.485731253112135e-08, -0.20068827271461487, 0.34760206937789917), 
    (-5.980975004149514e-08, -0.2838158905506134, 0.2838158905506134), (-2.990487502074757e-08, -0.34760230779647827, 0.20068813860416412), (-2.990487502074757e-08, -0.3876999318599701, 0.10388384014368057), 
    (-2.990487502074757e-08, -0.40137654542922974, 3.030309159157696e-08), (-2.990487502074757e-08, -0.3876999318599701, -0.10388379544019699), (0.0, -0.34760230779647827, -0.20068813860416412), 
    (0.0, -0.2838161289691925, -0.2838158905506134), (1.4952437510373784e-08, -0.20068827271461487, -0.34760206937789917), (2.2428656265560676e-08, -0.10388395935297012, -0.3876999318599701), 
    (2.990486080989285e-08, -1.5630175198566576e-07, -0.40137654542922974), (3.738109199957762e-08, 0.10388367623090744, -0.3876999318599701), (4.485731253112135e-08, 0.20068803429603577, -0.34760230779647827), 
    (5.980975004149514e-08, 0.2838158905506134, -0.2838161289691925), (2.990487502074757e-08, 0.34760206937789917, -0.20068837702274323), (2.990487502074757e-08, 0.387699693441391, -0.10388403385877609), 
    (2.990487502074757e-08, 0.40137654542922974, -1.8660485068267008e-07), (2.990487502074757e-08, 0.3876999318599701, 0.10388367623090744), (0.0, 0.34760230779647827, 0.20068803429603577), 
    (0.0, 0.2838161289691925, 0.2838158905506134), (-1.4952437510373784e-08, 0.20068851113319397, 0.34760206937789917), (-2.2428656265560676e-08, 0.10388415306806564, 0.387699693441391))
    
    selected_coords = [(coords+Vector(vert)*size*2.5) for vert in vertices]
    
    indices = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 8], [8, 9], [9, 10], [10, 11], [11, 12], [12, 13], [13, 14], [14, 15], [15, 16], [16, 17], [17, 18], [18, 19], [19, 20], [20, 21], [21, 22], [22, 23], [0, 23], [24, 25], [25, 26], [26, 27], [27, 28], [28, 29], [29, 30], [30, 31], [31, 32], [32, 33], [33, 34], [34, 35], [35, 36], [36, 37], [37, 38], [38, 39], [39, 40], [40, 41], [41, 42], [42, 43], [43, 44], [44, 45], [45, 46], [46, 47], [24, 47], [48, 49], [49, 50], [50, 51], [51, 52], [52, 53], [53, 54], [54, 55], [55, 56], [56, 57], [57, 58], [58, 59], [59, 60], [60, 61], [61, 62], [62, 63], [63, 64], [64, 65], [65, 66], [66, 67], [67, 68], [68, 69], [69, 70], [70, 71], [48, 71]]
    
    return selected_coords, indices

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
