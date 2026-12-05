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

"""Multikey, switched on in the preferences: the change of the current pose is added to every selected
key as the difference between the pose and the animation on the current frame, and two sliders scale
the selected keys of each F-curve around their average or add random values to them."""

import bpy
import random
from . import anim_tools
from ..core import animdata
from ..core import library
from ..core import lookup
from ..core import quiet

def store_handles(key):
    #storing the distance between the handles bezier to the key value
    handle_r = key.handle_right[1] - key.co[1]
    handle_l = key.handle_left[1] - key.co[1]
    
    return handle_r, handle_l

def apply_handles(key, handle_r, handle_l):
    key.handle_right[1] = key.co[1] + handle_r
    key.handle_left[1] = key.co[1] + handle_l

def selected_bones_filter(obj, fcu_data_path):
    '''True when an F-curve is skipped: "Selected Bones" is on and the F-curve belongs to a bone that is not
    selected. The callers ask only in pose mode'''
    if not bpy.context.window_manager.atb_ui.multikey.selectedbones:
        return False
    if obj.mode != 'POSE':
        return True
    transform_types = ['location', 'rotation_euler', 'rotation_quaternion', 'scale']
    #filter selected bones if option is turned on
    bones = [bone.path_from_id() for bone in bpy.context.selected_pose_bones]
    if fcu_data_path.split('].')[0]+']' not in bones and fcu_data_path not in transform_types:
        return True

def add_value(key, value):
    '''Add the value to a selected key, and move its handles with it'''
    if key.select_control_point:
        #store handle values in relative to the keyframe value
        handle_r, handle_l = store_handles(key)              
        
        key.co[1] += value
        apply_handles(key, handle_r, handle_l)
                
class ScaleValuesOp(bpy.types.Operator):
    """Modal operator used while scale value is running before release"""
    bl_idname = "animtoolbox.multikey_scale_value"
    bl_label = "Scale Values"
    bl_options = {'REGISTER', 'UNDO'}
    
    def invoke(self, context, event):
        #reset the values for dragging
        self.stop = False
        ui = context.window_manager.atb_ui
        ui.is_dragging = True
        #For each F-curve the selected keys as they were when the drag started, and the average they are scaled
        #around. A keyframe point kept from one step to the next can be freed meanwhile (adding a key moves the
        #others to new memory), so only the curve's key and the frames are kept, and both are looked up again
        #on every step: [(curve key, average, [[index, frame, value, right handle, left handle], ...]), ...]
        self.curves = []
        try:
            self.collect(context)
        except Exception:
            #a slider that stays marked as dragged would block every slider of the add-on
            ui.is_dragging = False
            quiet.write(ui.multikey, 'scale', 1.0)
            raise

        if not self.curves:
            ui.is_dragging = False
            quiet.write(ui.multikey, 'scale', 1.0)
            anim_tools.redraw_areas(['VIEW_3D'])
            return {'CANCELLED'}
                
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def collect(self, context):
        '''Fill self.curves with the selected keys of every F-curve the slider scales'''
        for obj in library.changeable(context.selected_objects):
            if animdata.assigned_action(obj) is None:
                continue
            fcurves = animdata.assigned_fcurves(obj)
            for fcu in fcurves:
                if obj.mode == 'POSE':
                    if selected_bones_filter(obj, fcu.data_path):
                        continue
                if anim_tools.filter_properties(context.scene.animtoolbox, fcu):
                    continue

                keys = [[index, key.co[0], key.co[1], key.handle_right[1], key.handle_left[1]]
                        for index, key in enumerate(fcu.keyframe_points) if key.select_control_point]
                #a single selected key has no average to be scaled around
                if len(keys) > 1:
                    average = sum(key[2] for key in keys) / len(keys)
                    self.curves.append((lookup.fcurve_key(obj, fcu), average, keys))

    def modal(self, context, event):

        ui = context.window_manager.atb_ui
        scale = ui.multikey.scale
        
        #Quit the modal operator when the slider is released
        if self.stop:
            ui.is_dragging = False
            quiet.write(ui.multikey, 'scale', 1.0)
            anim_tools.redraw_areas(['VIEW_3D'])
            #modal is being cancelled because of undo issue with the modal running through the property
            return {'FINISHED'}
        
        if event.value == 'RELEASE':  # Stop the modal on next frame. Don't block the event since we want to exit the field dragging
            self.stop = True
            return {'PASS_THROUGH'}
            
        for curve_key, avg_value, keys in self.curves:
            #the curve can be gone: deleted, or its object renamed or given another action
            fcu = lookup.find_fcurve(curve_key)
            if fcu is None:
                continue
            points = fcu.keyframe_points
            frame_indices = None
            for stored in keys:
                index, frame, key_value, handle_right_value, handle_left_value = stored
                if index >= len(points) or points[index].co[0] != frame:
                    #keys were added or removed: find each key by its frame, once for the curve
                    if frame_indices is None:
                        co = [0.0] * (2 * len(points))
                        points.foreach_get('co', co)
                        frame_indices = {key_frame: i for i, key_frame in enumerate(co[0::2])}
                    index = frame_indices.get(frame)
                    if index is None:
                        continue
                    stored[0] = index
                key = points[index]
                if not key.select_control_point:
                    continue

                #add the value of the distance from the average * scale factor
                key.co[1] = avg_value + ((key_value - avg_value)*scale)
                key.handle_right[1] = avg_value + ((handle_right_value - avg_value)*scale)
                key.handle_left[1] = avg_value + ((handle_left_value - avg_value)*scale)

        return {'PASS_THROUGH'}
    
@quiet.update_callback
def scale_value(self, context):
    
    ui = context.window_manager.atb_ui
    if ui.is_dragging:
        return
    obj = context.object
    
    if obj is None or obj.animation_data is None or not library.can_change(obj):
        quiet.write(self, 'scale', 1.0)
        return
    action = obj.animation_data.action
    
    if action is None:
        quiet.write(self, 'scale', 1.0)
        return
    
    if context.mode == 'POSE' and not context.selected_pose_bones:
        quiet.write(self, 'scale', 1.0)
        return

    bpy.ops.animtoolbox.multikey_scale_value('INVOKE_DEFAULT')
    
@quiet.update_callback
def random_value(self, context):
    
    for obj in library.changeable(context.selected_objects):
        if animdata.assigned_action(obj) is None:
            continue
        fcurves = animdata.assigned_fcurves(obj)
        for fcu in fcurves:
            if obj.mode == 'POSE':
                if selected_bones_filter(obj, fcu.data_path):
                    continue
            if anim_tools.filter_properties(context.scene.animtoolbox, fcu):
                continue
            value_list = []
            threshold = bpy.context.window_manager.atb_ui.multikey.randomness                        
            for key in fcu.keyframe_points: 
                if key.select_control_point == True: 
                    value_list.append(key.co[1])
                    
            if len(value_list) > 0:
                value = max(value_list)- min(value_list)
                for key in fcu.keyframe_points:
                    add_value(key, value * random.uniform(-threshold, threshold))
                fcu.update()
    
    quiet.write(self, 'randomness', 0.1)

                                
def evaluate_value(self, context):
    '''Add what the pose differs from the animation on the current frame to every selected key'''
    ui = context.window_manager.atb_ui
    frame = context.scene.frame_current
    transformations = ["rotation_quaternion","rotation_euler", "location", "scale"]
    for obj in library.changeable(context.selected_objects):
        
        #objects without animation are skipped, the rest of the selection is still edited
        action = animdata.assigned_action(obj)
        if action is None:
            continue
        
        if obj.mode == 'POSE': 
            bonelist = context.selected_pose_bones if ui.multikey.selectedbones else obj.pose.bones
            bones = {bone.path_from_id() : bone for bone in bonelist if bone.id_data == obj}
        
        #Each property once, with the F-curves of its indices
        properties = dict()
        for fcu in animdata.fcurves_of(obj, action):
            if anim_tools.filter_properties(context.scene.animtoolbox, fcu):
                continue
            if obj.mode == 'POSE' and selected_bones_filter(obj, fcu.data_path):
                continue
            properties.setdefault(fcu.data_path, []).append(fcu)

        #The keys of a strip that is edited in tweak mode are stored on other frames than they are played on
        stored_at = animdata.time_map(obj, action).to_keys(frame)
        layered = animdata.keys_are_blended(obj)

        for data_path, curves in properties.items():
            if obj.mode == 'POSE':
                bone_path, _, transform = data_path.rpartition('.')
                source = bones.get(bone_path)
                if source is None or transform not in transformations:
                    continue
            elif data_path.startswith('pose.bones'):
                #the bones are edited in pose mode
                continue
            else:
                source, transform = obj, data_path
            try:
                current_value = source.path_resolve(transform)
            except ValueError:
                continue

            if layered:
                #With strips in the NLA a key is not the value of the property. Blender converts the pose
                values = anim_tools.keyed_values(source, transform, curves, frame)
            elif not hasattr(current_value, '__len__'):
                values = {fcu : current_value for fcu in curves}
            else:
                values = {fcu : current_value[fcu.array_index] for fcu in curves if fcu.array_index < len(current_value)}

            for fcu, value in values.items():
                if isinstance(value, str):
                    continue
                difference = value - fcu.evaluate(stored_at)
                if not difference:
                    continue
                for key in fcu.keyframe_points:
                    add_value(key, difference)
                fcu.update()
                            
class MULTIKEY_OT_Multikey(bpy.types.Operator):
    """Add the change of the current pose to every selected key: the difference between the pose and the animation on the current frame"""
    bl_label = "Edit Selected Keyframes"
    bl_idname = "animtoolbox.multikey"
    bl_options = {'REGISTER', 'UNDO'}  
    
    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if obj is None or obj.animation_data is None:
            cls.poll_message_set("The active object has no animation")
            return False
        if context.scene.tool_settings.use_keyframe_insert_auto:
            cls.poll_message_set("Switch auto keying off: Multikey adds the change of the pose to the keys itself")
            return False
        return library.poll(cls, context)
      
    def execute(self, context):
        evaluate_value(self, context)
        return {'FINISHED'}

classes = (ScaleValuesOp, MULTIKEY_OT_Multikey)

def register():
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)

def unregister():
    from bpy.utils import unregister_class
    for cls in classes:
        unregister_class(cls)
