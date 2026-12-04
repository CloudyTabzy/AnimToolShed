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

"""Constraints and drivers between the controllers and the original bones."""

from .state import session

def add_twist_to_track(source, target, constraints):
    
    if target.id_data.type == 'ARMATURE':
        #Adding an extra copy rotation for the twist axis
        for rot_bone in target.id_data.pose.bones:
            #Find the org bone to use for local rotation for the twist
            if rot_bone.btc.org == 'ORG' and rot_bone.btc.setup_id == target.btc.setup_id:
                break
        constraint_add(rot_bone, target, 'COPY_ROTATION')
        rot_con = constraint_add(source, rot_bone, 'COPY_ROTATION')
        rot_con.target_space = 'LOCAL'
        rot_con.owner_space = 'LOCAL'
    else:
        rot_con = constraint_add(source, target, 'COPY_ROTATION')

    constraints.append(rot_con)

    return rot_con

def constraints_filter(self, source, target, con_type = 'COPY_TRANSFORMS'):
    '''add constraints but with attribute filter'''
    constraints = []
    attr_dict = {'x' : 0, 'y' : 1, 'z' : 2}

    #update all the properties and constraint for the twist before adding track constraints
    if con_type == 'DAMPED_TRACK':
        # twist = False if con_type == 'COPY_TRANSFORMS' else self.twist
        self.filter_location = (False, False, False)
        self.filter_scale = (False, False, False)

        if self.twist:
            rot_con = add_twist_to_track(source, target, constraints)

    #Adding Track constraint without any filters
    all_attributes = list(self.filter_location) + list(self.filter_rotation) + list(self.filter_scale)
    if not any(all_attributes) : # or con_type == 'TRACK_TO'
        con = constraint_add(source, target, con_type)
        constraints.append(con)
        return constraints
    
    con = None

    #Adding Constraints with filtered attributes
    if con_type == 'COPY_TRANSFORMS':
        filter_con_type = {'filter_rotation': 'COPY_ROTATION', 'filter_scale' : 'COPY_SCALE', 'filter_location' : 'COPY_LOCATION'}
        for filter, con_type in filter_con_type.items():
            #check if anything is turned  on for this attribute
            filter_transform = getattr(self, filter)
            if all(filter_transform):
                continue
            con = constraint_add(source, target, con_type)
            for attr, i in attr_dict.items():
                setattr(con, 'use_' + attr, not filter_transform[i])
            constraints.append(con)
    else:
        #In Case Track to is using Filters
        if any(list(self.filter_rotation)):
            for attr, i in attr_dict.items():
                #Exclude axes that are not part of the twist
                if self.twist and attr != self.axis[1].lower():
                    setattr(rot_con,'use_' + attr, False)
                    
                if self.filter_rotation[i]:
                    continue
                #if it's the same axis of the direction axis then skip it
                if attr.upper() in self.axis:
                    continue

                con = constraint_add(source, target, 'LOCKED_TRACK')
                con.lock_axis = ('LOCK_' + attr).upper()
                constraints.append(con)

    return constraints

def constraint_add(source, target, con_type = 'COPY_TRANSFORMS'):
    '''Add a constraint with the source and target, available both to bones and empties'''

    constraint = source.constraints.new(con_type)
    
    if target:
        if hasattr(target, 'bone'):
            constraint.target = target.id_data
            constraint.subtarget = target.name
        else:
            constraint.target = target
                 
    #Add name suffix if it's not on a control rig object
    # if 'bate' not in constraint.id_data.keys():
    constraint.name = con_type.capitalize() + '_to_Ctrl'

    return constraint

def constraint_ctrl_to_bone(ctrl, bone, bake_loc, con_type, constraints = []):
    constraint = constraint_add(ctrl, bone, con_type)
    if bake_loc == 'TAIL':
        constraint.head_tail = 1
        
    constraints.append(constraint)
    
    return constraints

def constraint_org_to_ctrl(self, ctrls, selected):
    if not self.con_back:
        return
    # con_type = 'DAMPED_TRACK' if self.ws_type == 'TRACK' else 'COPY_TRANSFORMS'
    if self.ws_type == 'TRACK':
        # con_type = 'TRACK_TO' if self.twist and 'Y' in self.axis else 'DAMPED_TRACK'
        con_type = 'DAMPED_TRACK'
    else:
        con_type = 'COPY_TRANSFORMS'
            
    for ctrl, bone in zip(ctrls, selected):
        if ctrl.btc.setup == 'ROOT': #dont need to add constrain for the root bone
            continue
        if self.child and session.child_names and ctrl.btc.org != 'ORG': #switch to the child controling the original bone
            # If the ctrls are org bones, then skip assigning to child bones
            child_name = session.child_names[ctrls.index(ctrl)]
            child_ctrl = session.rig.pose.bones[child_name]
            ctrl = child_ctrl

        # add constraints but with attribute filter
        constraints = constraints_filter(self, bone, ctrl, con_type)
        if not constraints:
            continue
        for constraint in constraints:
            if constraint.type in {'DAMPED_TRACK', 'TRACK_TO', 'LOCKED_TRACK'}:
                direction = 'NEGATIVE_' if '-' == self.axis[0] else ''
                constraint.track_axis = 'TRACK_' + direction + self.axis[1]
            
            add_enabled_driver(bone.id_data, ctrl.id_data, constraint)
        bone.select = False

def get_constrained_bones(smartfcus):
    constrained = set()
    # conbones_matrix = dict()
    for smartfcurve in smartfcus.values():
        bone = smartfcurve.posebone
        for con in bone.constraints:
            if con.type == 'CHILD_OF':
                continue
            if not hasattr(con, 'target'):
                continue
            if not con.target:
                continue
            if con.target == bone.id_data.animtoolbox.controller:
                continue
            #in case of empties that are not assigned as a controller
            if con.target.animtoolbox.controlled == bone.id_data:
                continue
            constrained.add(bone)

    return constrained

def get_con_influence(constrained):
    #This is done separatly so that we don't run view_layer.update() everytime for each bone
    
    if not constrained:
        return None
    con_influence = dict()
    #Turn off influence from tempctrls to check the other constraints offset
    for bone in constrained:
        for con in bone.constraints:
            if not hasattr(con, 'target'):
                continue
            if con.target is None:
                continue
            if con.target.animtoolbox.controlled == bone.id_data:
                con_influence.update({con : con.influence})
                con.influence = 0

    return con_influence

def add_enabled_driver(obj, rig, con):
    
    datapath = con.path_from_id() + '.enabled'
    
    if not obj.animation_data:
        obj.animation_data_create()
        
    #adding the driver
    drv = obj.animation_data.drivers.find(datapath)
    
    if drv is None:
        drv = obj.animation_data.drivers.new(datapath)
        
    #If variables exiwst already from before then use it
    if len(drv.driver.variables):
        var = drv.driver.variables[0]
    else:
        var = drv.driver.variables.new()
    var.name = con.name
    var.targets[0].id = rig
    var.targets[0].data_path = 'animtoolbox.ctrls_enabled'
    
    return drv

def constraints_clear(ctrls):
    #remove constraints from the temp controls
    for ctrl in ctrls:
        for con in ctrl.constraints:
            ctrl.constraints.remove(con)
