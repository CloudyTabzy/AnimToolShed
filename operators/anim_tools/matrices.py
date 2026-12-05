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

"""Copy and paste of world and relative matrices, on one frame or baked over a range."""

import contextlib
import math
import bpy
from mathutils import Matrix, Quaternion, Vector
from ...core import animdata
from ...core import library
from ...core import lookup
from .common import notification_invoke, update_notification
from .filters import filter_matrix_properties
from .rotations import add_inbetweens, add_interpolations, compatible_rotation, set_auto_handles
from .keyframes import add_keyframe, get_fcu_inbetweens, get_locked_fcus

def get_frame_range(context, obj):

    def selected_frame_range(frame_range):
        smartframes = set()

        if obj.mode == 'POSE':
            bones_paths = [bone.path_from_id() for bone in context.selected_pose_bones if bone.name in obj.pose.bones]
        fcurves = animdata.assigned_fcurves(obj)
        #the frames on which the keys are played, which is not where they are stored for a strip edited in tweak mode
        time = animdata.time_map(obj, animdata.assigned_action(obj))

        for fcu in fcurves:
            path = fcu.data_path.split('"].')[0] + '"]'
            if obj.mode == 'POSE' and path not in bones_paths:
                continue
            for keyframe in fcu.keyframe_points:
                frame = round(time.to_scene(keyframe.co[0]), 2)
                smartframes.add(frame)
                if keyframe.select_control_point:
                    frame_range.append(frame)

        return smartframes

    #get the frame range
    frame_range = []
    inbetweens = []
    atb = context.scene.animtoolbox
    if atb.range_type == 'CURRENT':
        frame_range = [context.scene.frame_current]
        
    elif atb.range_type == 'RANGE':
        #make sure that the first frame is before the second
        if atb.bake_frame_start > atb.bake_frame_end:
            atb.bake_frame_start = atb.bake_frame_end
        frame_range = list(range(atb.bake_frame_start, atb.bake_frame_end+1))
    
    elif obj.animation_data is None:
        return frame_range, inbetweens
    elif obj.animation_data.action is None:
        return frame_range, inbetweens
    
    elif atb.range_type == 'SELECTED_RANGE':
        # Create a list of a keyframes between the first selected keyframes and the last selected one
        selected_frame_range(frame_range)
        if frame_range:
            frame_range = list(range(int(min(frame_range)), int(max(frame_range))+1))

    elif atb.range_type == 'SELECTED':

        smartframes = selected_frame_range(frame_range)
        smartframes = sorted(smartframes)
        frame_range = sorted(set(frame_range))
        
        #getting the inbetweens
        smartframes += add_inbetweens(list(smartframes))
        smartframes = sorted(smartframes)

        #getting the inbetweens within the frame range
        inbetweens = []
        for frame in frame_range:
            index = smartframes.index(frame)
            if frame == smartframes[-1]:
                continue
            if smartframes[index+1] in frame_range or smartframes[index+2] in frame_range:
                continue
            inbetweens.append(smartframes[index+1])
            inbetweens.append(smartframes[index+2])

    return frame_range, inbetweens

class MatrixClipboard:
    '''What the copy operators keep for the paste operators.

    Only names and matrices are stored, never bones or objects, so the
    clipboard stays valid after an undo or when the scene changes.'''

    def __init__(self):
        self.clear_world()
        self.clear_relative()

    def clear_world(self):
        self.world = None           # matrix for items that were not copied themselves
        self.world_items = {}       # {object name: matrix} or {object name: {bone name: matrix}}

    def clear_relative(self):
        self.relative = None        # distance for items that were not copied themselves
        self.relative_items = {}    # {object name: matrix} or {object name: {bone name: matrix}}
        self.source_name = None     # the active bone or object the distances are measured from
        self.source_rig_name = None # the armature of the source bone, None when the source is an object

    @staticmethod
    def find(items, obj_name, bone_name = None):
        '''The matrix stored for an object or one of its bones, or None'''
        stored = items.get(obj_name)
        if isinstance(stored, dict):
            return stored.get(bone_name)
        return stored if bone_name is None else None

clipboard = MatrixClipboard()

class CopyMatrix(bpy.types.Operator):
    """Copy the world matrix of the selected objects or bones"""
    bl_idname = "anim.copy_matrix"
    bl_label = "Copy Matrix"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        if context.object is not None:
            return True
        cls.poll_message_set("Select the objects or bones to copy")
        return False
    
    def invoke(self, context, event):
        
        notification_invoke(self, context)
        context.window_manager.modal_handler_add(self)
        self.execute(context)
        return {'RUNNING_MODAL'}
    
    def modal(self, context, event):
        
        return_modal = update_notification(self, context, event)
                
        return return_modal
            
    def execute(self, context):
        clipboard.clear_world()
        
        for obj in context.selected_objects:
            if obj.mode == 'POSE':
                if not context.selected_pose_bones:
                    return {'CANCELLED'}
                for bone in context.selected_pose_bones:
                    if bone.id_data != obj:
                        continue

                    bone_matrix = obj.matrix_world @ bone.matrix.copy()
                    clipboard.world_items.setdefault(obj.name, dict())[bone.name] = bone_matrix
                        
                    #the active bone is pasted to bones that were not copied; any bone will do when the active one is not selected
                    if bone == context.active_pose_bone or clipboard.world is None:
                        clipboard.world = bone_matrix
                
            else:
                clipboard.world = obj.matrix_world.copy()
                clipboard.world_items[obj.name] = clipboard.world

        return {'FINISHED'}

class PasteMatrix(bpy.types.Operator):
    """Give the selection the copied world matrix, on the current frame or on the frames chosen in Paste To. Keys are added with auto keying on or on a range"""
    bl_idname = "anim.paste_matrix"
    bl_label = "Paste Matrix"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        if context.object is None:
            cls.poll_message_set("Select the objects or bones to paste to")
            return False
        return library.poll(cls, context)
    
    def execute(self, context):
        with unreached.collecting():
            result = self.paste(context)
        unreached.report(self, ("the copied pose", "the copied pose"))
        return result

    def paste(self, context):
        matrix = clipboard.world
        if matrix is None:
            self.report({'INFO'}, 'Copy a matrix first')
            return {'CANCELLED'}
        scene = context.scene
        frame_current_final = scene.frame_current_final
        
        bones_prevrot = dict()
        constrained = set()
        #constraint evaluation is
        # con.target.matrix_world.copy() @ con.inverse_matrix @ basis
        #to flip it I use
        # con.inverse_matrix.inverted() @ con.target.matrix_world.copy().inverted() @ matrix
        # to find the basis (Matrix.Identity(4) + con.target.matrix_world @ con.inverse_matrix).inverted() @ (2 * matrix)
        
        #finding the influence
        # using for location and rotation obj.matrix_basis = (Matrix.Identity(4) + 0.3 * (con.target.matrix_world @ con.inverse_matrix - Matrix.Identity(4))).inverted() @ matrix
        # using for scale obj.matrix_basis = (Matrix.Identity(4).lerp(offset, 0.7)).inverted() @ matrix
        #formula for the rest of the constraints
        # diff = basis.inverted() @ obj.matrix_parent_inverse.inverted() @ obj.parent.matrix_world.inverted() @ matrix_world 
        # obj.matrix_basis = obj.matrix_parent_inverse.inverted() @ obj.parent.matrix_world.inverted() @ matrix @ diff.inverted()
           
        #apply the new matrix with the difference
        for obj in library.changeable(context.selected_objects):
            frame_range, inbetweens = get_frame_range(context, obj)
            fcu_inbetweens = dict()

            # Checking for locked fcurves before iterating
            locked_fcus = get_locked_fcus(obj)
            

            for frame in sorted(frame_range + inbetweens):
                animdata.set_scene_frame(scene, frame)
                if obj.mode == 'POSE':
                    #first get all the bones and matrices before writing back
                    bones_matrices = dict()
                    goals = dict()
                    for bone in context.selected_pose_bones:
                        if bone.id_data != obj:
                            continue
                        matrix_copied = clipboard.find(clipboard.world_items, obj.name, bone.name)
                        if matrix_copied is None:
                            matrix_copied = matrix
                        
                        matrix_copied = obj.matrix_world.inverted() @ matrix_copied
                        goals[bone] = matrix_copied
                        #Store the matrices for each bone that will use it
                        matrix_copied = reverse_childof_constraint(bone, matrix_copied, constrained)
                        
                        #use matrix for bones without constraints
                        bones_matrices.update({bone : matrix_copied})
                        
                    #Reordering the bones, so that we apply first the matrix offset to the constrained bones
                    bones_matrices = reorder_bones_matrices(bones_matrices, constrained)

                    paste_bones_matrices(bones_matrices, constrained, goals = goals)

                    #adding the keyframes
                    for bone in bones_matrices.keys():
                        paste_keyframes_get_inbetweens(scene, bone, inbetweens, frame, frame_range, fcu_inbetweens, locked_fcus, bones_prevrot)
                        
                else:
                    target = obj
                    matrix_copied = reverse_childof_constraint(target, matrix, constrained)
                    paste_bone_matrix(target, matrix_copied, constrained, goal = matrix)
                    
                    paste_keyframes_get_inbetweens(scene, target, inbetweens, frame, frame_range, fcu_inbetweens, locked_fcus, bones_prevrot)
            
            if len(frame_range) > 1:
                time = animdata.time_map(obj, animdata.assigned_action(obj))
                if inbetweens:
                    add_interpolations(fcu_inbetweens.keys(), fcu_inbetweens, frames  = frame_range[:-1], time = time)
                else:
                    set_auto_handles(fcu_inbetweens.keys(), frame_range, time)
            
        if context.scene.frame_current_final != frame_current_final:
            scene.frame_current = int(frame_current_final)
            scene.frame_subframe = frame_current_final % 1
            
        #Turn off markers frame range if it' activated
        if context.scene.animtoolbox.bake_frame_range:
            context.scene.animtoolbox.bake_frame_range = False
        return {'FINISHED'}

class CopyRelativeMatrix(bpy.types.Operator):
    """Copy the offset of the selected objects or bones to the active one"""
    bl_idname = "anim.copy_relative_matrix"
    bl_label = "Copy Relative Matrix"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        if context.object is not None:
            return True
        cls.poll_message_set("Select the objects or bones, and make active the one they are relative to")
        return False
    
    def invoke(self, context, event):
        obj = context.object
        if context.selected_pose_bones:
            if len(context.selected_pose_bones) < 2 and len(context.selected_objects)  < 2:
                return {'CANCELLED'}
        else:
            if len(context.selected_objects)  < 2:
                return {'CANCELLED'}
            
        selection = context.active_pose_bone.name if context.active_pose_bone and obj.mode == 'POSE' else context.active_object.name
        notification_invoke(self, context, text = 'Copy Matrix relative to ' + selection)
        context.window_manager.modal_handler_add(self)
        self.execute(context)
        
        return {'RUNNING_MODAL'}
    
    def modal(self, context, event):
        
        return_modal = update_notification(self, context, event)       
        return return_modal
    
    def execute(self, context):
        clipboard.clear_relative()
        
        #get the source bone or object
        if context.active_pose_bone:
            source_active = context.active_pose_bone
            clipboard.source_rig_name = source_active.id_data.name
            source_matrix = source_active.matrix            
        else:
            source_active = context.active_object
            source_matrix = source_active.matrix_world

        clipboard.source_name = source_active.name
        
        for obj in context.selected_objects:
            if obj.type == 'ARMATURE':
                #Get the distance from the selected bones
                for bone_relative in obj.pose.bones:
                    if not bone_relative.select:
                        continue
                    if bone_relative == source_active:
                        continue
                    
                    #Adding the offset from the armature transform both for the active and relative
                    rig_offset = obj.matrix_world
                    if source_active.id_data.type == 'ARMATURE':
                        rig_offset = source_active.id_data.matrix_world.inverted() @ rig_offset
                        
                    matrix_dist = source_matrix.inverted() @ rig_offset @ bone_relative.matrix

                    #store each bone matrix distance by object and bone name
                    clipboard.relative = matrix_dist
                    clipboard.relative_items.setdefault(obj.name, dict())[bone_relative.name] = matrix_dist

            else:
                if obj == source_active:
                    continue  
                matrix_dist = source_matrix.inverted() @ obj.matrix_world
                clipboard.relative = matrix_dist
                clipboard.relative_items[obj.name] = matrix_dist
    
        return {'FINISHED'}

def paste_keyframes_get_inbetweens(scene, target, inbetweens, frame, frame_range, fcu_inbetweens, locked_fcus, bones_prevrot):

    #Make sure the rotation is compatible with the previous rotation
    compatible_rotation(target, bones_prevrot)

    #if autokey is turned on then add a keyframe
    if (scene.tool_settings.use_keyframe_insert_auto or scene.animtoolbox.range_type != 'CURRENT') and 'target' in locals():
        if frame not in inbetweens:
            add_keyframe(target, locked_fcus)
        #store the inbetween values
        if len(frame_range) > 1:
            fcu_inbetweens = get_fcu_inbetweens(target, frame, fcu_inbetweens, inbetweens)

#How often the matrix of a constrained bone is corrected at most, how close is close enough,
#and how many times over a correction is applied at most
CONSTRAINT_ROUNDS = 16
CONSTRAINT_TOLERANCE = 1e-5
CONSTRAINT_MAX_GAIN = 12.0

#How far a bone or object may stay from its matrix before the tool tells the user (largest value of the matrices)
CONSTRAINT_REPORT_DIFFERENCE = 1e-3
#How many names a report lists
CONSTRAINT_REPORT_NAMES = 5

def matrix_difference(matrix_a, matrix_b):
    '''The largest difference between two values of the matrices'''
    return max(abs(a - b) for row_a, row_b in zip(matrix_a, matrix_b) for a, b in zip(row_a, row_b))

class UnreachedMatrices:
    '''The bones and objects that their constraints kept away from the matrix a tool gave them.

    A tool runs inside collecting() and calls report() afterwards, which shows one warning: which items, on how
    many frames, and how far off they stayed at most. Nothing is recorded outside collecting().'''

    def __init__(self):
        self.depth = 0
        #{item key (core/lookup.py): [scene frames, largest distance, largest angle in degrees]}
        self.items = dict()
        #what the last report() said, None when everything was reached
        self.last_message = None

    @contextlib.contextmanager
    def collecting(self):
        if not self.depth:
            self.items.clear()
            self.last_message = None
        self.depth += 1
        try:
            yield self
        finally:
            self.depth -= 1

    def add(self, item, reached, target):
        '''Note that the item ended at the matrix reached instead of the target, on the current frame'''
        if not self.depth or matrix_difference(reached, target) < CONSTRAINT_REPORT_DIFFERENCE:
            return
        entry = self.items.setdefault(lookup.item_key(item), [set(), 0.0, 0.0])
        entry[0].add(round(bpy.context.scene.frame_current_final, 2))
        entry[1] = max(entry[1], (reached.to_translation() - target.to_translation()).length)
        angle = reached.to_quaternion().rotation_difference(target.to_quaternion()).angle
        entry[2] = max(entry[2], math.degrees(min(angle, 2 * math.pi - angle)))

    def message(self, what):
        '''The warning for the items noted, or None. what: (for one item, for more), such as
        ("its baked pose", "their baked pose")'''
        if not self.items:
            return None
        keys = sorted(self.items, key = lambda key: (key[0][0], key[0][1] or '', key[1] or ''))
        several_objects = len({key[0] for key in keys}) > 1
        names = []
        for (object_name, _), bone_name in keys:
            if bone_name is None:
                names.append(object_name)
            else:
                names.append('%s: %s' % (object_name, bone_name) if several_objects else bone_name)
        listed = ', '.join(names[:CONSTRAINT_REPORT_NAMES])
        if len(names) > CONSTRAINT_REPORT_NAMES:
            listed += ' and %d more' % (len(names) - CONSTRAINT_REPORT_NAMES)
        bones = sum(1 for key in keys if key[1] is not None)
        kind = 'bone' if bones == len(keys) else 'object' if not bones else 'item'
        count = len(keys)
        frames = set().union(*(entry[0] for entry in self.items.values()))
        distance = max(entry[1] for entry in self.items.values())
        angle = max(entry[2] for entry in self.items.values())
        off = []
        if distance >= CONSTRAINT_REPORT_DIFFERENCE:
            off.append('%.3g units' % distance)
        if angle >= 0.05:
            off.append('%.3g degrees' % angle)
        return 'Constraints kept %d %s%s from %s%s: %s (%s)' % (
            count, kind, '' if count == 1 else 's', what[0] if count == 1 else what[1],
            ' on %d frames' % len(frames) if len(frames) > 1 else '', listed,
            'up to %s off' % ' and '.join(off) if off else 'off in scale')

    def report(self, operator, what):
        '''Show the warning of message() on the operator. Returns it, or None'''
        self.last_message = self.message(what)
        if self.last_message:
            operator.report({'WARNING'}, self.last_message)
        return self.last_message

unreached = UnreachedMatrices()

class CorrectionGain:
    '''How much larger the corrections of one channel have to be made.

    A constraint that blends towards its own target only lets a part of a correction through.
    That part is measured from how much the last correction helped.'''

    def __init__(self):
        self.gain = 1.0
        self.previous = None
        self.trusted = True

    def next(self, missing):
        '''missing: how far the channel still is from the target. Returns the gain for the next correction'''
        if self.trusted and self.previous is not None and self.previous > CONSTRAINT_TOLERANCE:
            passed = (1 - missing / self.previous) / self.gain
            if passed <= 0:
                self.gain = 1.0
            else:
                self.gain = min(max(1 / passed, 1.0), CONSTRAINT_MAX_GAIN)
        self.previous = missing
        return self.gain if self.trusted else 1.0

    def distrust(self):
        self.gain, self.trusted = 1.0, False

def settle_constrained_matrix(context, bone, matrix_attr, target, given_for = None):
    '''Correct the matrix that was just given to a bone with constraints, until the bone ends up at the target.

    The constraints move the bone away from the matrix it was given. What is missing in location, rotation
    and scale is added and the result is evaluated again. That is exact at once for a constraint that adds
    a fixed offset. For a constraint that blends, the corrections are made as much larger as the blend
    takes away. When the target cannot be reached, behind a limit or a constraint at full influence, the
    bone keeps the matrix that came closest.

    given_for: for a bone that also has Child Of constraints, the function that turns the matrix the bone
    should end up with into the matrix that is handed to it.'''
    if given_for is None:
        given_for = lambda matrix: matrix
    target_location, target_rotation, target_scale = target.decompose()
    wanted = target.copy()
    given = None
    best_difference, best_wanted, best_given = None, wanted, None
    gains = CorrectionGain(), CorrectionGain(), CorrectionGain()
    enlarged = False

    for _ in range(CONSTRAINT_ROUNDS):
        reached = getattr(bone, matrix_attr).copy()
        difference = matrix_difference(reached, target)
        if best_difference is None or difference < best_difference - 1e-9:
            best_difference, best_wanted, best_given = difference, wanted, given
        elif enlarged:
            #The larger correction made it worse, these constraints do not behave like a blend.
            #Go back to the closest result and continue with plain corrections
            for gain in gains:
                gain.distrust()
            enlarged = False
            wanted, given = best_wanted, best_given
            if given is not None:
                setattr(bone, matrix_attr, given)
                context.view_layer.update()
            continue
        else:
            #A plain correction that does not help: the target cannot be reached
            break
        if difference < CONSTRAINT_TOLERANCE:
            return

        location, rotation, scale = wanted.decompose()
        reached_location, reached_rotation, reached_scale = reached.decompose()

        missing = target_location - reached_location
        location_gain = gains[0].next(missing.length)
        location = location + missing * location_gain

        #the rotation that is missing, the short way round
        turn = target_rotation @ reached_rotation.inverted()
        if turn.w < 0:
            turn.negate()
        axis, angle = turn.to_axis_angle()
        rotation_gain = gains[1].next(abs(angle))
        rotation = Quaternion(axis, angle * rotation_gain) @ rotation

        ratios = [goal / got if abs(got) > 1e-8 and goal / got > 0 else 1.0 for goal, got in zip(target_scale, reached_scale)]
        scale_gain = gains[2].next(max(abs(ratio - 1) for ratio in ratios))
        scale = Vector([value * ratio ** scale_gain for value, ratio in zip(scale, ratios)])

        enlarged = max(location_gain, rotation_gain, scale_gain) > 1.0
        wanted = Matrix.LocRotScale(location, rotation, scale)
        given = given_for(wanted)
        setattr(bone, matrix_attr, given)
        #important to have the extra update
        context.view_layer.update()
    else:
        #out of rounds: is the last correction the closest one?
        if matrix_difference(getattr(bone, matrix_attr), target) < best_difference:
            unreached.add(bone, getattr(bone, matrix_attr).copy(), target)
            return

    if given is not best_given and best_given is not None:
        setattr(bone, matrix_attr, best_given)
        context.view_layer.update()
    unreached.add(bone, getattr(bone, matrix_attr).copy(), target)

def reverse_childof_constraint(source, matrix_source, constrained = None):
    
    if constrained is None:
        constrained = set()
    obj = source.id_data
    if not len(source.constraints):
        return matrix_source #@ obj.matrix_world.inverted()
    
    offsets = []
    offset_inv = Matrix.Identity(4)
    offset_inv_lerp = Matrix.Identity(4)

    #If the source is a bone then get the Armature matrix to add to the calculation
    if type(source) == bpy.types.PoseBone:
        obj_offset = obj.matrix_world
    else:
        obj_offset = Matrix.Identity(4)
    
    #iterate and store all the inverted offsets of all the child constraints
    for con in source.constraints:
        if con.mute or not con.influence:
            continue
        if hasattr(con, 'target') and con.target is None:
            continue
        if con.type != 'CHILD_OF':
            constrained.add(source)
            continue
        if con.subtarget == '':
            parent_matrix = obj_offset.inverted() @ con.target.matrix_world
            #remove obj.matrix_world when connected to an object
            offset = parent_matrix @ con.inverse_matrix - Matrix.Identity(4)
            #offset for the scale with influence already included
            offset_lerp = Matrix.Identity(4).lerp(parent_matrix @ con.inverse_matrix, con.influence)
        else:
            
            parent_matrix = con.target.pose.bones[con.subtarget].matrix

            if con.target != obj:
                parent_matrix = obj_offset.inverted() @ con.target.matrix_world @ parent_matrix

            #Include armature object matrix
            offset =  parent_matrix @ con.inverse_matrix - Matrix.Identity(4)
            offset_lerp = Matrix.Identity(4).lerp(parent_matrix @ con.inverse_matrix, con.influence)

        #Adding the influence to the offset
        offset = Matrix.Identity(4) + con.influence * offset

        offset_inv = offset_inv @ offset.inverted() 
        offset_inv_lerp = offset_inv_lerp @ offset_lerp.inverted()

        offsets.append(offset)
    
    if not offsets:
        return  matrix_source
    
    #final Matrix values
    matrix_basis =  offset_inv @ matrix_source
    matrix_lerp = offset_inv_lerp @ matrix_source 
    loc, rot, scale = matrix_basis.decompose()
    loc_lerp, rot_lerp, scale_lerp = matrix_lerp.decompose()
    
    matrix_basis = Matrix.LocRotScale(loc, rot_lerp, scale_lerp)
    
    return matrix_basis

def reorder_bones_matrices(bones_matrices, constrained):
    '''The bones in the order to paste them: each one after the pasted bones it depends on, its parents and the
    targets of its constraints, and otherwise in the order they came. A matrix is set against the evaluated pose of
    the parents, and a constrained bone is settled against the pose of its targets, so those have to be pasted
    first. Bones that depend on each other in a loop keep their order'''
    items = list(bones_matrices)
    pasted = set(items)
    position = {item: index for index, item in enumerate(items)}

    def depends_on(item):
        found = set()
        parent = item.parent
        while parent is not None:
            found.add(parent)
            parent = parent.parent
        for con in item.constraints:
            target = getattr(con, 'target', None)
            if target is None:
                continue
            subtarget = getattr(con, 'subtarget', '')
            if subtarget and target.pose is not None:
                found.add(target.pose.bones.get(subtarget))
            else:
                found.add(target)
        found.discard(item)
        return sorted(found.intersection(pasted), key = position.get)

    ordered = []
    visiting, done = set(), set()

    def visit(item):
        if item in done or item in visiting:
            return
        visiting.add(item)
        for other in depends_on(item):
            visit(other)
        visiting.discard(item)
        done.add(item)
        ordered.append(item)

    for item in items:
        visit(item)
    return {item: bones_matrices[item] for item in ordered}

def paste_bone_matrix(bone, matrix_copied, constrained, bones = (), x_filter = True, goal = None):
    '''Give a bone or an object its matrix.

    matrix_copied: the matrix to hand to it, with its Child Of constraints already taken out.
    goal: the matrix it should end up with. Only needed when it has Child Of constraints together with
    other constraints, without it the matrix that is handed over is taken as the goal.'''
    # Determine whether to use bone.matrix or bone.matrix_world
    if hasattr(bone, 'matrix'):  # Check if it's a bone
        matrix_attr = 'matrix'
    elif hasattr(bone, 'matrix_world'):  # Check if it's an object
        matrix_attr = 'matrix_world'
    else:
        raise AttributeError("The provided 'bone' does not have a valid matrix attribute.")
    
    context = bpy.context
    if x_filter and goal is not None and bone in constrained:
        goal = filter_matrix_properties(context, getattr(bone, matrix_attr), goal)
    if x_filter : matrix_copied = filter_matrix_properties(context, getattr(bone, matrix_attr), matrix_copied)
    setattr(bone, matrix_attr, matrix_copied) # bone.id_data.matrix_world.inverted() @ 
    
    children = set(bone.children_recursive).intersection(bones)
    if children or bone in constrained:
        context.view_layer.update()
    #Check if the bone has constrainsts on it that need extra iteration
    if bone not in constrained:
        return
    
    if goal is None:
        settle_constrained_matrix(context, bone, matrix_attr, matrix_copied)
    else:
        settle_constrained_matrix(context, bone, matrix_attr, goal, lambda matrix: reverse_childof_constraint(bone, matrix))

def paste_bones_matrices(bones_matrices, constrained, x_filter = True, goals = None):
    '''goals: the matrices the bones should end up with, see paste_bone_matrix'''
    #running again separatly in case the bones are in a hierarchy and influencing each other
    pasted_bones = set()
    for bone, matrix_copied in bones_matrices.items():
        #Get the rest of the bones to check if they are children of the current bone
        bones = set(bones_matrices.keys()).difference(pasted_bones)
        paste_bone_matrix(bone, matrix_copied, constrained, bones, x_filter, goals.get(bone) if goals else None)
        pasted_bones.add(bone)

class PasteRelativeMatrix(bpy.types.Operator):
    """Put the selection back at the copied offset to the active object or bone, on the current frame or on the frames chosen in Paste To"""
    bl_idname = "anim.paste_relative_matrix"
    bl_label = "Paste Relative Matrix"
    bl_options = {'REGISTER', 'UNDO'}
    
    @classmethod
    def poll(cls, context):
        if context.object is None:
            cls.poll_message_set("Select the objects or bones to paste to")
            return False
        return library.poll(cls, context)
    
    def execute(self, context):
        with unreached.collecting():
            result = self.paste(context)
        unreached.report(self, ("the pasted pose", "the pasted pose"))
        return result

    def paste(self, context):
        obj = context.object
        scene = context.scene
        frame_current = scene.frame_current
        matrix_dist = clipboard.relative
        if matrix_dist is None or clipboard.source_name is None:
            self.report({'INFO'}, 'Copy a relative matrix first')
            return {'CANCELLED'}
        
        source_rig = None
        source_bone = None
        source_obj = None
        # Store previous rotations to be compared and avoid flips
        bones_prevrot = dict()
        constrained = set()
        #get the source matrix
        if clipboard.source_rig_name is not None:
            source_rig = bpy.data.objects.get(clipboard.source_rig_name)
            if source_rig is not None and source_rig.pose is not None:
                source_bone = source_rig.pose.bones.get(clipboard.source_name)
            if source_bone is None:
                self.report({'INFO'}, 'The bone the matrix was copied from is gone')
                return {'CANCELLED'}
            source_obj = source_rig
            #Get the current matrix of the source bone
            matrix_source = source_bone.matrix
        else:
            source_obj = bpy.data.objects.get(clipboard.source_name)
            if source_obj is None:
                self.report({'INFO'}, 'The object the matrix was copied from is gone')
                return {'CANCELLED'}
            matrix_source = source_obj.matrix_world
            
        for obj in library.changeable(context.selected_objects):
            #if the source object was in object mode during copy and now it's pose mode then quit
            frame_range, inbetweens = get_frame_range(context, obj)
            fcu_inbetweens = dict()
            
            # Checking for locked fcurves before iterating
            locked_fcus = get_locked_fcus(obj)

            for frame in sorted(frame_range+inbetweens):
                animdata.set_scene_frame(scene, frame)
                if obj.mode == 'POSE':
                    bones_matrices = dict()
                    goals = dict()
                    for bone in context.selected_pose_bones:
                        if bone.id_data != obj:
                            continue
                        #check that the selected bone is not the source bone
                        if bone == source_bone:
                            continue
                                                
                        #get the matrix from the bone itself
                        bone_matrix_dist = clipboard.find(clipboard.relative_items, obj.name, bone.name)
                        if bone_matrix_dist is None:
                            bone_matrix_dist = matrix_dist
                        
                        #Adding the offset from the armature transform both for the active and relative
                        #If it's the same Armature it will cancel each other
                        rig_offset = obj.matrix_world.inverted()
                        if source_rig:
                            rig_offset = rig_offset @ source_rig.matrix_world
                        matrix_new = rig_offset @ matrix_source @ bone_matrix_dist 
                        goals[bone] = matrix_new

                        #Store the matrices for each bone that will use it
                        matrix_new = reverse_childof_constraint(bone, matrix_new, constrained)

                        bones_matrices.update({bone : matrix_new})
     
                    #Reordering the bones, so that we apply first the matrix offset to the constrained bones
                    bones_matrices = reorder_bones_matrices(bones_matrices, constrained)

                    paste_bones_matrices(bones_matrices, constrained, goals = goals)

                    for bone in bones_matrices.keys():
                        paste_keyframes_get_inbetweens(scene, bone, inbetweens, frame, frame_range, fcu_inbetweens, locked_fcus, bones_prevrot)
                        
                else:
                    target = obj
                    #check that the selected obj is not the source object
                    if source_rig is None and target == source_obj:
                        continue

                    obj_matrix_dist = clipboard.find(clipboard.relative_items, obj.name)
                    if obj_matrix_dist is None:
                        obj_matrix_dist = matrix_dist
                        
                    matrix_goal = matrix_source @ obj_matrix_dist
                    matrix_new = reverse_childof_constraint(target, matrix_goal, constrained)
                    paste_bone_matrix(target, matrix_new, constrained, goal = matrix_goal)
                        
                    paste_keyframes_get_inbetweens(scene, target, inbetweens, frame, frame_range, fcu_inbetweens, locked_fcus, bones_prevrot)
            
            if len(frame_range) > 1:
                time = animdata.time_map(obj, animdata.assigned_action(obj))
                if inbetweens:
                    add_interpolations(fcu_inbetweens.keys(), fcu_inbetweens, frames  = frame_range[:-1], time = time)
                else:
                    set_auto_handles(fcu_inbetweens.keys(), frame_range, time)

        #return to the original frame in case of using frame range
        if context.scene.frame_current != frame_current:
            scene.frame_current = frame_current
        
        #Turn off markers frame range if it' activated
        if context.scene.animtoolbox.bake_frame_range:
            context.scene.animtoolbox.bake_frame_range = False
        return {'FINISHED'}

def copy_paste_world_update(self, context):
    if self.copy_paste_world:
        self.copy_paste_relative = not self.copy_paste_world

def copy_paste_relative_update(self, context):
    if self.copy_paste_relative:
        self.copy_paste_world = not self.copy_paste_relative

def bake_range_type(self, context):
    #start bake range with 10 frames range around the current frame
    if self.range_type != "RANGE":
        return
    if self.bake_frame_end:
        return
    self.bake_frame_start = context.scene.frame_current - 5
    self.bake_frame_end = context.scene.frame_current + 5

def bake_frame_end_limit(self, context):
    #property update - limit the frame start to be smaller then frame end
    if self.bake_frame_start > self.bake_frame_end:
        self.bake_frame_start = self.bake_frame_end

def bake_frame_start_limit(self, context):
    #property update - limit the frame start to be smaller then frame end
    if self.bake_frame_start > self.bake_frame_end:
        self.bake_frame_end = self.bake_frame_start
