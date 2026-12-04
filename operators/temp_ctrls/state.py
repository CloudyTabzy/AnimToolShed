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

"""The setup that is being built while its options dialog is open."""

class SetupSession:
    '''The Temp Ctrls setup that is being built.

    A setup is made in two steps. First the controllers are created and shown
    while the options dialog is open, and the options change them through
    property callbacks. Then the operator finishes the setup. This object is
    what those steps share. It is empty while no setup is being built.'''

    def __init__(self):
        self.clear()

    def clear(self):
        self.rig = None           # the armature that holds the controller bones
        self.selected = None      # the pose bones the setup is made for
        self.ctrls = None         # the controllers: pose bones, or empties
        self.child_names = None   # names of the extra child controller bones
        self.child_ctrls = None   # the extra child controllers when they are empties
        self.root_name = None     # name of the root controller bone
        self.root_ctrl = None     # the root controller when it is an empty
        self.setup_ids = None     # ids of the setups created in this session
        self.ik_chains = None     # the chains of a Temp IK setup

    @property
    def active(self):
        '''True from the moment the controllers exist until the setup is finished or cancelled'''
        return self.ctrls is not None

session = SetupSession()
