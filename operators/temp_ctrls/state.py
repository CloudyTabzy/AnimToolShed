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

"""The setup that is being built while its options dialog is open, and what the last Smart Bake left between
the keys."""

import contextlib
import math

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

#a curve that misses the baked motion by less than this between the keys is not worth a report: a thousandth of a
#unit, or 0.06 degrees of an euler rotation
SMARTBAKE_REPORT_MISS = 1e-3

class SmartBakeFit:
    '''How close Smart Bake came to the baked motion between the keys, for the operator's report.

    A tool runs its bakes inside collecting() and calls report() afterwards, which shows one line: the keys that
    were added to stay within the Error Margin, or how far the curves are off between the keys when only the keys
    were kept. add_interpolations (bake.py) notes what it fitted; nothing is noted outside collecting().'''

    def __init__(self):
        self.depth = 0
        self.clear()

    def clear(self):
        self.miss = 0.0           # the largest difference between a fitted curve and the motion on a baked frame
        self.where = None         # (item name, channel name, scene frame, 'rotation' or 'location' or '') of it
        self.added = 0            # frames that got a key because a gap missed by more than the margin
        self.margin = 0.0         # the largest Error Margin of the bakes
        self.last_message = None  # what the last report() said, None when there was nothing to say

    @contextlib.contextmanager
    def collecting(self):
        if not self.depth:
            self.clear()
        self.depth += 1
        try:
            yield self
        finally:
            self.depth -= 1

    def add(self, miss, where, added, margin):
        '''Note the largest miss of a bake, where it is, and the frames that got a key'''
        if not self.depth:
            return
        if miss > self.miss:
            self.miss, self.where = miss, where
        self.added += added
        self.margin = max(self.margin, margin)

    def message(self):
        if self.added:
            return 'Smart Bake added keys on %d frames (key type Generated) to stay within the Error Margin of %g' % (
                self.added, self.margin)
        if self.miss < SMARTBAKE_REPORT_MISS or (self.margin and self.miss <= self.margin):
            return None
        name, channel, frame, kind = self.where
        if kind == 'rotation':
            off = '%.2g degrees' % math.degrees(self.miss)
        else:
            off = '%.3g%s' % (self.miss, ' units' if kind == 'location' else '')
        return ('Smart Bake kept only the keys: between them the curves are up to %s off the motion (%s, %s, frame %g). '
                'Raise its Error Margin to add keys where they miss' % (off, name, channel, frame))

    def report(self, operator):
        '''Show the line of message() on the operator. Returns it, or None'''
        self.last_message = self.message()
        if self.last_message:
            operator.report({'INFO'}, self.last_message)
        return self.last_message

smartbake_fit = SmartBakeFit()
