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

"""Reading values back from custom properties."""

from mathutils import Matrix


def read_matrix(owner, name):
    """The 4x4 matrix kept in the custom property ``name`` of ``owner``, or
    None when there is no such property.

    A matrix assigned to a custom property is stored as a plain array of 16
    numbers, column after column, so it has to be put together again."""
    value = owner.get(name)
    if value is None:
        return None
    values = list(value)
    if len(values) == 16:
        return Matrix([values[row::4] for row in range(4)])
    return Matrix(values)
