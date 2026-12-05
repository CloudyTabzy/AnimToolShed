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

"""Property groups and the properties they add to Blender's data types."""

import bpy
from bpy.utils import register_class
from bpy.utils import unregister_class

from .operators import anim_tools
from .operators import multikey
from .operators import temp_ctrls

class TempCtrlsItems(bpy.types.PropertyGroup):
    #located at context.scene.btc.ctrl_items
    controlled: bpy.props.PointerProperty(name = "controlled object", description = "rigs and objects that are being controlled", type=bpy.types.Object, override = {'LIBRARY_OVERRIDABLE'})
    controller: bpy.props.PointerProperty(name = "controller object", description = "rigs and objects that are controling", type=bpy.types.Object, override = {'LIBRARY_OVERRIDABLE'})

class TempCtrlsSceneSettings(bpy.types.PropertyGroup):
    #located at context.scene.btc
    root: bpy.props.BoolProperty(name = "Root Empty", description = "Add a root to the empties ", default = False, override = {'LIBRARY_OVERRIDABLE'}, update = temp_ctrls.root_prop)
    root_bone: bpy.props.StringProperty(name = "Root bone", description = "Root empty as a root bone ", override = {'LIBRARY_OVERRIDABLE'}, update = temp_ctrls.root_update)
    root_object: bpy.props.PointerProperty(name = "Root object", description = "Root empty as a root object ", update = temp_ctrls.root_update, type = bpy.types.Object, override = {'LIBRARY_OVERRIDABLE'})
    ctrl_type: bpy.props.EnumProperty(name = 'Controllers', description="Select empties or a bone with a new rig to bake to", items = [('BONE', 'Bone','Bake to bones','BONE_DATA', 0), ('EMPTY', 'Empty', 'Bake to empties', 'EMPTY_ARROWS', 1)])
    ctrl_items: bpy.props.CollectionProperty(type = TempCtrlsItems, override = {'LIBRARY_OVERRIDABLE', 'USE_INSERTION'})
        
    bake_range_type: bpy.props.EnumProperty(name = 'Bake Range', description="The frames that are baked: the scene range, the range of the keys, or a custom range", default = 'KEYFRAMES', update= temp_ctrls.update_range_type,
        items = [('SCENE', 'Scene Range', 'Bake to the scene range'), ('KEYFRAMES', 'Keyframes Range', 'Bake from the first to the last key'), ('CUSTOM', 'Custom', 'Enter a custom frame range')], override = {'LIBRARY_OVERRIDABLE'})
    bake_range: bpy.props.IntVectorProperty(name='Frame Range', description='Bake to a custom frame range', size = 2, update= temp_ctrls.update_bake_range)
    bake_layers: bpy.props.BoolProperty(name = "All Layers", description = "Take the key frames from every NLA layer, not only from the action being edited", default = False) 
    
    target: bpy.props.EnumProperty(name = 'Affect', description="The Temp Ctrls that Bake Temp Ctrls and Cleanup work on",  default = 1, 
        items = [('ALL', 'All Ctrl Rigs','Every Temp Ctrls setup in the scene', 0),
                ('SELECTED', 'Selected Chains','The setups of the selected controllers or bones', 1),
                ('RELATIVE', 'Relative Ctrls Rig','Every setup of the selected rigs: the controller rig or the animated rig is selected', 2)])
                # ('CONTROLLERS', 'Controllers', 'Remove all the baked empties', 4)])
    
    selection: bpy.props.EnumProperty(name = 'Select', description="What Select picks: the controllers, the bones they drive, or the relatives of the selection", default = 'CONTROLLERS',
        items = [('RELATIVE_CTRLS', 'Relative Ctrls','Select the Relative controller to your current selection', 0), 
                ('RELATIVE_CONSTRAINED', 'Relative Constrained','Select the Relative original constrained bone to your current selection', 1), 
                ('CONTROLLERS', 'All Ctrls', 'Select all the controller bones or empties', 2), ('CONSTRAINED', 'All Constrained', 'Select all the original constrained bones', 3)])

    #smartbake setting
    linksettings: bpy.props.BoolProperty(name = "Chains", description = "Show the tools that link Temp Ctrls chains to each other", default = False, override = {'LIBRARY_OVERRIDABLE'}) 
    bakesettings: bpy.props.BoolProperty(name = "Bake & Cleanup Settings", description = "Show the settings of Bake Temp Ctrls and Cleanup", default = False, override = {'LIBRARY_OVERRIDABLE'}) 
    cleansettings: bpy.props.BoolProperty(name = "Cleanup Settings", description = "Show the settings of Cleanup", default = False, override = {'LIBRARY_OVERRIDABLE'})
    smartbake: bpy.props.BoolProperty(name = "Smart Bake", description = "Bake only on the frames that have keys, with handles that follow the motion between them, instead of a key on every frame", default = True, override = {'LIBRARY_OVERRIDABLE'}) 
    smartbake_margin: bpy.props.FloatProperty(name = "Error Margin", description = "Smart Bake adds a key (key type Generated) where the curve between the keys misses the baked motion by more than this: Blender units for location, radians for rotation (for a quaternion, the angle between the rotations), plain values for scale. 0 keeps only the keys", default = 0.0, min = 0.0, soft_max = 0.1, step = 1, precision = 4, override = {'LIBRARY_OVERRIDABLE'})
    inbetween_keyframes: bpy.props.IntProperty(name = "Inbetween Keyframes", description = "Add inbetween keyframes", default = 0, override = {'LIBRARY_OVERRIDABLE'}) 
    from_origin: bpy.props.BoolProperty(name = "From Origin", description = "Bake on the key frames of the original bones", default = True, override = {'LIBRARY_OVERRIDABLE'})
    from_ctrl: bpy.props.BoolProperty(name = "From Controller", description = "Bake on the key frames of the controllers, including keys added while they were used", default = False, override = {'LIBRARY_OVERRIDABLE'})
    clean_ctrls: bpy.props.BoolProperty(name = "Remove Ctrls", description = "Delete the controllers after the bake or the cleanup", default = True, override = {'LIBRARY_OVERRIDABLE'})
    clean_constraints: bpy.props.BoolProperty(name = "Remove Constraints", description = "Remove the constraints that make the bones follow the controllers, after the bake or the cleanup", default = True, override = {'LIBRARY_OVERRIDABLE'})
    rebake_to_org: bpy.props.BoolProperty(name = "Rebake Links to Bones", description = "When the selected chains are removed, bake the current animation of the chains linked to them back into the original bones", default = False, override = {'LIBRARY_OVERRIDABLE'})
    
    link_to: bpy.props.EnumProperty(name = 'Link to Chain', description="Link to begining of an active chain or the tip of the chain", default = 1,
                                     items = [('BASE', 'Base','Link to the base of the active chain', 0), ('TIP', 'Tip', 'Link to the tip of the chain', 1)])
    # link_from: bpy.props.EnumProperty(name = 'Link to Chain', description="Link to begining of an active chain or the tip of the chain", default = 0,
    #                                  items = [('BASE', 'Base','Link to the base of the active chain', 0), ('TIP', 'Tip', 'Link to the tip of the chain', 1)])
    
    shape_size: bpy.props.FloatProperty(name='Size', description="Multiple factor for the shape size of the temp controls",  update = temp_ctrls.tempctrl_shapesize, min = 0.001, default = 1.5, override = {'LIBRARY_OVERRIDABLE'})#
    shape_type: bpy.props.EnumProperty(name = 'Shape Type', description="Display type for the controls", items = temp_ctrls.ctrl_shape_items, update = temp_ctrls.tempctrl_shape_type)
    color_set: bpy.props.EnumProperty(name="Bone Color Set", description="Choose a bone color set", items = temp_ctrls.get_bone_color_sets, update = temp_ctrls.update_bone_color, default = 9)
    
    add_ik_ctrl: bpy.props.BoolProperty(name = 'Add an Extra IK Ctrl Bone', description = "Adds an extra bone ctrl as the ik ctrl", default = False, update = temp_ctrls.add_ik_prop)
    pole_target: bpy.props.BoolProperty(name = 'Add Pole Target', description = "Adding Pole Target to the IK Chain", default = True, update = temp_ctrls.pole_prop)
    pole_offset: bpy.props.FloatProperty(name="Offset", description="Offset the bone in the axis direction", default=1.0, update = temp_ctrls.pole_offset)
    child: bpy.props.BoolProperty(name = 'Add extra child Ctrls', description = "Add an child control for an overlay control", default = False, update = temp_ctrls.child_prop)
    orientation: bpy.props.BoolProperty(name = 'Use World Space Orientation', description = "Orient the bones to world space instead of to the original bones", default = True)
    
class TempCtrlsBoneSettings(bpy.types.PropertyGroup):
    #located at obj.pose.bones[##].btc
    root: bpy.props.BoolProperty(name = "Root Bone", description = "Bone is marked as the root bone", default = False, override = {'LIBRARY_OVERRIDABLE'})
    child: bpy.props.BoolProperty(name = "Child Bone", description = "Bone is marked as a child bone inside the setup", default = False, override = {'LIBRARY_OVERRIDABLE'})
    org_id: bpy.props.IntProperty(name = "Originate ID", description = "ID number of the bone the ctrl originates from", override = {'LIBRARY_OVERRIDABLE'})
    setup_id: bpy.props.IntProperty(name = "Setup ID", description = "ID number of the current chain setup", override = {'LIBRARY_OVERRIDABLE'})
    setup: bpy.props.EnumProperty(name = 'Setup Type', description="Describes what kind of setup the bone is part of", override = {'LIBRARY_OVERRIDABLE'},
        items = [('NONE', 'No Setup','No Setup Applied', 0),
                ('WORLDSPACE', 'World Space Ctrl','World Space Ctrl setup', 1),
                ('WORLDSPACE_CURSOR', 'World Space Cursor Ctrl','World Space Cursor pivot', 2),
                ('TEMPFK', 'Temporary FK setup','Temporary FK chain setup', 3),
                ('TEMPFK_FLIP', 'Temporary flipped FK setup','Temporary flipped FK chain setup', 4),
                ('TEMPIK', 'Temporary IK setup','Temporary IK setup', 5),
                ('POLE', 'Temporary IK Pole setup','Temporary IK Pole', 6),
                ('PARENTCTRL', 'Parent Ctrl from cursor setup','Parent Ctrl from cursor setup', 7), 
                ('ROOT', 'Root', 'Root Ctrl for all the setups', 8),
                ('EMPTY', 'Root', 'Root Ctrl for all the setups', 9),
                ('TRACK_TO', 'Track To','World Space Track to Ctrl setup', 10),
                ('TRACK_TO_EMPTY', 'Track To Empty','World Space Track to Empty Ctrl setup', 11)])
    
    #using org mostly to decide if it needs a custom shape
    org: bpy.props.EnumProperty(name = 'Org Type', description="Describes what if the function of the bone", override = {'LIBRARY_OVERRIDABLE'},
        items = [('CTRL', 'Controller Bone','Controller Bone', 0),
                ('ORG', 'Original Bone','Original Bone', 1),
                ('MCH', 'Mechanical Bone','Mechanical Bone', 2),
                ('NONE', 'Nothing applied','Nothing applied', 3)])
    
    shape: bpy.props.BoolProperty(name = "Apply shape", description = "Mark if the bone needs a shape", default = False, override = {'LIBRARY_OVERRIDABLE'})

class TempCtrlsOrgIds(bpy.types.PropertyGroup):
    # A collection of the org ids used in each setup. Org ID is the direct connection
    # between original bones and ctrls
    pass

class TempCtrlsObjectSetups(bpy.types.PropertyGroup):
    #located at obj.animtoolbox.ctrl_setups
    #name: using string of the id
    setup: bpy.props.EnumProperty(name = 'Setup Type', description="Describes what kind of setup the bone is part of", 
        items = [('NONE', 'No Setup','No Setup Applied', 0),
                ('WORLDSPACE', 'World Space Ctrl','World Space Ctrl setup', 1),
                ('WORLDSPACE_CURSOR', 'World Space Cursor Ctrl','World Space Cursor pivot', 2),
                ('TEMPFK', 'Temporary FK setup','Temporary FK chain setup', 3),
                ('TEMPFK_FLIP', 'Temporary flipped FK setup','Temporary flipped FK chain setup', 4),
                ('TEMPIK', 'Temporary IK setup','Temporary IK setup', 5),
                ('POLE', 'Temporary IK Pole setup','Temporary IK Pole', 6),
                ('PARENTCTRL', 'Parent Ctrl from cursor setup','Parent Ctrl from cursor setup', 7), 
                ('ROOT', 'Root', 'Root Ctrl for all the setups', 8),
                ('EMPTY', 'Root', 'Root Ctrl for all the setups', 9),
                ('TRACK_TO', 'Track To','World Space Track to Ctrl setup', 10),
                ('TRACK_TO_EMPTY', 'Track To Empty','World Space Track to Empty Ctrl setup', 11)])
    
    org_ids: bpy.props.CollectionProperty(type = TempCtrlsOrgIds)

class MultikeyProperties(bpy.types.PropertyGroup):
    
    selectedbones: bpy.props.BoolProperty(name="Selected Bones", description="Affect only selected bones", default=True, options={'HIDDEN'})
    handletype: bpy.props.BoolProperty(name="Keep handle types", description="Keep handle types", default=False, options={'HIDDEN'})
    scale: bpy.props.FloatProperty(name="Scale Factor", description="Scale percentage of the average value", default=1.0, update = multikey.scale_value)
    randomness: bpy.props.FloatProperty(name="Randomness", description="Random Threshold of keyframes", default=0.1, min=0.0, max = 1.0, update = multikey.random_value)

class AnimToolBoxObjectSettings(bpy.types.PropertyGroup):

    controlled: bpy.props.PointerProperty(name = 'Controlled Rig', description="Adding the rig object that is being controlled by the current object", type=bpy.types.Object, override = {'LIBRARY_OVERRIDABLE'})
    controller: bpy.props.PointerProperty(name = 'Controller Rig', description="Adding the rig object that is used as the temp control object", type=bpy.types.Object, override = {'LIBRARY_OVERRIDABLE'})
    ctrl_setups: bpy.props.CollectionProperty(type = TempCtrlsObjectSetups, override = {'LIBRARY_OVERRIDABLE', 'USE_INSERTION'})
    ctrls_enabled: bpy.props.BoolProperty(name = 'Temp Ctrls Switch', description = "Enabling and Disabling Temp Ctrls influence", default = True)
    
    #Used for Bake to Empties
    setup_id: bpy.props.IntProperty(name = "Setup ID", description = "ID number of the current chain setup", override = {'LIBRARY_OVERRIDABLE'})
    root: bpy.props.BoolProperty(name = "Root Empty", description = "Empty is marked as the root ctrl", default = False, override = {'LIBRARY_OVERRIDABLE'})
    child: bpy.props.BoolProperty(name = "Child Empty", description = "Empty is marked as a child bone inside the setup", default = False, override = {'LIBRARY_OVERRIDABLE'})
    
    keyframes_offset: bpy.props.FloatProperty(name = "Keyframes Offset", description = "Interactive slider to offset keyframes back and forth ", default = 0)

class IsolatedRigs(bpy.types.PropertyGroup):
    
    hidden: bpy.props.PointerProperty(name = "Hidden Rigs", description = "List of Rigs that are hidden during pose mode isolation", type=bpy.types.Object, override = {'LIBRARY_OVERRIDABLE'})
    selected: bpy.props.PointerProperty(name = "Selected Rigs", description = "List of Rigs that are hidden during pose mode isolation", type=bpy.types.Object, override = {'LIBRARY_OVERRIDABLE'})

class AnimToolBoxUILayout(bpy.types.PropertyGroup):
    '''Layout properties for the UI'''
    quick_menu: bpy.props.BoolProperty(name = "Use Quick Menu", description = "Opens header menu with only icon", default = False)
    copy_paste_matrix: bpy.props.BoolProperty(name = "Copy & Paste Matrix", description = "Show the tools that copy and paste matrices", default = True)
    copy_paste_world: bpy.props.BoolProperty(name = "Copy Paste World Matrix", description = "Copy and Paste the World Matrix", default = False, update = anim_tools.copy_paste_world_update)
    copy_paste_relative: bpy.props.BoolProperty(name = "Copy Paste Relative Matrix", description = "Copy and Paste the Matrix relative to the active bone", default = False, update = anim_tools.copy_paste_relative_update)
    Inbetweens: bpy.props.BoolProperty(name = "Inbetweens", description = "Show the inbetween and mirror sliders", default = True)
    gizmo_size: bpy.props.BoolProperty(name = "Gizmo size", description = "Change the Gizmo size using alt +/- hotkeys", default = False)
    temp_ctrls_switch: bpy.props.BoolProperty(name = "Temp Ctrls Switch", description = "Temp Ctrls Switch", default = True)
    temp_ctrls_shapes: bpy.props.BoolProperty(name = "Controllers", description = "Show the settings of the Temp Ctrls controllers: on or off, shape, size and color", default = True)
    
    markers_retimer: bpy.props.BoolProperty(name = "Marker Retimer", description = "Flag when marker retimer turned on", default = False, override = {'LIBRARY_OVERRIDABLE'})
    relative_cursor: bpy.props.BoolProperty(name = "Relative Cursor Mode", description = "Cursor moves relative to the selection", default = False)
    
    is_dragging: bpy.props.BoolProperty(default = False)
    #using Blending sliders in the window manager to avoid undo issues with modal operators
    inbetween_worldmatrix: bpy.props.FloatProperty(name='Inbetween World Matrix', description="Adds an inbetween of the World Matrix to the Layer's neighbor keyframes", soft_min = -1, soft_max = 1, default=0.0, update = anim_tools.add_inbetween_worldmatrix, override = {'LIBRARY_OVERRIDABLE'})
    blend_mirror: bpy.props.FloatProperty(name='Blend Mirror', description="Blend into the mirrored pose", soft_min = 0, soft_max = 1, default=0, step = 1, update = anim_tools.blend_to_mirror, override = {'LIBRARY_OVERRIDABLE'})

    multikey: bpy.props.PointerProperty(type = MultikeyProperties, options={'LIBRARY_EDITABLE'}, override = {'LIBRARY_OVERRIDABLE'})

class AnimToolBoxGlobalSettings(bpy.types.PropertyGroup):
    #context.scene.animtoolbox
    marker_frame_range: bpy.props.BoolProperty(name = "Marker Frame Range", description = "Flag when marker frame range turned on", default = False, override = {'LIBRARY_OVERRIDABLE'})
    bake_frame_range: bpy.props.BoolProperty(name = "Bake Frame Range", description = "Flag when marker bake range turned on", default = False, override = {'LIBRARY_OVERRIDABLE'})
    keyframes_offset: bpy.props.FloatProperty(name = "Keyframes Offset", description = "Drag to move the keys of the selection back and forth in time; Apply keeps them there", soft_max = 2, soft_min = -2, default = 0, update = anim_tools.keyframes_offset_slider)
    rotation_mode: bpy.props.EnumProperty(name = 'Rotation Mode', description="The rotation mode that Convert changes the selected bones to", override = {'LIBRARY_OVERRIDABLE'}, 
        items = [('QUATERNION', 'Quaternion','Quaternion Rotation Order - No Gimbal Lock', 0),
            ('XYZ', 'XYZ', 'XYZ Rotation Order', 1), ('XZY', 'XZY','XZY Rotation Order', 2),
            ('YXZ', 'YXZ','YXZ Rotation Order', 3), ('YZX', 'YZX', 'YZX Rotation Order', 4),
            ('ZXY', 'ZXY', 'ZXY Rotation Order', 5), ('ZYX', 'ZYX', 'ZYX Rotation Order', 6),
            ('AXIS_ANGLE', 'AXIS_ANGLE', 'Axis Angle Rotation Order', 7)])
    
    isolate_pose_mode: bpy.props.BoolProperty(name = "Isolate rig in pose mode", description = "Isolates the rig during pose mode, rigs in object mode are hidden", default = False)
    active_obj: bpy.props.PointerProperty(name = "Active Object", description = "Current Active Object", type=bpy.types.Object, override = {'LIBRARY_OVERRIDABLE'})
    isolated: bpy.props.CollectionProperty(type = IsolatedRigs, override = {'LIBRARY_OVERRIDABLE', 'USE_INSERTION'})
    
    #Blendings
    inbetweener : bpy.props.FloatProperty(name='Inbetween Keyframe', description="Adds an inbetween Keyframe between the Layer's neighbor keyframes", soft_min = -1, soft_max = 1, default=0.0, options = set(), update = anim_tools.add_inbetween_key, override = {'LIBRARY_OVERRIDABLE'})
    
    gizmo_size: bpy.props.IntProperty(name = "Gizmo Size Step", description = "How much the transform gizmo grows or shrinks with each press of the buttons beside it, or of Alt Numpad + and -", max = 100, min = -100, default = 10)
    
    #Copy/Pase Matrix
    range_type: bpy.props.EnumProperty(name = 'Paste to Frames', description="Where Paste puts the matrix: on the current frame, on the selected keys, or on every frame of a range", update = anim_tools.bake_range_type, 
        items = [('CURRENT', 'Current Frame','Paste Matrix to only current frame', 0),
                ('SELECTED', 'Selected Keyframes','Paste Matrix only to the selected keyframes', 1),
                ('RANGE', 'Frame Range','Paste Matrix to a Custom Frame Range', 2),
                ('SELECTED_RANGE', 'Selected Keyframes Range','Paste Matrix to every frame within a selected keyframe range', 3)])  
    bake_frame_start: bpy.props.IntProperty(name = "Bake Frame Start", description = "Define the start frame to paste the matrix", min = 0, update = anim_tools.bake_frame_start_limit)
    bake_frame_end: bpy.props.IntProperty(name = "Bake Frame End", description = "Define the end frame to paste the matrix", min = 0, update = anim_tools.bake_frame_end_limit)
    
    filter_location: bpy.props.BoolVectorProperty(name="Location", description="Filter Location properties", default=(False, False, False), size = 3, options={'HIDDEN'}, update = anim_tools.filter_name_update)
    filter_rotation: bpy.props.BoolVectorProperty(name="Rotation", description="Filter Rotation properties", default=(False, False, False, False), size = 4, options={'HIDDEN'}, update = anim_tools.filter_name_update)
    filter_scale: bpy.props.BoolVectorProperty(name="Scale", description="Filter Scale properties", default=(False, False, False), size = 3, options={'HIDDEN'}, update = anim_tools.filter_name_update)
    #The name displayed on the filter button
    filter_name: bpy.props.StringProperty(name="Filter Name", description="Change the name of the button while chaging the filter options", default= "", options={'HIDDEN'})
    filter_custom_props: bpy.props.BoolProperty(name = "Filter Custom Properties", description = "Filter custom properties", default = False)
    filter_keyframes: bpy.props.BoolProperty(name = "Filter Aelected Keyframes", description = "Filter selected keyframes for specific tools", default = False)

    col_vis: bpy.props.BoolProperty(name = "Animated collections visibility", description = "Display if animated collections are turned on or off", default = False)

# Registration order matters, a group has to be registered before the groups that point to it
classes = (TempCtrlsItems, TempCtrlsOrgIds, TempCtrlsObjectSetups, TempCtrlsSceneSettings, TempCtrlsBoneSettings,
           MultikeyProperties, IsolatedRigs, AnimToolBoxObjectSettings, AnimToolBoxUILayout, AnimToolBoxGlobalSettings)

def register():
    for cls in classes:
        register_class(cls)

    bpy.types.Scene.btc = bpy.props.PointerProperty(type = TempCtrlsSceneSettings, override = {'LIBRARY_OVERRIDABLE'})
    bpy.types.PoseBone.btc = bpy.props.PointerProperty(type = TempCtrlsBoneSettings, override = {'LIBRARY_OVERRIDABLE'})
    bpy.types.Object.animtoolbox = bpy.props.PointerProperty(type = AnimToolBoxObjectSettings, override = {'LIBRARY_OVERRIDABLE'})
    bpy.types.Scene.animtoolbox = bpy.props.PointerProperty(type = AnimToolBoxGlobalSettings, override = {'LIBRARY_OVERRIDABLE'})
    bpy.types.WindowManager.atb_ui = bpy.props.PointerProperty(type = AnimToolBoxUILayout, override = {'LIBRARY_OVERRIDABLE'})

def unregister():
    del bpy.types.Scene.btc
    del bpy.types.PoseBone.btc
    del bpy.types.Object.animtoolbox
    del bpy.types.Scene.animtoolbox
    del bpy.types.WindowManager.atb_ui

    for cls in reversed(classes):
        unregister_class(cls)
