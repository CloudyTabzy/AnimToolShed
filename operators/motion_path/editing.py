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

"""Moving, rotating, scaling, smoothing and selecting the keys on the path."""

import bpy
import bpy_extras.view3d_utils
from .. import anim_tools
from ...core import animdata
import math
from mathutils import Vector
import numpy as np
import copy
from .state import serialize_dict
from .channels import (
    add_frame_offset, get_current_bones_keys, get_fcu_path, get_keyframe_locations, get_next_frame,
    get_previous_frame,
)
from .coords import (
    coords_2d_update, get_keyframe_coord2d, get_rotation_2d, mouse_hover_keyframe,
    unpack_hover_frame, update_keyframe_coords,
)
from .velocity import calculate_velocities
from .notifications import check_notification, get_notification_text, remove_notification
from .handles import (
    align_handles, get_distance, get_handles, get_rotation_difference, get_side_auto,
    acting_constraints, handle_share, handles_frame_remove, handles_selection_clear, key_change, keys_blocked, moves_head,
    mp_update_keyframes, settle_dropped_keys, settle_dropped_turns, still_space,
)
from .points import add_distance_to_cyclic, add_distance_to_points, update_mp_points

def filter_axis_distance(self, points, initial_coords):
    '''Filtering the X Y Z from the location while scaling or moving the keyframes'''
    if not self.scale and not self.press and not self.rotate:
        return points
    if self.filter_axis == '':
        ('cancel filtering')
        return points
    new_points = initial_coords.copy()
    axis_array =  {'X' : 0, 'Y' : 1, 'Z' : 2}
    filter_axis = self.text.split(' along world ')[1]
    for axis in filter_axis:
        i = axis_array[axis]
        new_points[i] = points[i]
    return new_points

def filter_axis_keyframes(self, event):
    
    if not self.press and not self.scale and not self.rotate:
        return False
    if event.type not in {'X', 'Y', 'Z'}:
        return False
    if event.value != 'PRESS':
        return False
    if not self.bones_selected_keyframes:
        return False
    if not any(self.hover_bone_frame.values()):
        return False
    
    axis = 'XYZ'.replace(event.type, '') if self.shift else event.type
    filter_axis = ' along world ' + axis
    
    #Remove filter axis when double click on the axis
    self.filter_axis = '' if self.filter_axis == filter_axis else filter_axis
    if ' along world ' in self.text:
        self.text = self.text.split(' along world ')[0]

    self.text = self.text + self.filter_axis

def move_rotate_scale_keyframes(self, event):
    '''Applying the G R S hotkeys'''
    # Reseting before movement, need to check if this is really necessery
    
    if event.type not in {'G','R', 'S'}:
        return False
    if event.value != 'PRESS':
        return False
    if not self.bones_selected_keyframes:
        return False
    if not any(self.hover_bone_frame.values()):
        return False
    
    obj_bonename, key, frame, selection, coord_3d = unpack_hover_frame(self)
    #if it's not in the selected keyframes then skip
    if obj_bonename in selection:
        if frame not in selection[obj_bonename]:
            return False
    else:
        return False

    #scaling and rotating need minimum of 2 selected keyframes
    if len(self.bones_selected_keyframes[obj_bonename]) < 2 and event.type in {'R', 'S'}:
        return False
    
    initialize_g_r_s(self, event.type)
    
    # Need to check if this is necessery since its already happenning on mouse presse

    initialize_points(self)
    initialize_prop_edit_coord2d(self, bpy.context, obj_bonename)

    self.initial_coord = Vector(coord_3d)
    self.grab_offset = grab_offset(self, coord_3d)
    self.prev_event_value = None

def initialize_g_r_s(self, transform):
    '''set the attribute for the operator and reset the others'''
    
    op = {'G' : 'press', 'R' : 'rotate', 'S' : 'scale'}
    if getattr(self, op[transform]):
        return

    # Setting self.press, self.rotate or self.press to be True
    setattr(self, op[transform], True)
    
def scale_points(points, pivot, scale_factor):
    direction = points - pivot
    scaled_points = pivot + direction * scale_factor
        
    return scaled_points

def zoom_keyframes(self, context, event):
    '''Zoom into selected keyframes'''
    if event.type != 'NUMPAD_PERIOD':
        return False
    if not self.bones_selected_keyframes:
        return False
    if (int(self.mouse_x), int(self.mouse_y)) not in self.coords2d_ranges:
        return False
    
    locations = get_keyframe_locations(self, self.bones_keyframes_coords)
    avg_loc = sum(locations) / len(locations)
    self.region_data.view_location = avg_loc
    max_loc = max([Vector(loc) for loc in locations])
    min_loc = min([Vector(loc) for loc in locations])
    self.region_data.view_distance = (max_loc - min_loc).length
    if self.region_data.view_distance < 1:
        self.region_data.view_distance = 1
    self.region_data.view_perspective = 'PERSP'
    return True

def grab_offset(self, coord_3d):
    '''Where the grabbed point is from the mouse, at the point's depth. A drag moves the points by how far the mouse
    travels: pressed away from the point, in reach of it, the point does not jump to the mouse'''
    under_mouse = bpy_extras.view3d_utils.region_2d_to_location_3d(self.region, self.region_data, (self.mouse_x, self.mouse_y), coord_3d)
    return Vector(coord_3d) - Vector(under_mouse)

def left_mouse_press(self, context):
    '''behavior when pressing on the left mouse either to select or initialize moving the point'''
    
    if self.ctrl or self.scale or self.rotate:
        return False
    
    if self.press:
        return True
    
    if not any(self.hover_bone_frame.values()):
        return False

    #apply the selection either to the keyframes or handles
    obj_bonename, key, frame, selection, coord_3d = unpack_hover_frame(self)

    # Initial coords when the mouse was clicking
    self.initial_coord = Vector(coord_3d)
    self.grab_offset = grab_offset(self, coord_3d)
    #Checking if shift was pressed for multiple selections
    if self.shift:
        #ADD or remove selection using shift
        if obj_bonename in selection:

            #if holding SHIFT then DESELECT the frame, remove selection and handles
            if frame in selection[obj_bonename]:
                selection[obj_bonename].remove(frame)
                if key == 'keyframe':
                    handles_frame_remove(self, obj_bonename, frame)
                if not len(selection[obj_bonename]):
                    del selection[obj_bonename]

                # When removing selection returning instead of initialzing the movement
                self.update = True
                anim_tools.redraw_areas(['VIEW_3D'])
                # Update selection into the undo system
                context.scene.emp.selected_keyframes = serialize_dict(self.bones_selected_keyframes)
                bpy.ops.ed.undo_push(message = 'Select Motion Path Keyframe')
                return True
            else:
                # Add the new keyframe to selection
                selection[obj_bonename].append(frame)
        else:
            # Add the keyframe and object to the selection
            selection.update({obj_bonename : [frame]})

    else:
        if obj_bonename in selection and frame in selection[obj_bonename]:
            # In case the frame is already selected, then it doesn't need to reset the selection
            # This is especially useful when selecting multiple keyframes and pressing to move them
            pass
        else:
            # If shift was not pressed then clear selection and create a new one
            clear_reselection(self, obj_bonename, key, frame, selection)
            
    # Initialize in order to start moving the keyframes when dragging the mouse. The handles of keys that were
    # selected already are where they are drawn
    get_handles(self, context, only_missing = True)
    coords_2d_update(self, context)

    initialize_g_r_s(self, 'G')
    initialize_points(self)
    initialize_prop_edit_coord2d(self, context, obj_bonename)

    self.prev_event_value = 'PRESS'
    self.update = True
    anim_tools.redraw_areas(['VIEW_3D'])

    # Update selection into the undo system
    context.scene.emp.selected_keyframes = serialize_dict(self.bones_selected_keyframes)
    bpy.ops.ed.undo_push(message = 'Select Motion Path Keyframe')
    
    return True

def initialize_prop_edit_coord2d(self, context, obj_bonename):
    # Get the position for the circle during proportional editing
    # Flipping the 2d coords dictionary to get the coords based on frames for the edit prop frames
    if not context.scene.emp.prop_edit:
        return
    self.bones_frames_coords2d = dict()
    for coords2d, bones_frames in self.coords2d_bones_frames.items():
        for bone, frame in bones_frames.items():
            if bone not in self.bones_frames_coords2d:
                self.bones_frames_coords2d[bone] = dict()
            self.bones_frames_coords2d[bone][frame] = coords2d

    # The frames of each path in this order, their index, and the distance on the screen from one to the next.
    # They stay the same during the drag, so they are not worked out again on every mouse move
    self.prop_edit_paths = dict()
    for bone, frames_coords2d in self.bones_frames_coords2d.items():
        frames = list(frames_coords2d.keys())
        coords = np.array([frames_coords2d[f] for f in frames])
        distances = np.linalg.norm(np.diff(coords, axis=0), axis=1).tolist()
        self.prop_edit_paths[bone] = (frames, {f: i for i, f in enumerate(frames)}, distances)

    # Getting the coord2d where the circle is going to be displayed
    frame = self.current_hover_frame[1]
    coords2d =  self.bones_frames_coords2d[obj_bonename][frame]
    self.prop_edit_mouse = coords2d

def initialize_points(self):
    """Storing all the motion path points before moving them"""
    self.initial_keyframe_coords = copy.deepcopy(self.bones_keyframes_coords)
    self.initial_bones_points = copy.deepcopy(self.bones_points)

    self.initial_handles_right = copy.deepcopy(self.bones_handles_right)
    self.initial_handles_left = copy.deepcopy(self.bones_handles_left)

def clear_reselection(self, obj_bonename, key, frame, selection):
    if key == 'keyframe':
        selection.clear()
    handles_selection_clear(self)
    selection[obj_bonename] = [frame]

def edit_motion_path_update(self, context, event):
    '''update mouse interaction with editable motion paths'''
    scene = context.scene
    if not self.coords2d_ranges:
        coords_2d_update(self, context)
            
    #if view angle is changed then update the 2d coords of the keyframess
    #or when the mouse is over another region: two regions of a view split in four can share their matrices
    if (self.prev_view_matrix != self.region_data.view_matrix or self.prev_window_matrix != self.region_data.window_matrix
            or self.prev_region != self.region.as_pointer()):
        self.prev_view_matrix = self.region_data.view_matrix.copy()
        self.prev_window_matrix = self.region_data.window_matrix.copy()
        self.prev_region = self.region.as_pointer()
        coords_2d_update(self, context)
                
    mouse_hover_keyframe(self, event)
    
    if scene.emp.smooth:
        return False
    
    move_rotate_scale_keyframes(self, event)
    filter_axis_keyframes(self, event)
    
    if event.type == self.select_mouse: #'LEFTMOUSE'
        frame_current = scene.frame_current_final

        #add or remove keyframes using Ctrl hotkey
        if event.value == 'RELEASE' and self.ctrl:
            if not self.hover_bone_frame['keyframe']:
                return True
            
            obj_bonename, frame =  next(iter(self.hover_bone_frame['keyframe'].items()))
                        
            key_frames = self.mp_bones_keys[obj_bonename]
            obj = context.view_layer.objects[obj_bonename[0]]
            if keys_blocked(self, obj):
                return True
            path, array_len = get_fcu_path(context, self.posemode, obj, obj_bonename[1])
            fcurves = animdata.assigned_fcurves(obj)

            #if there is a keyframe then remove it
            if frame in key_frames:                 
                
                #removing keyframes
                for i in range(array_len):
                    fcu = fcurves.find(data_path = path, index = i)
                    if fcu is None:
                        continue
                    for keyframe in fcu.keyframe_points:
                        if round(add_frame_offset(obj, keyframe.co[0])) == frame:
                            fcu.keyframe_points.remove(keyframe)
                            
                #deselect if selected
                if obj_bonename in self.bones_selected_keyframes:
                    if frame in self.bones_selected_keyframes[obj_bonename]:
                        self.bones_selected_keyframes[obj_bonename].remove(frame)
                        handles_frame_remove(self, obj_bonename, frame)
                self.mp_bones_keys[obj_bonename].remove(frame)
                
                #reset the motion path
                initialize_points(self)
                update_mp_points(self, context, [frame], [obj_bonename])

            else: #if there is no keyframe then add a new one
                if frame != frame_current:
                    scene.frame_set(int(frame), subframe = frame%1)
                #Offset is already applied to the frame
                obj.keyframe_insert(data_path = path, frame = frame)
                self.mp_bones_keys[obj_bonename].append(frame)
                self.mp_bones_keys[obj_bonename].sort()
                
                get_handles(self, context)

            update_keyframe_coords(self)
            calculate_velocities(self, context)

            coords_2d_update(self, context)
            self.current_bones_keys = get_current_bones_keys(self, context)
            
            scene.frame_set(int(frame_current), subframe = frame_current % 1)
            
            #update selected keyframes property serialization for undo purpose
            context.scene.emp.selected_keyframes = serialize_dict(self.bones_selected_keyframes)
            bpy.ops.ed.undo_push(message = 'Add / Remove Keyframe')
            self.update = True
            return True
        
        if event.value == 'PRESS':
            if left_mouse_press(self, context):
                return True
        
        if event.value == 'RELEASE' and (self.press or self.scale or self.rotate):
            obj_bonename, key, frame, selection, coord_3d = unpack_hover_frame(self)
            # When releasing directly after press it will cancel the movement and reselect
            if self.prev_event_value == 'PRESS':
                if not self.shift:
                    # Reselect a single frame if shift is not on
                    clear_reselection(self, obj_bonename, key, frame, selection)
                    get_handles(self, context, only_missing = True)
                    coords_2d_update(self, context)
                cancel_update(self)
                self.prev_event_value = event.value
                return True

            apply_keyframe_movement(self, context, event, key, coord_3d)
            remove_notification(self, context)

            return True
        
    elif event.type == 'MOUSEMOVE' and (self.press or self.scale or self.rotate):
        #updating only the moving keyframe

        check_notification(self, text = get_notification_text(self, context.scene.emp), size = 15)

        if add_distance_on_mouse_change(self, context, event):
            return True
                        
    #Cancel the operation, usually with RIGHTMOUSE go back to initial coordinates
    elif event.type in {self.cancel_mouse, 'ESC'} and (self.press or self.scale or self.rotate):
        cancel_update(self)
        return True
    
    elif (event.type == 'LEFT_CTRL' or event.type == 'RIGHT_CTRL'):
        
        if event.value == 'RELEASE' and self.ctrl:
            #Go out of Ctrl mode
            self.bones_allframes_coords = dict()
            self.ctrl = False

            coords_2d, bone_frame = get_keyframe_coord2d(self)
            if coords_2d in self.coords2d_bones_frames:
                #remove extra keyframes that were added during hovering with ctrl
                self.hover_bone_frame['keyframe'] = bone_frame
                bone, frame = next(iter(bone_frame.items()))
                
                #if the keyframe was added only during hovering with ctrl but not actually added, then remove it
                if frame in self.bones_keyframes_coords[bone] and frame not in self.mp_bones_keys[bone]:
                    self.bones_keyframes_coords[bone].pop(frame)
                self.coords2d_bones_frames[coords_2d].pop(bone)
                
            coords_2d_update(self, context)
            self.update = True
            anim_tools.redraw_areas(['VIEW_3D'])
            return True
        
        elif event.value == 'PRESS' and not self.ctrl:
            #Setting up adding keyframe mode
            self.ctrl = True
            self.bones_allframes_coords = dict()

            #Create self.bones_allframes_coords that is similiar to self.bones_keyframes_coords
            for obj_bonename, points in self.bones_points.items():
                for i in range(len(points)):
                    frame = i + self.avz_frame_start[obj_bonename]
                    if obj_bonename in self.bones_allframes_coords:
                        self.bones_allframes_coords[obj_bonename].update({frame : points[i]})
                    else:
                        self.bones_allframes_coords.update({obj_bonename : {frame : points[i]}})
                        
            coords_2d_update(self, context)
            coords_2d, bone_frame = get_keyframe_coord2d(self)
            if coords_2d in self.coords2d_bones_frames:
                self.hover_bone_frame['keyframe'] = bone_frame
            self.update = True
            anim_tools.redraw_areas(['VIEW_3D'])
            return True
        
    return False

def apply_keyframe_movement(self, context, event, key, coord_3d):
    ###Apply the keyframe movement, normally after release ###
    #get the new coordinates and distance from the selected frame
    #Using obj_bonename for hovered object to get the distance, and the selected_obj_bonename
    # for the  rest of the selected bones      

    #one measurement of a key's blend serves its key and its handles for the whole release
    self.blend_cache = dict()
    try:
        apply_moved_keys(self, context, event, key, coord_3d)
    finally:
        self.blend_cache = None

def apply_moved_keys(self, context, event, key, coord_3d):
    update_frames = set()
    unreached = []
    for obj_bonename, frames_distance in self.frames_distance.items():
        objname, bonename = obj_bonename
        obj = context.view_layer.objects[objname]
        if keys_blocked(self, obj):
            #the keys stay: the path and the handles go back to where they were before the drag
            self.bones_points[obj_bonename] = copy.deepcopy(self.initial_bones_points[obj_bonename])
            for handles, initial in ((self.bones_handles_right, self.initial_handles_right), (self.bones_handles_left, self.initial_handles_left)):
                if obj_bonename in initial:
                    handles[obj_bonename] = copy.deepcopy(initial[obj_bonename])
            continue
        # if we are using an object then treat the object as a bone when getting the distance
        posebone = obj.pose.bones[bonename] if self.posemode else obj
        # get the distance from the initial coords

        frames_local_distance = dict()
        #the parents and the object, when they are the same on every frame
        space = still_space(self, context, obj, posebone) if self.channels == 'HEADS' else None
        #where each key was dropped, for a bone whose constraints can move its head, or turn it on a rotation path; a
        #handle of a rotation path is drawn on the path, which it moves by a part of its change: always settled
        if key == 'keyframe':
            settle = moves_head(posebone) if self.channels == 'HEADS' else self.posemode and acting_constraints(posebone)
            dropped = {frame : Vector(self.bones_keyframes_coords[obj_bonename][frame]) for frame in frames_distance} if settle else None
        else:
            handles = self.bones_handles_right if key == 'handle_r' else self.bones_handles_left
            settle = self.channels == 'TAILS' and self.posemode
            dropped = {frame : Vector(handles[obj_bonename][frame]) for frame in frames_distance
                       if frame in handles.get(obj_bonename, {})} if settle else None
        for frame in frames_distance.keys():
            if self.channels == 'HEADS':
                local_distance = get_distance(key, self, context, posebone, obj_bonename, frame, space)
            else:
                local_distance = get_rotation_difference(key, self, context, posebone, obj_bonename, frame)
                #a handle of a rotation path is drawn on the path: it turns by what moves the curve there that much
                share = handle_share(self, obj_bonename, frame, key)
                if local_distance and share != 1.0:
                    local_distance = [value / share for value in local_distance]

            #in the NLA a key is blended with the strips: the keys move by what gives that change of the pose
            frames_local_distance[frame] = key_change(self, context, posebone, obj_bonename, frame, local_distance, key)

        #apply the coordinates and distance to all the selected keyframes and handles
        mp_update_keyframes(self, context, obj_bonename, frames_local_distance, key) #
        if settle and self.channels == 'HEADS':
            unreached += [(obj_bonename, frame) for frame in settle_dropped_keys(self, context, posebone, obj_bonename, dropped)]
        elif settle:
            unreached += [(obj_bonename, frame) for frame in settle_dropped_turns(self, context, posebone, obj_bonename, dropped, key)]
        update_frames.update(frames_distance.keys())
        
    if context.scene.frame_current_final != self.frame_current:
        context.scene.frame_set(int(self.frame_current), subframe = self.frame_current % 1)
    if unreached:
        self.report({'WARNING'}, 'Constraints kept %d key%s from where %s dropped' % (len(unreached), '' if len(unreached) == 1 else 's',
                    'it was' if len(unreached) == 1 else 'they were'))

    update_frames = sorted(update_frames)
    if update_frames:
        update_mp_points(self, context, update_frames, self.bones_selected_keyframes.keys(), key, coord_3d)
    
    update_keyframe_coords(self)
    calculate_velocities(self, context)
    self.coords2d_bones_frames = None
    coords_2d_update(self, context)
    self.initial_coord = None
    self.grab_offset = Vector()
    self.initial_keyframe_coords = dict()
    self.prev_event_value = event.value
    self.press = False
    self.scale = False
    self.rotate = False
    self.filter_axis = ''
    self.current_bones_keys = get_current_bones_keys(self, context)
    self.update = True

    context.scene.emp.selected_keyframes = serialize_dict(self.bones_selected_keyframes)
    bpy.ops.ed.undo_push(message = 'Move Motion Path Keyframe')

def smooth_motion_path_point(p0, p1, p2, p3, t=0.5):
    """Catmull-Rom interpolation between p1 and p2"""
    t2 = t * t
    t3 = t2 * t
    
    return 0.5 * (
        2.0 * p1 +
        (-p0 + p2) * t +
        (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 +
        (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )

def smooth_points(self, context, event):
    '''Running the Smooth Brush'''
    emp = context.scene.emp
    if not emp.smooth:
        if hasattr(self, 'text') and self.text == 'Smooth Brush Mode':
            remove_notification(self, context, text = 'Smooth Brush Mode')

        return False
    if not self.hover_bone_frame['keyframe']:
        return False
    
    #Add the smoothing While pressing and dragging
    obj_bonename, frame = next(iter(self.hover_bone_frame["keyframe"].items()))

    if event.type == self.select_mouse:
        if event.value == 'PRESS' and not self.smooth:
            self.frames_distance[obj_bonename] = dict()
            initialize_points(self)
            self.smooth = True
            return True
        elif event.value == 'RELEASE'and self.smooth:
            obj_bonename, key, frame, selection, coord_3d = unpack_hover_frame(self)
            apply_keyframe_movement(self, context, event, key, coord_3d)
            self.smooth = False
            return True
        
    if not self.smooth:
        return False
    
    frames_n_dist = get_smooth_frames_n_dist(self, context, obj_bonename)

    # Updating all the points while the mouse is moving and smooth is turned on
    for frame, n_dist in frames_n_dist.items():
        coord = self.bones_keyframes_coords[obj_bonename][frame]
        frames = self.mp_bones_keys[obj_bonename]
        # Use min keyframe in case of negative frames
        first_keyframe = min(self.bones_keyframes_coords[obj_bonename].keys())

        p1_frame = max(first_keyframe, get_previous_frame(frame, frames))
        p2_frame = get_next_frame(frame, frames)
        p0_frame = max(first_keyframe, get_previous_frame(p1_frame, frames))
        p3_frame = get_next_frame(p2_frame, frames)
        p0_coords = self.bones_keyframes_coords[obj_bonename][p0_frame]
        p1_coords = self.bones_keyframes_coords[obj_bonename][p1_frame]
        p2_coords = self.bones_keyframes_coords[obj_bonename][p2_frame]
        p3_coords = self.bones_keyframes_coords[obj_bonename][p3_frame]

        initial_coord = self.initial_keyframe_coords[obj_bonename][frame]
        # Using the catmull clarck algorithm
        t = (frame - p1_frame) / (p2_frame - p1_frame)

        # getting the final smooth point
        smooth_coord = smooth_motion_path_point(p0_coords, p1_coords, p2_coords, p3_coords, t)

        # Getting the new coordinates based on strength and distance from center

        new_coord = (smooth_coord - coord) * emp.smooth_strength * (1 - n_dist)

        i = round(frame - self.avz_frame_start[obj_bonename])
        self.bones_points[obj_bonename][i] += new_coord

        distance = Vector(self.bones_points[obj_bonename][i] - initial_coord)
        if obj_bonename in self.bones_handles_right:
            #get the distance from the keyframes
            if frame in self.bones_handles_right[obj_bonename]:
                self.bones_handles_right[obj_bonename][frame] = self.initial_handles_right[obj_bonename][frame] + distance
                self.bones_handles_left[obj_bonename][frame] = self.initial_handles_left[obj_bonename][frame] + distance

        self.frames_distance[obj_bonename][frame] = distance

    add_distance_to_points(self, obj_bonename, self.frames_distance[obj_bonename])
    self.update = True
    self.area.tag_redraw()
    return True

def get_smooth_frames_n_dist(self, context, obj_bonename):
    '''Get all the frames in the range of the smooth brush and their normlized distance'''
    emp = context.scene.emp

    # Getting the range around the mouse
    radius = emp.radius

    all_coords2d = np.array(list(self.coords2d_bones_frames.keys()))

    mouse_pos = np.array([self.mouse_x, self.mouse_y])
    diff = all_coords2d - mouse_pos
    dist = np.linalg.norm(diff, axis=1)
    in_range_mask = dist <= radius

    points_in_range = all_coords2d[in_range_mask]
    dist_in_range = dist[in_range_mask]

    # Normalize distances (0 at center, 1 at edge)
    norm_dist = dist_in_range / radius

    # Get the points that are in range
    points_in_range = all_coords2d[in_range_mask]
    
    # Build dict: frame -> normalized distance. The keys of other paths in range are left out
    frames_n_dist = dict()
    for coord, d in zip(points_in_range, norm_dist):
        bones_frames = self.coords2d_bones_frames[tuple(coord)]
        if obj_bonename in bones_frames:
            frames_n_dist[bones_frames[obj_bonename]] = d
    
    return frames_n_dist

def circle_select_keyframes(self, context, event):
    '''Running the Circle select Brush'''
    emp = context.scene.emp
    if not emp.select_circle:
        return False
    if not any(self.hover_bone_frame.values()):
        return False
    if any((self.press, self.rotate, self.scale)):
        return False
    
    #Add the smoothing While pressing and dragging

    key, frame = self.current_hover_frame
    obj_bonename, frame = next(iter(self.hover_bone_frame[key].items()))

    if event.type == self.select_mouse:
        if event.value == 'PRESS' and not self.select_circle:
            self.select_circle = True
            self.select_circle_changed = False
            return True
        # Turn off on release. The whole stroke is one undo step
        elif event.value == 'RELEASE'and self.select_circle:
            get_handles(self, context, only_missing = True)
            self.select_circle = False
            if self.select_circle_changed:
                context.scene.emp.selected_keyframes = serialize_dict(self.bones_selected_keyframes)
                bpy.ops.ed.undo_push(message = 'Select Motion Path Keyframes')
            return True
        
    if not self.select_circle:
        return False
    
    frames_n_dist = get_smooth_frames_n_dist(self, context, obj_bonename)

    changed = False
    for frame in frames_n_dist.keys():
        if self.shift:
            if frame in self.bones_selected_keyframes.get(obj_bonename, ()):
                self.bones_selected_keyframes[obj_bonename].remove(frame)
                changed = True

                # Remove frame from handles if existing there
                self.bones_handles_left.get(obj_bonename, {}).pop(frame, None)
                self.bones_handles_right.get(obj_bonename, {}).pop(frame, None)

        else:
            if obj_bonename in self.bones_selected_keyframes:
                if frame not in self.bones_selected_keyframes[obj_bonename]:
                    self.bones_selected_keyframes[obj_bonename].append(frame)
                    changed = True
            else:
                self.bones_selected_keyframes.update({obj_bonename : [frame]})
                changed = True

    if changed:
        self.select_circle_changed = True
        self.update = True
        self.area.tag_redraw()
    return True

def add_distance_on_mouse_change(self, context, event):
    #add the distance to all the selected keyframes or the selected handles
    obj_bonename, key, frame, selection, coord_3d = unpack_hover_frame(self)

    #get the new coordinates and distance from the selected moving keyframe: the mouse, and where the grabbed point
    #was from it when it was pressed
    loc_coord = Vector(bpy_extras.view3d_utils.region_2d_to_location_3d(self.region, self.region_data, (self.mouse_x, self.mouse_y), coord_3d))
    loc_coord += self.grab_offset
    
    if not self.press:
        locations = get_keyframe_locations(self, self.initial_keyframe_coords)
        pivot = Vector(sum(locations) / len(locations))
        
    if self.press:
        #adding text with all the detail
        axis_array = {0 : 'X', 1 : 'Y', 2 : 'Z'}
        if self.filter_axis == '':
            move_distance = loc_coord - self.initial_coord
        else:
            move_distance = (value if axis_array[i] in self.filter_axis else 0.0 for i, value in enumerate (loc_coord - self.initial_coord))
        distance_text = ' '.join(axis_array[i] + ': ' + str(round(value, 2)) for i, value in enumerate(move_distance))
        self.text = 'Move Keyframes ' + distance_text + self.filter_axis

    elif self.rotate:
        pivot_2d = bpy_extras.view3d_utils.location_3d_to_region_2d(self.region, self.region_data, pivot)
        rotation_matrix, angle = get_rotation_2d(self, context, self.initial_coord, loc_coord, pivot_2d)
        self.text = 'Rotate Keyframes ' + str(round(math.degrees(angle), 2)) + self.filter_axis
        
    elif self.scale:
        try:
            scale_factor = (loc_coord - pivot).length / (self.initial_coord - pivot).length
            self.text = 'Scale Keyframes ' + str(round(scale_factor, 2)) + self.filter_axis
        except ZeroDivisionError:
            return True
        # Check the direction using the dot product
        dot_product = (loc_coord - pivot).dot(self.initial_coord - pivot)
        dot = -1 if dot_product < 0 else 1            
        
    #add the distance to all the selected keyframes or the selected handles
    for obj_bonename in selection.keys():
        if key == 'keyframe':
            keyframes_coords = self.bones_keyframes_coords[obj_bonename]
            #get all the points from the curve of this bone
            self.frames_distance[obj_bonename] = dict()
            
            for frame, coord_3d in keyframes_coords.items():
                if frame not in selection[obj_bonename]:
                    continue
                initial_coords = Vector(self.initial_keyframe_coords[obj_bonename][frame])
                #get the index of the point based on the frame number
                i = round(frame - self.avz_frame_start[obj_bonename])
                
                if self.press:
                    # Initial coords are from the current frame, and self.initial_coords are where the mouse is hovering
                    new_coord = initial_coords + (Vector(loc_coord) - self.initial_coord)
                elif self.scale:                      
                    #scale only the initial coords and add it as a distance
                    new_coord = scale_points(initial_coords, pivot, scale_factor * dot)
                    
                elif self.rotate:
                    initial_coord_2d = bpy_extras.view3d_utils.location_3d_to_region_2d(self.region, self.region_data, initial_coords)
                    rotated_vector = (initial_coord_2d - pivot_2d) @ rotation_matrix + pivot_2d
                    new_coord = Vector(bpy_extras.view3d_utils.region_2d_to_location_3d(self.region, self.region_data, rotated_vector, coord_3d))    
                
                new_coord = filter_axis_distance(self, new_coord, initial_coords)
                
                #get the distance of the handles from the keyframe last position
                distance = Vector(new_coord - initial_coords)
                
                self.frames_distance[obj_bonename][frame] = distance
                
                #apply the keyframe scaled position
                self.bones_points[obj_bonename][i] = new_coord

                add_distance_to_cyclic(self, frame, i, obj_bonename, distance)
                
                if obj_bonename in self.bones_handles_right:
                    #get the distance from the keyframes
                    self.bones_handles_right[obj_bonename][frame] = self.initial_handles_right[obj_bonename][frame] + distance
                    self.bones_handles_left[obj_bonename][frame] = self.initial_handles_left[obj_bonename][frame] + distance

            add_distance_to_prop_edit(self, obj_bonename)
            add_distance_to_points(self, obj_bonename, self.frames_distance[obj_bonename])
                        
        else:
            distance = loc_coord - self.initial_coord

            for side in ['r', 'l']:
                move_handle_side(self, obj_bonename, distance, side, key)

    self.prev_event_value = None
    self.update = True
    self.area.tag_redraw()
    return True

def move_handle_side(self, obj_bonename, distance, side, key):
    """
    Move handles for one side using getattr for dynamic attribute access.
    
    Args:
        obj_bonename: Name of the bone object
        distance: Movement distance vector
        side: 'r' for right, 'l' for left
        key: Key parameter for get_side_auto function
    """
    # Dynamic attribute access using getattr
    handle_coords = getattr(self, f'bones_handles_{["left", "right"][side == "r"]}')[obj_bonename]
    init_handles = getattr(self, f'initial_handles_{["left", "right"][side == "r"]}')[obj_bonename]
    selected_handles = getattr(self, f'bones_selected_handles_{side}')
    opposite_handle_coords = getattr(self, f'bones_handles_{["right", "left"][side == "r"]}')[obj_bonename]
    opposite_init_handles = getattr(self, f'initial_handles_{["right", "left"][side == "r"]}')[obj_bonename]
    
    # Side-specific configuration
    auto_side_check = f'handle_{["l", "r"][side == "r"]}'
    
    # Check if any frames are selected for this bone and side
    if obj_bonename not in selected_handles:
        return
    
    selected_frames = set(selected_handles[obj_bonename])
    
    # Process only selected frames
    for frame in selected_frames:
        if frame not in handle_coords:
            continue
            
        # Skip if automatic handle should move the other side
        if get_side_auto(self, obj_bonename, frame, key) == auto_side_check:
            continue
        
        coord_3d = handle_coords[frame]
        keyframe_coord = self.bones_keyframes_coords[obj_bonename][frame]
        
        # Calculate distance length ratio
        try:
            dist_len = abs((init_handles[frame] + distance - Vector(keyframe_coord)).length / 
                          (init_handles[frame] - Vector(keyframe_coord)).length)
        except ZeroDivisionError:
            dist_len = None
        
        # Move the current side handle
        handle_coords[frame] = init_handles[frame] + distance
        
        # Handle AUTO type - align opposite handle
        if self.bones_handles_types[obj_bonename][frame] == 'AUTO':
            opposite_handle_coords[frame] = align_handles(
                opposite_init_handles[frame], 
                coord_3d, 
                Vector(keyframe_coord), 
                dist_len
            )

        if obj_bonename not in self.frames_distance:
            self.frames_distance[obj_bonename] = dict()
        self.frames_distance[obj_bonename][frame] = distance


def cancel_update(self):
    '''Cancelling the operation, moving the points to their initial position'''
    obj_bonename, key, frame, selection, coord_3d = unpack_hover_frame(self)
    if key == 'keyframe':
        self.bones_points = copy.deepcopy(self.initial_bones_points)
        update_keyframe_coords(self)
    self.bones_handles_right = self.initial_handles_right
    self.bones_handles_left = self.initial_handles_left
    del self.initial_handles_right, self.initial_handles_left, self.initial_bones_points

    self.frames_distance = dict()
    self.press = False
    self.scale = False
    self.rotate = False
    self.filter_axis = ''
    self.initial_coord = None
    self.grab_offset = Vector()
    self.initial_keyframe_coords = None
    self.update = True

    remove_notification(self, bpy.context)

def edit_prop_frames(self, obj_bonename, frame, prev_k_dist, next_k_dist):
    '''Finds the previous and next last frames of proportional editing (optimized).'''
    emp = bpy.context.scene.emp
    if not emp.prop_edit:
        return None, None

    if frame not in self.bones_frames_coords2d[obj_bonename]:
        return None, None

    if not hasattr(self, 'prop_editor'):
        self.prop_editor = ProportionalEditor()

    def reset_frame_points(frame):
        i = round(frame - self.avz_frame_start[obj_bonename])
        self.bones_points[obj_bonename][i] = self.initial_bones_points[obj_bonename][i]

    # The frames in the order of the path and the distance between consecutive frames
    frames, frame_index, distances = self.prop_edit_paths[obj_bonename]
    index = frame_index[frame]
    moved = self.frames_distance[obj_bonename]
    radius = emp.radius

    # ================================
    # Next neighbors
    # ================================
    total_dist = 0.0
    for i in range(index + 1, len(frames)):
        # If distance is already known, stop early
        if frames[i] in moved:
            break

        # Add Euclidean step distance
        total_dist += distances[i - 1]  # distance between frames[i-1] and frames[i]
        if total_dist > radius:
            reset_frame_points(frames[i])
            break

        n_dist = total_dist / radius
        next_k_dist[frames[i]] = (frame, n_dist)

    # ================================
    # Previous neighbors
    # ================================
    total_dist = 0.0
    for i in range(index - 1, -1, -1):
        if frames[i] in moved:
            break

        total_dist += distances[i]  # distance between frames[i] and frames[i+1]
        if total_dist > radius:
            reset_frame_points(frames[i])
            break

        n_dist = total_dist / radius
        prev_k_dist[frames[i]] = (frame, n_dist)

    return prev_k_dist, next_k_dist

def add_distance_to_prop_edit(self, obj_bonename):
    '''Add distance to proportional editing keyframes and add the keyframes to frames_distance'''
    emp = bpy.context.scene.emp
    if not emp.prop_edit:
        return
    prev_k_dist = dict()
    next_k_dist = dict()
    added_frames_distance = dict()
    frames_distance = self.frames_distance[obj_bonename]
    selected_frames = sorted(frames_distance.keys())

    for frame in selected_frames:
        edit_prop_frames(self, obj_bonename, frame, prev_k_dist, next_k_dist)

    # Unify the two dictionaries based on the higher value (The frame that is closer)
    for neighbor_frame in prev_k_dist.keys() | next_k_dist.keys():
        # The dict values are tuples of original frame and normalized distance, we get the tuple with the lowest distance, so the original keyframe
        frame, n_dist = min(prev_k_dist.get(neighbor_frame, (0, 1)), next_k_dist.get(neighbor_frame, (0, 1)), key=lambda x: x[1])
        if not n_dist:
            continue
        interpolated_factor = self.prop_editor.apply_interpolation(n_dist, emp.prop_edit_falloff)
        # Applying the distance to the next keyframe
        distance = frames_distance[frame]
        neighbor_distance = distance * (interpolated_factor)
    
        added_frames_distance[neighbor_frame] = neighbor_distance

    # Add the values to bones points, the actual motion path points
    for added_key, added_dist in added_frames_distance.items():
        added_i = round(added_key - self.avz_frame_start[obj_bonename])
        self.bones_points[obj_bonename][added_i] = self.initial_bones_points[obj_bonename][added_i] + added_dist

    frames_distance.update(added_frames_distance)

class ProportionalEditor:
    # Class-level constants for interpolation types
    LINEAR = "linear"
    SMOOTH = "smooth"
    SPHERE = "sphere"
    ROOT = "root"
    INVERSE_SQUARE = "inverse_square"
    SHARP = "sharp"
    CONSTANT = "constant"
    RANDOM = "random"
    
    def __init__(self):
        # Dictionary mapping interpolation types to their functions
        self.interpolation_functions = {
            'SMOOTH': self._smooth,
            'SPHERE': self._sphere,
            'ROOT': self._root,
            'INVERSE_SQUARE': self._inverse_square,
            'SHARP': self._sharp,
            'LINEAR': self._linear,
            'CONSTANT': self._constant,
            'RANDOM': self._random,
        }
    
    # Interpolation functions as methods
    def _linear(self, t):
        return 1 - t
    
    def _smooth(self, t):
        # Smooth step function: 3t² - 2t³
        return 1-(3 * t * t - 2 * t * t * t)
    
    def _sphere(self, t):
        # Spherical falloff: sqrt(1 - (1-t)²)
        return math.sqrt(1- t * t)
    
    def _root(self, t):
        # Square root falloff
        return 1- math.sqrt(t)
    
    def _inverse_square(self, t):
        # Inverse square falloff: 1 - t²
        return 1 - t * t
    
    def _sharp(self, t):
        # Sharp falloff: t⁴
        return (1 - t) * (1 - t) * (1 - t) * (1 - t)
    
    def _constant(self, t):
        # Constant falloff (step function)
        return 1.0 if t < 1.0 else 0.0
    
    def _random(self, t):
        # Random falloff
        return np.random.random() * (1 - t)
    
    def apply_interpolation(self, normalized_distance, interpolation_type):
        """
        Apply interpolation curve to normalized distance (0-1 range)
        
        Args:
            normalized_distance: float between 0-1, where 0 is at center, 1 is at edge
            interpolation_type: string matching class constants
        
        Returns:
            float: transformed distance value
        """
        # Clamp to 0-1 range
        t = max(0, min(1, normalized_distance))
        
        # Get the interpolation function from dictionary
        interpolation_func = self.interpolation_functions.get(interpolation_type) #  # Default fallback
        
        return interpolation_func(t)
