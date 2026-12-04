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

"""Setting a property of the add-on without running its update callback.

A slider puts itself back to zero from its own callback, and one option
switches another one off: the callback of the property that is set must not
run then. ``write`` sets the property through its attribute, and every update
callback that a ``write`` can reach is decorated with ``update_callback``,
which returns at once while a ``write`` is running.
"""

import functools


class QuietWrites:
    """How many writes are running. One object, shared by reference."""

    __slots__ = ("depth",)

    def __init__(self):
        self.depth = 0


state = QuietWrites()


def write(owner, name, value):
    """Set the property ``name`` of ``owner`` to ``value`` without running
    its update callback. An enum is given by its identifier."""
    state.depth += 1
    try:
        setattr(owner, name, value)
    finally:
        state.depth -= 1


def active():
    """True while ``write`` is setting a property."""
    return state.depth > 0


def update_callback(callback):
    """Decorator for an update callback that ``write`` can reach: the
    callback does nothing while ``write`` runs."""
    @functools.wraps(callback)
    def update(self, context):
        if state.depth:
            return None
        return callback(self, context)
    update.skipped_by_quiet_writes = True
    return update
