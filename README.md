<p align="center">
  <img src="icons/animtoolshed.png" width="96" alt="AnimToolShed logo">
</p>

<h1 align="center">AnimToolShed</h1>

<p align="center">
  <b>Temp controls, smart bakes, editable motion paths and keyframe tools for Blender animators.</b><br>
  An expanded and corrected fork of Tal Hershkovich's AnimToolBox, rebuilt for Blender 5.
</p>

<p align="center">
  <a href="https://www.blender.org/"><img src="https://img.shields.io/badge/Blender-5.0%2B-E87D0D?logo=blender&logoColor=white" alt="Blender 5.0 or newer"></a>
  <a href="https://github.com/CloudyTabzy/AnimToolShed/releases/latest"><img src="https://img.shields.io/github/v/release/CloudyTabzy/AnimToolShed?color=AA9BEA&label=release" alt="Latest release"></a>
  <a href="#-tested-on"><img src="https://img.shields.io/badge/tested%20on-5.0%20%7C%205.2-AA9BEA?logo=blender&logoColor=white" alt="Tested on Blender 5.0 and 5.2"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--2.0--or--later-AA9BEA" alt="License: GPL 2.0 or later"></a>
  <a href="https://github.com/CloudyTabzy/AnimToolShed/releases"><img src="https://img.shields.io/github/downloads/CloudyTabzy/AnimToolShed/total?color=AA9BEA" alt="Downloads"></a>
</p>

<p align="center">
  <img src="media/hero.png" alt="The editable motion path on a rig, with the AnimToolShed sidebar open" width="900">
</p>

---

## ✨ Why AnimToolShed?

- 🎛️ **Temporary control rigs in one click.** World Space, FK, IK or empties on any selection; animate them; bake the result back onto your rig.
- 🔥 **Smart Bake that keeps your keys** and tells you how close it got. Set an **Error Margin** and it adds keys only where the curve would miss the motion.
- 🔑 **Smart Bake to Keys** turns what constraints, IK, drivers and the NLA do into plain keys, on your key frames.
- 〰️ **An editable motion path.** Drag keys and handles right in the viewport, in location or rotation, through NLA strips and linked rigs.
- 🧰 **Everyday keyframe tools**: copy and paste world and relative matrices, inbetweens, keyframe offset, share keys, markers retimer, rotation-mode conversion and more.
- ♿ **Friendly and accessible.** A tidy sidebar with tooltips everywhere, greyed-out buttons that say why, taller buttons on request, a color-blind safe motion path, and shortcuts you can assign.
- 🛠️ **Built for Blender 5.** Actions with slots, the NLA in tweak mode and library overrides all work.

## 🧩 Features

| | Tool | What it does |
|---|---|---|
| 🕹️ | **Temp Ctrls** | World Space controls, Temp FK and Temp IK chains, World Space empties. Link chains, switch them on and off, pick their shape and color. Bake back with Smart Bake, also over several rigs at once. |
| 🔥 | **Smart Bake** | Keeps your key frames and fits the curves between them. It reports the largest miss, and an Error Margin adds *Generated* keys only where they are needed. |
| 🔑 | **Smart Bake to Keys** | Bakes what moves the selected bones into their own keys, then mutes or removes the constraints and drivers. |
| 〰️ | **Editable Motion Path** | Drag keys and handles, use the selection, smooth and proportional brushes, camera space, cursor offset, and before/after or velocity colors. |
| 📋 | **Copy & Paste Matrix** | World and relative matrices, pasted on the current frame, the selected keys or a frame range (with draggable range markers). |
| 🎚️ | **Inbetweens** | World-matrix and keyframe inbetweens, plus blend to the mirrored pose. |
| ⏱️ | **Keyframe tools** | Interactive keyframe offset, share keyframes, markers retimer, a relative cursor pivot, and rotation-mode conversion with a suggested euler order. |
| 👁️ | **Viewport helpers** | Isolate Pose Mode, show all bone collections, gizmo size. |
| 🧪 | **Extras** | **Multikey** (add a pose change to many keys at once) and the **Rigger Toolbox** (B-Bone widgets, chain controls, merging rigs). |

<p align="center">
  <img src="media/sidebar.png" alt="The sidebar panels: Temp Controls, Animation Tools, Motion Path and Viewport" width="900">
</p>

## 📦 Installation

1. ⬇️ Download **`animtoolshed-1.0.0.zip`** from the [latest release](https://github.com/CloudyTabzy/AnimToolShed/releases/latest).
2. 🧩 In Blender open **Edit › Preferences › Get Extensions**, open the menu in the top right corner, choose **Install from Disk…** and pick the zip.
3. 🎬 Open the sidebar of the 3D viewport (**N**) and click the **AnimToolShed** tab.

<details>
<summary>🔧 Build from source, install as a classic add-on, and other notes</summary>

Build the extension zip from the repository root, which is the add-on's folder:

```
blender --command extension build --source-dir <add-on folder> --output-dir .
```

As a classic add-on: copy the add-on's folder into Blender's `scripts/addons`
folder and enable "AnimToolShed" in the add-on preferences.

AnimToolShed has its own extension id (`animtoolshed`), so it can be
installed beside the original AnimToolBox. Enable only one of the two at a
time: AnimToolShed keeps the operator and property names of AnimToolBox
v0.1.6, so that files and scripts made with that version keep working, and
the two would register the same names.

The add-on does not update itself and makes no network connections. New
versions are published on the [releases page](https://github.com/CloudyTabzy/AnimToolShed/releases):
install the new zip over the old one.

</details>

## 🚀 Quick start

1. **Select bones** in Pose Mode. The top of the sidebar shows what the tools will work on.
2. **Make controls**: in Temp Controls choose *World Space*, *Temp FK*, *Temp IK* or *Empties*. The dialog shows the options on the controllers before anything is baked.
3. **Animate the controllers.** World Space controls of a connected chain aim the bones: move them to pose the chain.
4. **Bake Temp Ctrls** puts the motion back into the keys of your bones and removes the controls. With Smart Bake only your key frames are kept, and the report says how close the curves stay to the motion.
5. **Polish** with the Editable Motion Path (*Start Editable Motion Path*, then drag keys and handles), the inbetween sliders or Copy & Paste Matrix.

> 💡 **Tip:** turn on *Smart Bake New Setups* in the preferences, so that the controllers get keys only on your key frames. Then an edit on one frame blends into the frames around it.

## ⚙️ Preferences

**Edit › Preferences › Add-ons › AnimToolShed**, in five tabs:

- 🖥️ **Interface**: the sidebar tab, the selection summary at the top of the
  sidebar, the height of the buttons (up to twice Blender's), and the menu
  and tool icons in the header. Blender's own Resolution Scale and tooltip
  settings are repeated there, since they change the text of every editor.
- 🕹️ **Temp Ctrls**: what new setups start with (Smart Bake and its Error Margin,
  controllers in front), and whether a new setup replaces one already on
  the bones.
- 〰️ **Motion Path**: how close the mouse has to come to take a key, the colors
  and sizes of the path (with a color-blind safe preset: orange and sky
  blue instead of red and green), and the colors of keys, handles,
  selections and brushes. A scene uses the path colors and sizes of the
  preferences until it sets its own in the sidebar.
- ⌨️ **Keymap**: shortcuts for the menus and the main tools. They come without a
  key, so that they take none from Blender or another add-on: click a field
  and press the keys to give a tool one.
- 🧪 **Extras**: Multikey and the Rigger Toolbox.

<p align="center">
  <img src="media/preferences.png" alt="The Motion Path tab of the preferences" width="800">
</p>

## ⚠️ Known limitations

- **Blender 5.0 or newer only.** For older versions use the original AnimToolBox.
- **Smart Bake is exact on the keys and approximate between them.** With an Error Margin of 0 (the default) only your keys are kept, and it reports how far the curves miss the motion. Raise the margin to add *Generated* keys where they miss by more.
- **New setups bake their controllers on every frame unless Smart Bake is on** (the original's behaviour). Moving such a controller on a single frame makes a one-frame pop. Turn on Smart Bake in the setup dialog or in the preferences, or give the bake back an Error Margin.
- **The motion path works on whole frames.** A key that plays between two frames (in a scaled NLA strip) is shown and edited on the nearest whole frame.
- **A repeating NLA strip in tweak mode** keys only the cycle stored in the action. Keying a later cycle lands outside the action; that is Blender's behaviour.
- **Smart Bake to Keys leaves out** bones of a Temp Ctrls setup (bake those back with Bake Temp Ctrls) and bones with an axis-angle rotation (convert their rotation mode first).
- **Linked data that is not overridden is left alone.** Blender does not save changes to linked data, so those buttons are greyed out and their tooltip says why.
- **The Rigger Toolbox is experimental**, and it is greyed out on library overrides, whose armature stays linked.
- **Track mode on a mirrored armature** (negative scale) leaves the twist out and says so.

## 🧪 Tested on

Developed on Blender 5.2 LTS (Python 3.13). Version 1.0.0 is tested on
Blender **5.0.0** and **5.2.2**; earlier builds of the fork were also tested on
5.0.1 and 5.1.2. Found a bug? Please [open an issue](https://github.com/CloudyTabzy/AnimToolShed/issues)
with your Blender version and the steps to reproduce it.

## 🧑‍💻 Using the tools from a script

The Temp Ctrls setups run without their dialog when they are called from a
script, with the options given as arguments:

```python
bpy.ops.anim.bake_to_ctrl('EXEC_DEFAULT', smartbake=False)   # World Space Ctrls
bpy.ops.anim.bake_temp_ctrls('EXEC_DEFAULT')                 # bake back and remove
```

<details>
<summary>🗂️ Project layout</summary>

```
animtoolshed/
    __init__.py            entry point: bl_info, register and unregister
    blender_manifest.toml  extension manifest
    addon.py               package name, icons folder, access to the preferences
    preferences.py         add-on preferences
    properties.py          property groups and where they are stored
    handlers.py            file load and selection handlers
    keymaps.py             keyboard shortcuts
    extras.py              optional features switched on from the preferences
    core/                  helpers without a user interface
        animdata.py            actions, slots and their F-curves, NLA time
        library.py             linked data that must not be changed
        lookup.py              finding objects, bones and F-curves again by name
        quiet.py               setting a property without its update callback
        selection.py           selection order
        idprops.py             reading values back from custom properties
    operators/             the tools, one module or package for each feature area
        temp_ctrls/            Temp Ctrls: FK, IK, world space, empties, baking,
                               Smart Bake to Keys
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

</details>

## 📝 Changelog

Every change is listed in [CHANGELOG.md](CHANGELOG.md), newest first, including the
full list of what changed since AnimToolBox v0.1.6.

### 1.0.0 (December 2026)

The first release of AnimToolShed. Highlights:

- 🛠️ Blender 5.0 or newer, installable as an extension, with every tool working again after the changes in Blender 5.0.
- 🔑 New: **Smart Bake to Keys**.
- 🔥 Smart Bake measures the miss between the keys and adds keys within an **Error Margin**.
- 🎨 A new **sidebar** with the original icons and new ones in their style, tooltips everywhere, and reasons on greyed-out buttons.
- ⚙️ New **preferences**: taller buttons, a color-blind safe motion path, defaults for new setups, and shortcuts.
- 🎞️ Every tool works with the **NLA** (tweak mode, moved, scaled, reversed and repeating strips) and with **library overrides**.
- 〰️ The motion path is faster and lands dragged keys and handles where they are dropped, also under constraints.
- 🐞 Many fixes to Temp Ctrls, Copy & Paste Matrix, the inbetweens, Multikey and the Rigger Toolbox.

## 🙏 Credits

AnimToolBox was created by **Tal Hershkovich**. AnimToolShed is a fork of
AnimToolBox v0.1.6, maintained by **CloudyTabzy**. Credit for the original
design, code and icons belongs to the original author. The shed logo is
drawn for the fork in the style of the original toolbox logo, and the icons
the fork added (Smart Bake to Keys, Error Margin, the bake settings, chains,
controllers, and the motion path's editing and display) in the style of the
original icons, partly from their artwork.

## 📄 License

GNU General Public License, version 2 or later, as stated in the header of
each source file and in [LICENSE](LICENSE).
