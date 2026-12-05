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

"""Screen coordinates of the path keys, and what is under the mouse."""

import bpy
import bpy_extras.view3d_utils
from .. import anim_tools
from mathutils import Vector
from mathutils import Matrix
import numpy as np

class HoverRanges:
    '''The parts of the screen where the mouse counts as hovering over a key or a handle:
    a square around each of them, `distance` pixels to every side.

    Only the centers are stored. A list of every pixel of every square takes about a thousand
    entries for each key at the default distance, and has to be searched on every mouse move.'''

    def __init__(self, distance = 0):
        self.distance = distance
        self.xs = []
        self.ys = []
        self.centers = None

    def add(self, x, y):
        self.xs.append(x)
        self.ys.append(y)
        self.centers = None

    def __bool__(self):
        return bool(self.xs)

    def __contains__(self, pixel):
        if not self.xs:
            return False
        if self.centers is None:
            self.centers = np.array((self.xs, self.ys), dtype = np.int64)
        x, y = pixel
        near = (np.abs(self.centers[0] - x) <= self.distance) & (np.abs(self.centers[1] - y) <= self.distance)
        return bool(near.any())

def coords_2d_update(self, context):
    '''update the 2d coordinates from the 3d coordinates, when the screen moves'''
    self.coords2d_ranges = HoverRanges(self.range_value)
    self.coords2d_bones_frames = dict()
    self.coords2d_handles_r = dict()
    self.coords2d_handles_l = dict()
    #when pressing ctrl, use all points to hover, for adding new keyframe points
    if self.ctrl:
        self.coords2d_bones_frames = coords_2d_add(self, context, self.bones_allframes_coords)
    else:
        #otherwise get only the keyframes
        self.coords2d_bones_frames = coords_2d_add(self, context, self.bones_keyframes_coords)
        #and coordinates of the handles
        if self.bones_handles_right:
            self.coords2d_handles_r = coords_2d_add(self, context, self.bones_handles_right)
            self.coords2d_handles_l = coords_2d_add(self, context, self.bones_handles_left)

def coords_2d_add(self, context, bones_frames_coords):
    '''Get all the coordinates withing the range value from keys or handles. The points of a bone are projected
    all at once, the way location_3d_to_region_2d projects one point'''
    coords2d_bones_frames = dict()
    ranges = self.coords2d_ranges
    perspective = np.array(self.region_data.perspective_matrix)
    width_half = self.region.width / 2.0
    height_half = self.region.height / 2.0
    for obj_bonename, keyframes_coords in bones_frames_coords.items():
        if not keyframes_coords:
            continue
        frames = list(keyframes_coords.keys())
        coords = np.array([keyframes_coords[frame] for frame in frames], dtype = float).reshape(-1, 3)
        projected = coords @ perspective[:, :3].T + perspective[:, 3]
        #a point behind the view has no place on the screen
        in_front = projected[:, 3] > 0.0
        w = np.where(in_front, projected[:, 3], 1.0)
        xs = width_half + width_half * (projected[:, 0] / w)
        ys = height_half + height_half * (projected[:, 1] / w)
        for frame, coord_2d, front in zip(frames, zip(xs.tolist(), ys.tolist()), in_front.tolist()):
            if not front:
                continue
            coord_x = int(coord_2d[0])
            coord_y = int(coord_2d[1])
            #continue if the coordinates are out of the screen
            if coord_x < 0 or coord_y < 0:
                continue
            # the mouse hovers over this point when it is inside the range value around it
            ranges.add(coord_x, coord_y)
            if coord_2d in coords2d_bones_frames:
                bone_frame = coords2d_bones_frames[coord_2d]
                bone_frame.update({obj_bonename : frame})
                coords2d_bones_frames.update({coord_2d : bone_frame})
            else:
                bone_frame = {obj_bonename: frame}
                coords2d_bones_frames.update({coord_2d : bone_frame})
    return coords2d_bones_frames

def get_keyframe_coord2d(self):
    '''get the coordinates frame and bone where the mouse is currently hovering'''
    mouse_x, mouse_y = int(self.mouse_x), int(self.mouse_y)
    if (mouse_x, mouse_y) in self.coords2d_ranges:

        #get both coordinates for the keyframes and for the handles
        coords2d_bones_frames = self.coords2d_bones_frames.copy()
        if self.coords2d_handles_r or self.coords2d_handles_l:
            coords2d_bones_frames.update(self.coords2d_handles_r.copy())
            coords2d_bones_frames.update(self.coords2d_handles_l.copy())

        #creating a dict with the coords and difference from mouse, using the difference as the key to find the coord.
        #The range is read once: every attribute of the operator is looked up through Blender first
        range_value = self.range_value
        coords_2d_dict = dict()
        for coord_2d, bone_frame in coords2d_bones_frames.items():
            x_diff = abs(mouse_x - int(coord_2d[0]))
            y_diff = abs(mouse_y - int(coord_2d[1]))
            #get all the coords that are inside the range
            if x_diff <= range_value and y_diff <= range_value:
                coords_2d_dict.update({(x_diff, y_diff) : coord_2d})
                
        if coords_2d_dict:
            #compare the coords in the range value to see which one is the closest to the mouse
            coord_2d_key = min(coords_2d_dict.keys())
            coord_2d = coords_2d_dict[coord_2d_key]
            return coord_2d, coords2d_bones_frames[coord_2d]
        
    return None, None

def mouse_hover_keyframe(self, event):
    '''get the property that recognizes when the mouse is hovering on a frame'''
    if self.press or self.scale or self.rotate:
        return
    if (int(self.mouse_x), int(self.mouse_y)) not in self.coords2d_ranges:
        if any(self.hover_bone_frame.values()):
            #give None to all the hover values when the mouse is out of range
            self.hover_bone_frame = {key : None for key in self.hover_bone_frame.keys()}
            self.current_hover_frame = (None, None)
            self.update = True
            anim_tools.redraw_areas(['VIEW_3D'])
        return
    
    coords_2d, bone_frame = get_keyframe_coord2d(self)

    if bone_frame is None:
        return
    
    if coords_2d in self.coords2d_bones_frames:
        self.hover_bone_frame = {key : bone_frame if key == 'keyframe' else None for key in self.hover_bone_frame.keys()}
        key = 'keyframe'
    elif coords_2d in self.coords2d_handles_r:
       self.hover_bone_frame = {key : bone_frame if key == 'handle_r' else None for key in self.hover_bone_frame.keys()}
       key = 'handle_r'
    elif coords_2d in self.coords2d_handles_l:
        self.hover_bone_frame = {key : bone_frame if key == 'handle_l' else None for key in self.hover_bone_frame.keys()}
        key = 'handle_l'

    frame = next(iter(bone_frame.values()))

    # Make sure to update the motion path ONLY when leaving the current hovered frame
    # Or getting closer to another frame, or switching from keyframe to handle
    if self.current_hover_frame[0] != key or self.current_hover_frame[1] != frame:
        self.current_hover_frame = (key, frame)
        self.update = True
        anim_tools.redraw_areas(['VIEW_3D'])


def get_rotation_2d(self, context, initial_coord, new_coord, pivot_2d):
    '''rotation the points in 2d'''
    new_coord_2d = bpy_extras.view3d_utils.location_3d_to_region_2d(self.region, self.region_data, new_coord)
    initial_coord_2d = bpy_extras.view3d_utils.location_3d_to_region_2d(self.region, self.region_data, initial_coord)
    
    vector1_2d = initial_coord_2d - pivot_2d
    vector2_2d = new_coord_2d - pivot_2d
    
    angle = vector1_2d.angle(vector2_2d)
    
    #check the direction it should rotate
    cross_product = vector1_2d.x * vector2_2d.y - vector1_2d.y * vector2_2d.x
    if cross_product > 0:
        angle *= -1
        
    rotation_matrix = Matrix.Rotation(angle, 2, 'Z')
    
    return rotation_matrix, angle

def unpack_hover_frame(self):
    for key, value in self.hover_bone_frame.items():
        if value is None:
            continue
        obj_bonename, frame = next(iter(value.items()))
        
        if key == 'keyframe':
            selection = self.bones_selected_keyframes
            coord_3d = self.bones_keyframes_coords[obj_bonename].get(frame)
        elif key == 'handle_r':
            selection = self.bones_selected_handles_r
            coord_3d = self.bones_handles_right[obj_bonename].get(frame)
        elif key == 'handle_l':
            selection = self.bones_selected_handles_l

            coord_3d = self.bones_handles_left[obj_bonename].get(frame)
        break

    return  obj_bonename, key, frame, selection, coord_3d

def in_camera_space(self, context):
    '''True when the path is baked in the space of the scene's camera, which needs a camera'''
    return self.camera_space and context.scene.camera is not None

def camera_projection(context):
    '''The matrix with which Blender bakes a path in camera space, for the scene's camera on the frame the scene is
    on: each point is where the camera of its frame sees the bone. From Blender 5.2 a point is in the camera's
    normalized device coordinates (its projection times its view); before, it was relative to the camera (its view
    only). With a lens that does not change both draw the same path'''
    scene = context.scene
    camera = scene.camera
    view = camera.matrix_world.inverted()
    if bpy.app.version < (5, 2, 0):
        return view
    render = scene.render
    projection = camera.calc_matrix_camera(context.evaluated_depsgraph_get(), x = render.resolution_x, y = render.resolution_y,
                                           scale_x = render.pixel_aspect_x, scale_y = render.pixel_aspect_y)
    return projection @ view

def project_point(matrix, point):
    clip = matrix @ Vector(point).to_4d()
    return clip.xyz / clip.w

def item_cursor_offset(self, obj_bonename):
    '''The cursor offset of an item of the path, a zero vector without one'''
    objname, bonename = obj_bonename
    obj = bpy.data.objects.get(objname)
    item = obj.pose.bones.get(bonename) if obj is not None and self.posemode else obj
    if not self.cursor_offset or item is None or 'mp_cursor_offset' not in item.keys():
        return Vector()
    return Vector(item['mp_cursor_offset'])

def camera_to_world(self, context, obj_bonename, coord):
    '''A point drawn on a path in camera space, as the world point that the camera on the frame the scene is on sees
    there: the path draws what the camera of each frame sees from where the camera of the current frame is'''
    ndc = project_point(self.display_projection, Vector(coord) - item_cursor_offset(self, obj_bonename))
    return project_point(camera_projection(context).inverted(), ndc)

def world_to_camera(self, context, obj_bonename, coord):
    '''A world point on the frame the scene is on, as a path in camera space draws it'''
    ndc = project_point(camera_projection(context), coord)
    return project_point(self.display_unprojection, ndc) + item_cursor_offset(self, obj_bonename)

def coords_cursor_offset(item, coord):
    if 'mp_cursor_offset' not in item.keys():
        return
    coord += Vector(item['mp_cursor_offset'])

def add_cursor_offset(self, context, obj_bonename, item):
    '''Currently still not applied since the motion path is having only the information of location
    Can maybe add it after including also rotations'''
    if not context.scene.emp.cursor_offset:
        if 'mp_cursor_offset' in item.keys():
            del item['mp_cursor_offset']
        return
    
    if 'mp_cursor_offset' not in item.keys():
        c_loc = context.scene.cursor.matrix.translation
        if type(item) == bpy.types.PoseBone:
            if context.scene.emp.channels == 'HEADS':
                item_loc = item.head
            else:
                item_loc = item.tail
        else:
            item_loc = item.matrix_world.translation
    
        item['mp_cursor_offset'] = c_loc - item_loc

    if in_camera_space(self, context) and obj_bonename in self.camspace_points:
        #the points in camera space are the camera's coordinates: the offset is added to the drawn points, which are
        #drawn again from those coordinates on every change of frame
        from .points import add_camera_space
        add_camera_space(self, context, obj_bonename)
        return

    distance = item['mp_cursor_offset']

    self.bones_points[obj_bonename] = self.bones_points[obj_bonename] + distance

def update_keyframe_coords(self):
    '''Updating the keyframes coords, this comes always after updating the mp points'''
    self.bones_keyframes_coords = dict()

    for obj_bonename, points in self.bones_points.items():
        keyframes = self.mp_bones_keys[obj_bonename]
        start = self.avz_frame_start[obj_bonename]
        keyframes_coords = dict()

        # Generate frame numbers as a NumPy array
        frames = np.arange(start, start + len(points))

        # Boolean mask for frames that exist in keyframes
        mask = np.isin(frames, keyframes)
        
        # Filter frames and corresponding coords
        valid_frames = frames[mask] 
        
        # Vectorized dictionary creation using zip, converting to int values to be used later with Json
        keyframes_coords = {int(f): points[i] for f, i in zip(valid_frames, valid_frames - start)}
        
        self.bones_keyframes_coords[obj_bonename] = keyframes_coords
