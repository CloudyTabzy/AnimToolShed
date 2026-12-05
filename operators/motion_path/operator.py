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

"""The modal operator that runs the motion path, with its start and its teardown."""

import bpy
from ...addon import ADDON_PACKAGE
from .. import anim_tools
from ...core import library
import traceback
from mathutils import Vector
from .state import deserialize_dict, flags
from .channels import (
    get_current_bones_keys, get_frame_range, get_layer_properties, get_mp_items, turn_nfr_on,
    update_avz_frame_start,
)
from .coords import HoverRanges, coords_2d_update, update_keyframe_coords
from .velocity import calculate_velocities
from .notifications import remove_notification
from .handles import get_handles, mp_handles_on_off
from .points import get_cyclic_modifiers, get_mp_points
from .editing import circle_select_keyframes, edit_motion_path_update, smooth_points, zoom_keyframes
from .drawing import (
    add_remove_draw_circle, draw_frames_callback_px, draw_motionpath_callback_px,
    remove_draw_handlers,
)
from .modes import update_prop_edit, update_select_circle, update_smooth
from .watch import (
    check_bone_names, clear_frame_range_owner, clear_names_owner, compare_bone_keys,
    compare_obj_layers, mp_frame_range_change, mp_set_handle_type, mp_set_interpolation,
    subscribe_to_names, subscribe_to_scene_frame_range,
)
from .settings import apply_display_defaults, check_velocity_update

def mp_value_update(scene, depsgraph):
    '''dependency handler to use to avoid modal operator repeating on every mouse move, 
    updating only on action change'''
    # Check if any animation data was updated
    for update in depsgraph.updates:
        # Check if this update is specifically about animation data
        if hasattr(update.id, 'bl_rna'):
            # Check for Action updates
            if isinstance(update.id, bpy.types.Action):
                flags.anim_update = True

        if hasattr(update.id, 'animation_data') and update.id.animation_data:
            if update.id.animation_data.nla_tracks:
                flags.layers_update = True

def mp_redo_update(self, context):
    '''dependency handler to use during redo'''
    flags.undo = True

def mp_undo_update(self, context):
    '''dependency handler to use during undo'''
    flags.undo = True

def mp_undo_check(self, context):
    if not flags.undo:
        return False
    flags.undo = False
    
    if len(context.scene.emp.selected_keyframes):
        self.bones_selected_keyframes = deserialize_dict(context.scene.emp.selected_keyframes)
    else:
        self.bones_selected_keyframes = {}
        
    if not self.mp_bone_names:
        return False
    
    #get all the items of the motion path using the bone or object names, since it's getting broken when using undo
    get_mp_items(self)
    
    get_mp_points(self, context)
    update_keyframe_coords(self)
    #the keys can be back where they were before an edit, and the selection with them
    get_handles(self, context)
    calculate_velocities(self, context)
    self.update = True
    return True

def left_out_message(items):
    '''Why the motion path leaves out these items, for the user'''
    reasons = dict()
    for item in items:
        obj = item.id_data
        reasons.setdefault(obj, [library.blocked(obj), 0])[1] += 1
    parts = []
    for obj, (reason, count) in reasons.items():
        if isinstance(items[0], bpy.types.PoseBone):
            parts.append('%d bone%s of "%s". %s' % (count, '' if count == 1 else 's', obj.name, reason))
        else:
            parts.append(reason)
    return 'The motion path leaves out what it cannot change: ' + '; '.join(parts)

# Operator with modal and draw handler
class MotionPathOperator(bpy.types.Operator):
    
    """Show the motion path of the selection, with keys and handles that can be dragged in the viewport to change the animation. Press again to stop"""
    bl_idname = "object.motion_path_operator"
    bl_label = "Editable Motion Path"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        if context.scene.emp.motion_path:
            return True
        if not context.selected_objects:
            cls.poll_message_set("Select the objects or bones to show the path of")
            return False
        return library.poll(cls, context)
    
    @property
    def range_value(self):
        #the range distance around the keyframes for hovering, getting a dynamic value
        return bpy.context.preferences.addons[ADDON_PACKAGE].preferences.keyframes_range
    
    def invoke(self, context, event):
        emp = context.scene.emp

        #The button is a toggle, the running operator stops in its next modal step
        if emp.motion_path:
            emp.motion_path = False
            return {'CANCELLED'}

        negative_frames = context.preferences.edit.use_negative_frames
        try:
            return self.start(context, event)
        except Exception as e:
            #Nothing of a start that failed halfway is left behind
            traceback.print_exc()
            emp.motion_path = False
            quit_mp(self, context)
            context.preferences.edit.use_negative_frames = negative_frames
            self.report({'ERROR'}, str(e) + '. The Motion Path could not start')
            return {'CANCELLED'}

    def start(self, context, event):
        '''Collect the animation of the selection and start drawing. Raises when something is missing'''
        scene = context.scene
        emp = scene.emp

        if context.selected_pose_bones is None and context.selected_objects is None:
            emp.motion_path = False
            return {'CANCELLED'}
        emp.motion_path = True
        apply_display_defaults(emp, context.preferences.addons[ADDON_PACKAGE].preferences)


        flags.undo = False
        flags.handle_type = None
        flags.interpolation = None
        
        self.window = context.window        
        self.show_overlays = True
        #Check if we use motion path in pose mode or object mode
        self.posemode = True if context.selected_pose_bones else False
        #Notify when it's turned off because of overlay or object mode
        self.mp_vis = check_mp_vis_off(self, context)

        self.area = context.area
        self.region = context.region
        self.region_data = context.region_data
        # Create multiple regions incase of multiple viewports for the frame number drawing
        self.regions = []
        self.window = context.window

        self.press = False #boolean turned on while pressing and moving a keyframe
        self.shift = False
        self.ctrl = False
        self.scale = False
        self.rotate = False
        self.filter_axis = ''
        self.smooth = False
        self.select_circle = False
        self.change_radius = False

        region = context.region
        self.mouse_x = event.mouse_x - region.x
        self.mouse_y = event.mouse_y - region.y

        # Draw only during update
        self.update = False
        self.channels = emp.channels if self.posemode else 'HEADS'
        self.cursor_offset = emp.cursor_offset
        self.camera_space = emp.camera_space

        # Using this variable to update the draw only once during hover
        self.current_hover_frame = (None, None)
        self.hover_bone_frame = {'keyframe': None, 'handle_r' : None, 'handle_l' : None} #get the bone and frame of the keyframe that change color while hovering

        #check for right or left mouse selection
        preferences = context.window_manager.keyconfigs.default.preferences
        if preferences:
            self.select_mouse = preferences.select_mouse + 'MOUSE'
            self.cancel_mouse = 'RIGHTMOUSE' if self.select_mouse == 'LEFTMOUSE' else 'LEFTMOUSE'
        else:
            self.select_mouse, self.cancel_mouse = 'LEFTMOUSE', 'RIGHTMOUSE'
        
        self.prev_event_value = None # records the previous mouse event to see if it was just a click and release for selecting
        self.initial_coord = None #the starting point of the coords when starting to move them with g or mouse press
        self.grab_offset = Vector() #where the grabbed point is from the mouse when the move starts
        self.blend_cache = None #the blends of keys measured during a release
        self.prev_view_matrix = context.region_data.view_matrix.copy() #caluclating 2d coordinates only when view and window matrixchange
        self.prev_window_matrix = context.region_data.window_matrix.copy()
        self.prev_region = context.region.as_pointer()
        
        self.items = context.selected_pose_bones if self.posemode else context.selected_objects
        
        #get rid of the items that don't have animation data
        self.items = [item for item in self.items if item.id_data.animation_data]
        #and of the items whose keys cannot be changed: Blender does not save keys of linked data, and does not
        #calculate the path of a linked object
        left_out = [item for item in self.items if not library.can_change(item.id_data)]
        self.items = [item for item in self.items if library.can_change(item.id_data)]

        if not self.items:
            emp.motion_path = False
            if left_out:
                self.report({'WARNING'}, left_out_message(left_out))
            else:
                self.report({'INFO'}, 'The selection has no animation to draw a motion path for')
            return {'CANCELLED'}
        if left_out:
            self.report({'WARNING'}, left_out_message(left_out))

        #Only once it is certain that the tool starts
        add_app_handlers()

        self.frame_range_type = emp.frame_range

        self.use_preview_range = scene.use_preview_range
        
        # Using this to compare with the properties if they changed
        self.frame_start = dict()
        self.frame_end = dict()
        
        # extra start property incase we need to calculate the path before the official start
        # if frame start is between two keyframes, then it will start from the previous keyframe
        self.avz_frame_start = dict()
        
        #All the points of the motion path per bone
        self.bones_points = dict()
        # Points in camera space
        self.camspace_points = dict()
        #All the coordinates of the keyframes per bone, it has a sub dictionary of keyframes_coords with the frame number and it's coordinates
        self.bones_keyframes_coords = dict()
        #a copy of the keyframe coords before they start to move
        self.initial_keyframe_coords = None
        #Dictionary to use the frames and distance from initial coords per bone/object
        self.frames_distance = dict()
        #check mark which bones are cyclic
        self.bones_cyclic = dict()
        #coordinates for all the frames when using the coordinates
        self.bones_allframes_coords = dict()
        #The 2D coordinates of the keyframes per bone, , it has a sub dictionary of keyframes_coords with the frame number and it's coordinates
        self.coords2d_bones_frames = dict()
        #The 2D coordinates of the keyframes per bone, , it has a sub dictionary of handles coords with the frame number and it's coordinates
        self.coords2d_handles_r = dict()
        self.coords2d_handles_l = dict()
        
        self.coords2d_ranges = HoverRanges()
        #Dictionary of selected bones and the frame numbers of the selected keyframes
        self.bones_selected_keyframes = dict() 
        self.bones_selected_handles_r = dict()
        self.bones_selected_handles_l = dict()
        
        #dictinary of bones, frames and the handles coordinates
        self.bones_handles_right = dict()
        self.bones_handles_left = dict()
        self.mp_handles = emp.handles
        #dictinary of bones, keyframe frames and handles frames
        self.bones_handles_frames = dict()
        #dictinary of bones, keyframe frames and handles types
        self.bones_handles_types = dict()
        #dictinary of bones, handles frames and the handles coordinates
        self.mp_bones_keys = dict()    
            
        self.mp_bone_names = []

        # Setting up the dictionaries for the shader containers
        self.batch_line = dict()
        self.batch_points = dict()
        self.batch_keyframes = dict()
        self.batch_selected = dict()
        self.draw_circle = None

        nfr = context.preferences.edit.use_negative_frames
            
        for item in self.items:
            obj_bonename = (item.id_data.name, item.name)
            self.mp_bone_names.append(obj_bonename)

            obj = item.id_data

            if self.posemode:
                avz_mp = obj.pose.animation_visualization.motion_path
            else:
                avz_mp = obj.animation_visualization.motion_path

            avz_mp.range ='KEYS_ALL' if emp.frame_range == 'AROUND' else emp.frame_range

            #Camera space relevant only from version 4.1 - currently disabled
            if hasattr(avz_mp, 'bake_in_camera_space'):
                if avz_mp.bake_in_camera_space:
                    avz_mp.bake_in_camera_space = False

            #assign the frame range per object
            frame_start, frame_end = get_frame_range(scene, obj)
            self.frame_start.update({obj_bonename : frame_start})
            self.frame_end.update({obj_bonename : frame_end})
            update_avz_frame_start(self, context, obj_bonename)
            
            #Negative frame range, needs to be checked in case frame start is minus
            turn_nfr_on(context.preferences, self.avz_frame_start[obj_bonename])

            avz_mp.frame_start, avz_mp.frame_end = self.avz_frame_start[obj_bonename], frame_end

            #store bone names in case they were changed
            item['atb_mp_name'] = item.name
            item.id_data['atb_mp_name'] = item.id_data.name

            get_cyclic_modifiers(self, context, obj, obj_bonename)

        self.current_selected_items = context.selected_pose_bones if self.posemode else context.selected_objects
        self.frame_current = scene.frame_current_final
        
        self.current_bones_keys = get_current_bones_keys(self, context)
        self.obj_layer_properties = get_layer_properties(self.items)

        flags.anim_update = True
        flags.layers_update = False
        flags.frame_range_update = False
        flags.names_update = False
        subscribe_to_names(emp)

        if emp.frame_range == 'SCENE':
            subscribe_to_scene_frame_range(scene)

        get_mp_points(self, context)
        update_keyframe_coords(self)
        if emp.vis_type == 'VELOCITY':
            flags.velocity_update = False
            calculate_velocities(self, context)
        #return negative frame range to what it was
        if context.preferences.edit.use_negative_frames != nfr: 
            context.preferences.edit.use_negative_frames = nfr

        #If overlays are turned off then skip drawing
        if self.mp_vis: 
            self._handle = bpy.types.SpaceView3D.draw_handler_add(draw_motionpath_callback_px, (self, context,), 'WINDOW', 'POST_VIEW')
            dns = bpy.app.driver_namespace
            dns['mp_dh'] = self._handle
            if emp.display_frames:
                self.draw_frames = bpy.types.SpaceView3D.draw_handler_add(draw_frames_callback_px, (self, context,), 'WINDOW', 'POST_PIXEL')
                dns['mp_df'] = self.draw_frames
            coords_2d_update(self, context)
            
            self.update = True
            self.area.tag_redraw()

        bpy.ops.ed.undo_push(message = 'Initialize Motion Path')
        #The last step: once the modal handler is added the operator has to keep running
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    
    
    def modal(self, context, event):
        
        emp = context.scene.emp
        #Quit the draw handler
        if not emp.motion_path:
            quit_mp(self, context) 
            return {'FINISHED'}
        
        if not self.mp_vis:
            check_mp_vis_on(self, context)
            return {'PASS_THROUGH'}
        
        
        try:
            
            if mp_undo_check(self, context):
                return {'PASS_THROUGH'}
            
            if check_bone_names(self, context):
                return {'PASS_THROUGH'}

            self.info(context, event)

            if compare_bone_keys(self,context, event):
                return {'PASS_THROUGH'}
            
            compare_obj_layers(self, context, event)

            if mp_frame_range_change(self, context):
                return {'PASS_THROUGH'}
            
            if not self.find_area_under_mouse(context, event):
                return {'PASS_THROUGH'}
            
            if update_prop_edit(self, context, event, emp):
                return{'RUNNING_MODAL'}
            if update_smooth(self, context, event, emp):
                return{'RUNNING_MODAL'}
            if update_select_circle(self, context, event, emp):
                return{'RUNNING_MODAL'}

            region = self.region
            self.mouse_x = event.mouse_x - region.x
            self.mouse_y = event.mouse_y - region.y
            if check_velocity_update(self, context):
                return {'PASS_THROUGH'}

            #in case the draw handler stopped when the armature went out of edit mode
            dns = bpy.app.driver_namespace
            if not hasattr(self, '_handle'):
                self._handle = bpy.types.SpaceView3D.draw_handler_add(draw_motionpath_callback_px, (self, context,), 'WINDOW', 'POST_VIEW')
                dns['mp_dh'] = self._handle
                self.update = True
                self.area.tag_redraw()

            #Add or remove frame numbers depending on the options
            if emp.display_frames and not hasattr(self, 'draw_frames'):
                self.draw_frames = bpy.types.SpaceView3D.draw_handler_add(draw_frames_callback_px, (self, context,), 'WINDOW', 'POST_PIXEL')
                dns['mp_df'] = self.draw_frames
            if not emp.display_frames and hasattr(self, 'draw_frames'):
                if hasattr(self, 'draw_frames'):
                    bpy.types.SpaceView3D.draw_handler_remove(self.draw_frames, 'WINDOW')
                    del self.draw_frames
                if 'mp_df' in dns:
                    dns.pop('mp_df')

            if not check_mp_vis_off(self, context):
                self.mp_vis = False
                remove_draw_handlers(self)
                self.area.tag_redraw()
                return{'PASS_THROUGH'}
            
            add_remove_draw_circle(self, context)
            
            if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'}:
                self.shift = event.value == 'PRESS'
            else:
                #every event carries the shift key: it can be pressed, or let go, outside the view
                self.shift = event.shift
            
            if zoom_keyframes(self, context, event):
                return {'RUNNING_MODAL'}
            
            if circle_select_keyframes(self, context, event):
                return {'RUNNING_MODAL'}
            
            if smooth_points(self, context, event):
                return {'RUNNING_MODAL'}
            
            if edit_motion_path_update(self, context, event):
                return {'RUNNING_MODAL'}
            
            if self.press or self.scale or self.rotate:
                return {'RUNNING_MODAL'}
            
            #check if the bone selection was changed
            selected_items = context.selected_pose_bones if self.posemode else context.selected_objects
            if self.current_selected_items != selected_items:
                #need to checek this condition
                if selected_items not in self.current_selected_items:
                    self.current_selected_items = selected_items
                    self.current_bones_keys = get_current_bones_keys(self, context)
                    return {'PASS_THROUGH'}
                
                self.current_selected_items = context.selected_pose_bones
                return {'PASS_THROUGH'}
            
            flags.anim_update = False
            
            mp_handles_on_off(self, context)
                
            if mp_set_handle_type(self, context, event):
                return {'PASS_THROUGH'}
            mp_set_interpolation(self, context, event)
            check_property_change(self, context)

            return {'PASS_THROUGH'}
        
        except Exception as e:
            context.scene.emp.motion_path = False
            quit_mp(self, context) 
            self.report({'ERROR'}, str(e) + '. Quitting Motion Paths')
            traceback.print_exc()
            return {'CANCELLED'}

    def info(self, context, event):
        
        def draw_status(drawself, context):
            row = drawself.layout.row(align=True)
            if any((self.press, self.rotate, self.scale)):
                row.label(text=" or",icon="EVENT_ESC")
                row.label(text=" Cancel operation", icon="MOUSE_RMB")
                row.label(text="", icon="EVENT_X")
                row.label(text="", icon="EVENT_Y")
                row.label(text=" Lock an axis", icon="EVENT_Z")
                row.separator()
                row.label(text=" Proportional Editing", icon="EVENT_O")
            elif context.scene.emp.smooth:
                row.label(text="Smooth brush   ")
                row.label(text=" Change Radius", icon="EVENT_F")
                row.separator()
                row.label(icon="KEY_SHIFT")
                row.label(text=" Turn Off Smooth Keyframes", icon="EVENT_S")
            elif context.scene.emp.select_circle:
                row.label(text="Select brush   ")
                row.label(text=" Select Keyframes", icon="MOUSE_LMB")
                row.separator()
                row.label(text=" Remove Selection", icon="KEY_SHIFT")
                row.separator()
                row.label(icon="EVENT_G")
                row.label(icon="EVENT_R")
                row.label(text=" Move/Rotate/Scale ", icon="EVENT_S")
                row.separator()
                row.label(text=" Change Radius", icon="EVENT_F")
                row.separator()
                row.label(text=" Turn Off Select brush", icon="EVENT_C")
            else:
                row.label(text="Hotkeys during keyframe hovering   ")
                row.label(text=" Move/Select Keyframes", icon="MOUSE_LMB")
                row.separator()
                row.label(icon="EVENT_G")
                row.label(icon="EVENT_R")
                row.label(text=" Move/Rotate/Scale ", icon="EVENT_S")
                row.separator()
                row.label(text=" Add/Remove to selection", icon="KEY_SHIFT")
                row.separator()
                row.label(text=" +", icon="EVENT_CTRL")
                row.label(text=" Add/Remove Keyframes", icon="MOUSE_LMB")
                row.separator()
                row.label(text=" +", icon="EVENT_CTRL") 
                row.label(text=" Set Interpolation", icon="EVENT_T")
                row.separator()
                row.label(text=" Set Handles Type", icon="EVENT_V")
                row.separator()
                row.label(text=" Proportional Editing", icon="EVENT_O")
                row.label(icon="KEY_SHIFT")
                row.label(text=" Smooth Keyframes", icon="EVENT_S")
                row.separator()
                row.label(text=" Zoom Keyframes", icon="EVENT_PERIOD")

        context.workspace.status_text_set(draw_status)

    def update_context(self, context):

        # Update context if it becomes invalid (workspace switch)
        if context.area == self.area and context.region == self.region:
            return

        # Try to find a valid 3D viewport in the current context
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                self.area = area
                for region in area.regions:
                    if region.type == 'WINDOW':
                        self.region = region # Get the main region
                        self.region_data = region.data
                return
            
    def find_area_under_mouse(self, context, event):
        """Find the 3D viewport area and region under the mouse cursor."""
        wm = context.window_manager
        mouse_x, mouse_y = event.mouse_x, event.mouse_y
        #the events come from the window the tool runs in, in its coordinates: an area of another window that covers
        #the same coordinates is not under the mouse
        for window in ([context.window] if context.window is not None else wm.windows):
            if not window.screen:
                continue
            # Check bounds
            if not (0 <= mouse_x < window.x + window.width and 0 <= mouse_y <  window.y + window.height):
                continue

            # Find area under mouse
            for area in window.screen.areas:
                if area.type != 'VIEW_3D':
                    continue
                if not (area.x <= mouse_x < area.x + area.width and area.y <= mouse_y < area.y + area.height):
                    continue
                # Find the main region
                for region in area.regions:
                    if region.type != 'WINDOW':
                        continue
                    #inside the region both ways: a view split in four has four main regions
                    if region.x <= mouse_x <= (region.x + region.width) and region.y <= mouse_y <= (region.y + region.height):
                        self.area = area
                        self.region = region # Get the main region
                        self.region_data = region.data
                        return True

        return False

def check_mp_vis_on(self, context):
    '''Check if the visiblity turned back on after it was off because of overlays or posemode'''
    if context.mode != 'POSE' and self.posemode:
        return
    
    if hasattr(context.space_data, 'overlay'):
        if not context.space_data.overlay.show_overlays and not self.show_overlays:
            return
        if not context.space_data.overlay.show_motion_paths and not self.show_overlays:
            return
    
    #Turn Motion Path visibilty back on
    self.mp_vis = True

def check_mp_vis_off(self, context):
    '''Check if the visibility need to turn off'''
    #when going out of pose mode remove the draw handler, bone motion path is hidden
    if context.mode != 'POSE' and self.posemode:
       return False
    
    if hasattr(context.space_data, 'overlay'):
        if not context.space_data.overlay.show_overlays and self.show_overlays:
            self.show_overlays = context.space_data.overlay.show_overlays 
            return False
        
        #In case motion path is specifically turned off from overlays
        elif not context.space_data.overlay.show_motion_paths and self.show_overlays:
            self.show_overlays = context.space_data.overlay.show_motion_paths
            return False
        
        elif self.show_overlays != context.space_data.overlay.show_overlays:
            self.show_overlays = context.space_data.overlay.show_overlays

    return True

def ShowMessageBox(message = "", title = "", icon = 'INFO'):

    def draw(self, context):
        self.layout.label(text=message)

    bpy.context.window_manager.popup_menu(draw, title = title, icon = icon)

def check_property_change(self, context):
    '''Check for different property changes'''

    properties = ['channels', 'cursor_offset', 'camera_space']
    for prop in properties:
        prop_val = getattr(context.scene.emp, prop)
        if getattr(self, prop) == prop_val:
            continue

        if not self.posemode and context.scene.emp.channels != self.channels:
            context.scene.emp.channels = 'HEADS'
            self.area.tag_redraw()
            ShowMessageBox(message = "Motion path rotations are only available for Armature bones",
                            title = "Rotation Channels")
            return
        
        setattr(self, prop, prop_val)
        get_mp_points(self, context)
        update_keyframe_coords(self)
        removed_selected_unknown_keyframes(self)
        get_handles(self, context)
        calculate_velocities(self, context)
        coords_2d_update(self, context)
        self.update = True
        return

def removed_selected_unknown_keyframes(self):
    '''Finding keyframes that are selected and doesn't exist, relevant when changing channels for exampls'''
    for obj_bonename, frames in self.bones_selected_keyframes.items():
        removed_keyframes = set(frames).difference(set(self.mp_bones_keys[obj_bonename]))
        for frame in removed_keyframes:
            self.bones_selected_keyframes[obj_bonename].remove(frame)

def app_handlers():
    '''The application handlers of a running motion path, with the list each one belongs to'''
    handlers = bpy.app.handlers
    return ((handlers.depsgraph_update_post, mp_value_update),
            (handlers.undo_pre, mp_undo_update),
            (handlers.redo_pre, mp_redo_update))

def add_app_handlers():
    for handler_list, handler in app_handlers():
        if handler not in handler_list:
            handler_list.append(handler)

def remove_app_handlers():
    for handler_list, handler in app_handlers():
        while handler in handler_list:
            handler_list.remove(handler)

def quit_mp(self, context):
    '''Stop the motion path and remove everything it added.
    Also used when the start fails, so it only relies on what exists by then'''
    
    remove_draw_handlers(self)
        
    for obj_bonename in getattr(self, 'mp_bone_names', []):
        objname, bonename = obj_bonename
        if objname not in context.view_layer.objects:
            continue
        obj = context.view_layer.objects[objname]
        if 'atb_mp_name' in obj.keys():
            del obj['atb_mp_name']
            if not getattr(self, 'posemode', False):
                continue
            bone = obj.pose.bones.get(bonename)
            if bone is None:
                continue
            if 'atb_mp_name' in bone.keys():
                del bone['atb_mp_name']
            if 'mp_cursor_offset' in bone.keys():
                del bone['mp_cursor_offset']
                
    remove_app_handlers()
    clear_frame_range_owner()
    clear_names_owner()

    remove_notification(self, context)

    # Clear the status bar info before finishing
    context.workspace.status_text_set(None)
    context.scene.emp.selected_keyframes = '{}'
    flags.clear()
    anim_tools.redraw_areas(['VIEW_3D'])
