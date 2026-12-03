# AnimToolBox (CloudyTabzy Fork)

A set of animation tools for Blender: temporary control rigs (world space, FK,
IK), interactive keyframe offset, copy/paste of world and relative matrices,
inbetween and mirror blending, share keyframes, relative cursor pivot, markers
retimer, rotation mode conversion, isolate pose mode, editable motion paths,
and the optional Multikey and Rigger Toolbox extras.

## Credits

AnimToolBox was created by **Tal Hershkovich**. This is a fork of AnimToolBox
v0.1.6, maintained by **CloudyTabzy**. Credit for the original design and code
belongs to the original author.

## License

GNU General Public License, version 2 or later, as stated in the header of
each source file.

## Installing and updating

Copy the `animtoolbox` folder into Blender's `scripts/addons` folder, or zip
the folder and install the zip from Blender's add-on preferences, then enable
"AnimToolBox (CloudyTabzy Fork)".

The add-on does not update itself. New versions are published on the project's
GitHub page: check there from time to time and install the new version over
the old one.

## Project layout

```
animtoolbox/
    __init__.py          entry point: bl_info, register and unregister
    addon.py             package name, icons folder, access to the preferences
    preferences.py       add-on preferences
    properties.py        property groups and where they are stored
    handlers.py          file load handlers
    keymaps.py           keyboard shortcuts
    extras.py            optional features switched on from the preferences
    operators/           the tools, one module for each feature area
        temp_ctrls.py        Temp Ctrls
        anim_tools.py        keyframe offset, copy/paste matrix, inbetweens,
                             markers, share keyframes, relative cursor,
                             rotation conversion
        motion_path.py       editable motion path
        display.py           gizmo size, isolate pose mode, collections visibility
        multikey.py          Multikey (optional)
        rigger_toolbox.py    Rigger Toolbox (optional)
    ui/                  icons.py, menus.py, panels.py, workspace_tools.py
    icons/               image files
```

Every module that registers something with Blender has its own `register()`
and `unregister()`. A new feature gets a module in `operators/`, an entry in
`operators/__init__.py`, and its menus and panels in `ui/`.

## Changes in this fork

December 2026:

- The add-on is listed as "AnimToolBox (CloudyTabzy Fork)", with CloudyTabzy as
  maintainer and Tal Hershkovich credited as the original author.
- Removed the leftover Patreon link from the main panel code.
- Removed the in-app updater, which downloaded from the original author's
  repository. Updates are distributed through GitHub instead.
- Reorganised the flat list of modules into the `operators/` and `ui/`
  packages shown above. `Tools.py`, `TempCtrls.py` and `emp.py` became
  `operators/anim_tools.py`, `operators/temp_ctrls.py` and
  `operators/motion_path.py`.
- Disabling the add-on now also removes the optional extras and the
  properties it added to pose bones and the window manager.
- Fixed the name of the copy matrix icon file, which did not load on
  case-sensitive file systems, and removed icon entries whose files were
  never shipped.
