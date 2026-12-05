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

"""Marker tools: the retimer and the frame ranges that follow two markers."""

import bpy
import numpy as np
import traceback
from ...core import animdata
from ...core import library
from .common import draw_text_callback_px, redraw_areas
from .filters import filter_properties

def marker_retime(old_frames, new_frames):
    '''How moved markers move keys, as a function of an array of scene frames. Between two markers time is
    stretched or squeezed, so a key on a marker moves with it; before the first and after the last marker a key
    moves as far as that marker. old_frames, new_frames: the frames of the same markers before and after.'''
    pairs = sorted(zip(old_frames, new_frames))
    old = np.array([pair[0] for pair in pairs], dtype=float)
    new = np.array([pair[1] for pair in pairs], dtype=float)
    #of markers on the same frame the first one counts
    keep = np.concatenate(([True], np.diff(old) > 0))
    old, new = old[keep], new[keep]

    def retime(times):
        result = np.interp(times, old, new)
        result = np.where(times < old[0], times + (new[0] - old[0]), result)
        return np.where(times > old[-1], times + (new[-1] - old[-1]), result)
    return retime

def retimed_curves(objects):
    '''The F-curves the retimer moves, with how their keys are played in time: of each object the assigned
    action and the actions of its strips on tracks that are not muted, each channelbag once'''
    found = set()
    for obj in objects:
        anim_data = obj.animation_data
        if anim_data is None:
            continue
        actions = [anim_data.action]
        if anim_data.use_nla:
            actions += [strip.action for strip in animdata.nla_strips(obj, playing=True)]
        for action in actions:
            channelbag = animdata.channelbag_of(obj, action)
            if channelbag is None or channelbag.as_pointer() in found:
                continue
            found.add(channelbag.as_pointer())
            yield channelbag.fcurves, animdata.time_map(obj, action)

class Markers_Retimer(bpy.types.Operator):
    """Retime the animation by dragging timeline markers: a key on a marker moves with it, and the time between two markers stretches or squeezes. Press again to stop. Needs at least two markers"""
    bl_idname = "anim.markers_retimer"
    bl_label = "Markers Retimer"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if len(context.scene.timeline_markers) > 1:
            return True
        cls.poll_message_set("Needs at least two timeline markers (M in the timeline adds one)")
        return False
    
    def store_markers(self, scene):
        #the frame of every marker, in the order of the scene's markers. Only frames are kept: a marker held from
        #one event to the next can be freed meanwhile, by an undo for one
        self.marker_frames = [marker.frame for marker in scene.timeline_markers]

    def invoke(self, context, event):
        #If the modal is already running, then don't run it the second time
        scene = context.scene
        ui = context.window_manager.atb_ui
        
        if ui.markers_retimer:
            ui.markers_retimer = False
            return {'CANCELLED'}
        
        self.store_markers(scene)
        ui.markers_retimer = True
        
        if context.area.type == 'VIEW_3D':
            # the arguments we pass the the callback
            args = (self, context)
            # Add the region OpenGL drawing callback
            # draw in view space with 'POST_VIEW' and 'PRE_VIEW'
            wm = context.window_manager
            self.timer = wm.event_timer_add(0.1, window=context.window)
            self.no_timer = False
            self.fade_out_start = False
            self.fade_duration = 3.0
            self.text = 'Markers Retimer is On'
            self.size = 20
            self.draw_handle = bpy.types.SpaceView3D.draw_handler_add(draw_text_callback_px, args, 'WINDOW', 'POST_PIXEL')
            bpy.app.driver_namespace['markers_retimer_dh'] = self.draw_handle
            
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    
    def modal(self, context, event):
        try:
            scene = context.scene
            ui = context.window_manager.atb_ui

            if event.type in {'ESC'}:
                ui.markers_retimer = False

            if not ui.markers_retimer:
                self.quit(context)
                self.report({'INFO'},'Quitting RetimerMarkers')
                return {'FINISHED'}

            if event.type == 'TIMER' and getattr(self, 'timer', None) is not None:
                #check if the fade in finished and remove the timer
                if self.timer.time_duration >= self.fade_duration and not self.no_timer:
                    self.no_timer = True
                else:
                    redraw_areas(['VIEW_3D'])
            
            #continue if nothing changed
            frames = [marker.frame for marker in scene.timeline_markers]
            if frames == self.marker_frames:
                return{'PASS_THROUGH'}

            #if markers were added or removed then start again from them
            if len(frames) != len(self.marker_frames):
                self.store_markers(scene)
                return{'PASS_THROUGH'}

            retime = marker_retime(self.marker_frames, frames)
            only_selected = context.scene.animtoolbox.filter_keyframes
            #the action on top and the actions of the strips below, each once. Markers are scene frames, and
            #the keys of a strip that is moved, scaled or reversed are played on other frames than they are stored at
            for fcurves, time in retimed_curves(library.changeable(context.selected_objects)):
                for fcu in fcurves:
                    if filter_properties(context.scene.animtoolbox, fcu):
                        continue
                    count = len(fcu.keyframe_points)
                    keyframes = np.zeros(count * 2)
                    left_handles = np.zeros(count * 2)
                    right_handles = np.zeros(count * 2)
                    fcu.keyframe_points.foreach_get('co', keyframes)
                    fcu.keyframe_points.foreach_get('handle_left', left_handles)
                    fcu.keyframe_points.foreach_get('handle_right', right_handles)

                    key_times = keyframes[::2]
                    scene_times = key_times if time.same else time.start + time.rate * key_times
                    new_key_times = retime(scene_times)
                    if not time.same:
                        new_key_times = (new_key_times - time.start) / time.rate
                    moved = new_key_times - key_times
                    if only_selected:
                        selected = np.zeros(count)
                        fcu.keyframe_points.foreach_get('select_control_point', selected)
                        moved *= selected
                    if not moved.any():
                        continue
                    #the handles move with their key
                    keyframes[::2] += moved
                    left_handles[::2] += moved
                    right_handles[::2] += moved
                    fcu.keyframe_points.foreach_set('co', keyframes)
                    fcu.keyframe_points.foreach_set('handle_left', left_handles)
                    fcu.keyframe_points.foreach_set('handle_right', right_handles)
                    fcu.update()

            redraw_areas(['DOPESHEET_EDITOR', 'GRAPH_EDITOR'])
            self.store_markers(scene)
            return {'PASS_THROUGH'}
        
        except Exception as e:
                # Log the error
                context.window_manager.atb_ui.markers_retimer = False
                self.quit(context)
                traceback.print_exc()
                self.report({'ERROR'}, str(e) + '. Quitting RetimerMarkers')
                return {'CANCELLED'}

    def quit(self, context):
        '''Remove what invoke() added. Started outside the 3D viewport it added no text and no timer'''
        draw_handle = getattr(self, 'draw_handle', None)
        if draw_handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(draw_handle, 'WINDOW')
            self.draw_handle = None
        bpy.app.driver_namespace.pop('markers_retimer_dh', None)
        timer = getattr(self, 'timer', None)
        if timer is not None:
            context.window_manager.event_timer_remove(timer)
            self.timer = None
        redraw_areas(['VIEW_3D'])

class MarkerRange:
    '''The two markers of an interactive frame range.

    The markers are found by name whenever they are needed, because a
    reference to a marker does not survive an undo or a removed marker.'''

    frame_start_marker_name = "Frame_Start"
    frame_end_marker_name = "Frame_End"

    @property
    def frame_start_marker(self):
        return bpy.context.scene.timeline_markers.get(self.frame_start_marker_name)

    @property
    def frame_end_marker(self):
        return bpy.context.scene.timeline_markers.get(self.frame_end_marker_name)

    def remove_markers(self, scene):
        for marker in (self.frame_start_marker, self.frame_end_marker):
            if marker is not None:
                scene.timeline_markers.remove(marker)

def init_frame_start_marker(self, scene, name = "Frame_Start"):
    '''Create the start frame marker'''
    marker = scene.timeline_markers.new(name, frame = self.frame_start)
    marker.select = False
    self.frame_start_marker_name = marker.name

def init_frame_end_marker(self, scene, name = "Frame_End"):
    '''Create the end frame marker'''
    marker = scene.timeline_markers.new(name, frame = self.frame_end)
    marker.select = False
    self.frame_end_marker_name = marker.name

def check_removed_markers(self, scene):
    '''Create the markers again if they are gone, in case of undo or if they were removed'''
    removed = False
    if self.frame_start_marker is None:
        init_frame_start_marker(self, scene, self.frame_start_marker_name)
        removed = True
    if self.frame_end_marker is None:
        init_frame_end_marker(self, scene, self.frame_end_marker_name)
        removed = True
    return removed

def update_frame_range_markers(self, scene, frame_start, frame_end):
    #update the frame range using marker only if it was changed both from the scene frame range and the operator frame range properties
    if getattr(scene, frame_start) != self.frame_start_marker.frame and self.frame_start_marker.frame != self.frame_start:
        if self.frame_start_marker.frame < 0:
            self.frame_start_marker.frame = 0
        setattr(scene, frame_start, self.frame_start_marker.frame)
        self.frame_start = self.frame_start_marker.frame
        redraw_areas(['VIEW_3D'])
        return True
    elif getattr(scene, frame_start) != self.frame_start:
        self.frame_start_marker.frame = self.frame_start = getattr(scene, frame_start)
        return True
    
    if getattr(scene, frame_end) != self.frame_end_marker.frame and self.frame_end_marker.frame != self.frame_end:
        setattr(scene, frame_end, self.frame_end_marker.frame)
        self.frame_end = self.frame_end_marker.frame
        redraw_areas(['VIEW_3D'])
        return True
    elif getattr(scene, frame_end) != self.frame_end:
        self.frame_end_marker.frame = self.frame_end = getattr(scene, frame_end)
        
    return False

class Markers_FrameRange(MarkerRange, bpy.types.Operator):
    """Create Markers for an interactive frame range"""
    bl_idname = "anim.markers_framerange"
    bl_label = "Markers_Framerange"
    bl_options = {'REGISTER', 'UNDO'}
    
    frame_start: bpy.props.IntProperty(name = 'Frame Start', description="Storing the frame start to check if the property or marker were changed")
    frame_end: bpy.props.IntProperty(name = 'Frame End', description="Storing the frame end to check if the property or marker were changed")
        
    def execute(self, context):
        context.scene.animtoolbox.marker_frame_range = False
        self.remove_markers(context.scene)
        return {'FINISHED'}
    
    def invoke(self, context, event):
        #If the modal is already running, then don't run it the second time
        scene = context.scene
        atb = scene.animtoolbox
        if atb.marker_frame_range:
            atb.marker_frame_range = False
            return {'CANCELLED'}
        
        scene.animtoolbox.marker_frame_range = True
        
        self.frame_start = scene.frame_preview_start if scene.use_preview_range else scene.frame_start
        self.frame_end = scene.frame_preview_end if scene.use_preview_range else scene.frame_end
        init_frame_start_marker(self, scene)
        init_frame_end_marker(self, scene)
        
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
        
    def modal(self, context, event):
        scene = context.scene
        
        if check_removed_markers(self, scene):
            return {'PASS_THROUGH'} 
        
        #If the modal was running again or changed then exit
        if not scene.animtoolbox.marker_frame_range:
            self.execute(context)
            return {'FINISHED'}
        
        #get the attribute depending if using preview range or normal frame range
        if scene.use_preview_range:
            frame_start = 'frame_preview_start'
            frame_end = 'frame_preview_end'
        else:
            frame_start = 'frame_start'
            frame_end = 'frame_end'
        
        if update_frame_range_markers(self, scene, frame_start, frame_end):
            return {'RUNNING_MODAL'}
        
        if event.type in {'ESC'}:  # Cancel
            self.execute(context)
            return {'FINISHED'}

        return {'PASS_THROUGH'}

class Markers_BakeRange(MarkerRange, bpy.types.Operator):
    """Show the paste range as two timeline markers, which can be dragged to change it"""
    bl_idname = "anim.markers_bakerange"
    bl_label = "Range Markers"
    bl_options = {'REGISTER', 'UNDO'}
    
    frame_start: bpy.props.IntProperty(name = 'Frame Start', description="Storing the frame start to check if the property or marker were changed")
    frame_end: bpy.props.IntProperty(name = 'Frame End', description="Storing the frame end to check if the property or marker were changed")
      
    def execute(self, context):
        context.scene.animtoolbox.bake_frame_range = False
        self.remove_markers(context.scene)
        return {'FINISHED'}
    
    def invoke(self, context, event):
        #If the modal is already running, then don't run it the second time
        scene = context.scene
        atb = scene.animtoolbox
        if atb.bake_frame_range:
            atb.bake_frame_range = False
            return {'CANCELLED'}
        
        scene.animtoolbox.bake_frame_range = True
        
        self.frame_start = atb.bake_frame_start
        self.frame_end = atb.bake_frame_end
        init_frame_start_marker(self, scene, name = 'Bake Start')
        init_frame_end_marker(self, scene, name = 'Bake End')
        
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
        
    def modal(self, context, event):
        scene = context.scene
        
        if check_removed_markers(self, scene):
            return {'PASS_THROUGH'} 
        
        #If the modal was running again or changed then exit
        if not scene.animtoolbox.bake_frame_range:
            self.execute(context)
            return {'FINISHED'}
        
        #get the attribute depending if using preview range or normal frame range
        frame_start = 'bake_frame_start'
        frame_end = 'bake_frame_end'
            
        if update_frame_range_markers(self, scene.animtoolbox, frame_start, frame_end):
            return {'RUNNING_MODAL'}
        
        if event.type in {'ESC'}:  # Cancel
            self.execute(context)
            return {'FINISHED'}

        return {'PASS_THROUGH'}

def draw_func(self, context):
    layout = self.layout

    # Append your label to the frame range template ID
    layout.operator("anim.markers_framerange", icon = 'MARKER', text ='', depress = context.scene.animtoolbox.marker_frame_range)
