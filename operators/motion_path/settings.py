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

"""The settings of the motion path and the small operators of its panel."""

import bpy
from .. import anim_tools
from ...core import quiet
from .state import deserialize_dict, flags
from .velocity import calculate_velocities
from .watch import (
    update_frame_range_type, update_handle_type_prop, update_interpolation_prop,
    update_manual_frame_range,
)

class GoToKeyframe(bpy.types.Operator):
    """Go to the last selected Frame"""
    bl_idname = "anim.go_to_keyframe"
    bl_label = "Go To Active Keyframe"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        return context.scene.emp.motion_path

    def execute(self, context):
        selected_keyframes = context.scene.emp.selected_keyframes
        if not len(selected_keyframes):
            return {'CANCELLED'}
        
        # Converting str to dict
        bones_selected_keyframes = deserialize_dict(selected_keyframes)
        if not len(bones_selected_keyframes):
            return {'CANCELLED'}
        
        # Flattening the list from multiple selections
        values = [int(value) for selection in bones_selected_keyframes.values() for value in selection]
        active_frame = values[-1]

        context.scene.frame_set(active_frame)

        return {'FINISHED'}

@quiet.update_callback
def update_prop_callback(self, context):
    if self.vis_type == 'VELOCITY':
        if self.clamp_min > self.clamp_max:
            self.clamp_min = self.clamp_max
        flags.velocity_update = True
    
    self.update = True
    anim_tools.redraw_areas(['VIEW_3D'])

def check_velocity_update(self, context):
    if flags.velocity_update:
        calculate_velocities(self, context)
        flags.velocity_update = False
        self.update = True
        return True
    
    return False

def default_colors(self, context):
    if self.vis_type != 'VELOCITY':
        if (self.color_after.r, self.color_after.g, self.color_after.b) == (0.0, 0.0, 1.0):
            quiet.write(self, 'color_after', (0.0, 1.0, 0.0))

        self.update = True  
    else:
        flags.velocity_update = True
        if (self.color_after.r, self.color_after.g, self.color_after.b) == (0.0, 1.0, 0.0):
            quiet.write(self, 'color_after', (0.0, 0.0, 1.0))

@quiet.update_callback
def disbale_non_select_circle(self, context):
    if self.smooth:
        quiet.write(self, 'smooth', False)
    if self.prop_edit:
        quiet.write(self, 'prop_edit', False)

@quiet.update_callback
def disbale_non_prop_edit(self, context):
    if self.smooth:
        quiet.write(self, 'smooth', False)
    if self.select_circle:
        quiet.write(self, 'select_circle', False)

@quiet.update_callback
def disbale_non_smooth(self, context):
    if self.prop_edit:
        quiet.write(self, 'prop_edit', False)
    if self.select_circle:
        quiet.write(self, 'select_circle', False)

class EditableMotionPathSettings(bpy.types.PropertyGroup):
    '''All the settings for Editable motion path'''
    motion_path: bpy.props.BoolProperty(name = "Motion Path", description = "Flag when Motion Path is on", default = False, override = {'LIBRARY_OVERRIDABLE'})
    settings: bpy.props.BoolProperty(name = "Motion Path Settings", description = "Open the settings Menu", default = False, override = {'LIBRARY_OVERRIDABLE'})
    # mp_keyframe_scale: bpy.props.FloatProperty(name = "Scale Selecgted Keyframes Bounding Box", description = "Change the scale of the bounding box around the selected keyframes ", default = 0.1, step = 0.1, precision = 3)
    color_before: bpy.props.FloatVectorProperty(name="Motion Path Before Color", subtype='COLOR', default=(1.0, 0.0, 0.0), min=0.0, max=1.0, description="Motion path color before the current frame", update=update_prop_callback)
    color_after: bpy.props.FloatVectorProperty(name="Motion Path After Color", subtype='COLOR', default=(0.0, 1.0, 0.0), min=0.0, max=1.0, description="Motion path color before the current frame", update=update_prop_callback)
    infront: bpy.props.BoolProperty(name = "Motion Path In Front", description = "Display motion path in front of all the objects", default = True, override = {'LIBRARY_OVERRIDABLE'})
    points: bpy.props.BoolProperty(name = "Motion Path Points", description = "Display motion path points", default = True, override = {'LIBRARY_OVERRIDABLE'})
    lines: bpy.props.BoolProperty(name = "Motion Path Lines", description = "Display motion path lines", default = True, override = {'LIBRARY_OVERRIDABLE'})
    handles: bpy.props.BoolProperty(name = "Motion Path Handles", description = "Display motion path handles on keyframe selection", default = True, override = {'LIBRARY_OVERRIDABLE'})
    display_frames: bpy.props.BoolProperty(name = "Frame Numbers", description = "Display frame numbers on all the keyframes", default = False, override = {'LIBRARY_OVERRIDABLE'})
    
    radius: bpy.props.IntProperty(name = "Radius", description = "Radius for proportional editing", min = 1, max = 800, default = 30)
    smooth: bpy.props.BoolProperty(name = "Smooth Keyframes", description = "Smoothing keyframes on the motion path", default = False, update=disbale_non_smooth)
    smooth_strength: bpy.props.FloatProperty(name = "Smooth Strength", description = "How strong smoothing will apply", min = 0, max = 1, default = 0.01)

    prop_edit: bpy.props.BoolProperty(name = "Proportional Editing", description = "Move multiple keyframes with proportional editing", default = False, update=disbale_non_prop_edit )
    prop_edit_falloff: bpy.props.EnumProperty(name = 'Propotional Editing Falloff', description="Set the falloff interpolation for the motion path proportional editing", default = 'SMOOTH',
        items = [('SMOOTH','smooth', 'smooth', 'SMOOTHCURVE', 0),
                ('SPHERE', 'sphere', 'sphere', 'SPHERECURVE', 1), 
                ('ROOT','root', 'root', 'ROOTCURVE', 2), 
                ('INVERSE_SQUARE','inverse_square', 'inverse_square', 'INVERSESQUARECURVE', 3),
                ('SHARP','sharp', 'sharp', 'SHARPCURVE', 4),
                ('LINEAR', 'linear', 'linear', 'IPO_LINEAR', 5),
                ('CONSTANT','constant', 'constant', 'IPO_CONSTANT', 6),
                ('RANDOM','random', 'random', 'IPO_ELASTIC', 7)])
    select_circle: bpy.props.BoolProperty(name = "Selection Brush", description = "Select multiple Keyframes using the selection brush", default = False, update = disbale_non_select_circle)

    camera_space: bpy.props.BoolProperty(name = "Camera Space", description = "Baking the motion path into the active camera space", default = False)
    cursor_offset: bpy.props.BoolProperty(name = "Cursor Offset", description = "Offseting the Motion Path to the cursor position", default = False)
    handle_types: bpy.props.EnumProperty(name = 'Set Keyframe Handle Type', description="Set handle type for selected keyframes", default = 'AUTO', update = update_handle_type_prop,
        items = [('FREE', 'Free', 'Free', 'HANDLE_FREE', 0), 
                ('ALIGNED','Aligned', 'Aligned', 'HANDLE_ALIGNED', 1), 
                ('VECTOR', 'Vector', 'Vector', 'HANDLE_VECTOR', 2), 
                ('AUTO','Automatic', 'Automatic', 'HANDLE_AUTO', 3), 
                ('AUTO_CLAMPED','Auto Clamped', 'Auto Clamped', 'HANDLE_AUTOCLAMPED', 4)])
    
    interpolation: bpy.props.EnumProperty(name = 'Set Interpolation', description="Set Keyframe Interpolation", default = 'BEZIER', update = update_interpolation_prop,
        items = [('BEZIER', 'Bezier', 'Bezier', 'IPO_BEZIER', 0), 
                ('LINEAR','Linear', 'Linear', 'IPO_LINEAR', 1), 
                ('CONSTANT', 'Constant', 'Constant', 'IPO_CONSTANT', 2)])

    channels: bpy.props.EnumProperty(name = 'Channel', description="Type of Frame Range", default = 'HEADS',
        items = [('HEADS', 'Location','Create Motion Path on location channels','OBJECT_ORIGIN', 0), 
                ('TAILS', 'Rotation','Create Motion Path on rotation channels','TRACKING', 1)])
    
    frame_range: bpy.props.EnumProperty(name = 'Frame Range', description="Type of Frame Range", default = 'SCENE', update = update_frame_range_type, 
        items = [('KEYS_ALL', 'All_Keys','Use the Scene Frame Length for the Range', 0), 
                ('SCENE', 'Scene','Use the Scene Frame Length for the Range', 1), 
                ('MANUAL', 'Manual','Custom Frame range using numerical input or the markers frame ranger', 2),
                ('AROUND', 'Around Frames','Show only around the current frame', 3)])
    frame_start: bpy.props.IntProperty(name = "Frame Start", description = "Define the motion path frame start", min = 0, update = update_manual_frame_range)
    frame_end: bpy.props.IntProperty(name = "Frame End", description = "Define the motion path frame start", min = 0, update = update_manual_frame_range)
    
    before: bpy.props.IntProperty(name = "Before", description = "Show the frames Before the current frame", min = 0, default = 10, update=update_prop_callback)
    after: bpy.props.IntProperty(name = "After", description = "Show the frames After the current frame", min = 0, default = 10, update=update_prop_callback)
    # Velocity properties
    clamp_min: bpy.props.IntProperty(name = "Clamp Min", description = "Sets the clampping for the minimum values of velocity", min = 0, max = 100, default = 5, update=update_prop_callback)
    clamp_max: bpy.props.IntProperty(name = "Clamp Max", description = "Sets the clampping for the minimum values of velocity", min = 0, max = 100, default = 95, update=update_prop_callback)
    velocity_factor: bpy.props.FloatProperty(name = "Blending Factor", description = "Use a factor value to set the blending and contrast between the colors", min = 0.1, max = 5, default = 1, update=update_prop_callback)

    display_size: bpy.props.BoolProperty(name = "Size and Thickness", description = "Set the Line Thickness and point size", default = False, override = {'LIBRARY_OVERRIDABLE'})
    thickness: bpy.props.FloatProperty(name = "Motion Path Thickness", description = "The Width of the motion path", min = 0.1, default = 1)
    keyframe_size: bpy.props.FloatProperty(name = "Keyframe Size", description = "The Size of the keyframe size", min = 1, default = 8)
    frame_size: bpy.props.FloatProperty(name = "Frame Size", description = "The Size of the frame points", min = 1, default = 6)
    selection_size: bpy.props.FloatProperty(name = "Selection Size", description = "The Size of the points around the selection", min = 0, default = 10)
   
    vis_type:  bpy.props.EnumProperty(name = 'Visualisation type', description="Set handle type for selected keyframes", default = 'BEFORE_AFTER', update = default_colors,
        items = [('BEFORE_AFTER', 'Before-After', 'Before After', 0),
                ('ALTERNATE', 'Alternate', 'Alternating between the colors on each frame', 1),
                ('VELOCITY','Velocity', 'Velocity colors based on spacing', 2)])

    update: bpy.props.BoolProperty(name = "Update", default = False)
    # Used for undo purpose using json
    selected_keyframes: bpy.props.StringProperty(name="Selected Keyframes", description="Serialized representation of selected keyframes", default = "{}")
    
########################################################################################################################
