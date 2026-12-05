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

"""Keyboard shortcuts added by the add-on, which the Keymap tab of the preferences lists and lets the user change."""

import bpy

addon_keymaps = []

# The shortcuts, in the order of the Keymap tab: (label, operator, its properties, key, modifiers). The tools come
# without a key (NONE), so that they take none from Blender or another add-on: the user gives them one
SHORTCUTS = (
    ("Gizmo Bigger", 'view3d.gizmo_size_up', {}, 'NUMPAD_PLUS', {'alt': True}),
    ("Gizmo Smaller", 'view3d.gizmo_size_down', {}, 'NUMPAD_MINUS', {'alt': True}),
    ("AnimToolShed Menu", 'wm.call_menu', {'name': 'ANIMTOOLBOX_MT_menu_operators'}, 'NONE', {}),
    ("Temp Ctrls Menu", 'wm.call_menu', {'name': 'ANIMTOOLBOX_MT_Temp_Ctrls'}, 'NONE', {}),
    ("Bake Temp Ctrls", 'anim.bake_temp_ctrls', {}, 'NONE', {}),
    ("Smart Bake to Keys", 'anim.smart_bake_to_keys', {}, 'NONE', {}),
    ("Editable Motion Path", 'object.motion_path_operator', {}, 'NONE', {}),
    ("Copy Matrix", 'anim.copy_matrix', {}, 'NONE', {}),
    ("Paste Matrix", 'anim.paste_matrix', {}, 'NONE', {}),
)

def same_item(kmi, idname, properties):
    return kmi.idname == idname and all(getattr(kmi.properties, name, None) == value for name, value in properties.items())

def register():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    #no key configuration is available when Blender runs without a window
    if kc is None:
        return

    km = kc.keymaps.new(name= '3D View', space_type= 'VIEW_3D')
    for label, idname, properties, key, modifiers in SHORTCUTS:
        if any(same_item(kmi, idname, properties) for kmi in km.keymap_items):
            continue
        kmi = km.keymap_items.new(idname, type= key, value= 'PRESS', repeat = idname.startswith('view3d.gizmo_size'), **modifiers)
        for name, value in properties.items():
            setattr(kmi.properties, name, value)
        addon_keymaps.append((km, kmi))

def user_items(kc):
    '''(label, keymap item) of each shortcut in the user key configuration, where a change is kept: the add-on's
    items are copied there. Empty without a window'''
    if kc is None:
        return []
    km = kc.keymaps.get('3D View')
    if km is None:
        return []
    found = []
    for label, idname, properties, key, modifiers in SHORTCUTS:
        kmi = next((kmi for kmi in km.keymap_items if same_item(kmi, idname, properties)), None)
        if kmi is not None:
            found.append((label, kmi))
    return found

def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
