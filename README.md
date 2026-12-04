# AnimToolBox (CloudyTabzy Fork)

A set of animation tools for Blender: temporary control rigs (world space, FK,
IK), interactive keyframe offset, copy/paste of world and relative matrices,
inbetween and mirror blending, share keyframes, relative cursor pivot, markers
retimer, rotation mode conversion, isolate pose mode, editable motion paths,
and the optional Multikey and Rigger Toolbox extras.

Version 0.2.0. Needs **Blender 5.0 or newer**; it is developed and tested on
Blender 5.2 LTS. For older Blender versions use the original AnimToolBox.

## Credits

AnimToolBox was created by **Tal Hershkovich**. This is a fork of AnimToolBox
v0.1.6, maintained by **CloudyTabzy**. Credit for the original design and code
belongs to the original author.

## License

GNU General Public License, version 2 or later, as stated in the header of
each source file.

## Installing and updating

As an extension (recommended): build a zip from the `animtoolbox` folder with

```
blender --command extension build --source-dir animtoolbox --output-dir .
```

then in Blender open Preferences > Get Extensions, choose "Install from Disk"
from the menu in the top right corner and pick the zip.

As a classic add-on: copy the `animtoolbox` folder into Blender's
`scripts/addons` folder and enable "AnimToolBox (CloudyTabzy Fork)" in the
add-on preferences.

The add-on does not update itself. New versions are published on the project's
GitHub page: check there from time to time and install the new version over
the old one.

## Using the tools from a script

The Temp Ctrls setups run without their dialog when they are called from a
script, with the options given as arguments:

```python
bpy.ops.anim.bake_to_ctrl('EXEC_DEFAULT', smartbake=False)   # World Space Ctrls
bpy.ops.anim.bake_temp_ctrls('EXEC_DEFAULT')                 # bake back and remove
```

## Project layout

```
animtoolbox/
    __init__.py            entry point: bl_info, register and unregister
    blender_manifest.toml  extension manifest
    addon.py               package name, icons folder, access to the preferences
    preferences.py         add-on preferences
    properties.py          property groups and where they are stored
    handlers.py            file load and selection handlers
    keymaps.py             keyboard shortcuts
    extras.py              optional features switched on from the preferences
    core/                  helpers without a user interface
        animdata.py            actions, slots and their F-curves
        selection.py           selection order
        idprops.py             reading values back from custom properties
    operators/             the tools, one module or package for each feature area
        temp_ctrls/            Temp Ctrls: FK, IK, world space, empties, baking
        anim_tools/            keyframe offset, copy/paste matrix, inbetweens,
                               markers, share keyframes, relative cursor,
                               rotation conversion
        motion_path/           editable motion path
        display.py             gizmo size, isolate pose mode, collections visibility
        multikey.py            Multikey (optional)
        rigger_toolbox.py      Rigger Toolbox (optional)
    ui/                    icons.py, menus.py, panels.py, workspace_tools.py
    icons/                 image files
```

Every module that registers something with Blender has its own `register()`
and `unregister()`. The three packages in `operators/` list the names the rest
of the add-on uses in their `__init__.py`; the modules inside a package only
import from modules that come before them in that list, so there are no
circular imports. A new feature gets a module in `operators/`, an entry in
`operators/__init__.py`, and its menus and panels in `ui/`.

State that has to survive between the steps of an operator (the dialog of a
Temp Ctrls setup, the relative cursor, the motion path) lives in one object
for each feature (`temp_ctrls/state.py`, `anim_tools/relative_cursor.py`,
`motion_path/state.py`), not in module globals.

## Changes in this fork

Version 0.2.0, December 2026:

- Blender 5.0 is the minimum version. The tools broken by the changes in
  Blender 5.0 (actions with slots, bone selection moved to pose bones, markers
  without custom properties) work again.
- The add-on can be installed as an extension.
- Temp Ctrls
  - The four setups run from a script and from "Adjust Last Operation".
    Cancelling a setup dialog removes what it had started to build.
  - Baking back keeps the keys outside the baked range, works on a rig without
    animation, and keeps euler rotations continuous.
  - Bones that have a constraint of their own (also together with a Child Of)
    come back with their motion unchanged.
  - Baking is about two to six times faster on a 40 bone rig.
- Copy and paste matrix
  - Pasting to a bone or an object with constraints ends at the copied matrix
    whenever the constraints allow it, also when the rig is not at the world
    origin.
  - What was copied survives an undo and a change of scene.
- Inbetween sliders no longer write keys that are not numbers.
- The keyframe offset slider handles bone names with quotes and is about
  twice as fast.
- Blend to Mirror finds the opposite bone with Blender's naming rules.
- Motion path: a failed start leaves nothing switched on, and moving the mouse
  over a long path is about eight times faster.
- Relative cursor: switching it off, or disabling the add-on, removes its
  handlers and gives the pivot point back.
- `eval()` on stored strings was replaced by literal parsing.
- `anim_tools.py`, `temp_ctrls.py` and `motion_path.py` became packages.

Restructuring of v0.1.6, December 2026:

- The add-on is listed as "AnimToolBox (CloudyTabzy Fork)", with CloudyTabzy as
  maintainer and Tal Hershkovich credited as the original author.
- Removed the leftover Patreon link from the main panel code.
- Removed the in-app updater, which downloaded from the original author's
  repository. Updates are distributed through GitHub instead.
- Reorganised the flat list of modules into the `operators/` and `ui/`
  packages shown above.
- Disabling the add-on now also removes the optional extras and the
  properties it added to pose bones and the window manager.
- Fixed the name of the copy matrix icon file, which did not load on
  case-sensitive file systems, and removed icon entries whose files were
  never shipped.
