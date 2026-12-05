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
    """Go to the frame of the key last selected on the motion path"""
    bl_idname = "anim.go_to_keyframe"
    bl_label = "Go To Active Keyframe"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        if context.scene.emp.motion_path:
            return True
        cls.poll_message_set("Start the Editable Motion Path first")
        return False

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

# The display settings of the motion path that come from the preferences while a scene has not set its own
DISPLAY_DEFAULTS = (('color_before', 'mp_color_before'), ('color_after', 'mp_color_after'), ('thickness', 'mp_thickness'),
                    ('keyframe_size', 'mp_keyframe_size'), ('frame_size', 'mp_frame_size'))

def same_value(a, b):
    a = list(a) if hasattr(a, '__len__') else [a]
    b = list(b) if hasattr(b, '__len__') else [b]
    return len(a) == len(b) and all(abs(x - y) < 1e-5 for x, y in zip(a, b))

def apply_display_defaults(emp, prefs):
    '''Give the motion path of a scene the colors and sizes of the preferences, where the scene has not set its own:
    a setting never set, or still holding the value the preferences gave it. The values given are kept in the
    scene's settings ("from_preferences"), so that a later change in the preferences reaches the scene too, and a
    change in the sidebar is the scene's own'''
    given = dict(emp.get('from_preferences', {}))
    for name, pref in DISPLAY_DEFAULTS:
        own = emp.is_property_set(name) and not (name in given and same_value(getattr(emp, name), given[name]))
        if own:
            given.pop(name, None)
            continue
        value = getattr(prefs, pref)
        value = tuple(value) if hasattr(value, '__len__') else value
        if not same_value(getattr(emp, name), value):
            quiet.write(emp, name, value)
        if emp.is_property_set(name):
            given[name] = value
    emp['from_preferences'] = given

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
    settings: bpy.props.BoolProperty(name = "Motion Path Display", description = "Show the display settings of the motion path", default = False, override = {'LIBRARY_OVERRIDABLE'})
    color_before: bpy.props.FloatVectorProperty(name="Motion Path Before Color", subtype='COLOR', default=(1.0, 0.0, 0.0), min=0.0, max=1.0, description="The color of the path before the current frame", update=update_prop_callback)
    color_after: bpy.props.FloatVectorProperty(name="Motion Path After Color", subtype='COLOR', default=(0.0, 1.0, 0.0), min=0.0, max=1.0, description="The color of the path after the current frame", update=update_prop_callback)
    infront: bpy.props.BoolProperty(name = "Motion Path In Front", description = "Draw the path over the objects, so that nothing hides it", default = True, override = {'LIBRARY_OVERRIDABLE'})
    points: bpy.props.BoolProperty(name = "Motion Path Points", description = "Draw a point on every frame and every key", default = True, override = {'LIBRARY_OVERRIDABLE'})
    lines: bpy.props.BoolProperty(name = "Motion Path Lines", description = "Draw the line of the path", default = True, override = {'LIBRARY_OVERRIDABLE'})
    handles: bpy.props.BoolProperty(name = "Motion Path Handles", description = "Draw the handles of the selected keys, which can be dragged to change the curve", default = True, override = {'LIBRARY_OVERRIDABLE'})
    display_frames: bpy.props.BoolProperty(name = "Frame Numbers", description = "Write the frame number beside every key", default = False, override = {'LIBRARY_OVERRIDABLE'})
    
    radius: bpy.props.IntProperty(name = "Radius", description = "The radius of Proportional Editing and of Smooth, in pixels", min = 1, max = 800, default = 30)
    smooth: bpy.props.BoolProperty(name = "Smooth Keyframes", description = "Drag over the path to smooth the keys within the radius", default = False, update=disbale_non_smooth)
    smooth_strength: bpy.props.FloatProperty(name = "Smooth Strength", description = "How much each stroke smooths the keys", min = 0, max = 1, default = 0.01)

    prop_edit: bpy.props.BoolProperty(name = "Proportional Editing", description = "A dragged key also moves the keys around it, less with distance, within the radius (the mouse wheel changes the radius while dragging)", default = False, update=disbale_non_prop_edit )
    prop_edit_falloff: bpy.props.EnumProperty(name = 'Propotional Editing Falloff', description="Set the falloff interpolation for the motion path proportional editing", default = 'SMOOTH',
        items = [('SMOOTH','smooth', 'smooth', 'SMOOTHCURVE', 0),
                ('SPHERE', 'sphere', 'sphere', 'SPHERECURVE', 1), 
                ('ROOT','root', 'root', 'ROOTCURVE', 2), 
                ('INVERSE_SQUARE','inverse_square', 'inverse_square', 'INVERSESQUARECURVE', 3),
                ('SHARP','sharp', 'sharp', 'SHARPCURVE', 4),
                ('LINEAR', 'linear', 'linear', 'IPO_LINEAR', 5),
                ('CONSTANT','constant', 'constant', 'IPO_CONSTANT', 6),
                ('RANDOM','random', 'random', 'IPO_ELASTIC', 7)])
    select_circle: bpy.props.BoolProperty(name = "Selection Brush", description = "Select keys of the path by painting over them", default = False, update = disbale_non_select_circle)

    camera_space: bpy.props.BoolProperty(name = "Camera Space", description = "Show the path as it moves on the screen of the active camera, the camera's own motion included", default = False)
    cursor_offset: bpy.props.BoolProperty(name = "Cursor Offset", description = "Draw the path from the 3D cursor instead of from the bone, to move it somewhere it is easier to see and edit", default = False)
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

    channels: bpy.props.EnumProperty(name = 'Channel', description="Edit the path of the location of the selection, or of where its rotation points (the tip of the bone)", default = 'HEADS',
        items = [('HEADS', 'Location','Create Motion Path on location channels','OBJECT_ORIGIN', 0), 
                ('TAILS', 'Rotation','Create Motion Path on rotation channels','TRACKING', 1)])
    
    frame_range: bpy.props.EnumProperty(name = 'Frame Range', description="The frames the path shows", default = 'SCENE', update = update_frame_range_type, 
        items = [('KEYS_ALL', 'All Keys','From the first to the last key of the action', 0), 
                ('SCENE', 'Scene','The frame range of the scene, or its preview range when that is on', 1), 
                ('MANUAL', 'Manual','Custom Frame range using numerical input or the markers frame ranger', 2),
                ('AROUND', 'Around Frames','Show only around the current frame', 3)])
    frame_start: bpy.props.IntProperty(name = "Frame Start", description = "The first frame of the path", min = 0, update = update_manual_frame_range)
    frame_end: bpy.props.IntProperty(name = "Frame End", description = "The last frame of the path", min = 0, update = update_manual_frame_range)
    
    before: bpy.props.IntProperty(name = "Before", description = "How many frames before the current frame the path shows", min = 0, default = 10, update=update_prop_callback)
    after: bpy.props.IntProperty(name = "After", description = "How many frames after the current frame the path shows", min = 0, default = 10, update=update_prop_callback)
    # Velocity properties
    clamp_min: bpy.props.IntProperty(name = "Clamp Min", description = "Speeds below this percentile all get the slowest color", min = 0, max = 100, default = 5, update=update_prop_callback)
    clamp_max: bpy.props.IntProperty(name = "Clamp Max", description = "Speeds above this percentile all get the fastest color", min = 0, max = 100, default = 95, update=update_prop_callback)
    velocity_factor: bpy.props.FloatProperty(name = "Blending Factor", description = "The contrast between the slow and the fast colors", min = 0.1, max = 5, default = 1, update=update_prop_callback)

    display_size: bpy.props.BoolProperty(name = "Sizes", description = "Show the sizes of the line and the points", default = False, override = {'LIBRARY_OVERRIDABLE'})
    thickness: bpy.props.FloatProperty(name = "Motion Path Thickness", description = "The width of the line of the path", min = 0.1, default = 1)
    keyframe_size: bpy.props.FloatProperty(name = "Keyframe Size", description = "The size of the key points", min = 1, default = 8)
    frame_size: bpy.props.FloatProperty(name = "Frame Size", description = "The size of the frame points", min = 1, default = 6)
    selection_size: bpy.props.FloatProperty(name = "Selection Size", description = "The Size of the points around the selection", min = 0, default = 10)
   
    vis_type:  bpy.props.EnumProperty(name = 'Colors', description="How the path is colored: before and after the current frame, alternating on each frame, or by speed", default = 'BEFORE_AFTER', update = default_colors,
        items = [('BEFORE_AFTER', 'Before-After', 'One color before the current frame and one after it', 0),
                ('ALTERNATE', 'Alternate', 'Alternating between the colors on each frame', 1),
                ('VELOCITY','Velocity', 'Color by the speed: the spacing between the frames', 2)])

    update: bpy.props.BoolProperty(name = "Update", default = False)
    # Used for undo purpose using json
    selected_keyframes: bpy.props.StringProperty(name="Selected Keyframes", description="Serialized representation of selected keyframes", default = "{}")
    
########################################################################################################################
