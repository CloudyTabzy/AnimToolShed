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

"""Smart Bake to Keys: bake what moves the selected bones into keys of their own, on the key frames of the
animation."""

import bpy
from ...core import library
from .bake import smartbake_to_keys
from .state import smartbake_fit

def ik_chain(bone):
    '''The bones that the IK constraints of a bone move besides itself: its parents, as many as the chain is
    long (all of them for a chain length of 0)'''
    chain = []
    for con in bone.constraints:
        if con.mute or con.type not in {'IK', 'SPLINE_IK'}:
            continue
        parents = list(bone.parent_recursive)
        chain += parents if con.chain_count == 0 else parents[:con.chain_count - 1]
    return chain

def bakeable_bones(bones):
    '''The bones Smart Bake to Keys can bake, with the parents their IK moves, and the names of those left out
    with the reason: (bones by rig, [(bone name, reason)])'''
    left_out = dict()
    def reason(bone):
        if not library.can_change(bone.id_data):
            return 'linked data'
        if bone.btc.setup_id:
            return 'part of a Temp Ctrls setup, bake it back with Bake Temp Ctrls'
        if bone.rotation_mode == 'AXIS_ANGLE':
            return 'axis-angle rotation, convert its rotation mode first'
        return None
    wanted = list(bones)
    for bone in bones:
        wanted += [parent for parent in ik_chain(bone) if parent not in wanted]
    baked = []
    for bone in wanted:
        why = reason(bone)
        if why is None:
            why = next((reason(parent) for parent in ik_chain(bone) if reason(parent)), None)
            if why is not None:
                why = 'its IK chain has a bone that cannot be baked (%s)' % why
        if why is None:
            baked.append(bone)
        else:
            left_out[bone.name] = why
    by_rig = dict()
    for bone in baked:
        by_rig.setdefault(bone.id_data.name, []).append(bone)
    return list(by_rig.values()), list(left_out.items())

class SmartBakeToKeys(bpy.types.Operator):
    """Bake what moves the selected bones (constraints, IK, drivers, the NLA) into keys of their own on the key frames of the animation. Keys are added only where the curves miss the motion by more than the Error Margin"""
    bl_idname = "anim.smart_bake_to_keys"
    bl_label = "Smart Bake to Keys"
    bl_options = {'REGISTER', 'UNDO'}

    keys_from: bpy.props.EnumProperty(name = 'Keys On', default = 'ALL',
        items = [('ALL', 'Shared Key Frames', "Every baked bone gets keys on the key frames of all the selected bones and of the bones and objects their constraints follow, so that the rig stays keyed together"),
                 ('OWN', 'Own Key Frames', "Each bone keeps its own key frames; a bone with fewer than two takes the shared ones")])
    margin: bpy.props.FloatProperty(name = 'Error Margin', default = 0.001, min = 0.0, soft_max = 0.1, step = 1, precision = 4,
        description = "A key (key type Generated) is added where the curve between the keys misses the baked motion by more than this: Blender units for location, radians for rotation (for a quaternion, the angle between the rotations), plain values for scale. 0 keeps only the key frames")
    constraints: bpy.props.EnumProperty(name = 'Constraints', default = 'MUTE',
        items = [('MUTE', 'Mute', "Mute the constraints of the baked bones and the drivers of their transform channels, which can be switched on again"),
                 ('REMOVE', 'Remove', "Remove the constraints of the baked bones and the drivers of their transform channels")])

    @classmethod
    def poll(cls, context):
        obj = context.object
        if obj is None or obj.mode != 'POSE' or not context.selected_pose_bones:
            cls.poll_message_set("Select the bones to bake, in Pose Mode")
            return False
        return library.poll(cls, context)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width = 320)

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, 'keys_from')
        col.prop(self, 'margin')
        col.prop(self, 'constraints')

    def execute(self, context):
        rigs, left_out = bakeable_bones(context.selected_pose_bones or [])
        if not rigs:
            self.report({'WARNING'}, 'Smart Bake to Keys: no bone can be baked (%s)' % '; '.join('%s: %s' % item for item in left_out[:3]))
            return {'CANCELLED'}
        with smartbake_fit.collecting():
            for bones in rigs:
                smartbake_to_keys(context, bones, self.keys_from, self.margin, self.constraints)
        count = sum(len(bones) for bones in rigs)
        self.report({'INFO'}, 'Smart Bake to Keys baked %d bone%s' % (count, '' if count == 1 else 's'))
        smartbake_fit.report(self)
        if left_out:
            listed = '; '.join('%s: %s' % item for item in left_out[:3])
            more = ' and %d more' % (len(left_out) - 3) if len(left_out) > 3 else ''
            self.report({'WARNING'}, 'Smart Bake to Keys left out %s%s' % (listed, more))
        return {'FINISHED'}
