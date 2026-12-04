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

"""The velocity colors of the path."""

import numpy as np

def calculate_velocities(self, context):
    emp = context.scene.emp
    if not emp.vis_type == 'VELOCITY':
        return
    
    self.bones_interpolated_colors = dict()
    for obj_bonename, points in self.bones_points.items():
        # Reshaping all the points into array of vectors
        vectors = points.copy()
        # Calculating all the velocities between all the vectors
        velocity_vectors = vectors[1:] - vectors[:-1]

        # Calculate speeds (magnitudes) for all vectors at once
        velocities = np.linalg.norm(velocity_vectors, axis = 1)
        if not np.any(velocities):
            continue

        normal_color_values = map_to_colors_percentile(velocities, context)
        # normal_color_values *= emp.velocity_factor

        # Convert the color values into the color vectors based on the selected colors
        interpolated_colors = interpolate_colors_vectorized(normal_color_values, emp.color_before, emp.color_after)

        # Duplicating the first color to match the number of points
        interpolated_colors = np.insert(interpolated_colors, 0, interpolated_colors[0], axis = 0)

        # Creating the frame numbers
        frames = np.arange(len(interpolated_colors)) + self.avz_frame_start[obj_bonename]

        # Mapping the frames to the colors using a dictionary
        self.bones_interpolated_colors.update({obj_bonename : dict(zip(frames, interpolated_colors))})

def map_to_colors_percentile(velocities, context):
    """Use percentiles instead of absolute min/max to clamp/limit values and also normalizing the values"""
    if len(velocities) == 0:
        return []
    lower_percentile = context.scene.emp.clamp_min
    upper_percentile = context.scene.emp.clamp_max

    # Remove velocity vecotors that are 0, usually caused with empty frames in scene frame range
    filtered_velocities = velocities[velocities != 0]
    min_speed = np.percentile(filtered_velocities, lower_percentile)
    max_speed = np.percentile(filtered_velocities, upper_percentile)
    
    #Clamp velocity to not get hard spikes that will tone down the rest of the velocities
    clamped = np.clip(velocities, min_speed, max_speed)

    if max_speed != min_speed:
        color_values = (clamped - min_speed) / (max_speed - min_speed)
    else:
        color_values = np.full_like(velocities, 0.5)

    velocity_factor = context.scene.emp.velocity_factor
    if velocity_factor != 1.0:
        # Factor > 1.0: increases contrast (sharper transitions)
        # Factor < 1.0: decreases contrast (smoother transitions)
        color_values = np.power(color_values, velocity_factor)
    
    return color_values

def interpolate_colors_vectorized(color_values, color_before, color_after):
    """Vectorized color interpolation"""
    color_before = np.array(color_before)
    color_after = np.array(color_after)
    
    # Expand color_values to match RGB dimensions
    t = color_values[:, np.newaxis]  # Shape: (N, 1)
    
    # Linear interpolation for all colors at once
    interpolated = (1 - t) * color_after + t * color_before
    
    return interpolated
