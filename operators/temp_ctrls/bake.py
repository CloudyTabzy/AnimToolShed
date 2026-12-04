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

"""Smart Bake: move animation between bones and controllers, on every frame or on the original keys."""

import bpy
from mathutils import Matrix
from .. import anim_tools
from ...core import selection
from ...core import animdata
from .registry import find_empty_ctrl
from .constraints import get_con_influence, get_constrained_bones
from .rig import find_pole_vector, get_bone_matrix
from .fcurves import (
    add_missing_ctrl_smartfcurves, add_missing_fcurves, copy_modifiers, get_bone_layers_actions,
    get_enabled_keyframes, get_framerange, get_smartfcurve, get_smartframes, get_transforms_array, key_frames,
    paste_modifiers, remove_unnecessey_keyframes, replace_rot_mode, scene_frames, smartbake_add_fcurve, smartfcu,
)

class BakeOptions:
    '''The faster ways of a bake. Both give the same keys as the plain way, and
    the tests switch them off to compare (test_bake_keys.py)'''
    __slots__ = ("batch_keys", "skip_unchanged_parents")

    def __init__(self):
        #write the keys of each F-curve in one go after the last frame (animdata.KeyBatch)
        self.batch_keys = True
        #no scene update after pasting a bone whose evaluated pose stays as it is (keeps_pose)
        self.skip_unchanged_parents = True

options = BakeOptions()

def smartbake_to_ctrls(context, self, posebones, ctrls, ctrl_rig = None, distance = False):
    #Iterating over posebones
    #Getting all the fcurves from the posebones from all the layer actions
    #Iterating over the posebone fcurves
    #Adding missing fcurves
    #Iterating over the ctrlbones
    #Converting posebone datapath to ctrlbone datapath
    #Creating smartfcurve from the fcurve
    #Merging smartcurves
    #Merging to smartframes

    scene = context.scene
    frame_current = scene.frame_current
    smartfcus = dict()
    smartframes = set()
    #Store all the fcurves data and the frame count
    for posebone, ctrl_bone in zip(posebones, ctrls):
        #Boolean to check if an fcurve was found
        org_rig = posebone.id_data
        path = posebone.path_from_id()
        if not ctrl_rig:
            ctrl_rig = org_rig.animtoolbox.controller
        
        if ctrl_rig:
            if not hasattr(ctrl_rig, 'animation_data'):
                continue
            if ctrl_rig.animation_data is None:
                continue
            if ctrl_rig.animation_data.action is None:
                continue
        
        transforms = get_transforms_array(posebone)
        actions = set()
        get_bone_layers_actions(posebone, actions)
        if posebone.id_data.animation_data.action:
            actions.add(posebone.id_data.animation_data.action)

        #getting all the fcurves from all the actions
        fcus = (fcu for action in actions for fcu in animdata.fcurves_of(org_rig, action))

        ctrl_rig = ctrl_bone.id_data
        
        #######Get smartfcurves from the current fcurves#########
        for fcu in fcus:
            if path not in fcu.data_path:
                continue
            #check that it's a really a transform channel
            if not any(fcu.data_path.endswith(transform) for transform in transforms.keys()):
                continue

            #if it's using euler and has too many array coming from quaternion, then skip
            #fixes a bug with the last index in case there is both euler and quaternion and we bake from euler to quaternion
            if 'rotation' in fcu.data_path:
                if len(ctrl_bone.rotation_mode) == 3 and fcu.array_index > 2: 
                    continue

            smartfcurve = get_smartfcurve(fcu, smartfcus, posebone, fcu.data_path, index = None, sb = self.smartbake)
        
        add_missing_ctrl_smartfcurves(self, ctrl_bone, posebone, smartfcus)

        #####Assign all the properties to the smartfcurves and change from posebone to ctrl bone######
        for smartfcurve in smartfcus.values():
            if posebone != smartfcurve.posebone:
                continue
            
            if type(ctrl_bone) == bpy.types.PoseBone:
                #change smartfcurve attributes from original to ctrl bone                
                ctrl_path = ctrl_bone.path_from_id()
                new_data_path = smartfcurve.data_path.replace(path, ctrl_path)
            else:
                #in case it's an empty, keep only the transform
                new_data_path = smartfcurve.data_path.replace(path + '.', '')
                                
            new_data_path = replace_rot_mode(new_data_path, ctrl_bone)
            
            smartfcurve.ctrlbone = ctrl_bone
            smartfcurve.data_path = new_data_path
            smartfcurve.posebone = posebone
            smartfcurve.group = ctrl_bone.name

            #using distance for relative controls
            if distance:
                smartfcurve.distance = Matrix.Identity(4)                    
                if self.ws_type in {'TRACK', 'CURSOR'}:
                    ctrl_bone_matrix = ctrl_bone.matrix if type(ctrl_bone) == bpy.types.PoseBone else ctrl_bone.matrix_world
                    smartfcurve.distance = (self.org_obj.matrix_world @ posebone.matrix).inverted() @ ctrl_bone_matrix #@ ctrl_bone.id_data.matrix_world
            
            #getting the action or channelbag for adding new fcurves
            fcurves_container = animdata.channelbag_of(ctrl_rig, ctrl_rig.animation_data.action, ensure=True)
            fcu_new = smartbake_add_fcurve(fcurves_container, new_data_path, smartfcurve.index, smartfcurve.group)
            smartfcurve.update_fcurves(fcu_new, new_data_path, ctrl_rig)
            if anim_tools.filter_properties(self, fcu_new):
                fcu_new.select = False
                fcu_new.hide = True

    smartframes = get_smartframes(scene, smartfcus)
    smartframes = sorted(smartframes)
    
    smartbake_write_keyframes(scene, smartframes, smartfcus, bake_ctrls = True)
      
    add_interpolations(smartfcus)
    scene.frame_set(frame_current)

def smartbake_to_ik(context, posebones, chain, sb):
    
    scene = context.scene
    frame_current = scene.frame_current
    ctrls = chain.ctrls_to_bake
    #the IK turns the bones of the chain between the base and the IK control, it does not scale them: their scale
    #is baked from the original bones, or a scale that is animated would stay at the value of the first frame
    scale_only = [ctrl for ctrl in chain.ctrls if ctrl not in ctrls]
    smartfcus = dict()
    smartframes = set()
    bone_path_ids = [bone.path_from_id() for bone in posebones if bone.btc.setup_id]
    actions = set()
    #Using this dict to get actions per object/slot
    obj_actions = dict()

    for bone in chain.org_bones:
        get_bone_layers_actions(bone, actions)
        obj = bone.id_data
        if obj.animation_data.action:
            actions.add(obj.animation_data.action)
        obj_actions = ({obj : actions})

    #Store all the fcurves data and the frame count
    #It is going to use the smartframes from the overall frames
    frames_start = []
    frames_end = []
    for obj, action in obj_actions.items():
        for action in actions:
            if action is None:
                continue
            fcurves = animdata.fcurves_of(obj, action)
            timed = False
            for fcu in fcurves:
                #check if the fcurve is in the original bones
                path = fcu.data_path.split('"].')[0] + ('"]')
                if path not in bone_path_ids:
                    continue
                if not timed:
                    #as in smartfcu.update_frames: where a strip fades in or out every frame is baked, and a strip
                    #that repeats its action jumps from its end back to its start, so the frame before each new cycle
                    #is baked
                    smartframes.update(animdata.fading_frames(obj))
                    smartframes.update(round(start - 1, 2) for start in animdata.time_map(obj, action).cycle_starts())
                    timed = True
                #the frames on which the keys are played, which is not where they are stored for an action in a moved strip
                smartframes.update(key_frames(fcu, obj))
                frame_start, frame_end = get_framerange(fcu, obj)
                frames_start.append(frame_start)
                frames_end.append(frame_end)
                if scene.btc.bake_range_type != 'KEYFRAMES':
                    smartframes.update([frame_start, frame_end])

    if not frames_start:
        #the bones of the chain have no keys of their own and move with their parents: as in the other bakes every
        #frame of the scene's range is baked, otherwise the controls would hold the pose of the current frame
        frame_start, frame_end = get_framerange(None, chain.org_bones[0].id_data)
        frames_start.append(frame_start)
        frames_end.append(frame_end)
        smartframes.update(range(frame_start, frame_end))

    smartframes = sorted([round(frame, 2) for frame in smartframes 
                          if min(frames_start) <= frame < max(frames_end)])
    if not sb and smartframes:
        smartframes = [frame for frame in range(int(min(smartframes)), int(max(smartframes))+1)]
    
    #create the fcurves and add them to smartfcurves
    for ctrl in list(ctrls) + scale_only:
        ctrl_action = ctrl.id_data.animation_data.action
        path = ctrl.path_from_id()
        rot = anim_tools.rot_mode_to_channel(ctrl.rotation_mode)

        for transform in (['scale'] if ctrl in scale_only else ['location', rot, 'scale']):
            #add the array length, depends on the transform
            array_len = 4 if transform in ['rotation_quaternion', 'rotation_axis_angle'] else 3
            for array_index in range(array_len):
                data_path = path + '.' + transform
                fcurves = animdata.fcurves_of(ctrl.id_data, ctrl_action, ensure=True)
                try:
                    fcu = fcurves.new(data_path = data_path, index = array_index, group_name = ctrl.name)
                except RuntimeError:
                    #in case it was already existing because of previous setup, find it and clean it
                    fcu = fcurves.find(data_path, index = array_index)
                    if fcu is None:
                        continue
                    fcu.keyframe_points.clear()

                smartfcurve = smartfcu(fcu, ctrl, sb, ik = True)
                smartfcurve.frames = smartframes
                smartfcurve.ctrlbone = ctrl
                smartfcurve.add_inbetweens()
                smartfcurve.add_interpolations()
                smartfcus.update({(fcu.data_path, fcu.array_index) : smartfcurve})

    #every curve is baked on its keys and on the two frames inside each gap that its handles are fitted to, as in
    #the other bakes: with the keys alone the gaps were not fitted
    frames = sorted(set(smartframes).union(*(smartfcurve.all_frames for smartfcurve in smartfcus.values())))
    smartbake_write_keyframes(scene, frames, smartfcus, chain, bake_ctrls = True)
     
    add_interpolations(smartfcus)
    scene.frame_set(frame_current)

def get_ctrl_matrix(bone, fcu, smartfcurve, chain, bones_matrices, bones_goals = None):
    '''Set the matrix of a bone when writing keyframes to the bake.

    bones_goals receives the matrix the bone should end up with, bones_matrices the matrix
    that is handed to it: they differ for a bone with Child Of constraints.'''
    
    org_obj_mat = smartfcurve.org_obj.matrix_world
    #once for each bone or empty on a frame, not once for each of its F-curves
    if bone in bones_matrices:
        return True
    if type(bone) == bpy.types.PoseBone:
        if bone.btc.setup == 'POLE' and chain:
            if not 'location' in fcu.data_path:
                return False
            matrix = find_pole_vector(chain.base_bone, chain.ik_tip, bone)
            bones_matrices.update({bone : matrix.copy()})
            return True
        
    if hasattr(smartfcurve, 'distance'):
        #If it is using track constraint then get the distance, This is currently being used always with worldspace controls
        matrix = org_obj_mat @ smartfcurve.posebone.matrix @ smartfcurve.distance # 
    else:
        matrix = get_bone_matrix(bone)

    if bones_goals is not None:
        bones_goals[bone] = matrix.copy()
    matrix = anim_tools.reverse_childof_constraint(bone, matrix)
    
    #Add the bone and matrix only to bones that are constrained 
    bones_matrices.update({bone : matrix.copy()})
    
    #In case of empties
    if type(bone) != bpy.types.PoseBone:
        bone.matrix_world = matrix
    

    return True


def set_ctrl_matrix(bones, ctrls):
    '''Assigning matrix, in case the original armature has no action'''
    constrained = set()
    bones_matrices = dict()
    goals = dict()
    for bone, ctrl in zip(bones, ctrls):
        if bone.btc.setup =='ROOT':
            continue
        goals[ctrl] = bone.matrix.copy()
        matrix_copied = anim_tools.reverse_childof_constraint(ctrl, goals[ctrl], constrained)
        bones_matrices.update({ctrl : matrix_copied})

    bones_matrices = anim_tools.reorder_bones_matrices(bones_matrices, constrained)
    anim_tools.paste_bones_matrices(bones_matrices, constrained, goals = goals)

def repeats_its_result(con):
    '''True for a constraint that gives the same pose when it is evaluated again on its own result:
    one that copies, tracks or limits, at full influence and without an offset'''
    if con.influence != 1.0 or not con.is_valid:
        return False
    if con.type in {'COPY_TRANSFORMS', 'COPY_ROTATION'}:
        return con.mix_mode == 'REPLACE'
    if con.type == 'COPY_LOCATION':
        return not con.use_offset
    if con.type == 'COPY_SCALE':
        return not con.use_offset and not con.use_add
    return con.type in {'DAMPED_TRACK', 'TRACK_TO', 'LOCKED_TRACK', 'LIMIT_LOCATION', 'LIMIT_ROTATION', 'LIMIT_SCALE'}

def keeps_pose(bone, matrix, rig_has_ik):
    '''True when giving the bone this matrix leaves its evaluated pose as it is, so that the bones below
    it need no scene update before they get their own matrices. That is so when
    - its last enabled constraint copies all the transforms of another bone or object at full influence,
      as the constraint to its controller does while a setup is baked back: the pose does not depend on
      the bone's own transforms, or
    - the matrix is the pose the bone has now, and each of its constraints repeats its result.
    A rig with IK keeps evaluating: the solver starts from the pose of the bones.'''
    if rig_has_ik:
        return False
    constraints = [con for con in bone.constraints if con.enabled and con.influence > 0.0]
    if constraints:
        con = constraints[-1]
        if con.type == 'COPY_TRANSFORMS' and con.influence == 1.0 and con.mix_mode == 'REPLACE' and con.is_valid:
            return True
        if not all(repeats_its_result(con) for con in constraints):
            return False
    return bone.matrix == matrix

def paste_matrices_by_level(bones_matrices, bones, ancestors_of, keeps = lambda bone, matrix: False):
    '''Give the bones their matrices, parents before children.

    The matrix of a bone can only be set after the new pose of its parents was evaluated.
    Bones on the same level of the hierarchy never depend on each other, so the scene is
    evaluated once for a level that needs it, not once for every bone. A parent whose
    evaluated pose stays as it is (keeps(bone, matrix)) needs no update.'''
    levels = dict()
    for bone in bones:
        levels.setdefault(len(ancestors_of(bone)), []).append(bone)

    #the bones that got a matrix since the scene was last evaluated
    waiting = set()
    for depth in sorted(levels):
        if waiting and any(not waiting.isdisjoint(ancestors_of(bone)) for bone in levels[depth]):
            bpy.context.view_layer.update()
            waiting.clear()
        for bone in levels[depth]:
            if type(bone) != bpy.types.PoseBone:
                bone.matrix_world = bones_matrices[bone]
            else:
                matrix = bones_matrices[bone]
                #asked before the matrix is set, while the bone still has its evaluated pose
                unchanged = keeps(bone, matrix)
                bone.matrix = matrix
                if unchanged:
                    continue
            waiting.add(bone)

def smartbake_write_keyframes(scene, smartframes, smartfcus, chain = None, bake_ctrls = False, posebones = set()):
    '''Go through the frames, give the bones their matrices and key them'''
    #The selection does not change during a bake, while the scene is evaluated on every frame
    with selection.paused():
        write_keyframes(scene, smartframes, smartfcus, chain, bake_ctrls, posebones)

def write_keyframes(scene, smartframes, smartfcus, chain, bake_ctrls, posebones):
    #Store the matrix of a bone in case it needs an extra iteration because of constraints
    #Need to update the object as well in case of using empties
    constrained = get_constrained_bones(smartfcus)
    posebones = set(posebones)
    #the keys of the F-curves that can take them in one go, the rest go through keyframe_insert
    keys = animdata.KeyBatch() if options.batch_keys else None

    rigs_ik = dict()
    def keeps(bone, matrix):
        if not options.skip_unchanged_parents:
            return False
        rig = bone.id_data
        if rig not in rigs_ik:
            rigs_ik[rig] = any(con.type in {'IK', 'SPLINE_IK'} and con.enabled for pbone in rig.pose.bones for con in pbone.constraints)
        return keeps_pose(bone, matrix, rigs_ik[rig])

    #The hierarchy does not change during the bake, look every bone up only once
    bones_ancestors = dict()
    def ancestors_of(bone):
        if bone not in bones_ancestors:
            parents = bone.parent_recursive if type(bone) == bpy.types.PoseBone else ()
            bones_ancestors[bone] = frozenset(parents)
        return bones_ancestors[bone]

    bones_baked_parents = dict()
    def baked_parents_of(bone):
        '''The parents of the bone that are part of this bake, the root first'''
        if bone not in bones_baked_parents:
            parents = reversed(bone.parent_recursive) if posebones and type(bone) == bpy.types.PoseBone else ()
            bones_baked_parents[bone] = tuple(parent for parent in parents if parent in posebones)
        return bones_baked_parents[bone]

    def get_parents_matrices(smartfcurve, bones_matrices, bones_goals):
        #get matrix also for parent bones
        for p_bone in baked_parents_of(bone):
            if p_bone in bones_matrices.keys():
                continue
            get_ctrl_matrix(p_bone, smartfcurve.fcu, smartfcurve, chain, bones_matrices, bones_goals)

    def set_parents_matrices(pasted_bones, bones_matrices, bones_goals):
        #Get all the parent bones that are also included in this calculation. If they don't have a keyframe, 
        #setting the matrix only on the child bone can cause the wrong matrix
        parent_posebones = [p_bone for p_bone in baked_parents_of(bone) if p_bone not in pasted_bones]
        
        #Pasting the matrix first to all the parent bones
        if parent_posebones:
            for p_bone in parent_posebones:
                #Get the rest of the bones to check if they are children of the current pasted bone
                bones = set(bones_matrices.keys()).difference(pasted_bones)
                anim_tools.paste_bone_matrix(p_bone, bones_matrices[p_bone], constrained, bones, x_filter = False, goal = bones_goals.get(p_bone))
                pasted_bones.add(p_bone)
    
    bone_fcus = dict()
    bones_prevrot = dict()
    
    wm = bpy.context.window_manager
    wm.progress_begin(0, len(smartframes))

    #Looking a frame up in a set does not get slower with the length of the animation
    smartfcus_frames = [(smartfcurve, set(smartfcurve.all_frames)) for smartfcurve in smartfcus.values()]

    for frame_index, frame in enumerate(smartframes):
        scene.frame_set(frame = int(frame), subframe = round(frame % 1, 2))

        #assign the matrix only once for each bone
        bones_matrices = dict()
        #the matrices the bones should end up with
        bones_goals = dict()

        for smartfcurve, fcu_frames in smartfcus_frames:
            if frame not in fcu_frames:
                continue
            fcu = smartfcurve.fcu

            #Write the keys either to a ctrl bone or to the original pose bones
            bone = smartfcurve.ctrlbone if bake_ctrls else smartfcurve.posebone
            
            obj = bone.id_data
            #add the keyframes to all the fcurves in the end of the iteration
            if get_ctrl_matrix(bone, fcu, smartfcurve, chain, bones_matrices, bones_goals):

                #get matrix also for parent bones
                get_parents_matrices(smartfcurve, bones_matrices, bones_goals)

                if bone in bone_fcus:
                    bone_fcus[bone].add(fcu)
                else:
                    bone_fcus.update({bone : {fcu}})

        #re-order first with constrained bones
        bones_matrices = anim_tools.reorder_bones_matrices(bones_matrices, constrained)

        #Using this set to avoid pasting the matrix multiple times to the same bone
        pasted_bones = set()

        #Store the influence and set them to 0 before calculating the matrix without the constraint (to get the offset)
        con_influence = get_con_influence(constrained)

        if not constrained:
            #No bone needs an extra pass for its constraints: paste level by level
            bones_to_paste = dict()
            for bone in bones_matrices:
                if bone not in bone_fcus:
                    continue
                for p_bone in baked_parents_of(bone):
                    if p_bone in bones_matrices:
                        bones_to_paste[p_bone] = True
                bones_to_paste[bone] = True
            paste_matrices_by_level(bones_matrices, bones_to_paste, ancestors_of, keeps)
            pasted_bones.update(bones_to_paste)

        #Paste the matrix to the bones, and add keyframes to them
        for bone, matrix in bones_matrices.items():
            if bone not in bone_fcus:
                continue
            obj = bone.id_data
            set_parents_matrices(pasted_bones, bones_matrices, bones_goals)

            #Paste the matrix to the bone itself before entering the keyframe
            if bone not in pasted_bones:
                if type(bone) != bpy.types.PoseBone:
                    bone.matrix_world = matrix
                else:
                    # Get the rest of the bones to check if they are children and if we need viewlayer update
                    bones = set(bones_matrices.keys()).difference(pasted_bones)
                    anim_tools.paste_bone_matrix(bone, matrix, constrained, bones, x_filter = False, goal = bones_goals.get(bone))
                pasted_bones.add(bone)

            #Compare the rotation with the previous frame to make sure it's not flipping
            anim_tools.compatible_rotation(bone, bones_prevrot)

            #Add keyframes to all the fcurves of the bone
            for fcu in bone_fcus[bone]:
                if keys is not None and keys.add(obj, fcu.data_path, fcu.array_index, frame):
                    continue
                groupname = fcu.group.name if fcu.group else ""
                obj.keyframe_insert(fcu.data_path, index = fcu.array_index , frame = frame, group = groupname) #

        #Turn the influence of the constraints back on
        if con_influence:
            for con, influence in con_influence.items():
                con.influence = influence

        wm.progress_update(frame_index)

    if keys is not None:
        keys.write()

    #####add interpolations#####
    for smartfcurve in smartfcus.values():
        
        remove_unnecessey_keyframes(smartfcurve)
        
        #Copy Paste the modifiers from the ctrl rig
        if smartfcurve.modifiers:
            for mod in smartfcurve.modifiers:
                mod_attr = copy_modifiers(mod)
                paste_modifiers(smartfcurve.fcu, mod_attr)
        
        #apply the saved extrapolation
        smartfcurve.fcu.extrapolation = smartfcurve.extrapolation
        
        if not smartfcurve.interpolations:
            continue
        
        keys = smartfcurve.fcu.keyframe_points
        inbetweens = set(smartfcurve.inbetweens)
        for index, frame in enumerate(scene_frames(smartfcurve.fcu, smartfcurve.key_time())):
            #skip inbetween keyframes
            if frame in inbetweens:
                continue
            if frame not in smartfcurve.interpolations:
                continue

            key = keys[index]
            key.interpolation = smartfcurve.interpolations[frame]
            if key.interpolation != 'BEZIER':
                continue
            key.handle_left_type = smartfcurve.handle_left_types[frame]
            key.handle_right_type = smartfcurve.handle_right_types[frame]
            
    wm.progress_end()
        
def fit_handles(p0, p1, p2, p3, t1, t2):
    '''The two inner control values of the cubic bezier that starts at p0, ends at p3
    and passes through p1 at t1 and through p2 at t2 (0 < t1 < t2 < 1)'''
    a1, b1 = 3 * (1 - t1)**2 * t1, 3 * (1 - t1) * t1**2
    a2, b2 = 3 * (1 - t2)**2 * t2, 3 * (1 - t2) * t2**2
    r1 = p1 - (1 - t1)**3 * p0 - t1**3 * p3
    r2 = p2 - (1 - t2)**3 * p0 - t2**3 * p3
    det = a1 * b2 - a2 * b1
    return (r1 * b2 - r2 * b1) / det, (a1 * r2 - a2 * r1) / det

def add_interpolations(smartfcus):
    #turn inbetween keyframes values to handles
    for smartfcurve in smartfcus.values():
        inbetweens = set(smartfcurve.inbetweens)
        if not inbetweens:
            #nothing was baked between the keys: nothing to fit and nothing to remove
            continue
        fcu = smartfcurve.fcu
        keys = fcu.keyframe_points
        #The lists of the smartfcurve hold scene frames. The keys of an action in a moved strip are stored elsewhere.
        #Fitting changes only handles, so the frames of the keys are read once
        frames = scene_frames(fcu, smartfcurve.key_time())

        i = 0
        while i < len(keys)-3:
            frame = frames[i]
            if frame not in smartfcurve.interpolations:
                i +=1
                continue
            
            #skip inbetweens
            if frame in inbetweens:
                i +=1
                continue
            
            if smartfcurve.interpolations[frame] != 'BEZIER':
                i +=1
                continue

            #the next two keys have to be the inbetweens of this key, keys that are a frame apart have none
            if frames[i+1] not in inbetweens or frames[i+2] not in inbetweens:
                i +=1
                continue

            #keyframes
            frame_start, P0 = keys[i].co
            frame_end, P3 = keys[i+3].co
            gap = frame_end - frame_start
            
            #inbetweens
            P1_frame, P1 = keys[i+1].co
            P2_frame, P2 = keys[i+2].co

            cp1, cp2 = fit_handles(P0, P1, P2, P3, (P1_frame - frame_start) / gap, (P2_frame - frame_start) / gap)

            keys[i].handle_right_type = 'FREE'
            keys[i+3].handle_left_type = 'FREE'
            
            #handles on a third of the gap make the curve a plain cubic over time, which is what was fitted
            keys[i].handle_right = [frame_start + gap / 3, cp1]
            keys[i+3].handle_left = [frame_start + gap * 2 / 3, cp2]
            
            i += 3
            
        # removing the inbetween keyframes, after a removed key the others move up by one
        removed = 0
        for index, frame in enumerate(frames):
            if frame in inbetweens:
                keys.remove(keys[index - removed])
                removed += 1
        
def smartbake(context, org_action, posebones, ids):
    '''Smart Bake back to the original controls'''

    scene = context.scene
    frame_current = scene.frame_current
    smartfcus = dict()
    smartframes = set()
    action_frames_remove = dict()
    #Use this to check if an fcurve exist also in the original action (and not just on a layer)
    org_action_fcus = set()
    transformations = ["rotation_quaternion","rotation_euler", "rotation_axis_angle", "location", "scale"]

    #Store all the fcurves data and the frame count
    for posebone in posebones:
        #Boolean to check if an fcurve was found
        setup_id = posebone.btc.setup_id
        #if the bone is not part of the setup ids then skip
        if setup_id not in ids:
            continue
        path = posebone.path_from_id()

        if 'EMPTY' in posebone.btc.setup:
            ctrl_rig = find_empty_ctrl(context, posebone)
        else:
            ctrl_rig = posebone.id_data.animtoolbox.controller
        
        actions = {org_action}
        get_bone_layers_actions(posebone, actions)
        #Get smartfcurves from the Original Bones
        for action in actions:
            fcurves = animdata.fcurves_of(posebone.id_data, action)
            for fcu in fcurves:
                if path not in fcu.data_path:
                    continue
                #apply the bake only to the transformation channels
                if fcu.data_path.split('"].')[-1] not in transformations:
                    continue
                if anim_tools.filter_properties(context.scene.animtoolbox, fcu):
                    continue
                if posebone.btc.setup in {'TRACK_TO', 'TRACK_TO_EMPTY'} and 'rotation'  not in fcu.data_path:
                    continue
                if scene.btc.from_origin:
                    smartfcurve = get_smartfcurve(fcu, smartfcus, posebone, fcu.data_path, fcu.array_index, scene.btc.smartbake)

                    if smartfcurve is None:
                        continue
                    #if it's not the original action then create a new fcurve in org_action where it's baked to and assign it to smartfcurve
                    #Usefull especially when working inside a new empty layer
                    if action != org_action and (fcu.data_path, fcu.array_index) not in org_action_fcus:
                        fcurves_container = animdata.channelbag_of(posebone.id_data, org_action, ensure=True)
                        # check if the fcurve exists in the original action, and if not then create one
                        org_fcu = smartbake_add_fcurve(fcurves_container, fcu.data_path, fcu.array_index, fcu.group.name if fcu.group else posebone.name)
                        smartfcurve.fcu = org_fcu
                        #Add frames from other smartfcurves, need to check if I need to move this after the first iteration
                        org_action_fcus.add((org_fcu.data_path, org_fcu.array_index))

                fcu.select = True
                fcu.hide = False

        if ctrl_rig is None:
            continue

        frames_remove = get_enabled_keyframes(ctrl_rig, action_frames_remove)

        #Getting the Fcurve container, either action or channelbag
        fcurves_container = animdata.channelbag_of(posebone.id_data, org_action, ensure=True)

        if scene.btc.from_ctrl:
            ctrl_paths = set()

            if not ctrl_rig.animation_data.action:
                new_action = bpy.data.actions.new(name = 'Temp_Ctrls_' + action.name)
                ctrl_rig.animation_data.action = new_action
                animdata.ensure_slot(ctrl_rig, new_action)
            
            ctrl_actions = {ctrl_rig.animation_data.action}
            if ctrl_rig.type == 'ARMATURE':

                # Iterate to find the controller bone
                for ctrl_bone in ctrl_rig.pose.bones:
                    if ctrl_bone.btc.setup_id != setup_id or ctrl_bone.btc.org != 'CTRL':
                        continue
                    ctrl_path = ctrl_bone.path_from_id()
                    get_bone_layers_actions(ctrl_bone, ctrl_actions)

            else:
                #for empties get the layers from the empty ctrl
                get_bone_layers_actions(ctrl_rig, ctrl_actions)
                ctrl_path = ''
                ctrl_paths.add('')

            for ctrl_action in ctrl_actions:
                #iterate over ctrl rig fcurves
                fcurves = animdata.fcurves_of(ctrl_rig, ctrl_action)
                for ctrl_fcu in fcurves:
                    #find the fcurve
                    if ctrl_path not in ctrl_fcu.data_path:
                        continue
                    if 'TRACK_TO' in posebone.btc.setup and not 'rotation' in ctrl_fcu.data_path:
                        continue
                    #bake only transformation channels
                    if ctrl_fcu.data_path.split('"].')[-1] not in transformations:
                        continue
                    #change the path to the original bone path
                    #Get the original path either using bones or empties
                    origin_data_path = ctrl_fcu.data_path.replace(ctrl_path, path) if ctrl_path else path + '.' + ctrl_fcu.data_path

                    origin_data_path = replace_rot_mode(origin_data_path, posebone)
                    
                    #if it's using euler and has too many array coming from quaternion, then skip
                    if ctrl_fcu.array_index > 2 and origin_data_path.split('"].')[-1] == 'rotation_euler':
                        continue                    

                    #fcurve was not found, get the keyframes from the ctrl bone
                    #update the smartfcurve frames from the controlers
                    smartfcurve = smartfcus.get((origin_data_path, ctrl_fcu.array_index))
                    if smartfcurve:
                        smartfcurve.update_frames(ctrl_fcu, scene.btc.smartbake, ctrl_rig)
                    else:
                        #Add the fcurve if it's in the ctrl but not in the original action
                        fcu = smartbake_add_fcurve(fcurves_container, origin_data_path, ctrl_fcu.array_index, posebone.name)
                        smartfcurve = get_smartfcurve(ctrl_fcu, smartfcus, posebone, origin_data_path, ctrl_fcu.array_index, scene.btc.smartbake, owner = ctrl_rig)
                        if smartfcurve : smartfcurve.fcu = fcu

                    #getting the group name from posebone instead of the ctrl group name
                    smartfcurve.group = posebone.name

                    if (origin_data_path, ctrl_fcu.array_index) not in smartfcus:
                        continue

                    #get only the modifiers from the controlers to the existing fcurves
                    smartfcurve = smartfcus[(origin_data_path, ctrl_fcu.array_index)]
                    for mod in ctrl_fcu.modifiers:
                        smartfcurve.modifiers.append(mod)
        
        #Remove frames to not include in the bake, in case of custom frame range
        if frames_remove and smartfcurve:
            smartframes = {frame for frame in smartframes if round(frame) not in frames_remove}
            smartfcurve.frames = [frame for frame in smartfcurve.frames if round(frame) not in frames_remove]
            smartfcurve.interpolations = {frame : interpolation for frame, interpolation in smartfcurve.interpolations.items() if round(frame) not in frames_remove}

        #need to add the fcurves
        add_missing_fcurves(org_action, posebone, smartfcus)

    smartframes = get_smartframes(scene, smartfcus)
    smartframes = sorted(smartframes)

    #write all the keyframes
    smartbake_write_keyframes(scene, smartframes, smartfcus, posebones = posebones)

    add_interpolations(smartfcus)

    scene.frame_set(frame_current)
