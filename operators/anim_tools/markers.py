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
from ...core import animdata
from .common import draw_text_callback_px, redraw_areas
from .filters import filter_properties

class Markers_Retimer(bpy.types.Operator):
    """Use Markers to retime your keyframes"""
    bl_idname = "anim.markers_retimer"
    bl_label = "Markers_Retimer"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.timeline_markers) > 1
    
    def store_markers(self, scene):
        self.marker_frames = {}
        for marker in scene.timeline_markers:
            self.marker_frames.update({marker : marker.frame})
        #create a list of the frames sorted
        self.sorted_frames = sorted(self.marker_frames.values())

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
                bpy.types.SpaceView3D.draw_handler_remove(self.draw_handle, 'WINDOW')
                if 'markers_retimer_dh' in bpy.app.driver_namespace:
                    bpy.app.driver_namespace.pop('markers_retimer_dh')
                redraw_areas(['VIEW_3D'])
                self.report({'INFO'},'Quitting RetimerMarkers')
                context.window_manager.event_timer_remove(self.timer)
                return {'FINISHED'}
            
            if event.type == 'TIMER':
                #check if the fade in finished and remove the timer
                if self.timer.time_duration >= self.fade_duration and not self.no_timer:
                    # context.window_manager.event_timer_remove(self.timer)
                    self.no_timer = True
                else:
                    redraw_areas(['VIEW_3D'])
            
            #continue if nothing changed
            marker_frames = np.array(list(self.marker_frames.values()))
            markers_array = np.zeros(len(scene.timeline_markers))
            scene.timeline_markers.foreach_get('frame', markers_array)
            if np.array_equal(marker_frames, markers_array):
                return{'PASS_THROUGH'}
            
            
            # context.area.tag_redraw()
            #if markers were added or removed then restore them
            if len(scene.timeline_markers) != len(self.marker_frames):
                self.store_markers(scene)
                return{'PASS_THROUGH'}
            
            #If markers are the same then skip
            marker_frames = np.array(list(self.marker_frames.values()))
            markers_array = np.zeros(len(scene.timeline_markers))
            scene.timeline_markers.foreach_get('frame', markers_array)
            if np.array_equal(marker_frames, markers_array):
                return{'PASS_THROUGH'}
            
            # actions = set()
            all_fcurves = set()
            #get all the actions that are going to be influenced from all objects and layers
            for obj in context.selected_objects:
                if obj.animation_data is None:
                    continue
                if obj.animation_data.use_nla:
                    for track in obj.animation_data.nla_tracks:
                        if track.mute:
                            continue
                        for strip in track.strips:
                            if strip.mute:
                                continue
                            # actions.add(strip.action)
                            all_fcurves.add(animdata.fcurves_of(obj, strip.action))
                fcurves = animdata.assigned_fcurves(obj)
                if fcurves not in all_fcurves:
                    all_fcurves.add(fcurves)
                    # actions.add(obj.animation_data.action)

            prev_frames = {}
            next_frames = {}
            changed_markers = {}
            prev_dist_dict = {}
            next_dist_dict = {}
            
            #check which marker was changed
            for marker in scene.timeline_markers:
                #If markers are not stored anymore in case of undo, store them again and start again
                if marker not in self.marker_frames:
                    self.store_markers(scene)
                    return {'PASS_THROUGH'}
                
                #check if the marker frame was changed and if yes then calculate the percentage of the scale
                if marker.frame != self.marker_frames[marker]:
                    #start_time = time.time()
                    
                    old_frame = self.marker_frames[marker]
                    frame_index = self.sorted_frames.index(self.marker_frames[marker])
                    #get the previous frame if it's not the first marker frame
                    if frame_index:
                        previous_frame = self.sorted_frames[frame_index-1]
                        old_prev_dist = old_frame - previous_frame
                        new_prev_dist = marker.frame - previous_frame
                        prev_dist_perc = (new_prev_dist - old_prev_dist) / old_prev_dist
                        
                        prev_frames.update({old_frame : previous_frame})
                        prev_dist_dict.update({old_frame : prev_dist_perc})
                    
                    #get the next frame if it's not the last marker frame
                    if max(self.sorted_frames) != old_frame:
                        next_frame = self.sorted_frames[frame_index+1]
                        old_next_dist = next_frame - old_frame
                        new_next_dist = next_frame - marker.frame
                        next_dist_perc = (new_next_dist - old_next_dist) / old_next_dist
                        
                        next_frames.update({old_frame : next_frame})
                        next_dist_dict.update({old_frame : next_dist_perc})

                    changed_markers.update({old_frame : marker})
                    
            #adding the distance calculation to the keyframes
            for fcurves in all_fcurves:
                for fcu in fcurves:
                    if filter_properties(context.scene.animtoolbox, fcu):
                        continue
                    keyframes = np.zeros([len(fcu.keyframe_points)*2])
                    updated_left_handle = np.zeros([len(fcu.keyframe_points)*2])
                    updated_right_handle = np.zeros([len(fcu.keyframe_points)*2])
                    fcu.keyframe_points.foreach_get('co', keyframes)    
                    fcu.keyframe_points.foreach_get('handle_left', updated_left_handle) 
                    fcu.keyframe_points.foreach_get('handle_right', updated_right_handle)
                    #initializing a new array to add
                    added_frames = np.zeros([len(fcu.keyframe_points)*2])
                    
                    if bpy.context.scene.animtoolbox.filter_keyframes:
                        select_control_points = np.zeros([len(fcu.keyframe_points)])
                        fcu.keyframe_points.foreach_get('select_control_point', select_control_points)
                    else:
                        select_control_points = 1
                    
                    #find the begining of the array to start iterating
                    start_index = 0
                    end_index = len(keyframes)
                    
                    #get the start frame, the one before the first changed marker
                    if prev_frames and len(prev_frames) == len(changed_markers):
                        previous_frame = prev_frames[min(changed_markers.keys())]
                        indices = np.where(keyframes[::2] > previous_frame)[0] * 2
                        if len(indices):
                            start_index = indices[0]
                    
                    #get the last frame, the one before the first changed marker
                    if next_frames and len(next_frames) == len(changed_markers):
                        next_frame = next_frames[max(changed_markers.keys())]
                        indices = np.where(keyframes[::2] > next_frame)[0] * 2
                        if len(indices):
                            end_index = indices[0]
                        
                    for i in range(start_index, end_index, 2):
                        #get the keyframe position along all the markers
                        key_in_markers = list(marker_frames)
                        if keyframes[i] not in changed_markers:
                            key_in_markers.append(keyframes[i])
                            key_in_markers.sort()
                        else:
                            #in case the keyframe is exactly on the frame
                            old_frame = keyframes[i]
                            marker = changed_markers[keyframes[i]]
                            added_frames[i]= marker.frame - old_frame
                            continue
                        
                        marker_i = key_in_markers.index(keyframes[i])
                        prev_marker = None if marker_i - 1 < 0  else key_in_markers[marker_i - 1]
                        next_marker = None if marker_i + 1 > len(key_in_markers)-1 else key_in_markers[marker_i + 1]
                        
                        #markers don't affect this frame
                        if prev_marker not in changed_markers and next_marker not in changed_markers:
                            continue
                        
                        #add from both directions
                        if (next_marker in changed_markers and prev_marker in changed_markers) or (next_marker in changed_markers and prev_marker is None):
                            # if both are selected or it the next is the first marker
                            old_frame = next_marker
                            marker = changed_markers[old_frame]
                            added_frames[i]= marker.frame - old_frame
                            continue
                        
                        if prev_marker in changed_markers:
                            if  next_marker is None:
                                old_frame = prev_marker
                                marker = changed_markers[old_frame]
                                added_frames[i]= marker.frame - old_frame 
                            else:
                                frame_dist = keyframes[i] - next_marker
                                next_dist_perc = next_dist_dict[prev_marker]
                                added_frames[i]= (frame_dist * next_dist_perc)
                        
                        elif next_marker  in changed_markers:
                            #I needed to flip here next marker with prev distance
                            frame_dist = keyframes[i] - prev_marker
                            prev_dist_perc = prev_dist_dict[next_marker]
                            added_frames[i]= (frame_dist * prev_dist_perc)

                    #add only to selected keyframes
                    added_frames[::2] *= select_control_points
                    #add the whole array to the keyframes
                    keyframes += added_frames
                    updated_left_handle += added_frames
                    updated_right_handle += added_frames
                    
                    fcu.keyframe_points.foreach_set('co', keyframes)
                    fcu.keyframe_points.foreach_set('handle_left', updated_left_handle)     
                    fcu.keyframe_points.foreach_set('handle_right', updated_right_handle)
                    fcu.update()
                    
                    # self.sorted_frames[frame_index] = marker.frame
                    # self.marker_frames[marker] = marker.frame
                    
                    #end_time= time.time()
                    # break
        
            redraw_areas(['DOPESHEET_EDITOR', 'GRAPH_EDITOR'])
            self.store_markers(scene)
            return {'PASS_THROUGH'}
        
        except Exception as e:
                # Log the error
                bpy.types.SpaceView3D.draw_handler_remove(self.draw_handle, 'WINDOW')
                if 'markers_retimer_dh' in bpy.app.driver_namespace:
                    bpy.app.driver_namespace.pop('markers_retimer_dh')
                redraw_areas(['VIEW_3D'])
                context.window_manager.event_timer_remove(self.timer)
                    
                print("Error:", e)
                self.report({'ERROR'}, str(e) + '. Quitting RetimerMarkers')
                return {'CANCELLED'}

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
        
        # #If one of the markers were removed then remove the rest and quit the modal operator
        # if self.frame_start_marker.name not in scene.timeline_markers:
        #     if self.frame_end_marker.name in scene.timeline_markers:
        #         scene.timeline_markers.remove(self.frame_end_marker)
        #     context.scene.marker_frame_range = False
        #     return {'CANCELLED'}
        # if self.frame_end_marker.name not in scene.timeline_markers:
        #     if self.frame_start_marker.name in scene.timeline_markers:
        #         scene.timeline_markers.remove(self.frame_start_marker)
        #     context.scene.marker_frame_range = False
        #     return {'CANCELLED'}
                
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
        
        # frame_start = getattr(scene, frame_start_attr)
        # frame_end = getattr(scene, frame_end_attr)
        
        if update_frame_range_markers(self, scene, frame_start, frame_end):
            return {'RUNNING_MODAL'}
        
        if event.type in {'ESC'}:  # Cancel
            self.execute(context)
            return {'FINISHED'}

        return {'PASS_THROUGH'}

class Markers_BakeRange(MarkerRange, bpy.types.Operator):
    """Create Markers for an interactive bake frame range"""
    bl_idname = "anim.markers_bakerange"
    bl_label = "Markers_Bakerange"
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
        #init_frame_range_markers(self, scene)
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
