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
        
import bpy
import random
from . import anim_tools
from ..core import animdata
from ..core import library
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
    if not bpy.context.window_manager.atb_ui.multikey.selectedbones:
    #if not obj.als.onlyselected:
        return False
    if obj.mode != 'POSE':
        return True
    transform_types = ['location', 'rotation_euler', 'rotation_quaternion', 'scale']
    #filter selected bones if option is turned on
    bones = [bone.path_from_id() for bone in bpy.context.selected_pose_bones]
    if fcu_data_path.split('].')[0]+']' not in bones and fcu_data_path not in transform_types:
        return True

# def filter_properties(obj, fcu):
#     'Filter the W X Y Z attributes of the transform properties'
#     transform = fcu.data_path.split('"].')[1] if obj.mode == 'POSE' else fcu.data_path
#     index = fcu.array_index
#     if 'rotation' in transform:
#         if transform == 'rotation_euler':
#             index -= 1
#         transform = 'rotation'
#     transform = 'filter_' + transform
#     if not hasattr(bpy.context.scene.multikey, transform):
#         return False
#     attr = getattr(bpy.context.scene.multikey, transform)
#     #print(fcu.data_path, index, transform, attr[index])
#     return True if attr[index] else False
        
def add_value(key, value):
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
        self.avg_value = dict()
        #dictionary of the keyframes and their original INITIAL values
        self.keyframes_values = dict()
        self.keyframes_handle_right = dict()
        self.keyframes_handle_left = dict()
        
        #the average value for each fcurve
        self.keyframes_avg_value = dict()
        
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
                
                #avg and value list per fcurve
                avg_value = []
                value_list = []
                for key in fcu.keyframe_points: 
                    if key.select_control_point: 
                        value_list.append(key.co[1])
                        self.keyframes_values.update({key : key.co[1]})
                        self.keyframes_handle_right.update({key : key.handle_right[1]})
                        self.keyframes_handle_left.update({key : key.handle_left[1]})
                        
                if len(value_list)>1:
                    #the average value with the scale property added to it
                    avg_value = sum(value_list) / len(value_list)
                    
                    for key in fcu.keyframe_points: 
                        if key.select_control_point:
                            self.keyframes_avg_value.update({key : avg_value})
                
        if not self.keyframes_avg_value:
            ui.is_dragging = False
            quiet.write(ui.multikey, 'scale', 1.0)
            anim_tools.redraw_areas(['VIEW_3D'])
            return {'CANCELLED'}
                
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
        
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
            
        for key, key_value in self.keyframes_values.items():
            if not key.select_control_point:
                continue
            if key not in self.keyframes_avg_value:
                continue
            avg_value = self.keyframes_avg_value[key]
            handle_right_value = self.keyframes_handle_right[key]
            handle_left_value = self.keyframes_handle_left[key]
            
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
    """Edit all selected keyframes"""
    bl_label = "Edit Selected Keyframes"
    bl_idname = "animtoolbox.multikey"
    bl_options = {'REGISTER', 'UNDO'}  
    
    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return (obj is not None and obj.animation_data is not None and not context.scene.tool_settings.use_keyframe_insert_auto
                and library.poll(cls, context))
      
    def execute(self, context):
        evaluate_value(self, context)
        return {'FINISHED'} 
 
class MultikeyProperties(bpy.types.PropertyGroup):
    
    selectedbones: bpy.props.BoolProperty(name="Selected Bones", description="Affect only selected bones", default=True, options={'HIDDEN'})
    handletype: bpy.props.BoolProperty(name="Keep handle types", description="Keep handle types", default=False, options={'HIDDEN'})
    scale: bpy.props.FloatProperty(name="Scale Factor", description="Scale percentage of the average value", default=1.0, update = scale_value)
    randomness: bpy.props.FloatProperty(name="Randomness", description="Random Threshold of keyframes", default=0.1, min=0.0, max = 1.0, update = random_value)
    
    #filters
    # filter_location: bpy.props.BoolVectorProperty(name="Location", description="Filter Location properties", default=(True, True, True), size = 3, options={'HIDDEN'})
    # filter_rotation: bpy.props.BoolVectorProperty(name="Rotation", description="Filter Rotation properties", default=(True, True, True, True), size = 4, options={'HIDDEN'})
    # filter_scale: bpy.props.BoolVectorProperty(name="Scale", description="Filter Scale properties", default=(True, True, True), size = 3, options={'HIDDEN'})

# class FilterProperties(bpy.types.Operator):
#     """Filter Location Rotation and Scale Properties"""
#     bl_idname = "fcurves.filter"
#     bl_label = "Filter Properties               W    X    Y    Z"
#     bl_options = {'REGISTER', 'UNDO'}
    
#     def invoke(self, context, event):
#         wm = context.window_manager
#         return wm.invoke_props_dialog(self, width = 200)
    
#     def draw(self, context):
#         layout = self.layout
#         row = layout.row()
#         row.label(text = 'Location')
#         row.prop(context.scene.multikey, 'filter_location', text = '')
#         row = layout.row()
#         row.label(text = 'Rotation')
#         row.prop(context.scene.multikey, 'filter_rotation', text = '')
#         row = layout.row()
#         row.label(text = 'Scale')
#         row.prop(context.scene.multikey, 'filter_scale', text = '')
    
#     def execute(self, context):
#         return {'CANCELLED'}
      
classes = (ScaleValuesOp, MULTIKEY_OT_Multikey)

#register, unregister = bpy.utils.register_classes_factory(classes)

def register():
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)
    # bpy.types.Scene.animtoolbox.multikey = bpy.props.PointerProperty(type = MultikeyProperties, options={'LIBRARY_EDITABLE'}, override = {'LIBRARY_OVERRIDABLE'})

def unregister():
    from bpy.utils import unregister_class
    for cls in classes:
        unregister_class(cls)
    # del bpy.types.Scene.animtoolbox.multikey                       