<p align="center">
  <img src="icons/animtoolbox.png" width="96" alt="AnimToolShed logo">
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

## 📝 Changes in this fork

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

<details>
<summary>📜 Full list of changes since AnimToolBox v0.1.6</summary>

- Blender 5.0 is the minimum version; tested on 5.0.0, 5.0.1, 5.1.2 and 5.2.2. The
  tools broken by the changes in Blender 5.0 (actions with slots, bone
  selection moved to pose bones, markers without custom properties) work
  again.
- The add-on can be installed as an extension.
- Smart Bake to Keys (new, in Anim Tools and the main menu): bakes what moves
  the selected bones (constraints, IK, drivers, the NLA) into keys of their
  own, on the key frames of the animation instead of every frame. Every frame
  between the keys is baked and fitted, and keys of type Generated are added
  only where the curves miss the motion by more than the Error Margin
  (default 0.001). Options: keys on the shared key frames of all the selected
  bones and of what their constraints follow (so the rig stays keyed
  together) or on each bone's own; mute (the default) or remove the
  constraints and the drivers that were baked. The parents an IK moves are
  baked with it. In tweak mode it keys the edited strip only where that strip
  plays, and on a repeating strip only the cycle stored in the action. Bones
  of a Temp Ctrls setup are left out (bake them back with Bake Temp Ctrls), as
  are bones with an axis-angle rotation (convert their rotation mode first).
- A new sidebar layout, on a tab of its own (AnimToolShed). The main panel
  names the active object and bone, the selection and what is running;
  Temp Controls, Animation Tools, Motion Path and Viewport are panels of
  their own, and the settings not needed all the time fold away. Buttons
  carry the add-on's own icons (new ones for what the fork added, in the
  same style) or Blender's, and readable labels; every button and setting
  has a tooltip that says what it does, and a greyed-out button says why it
  cannot run (bones have to be selected in Pose Mode, the markers retimer
  needs two markers, Multikey needs auto keying off). Wrong tooltips of the
  original were corrected: the motion path's colors, channel and frame end,
  the rotation mode, the selection and cleanup tools.
- The preferences are in tabs, with a tooltip on every setting: taller
  buttons for the sidebar, the selection summary and the header menu can be
  switched; new Temp Ctrls setups can start with Smart Bake and an Error
  Margin; the motion path's colors and sizes can be set for every scene,
  with a color-blind safe preset; and the main tools can be given
  shortcuts in a Keymap tab.
- Temp Ctrls
  - The four setups run from a script and from "Adjust Last Operation".
    Cancelling a setup dialog removes what it had started to build.
  - Baking back keeps the keys outside the baked range, works on a rig without
    animation, and keeps euler rotations continuous.
  - Bones that have a constraint of their own (also together with a Child Of)
    come back with their motion unchanged.
  - On a rig of 40 bones and 240 frames, creating the controllers is about
    three to six times as fast as in the original, and baking back eight to
    sixteen times: the keys of each curve are written in one go, and a bone
    whose pose stays as it is no longer waits for a scene update.
  - Smart Bake fits the curve after a key that came from another layer or
    from the controller.
  - Smart Bake says how close it came: it bakes every frame between the keys,
    and after a setup or a bake back reports how far the curves are off the
    motion between the keys, on which bone and frame. A new Error Margin
    under Smart Bake (in each setup's options and in the bake settings) adds
    keys only where the curve misses by more, until every frame is within it,
    on all channels of that bone. The margin is in Blender units for
    location and in radians for rotation (for a quaternion, the angle between
    the rotations). Added keys have the key type Generated, so they stand
    apart from your own keys in the Dope Sheet. At 0, the default, only your
    keys are kept, as before, and a setup baked back without edits gives the
    motion back unchanged. The bake back follows what the controllers do: a
    setup made with Smart Bake has controllers that are themselves off
    between the keys (it reports by how much), so give it the same Error
    Margin.
  - Smart Bake follows the motion between keys before frame 0: it went to the
    frames between two keys there one frame late, and the curve could be half a
    unit or 20 degrees off in that gap.
  - A setup with Smart Bake baked back no longer flips a quaternion key whose
    neighbour lies on the other side of the quaternion sphere (a turn past
    half a turn): the bone came back up to half a turn off between those two
    keys.
  - Track mode keeps the motion: from a script or "Adjust Last Operation" the
    targets were put back on the heads of the bones, which then turned; the
    empties of Bake to Empties and "Add Empties" were placed away from their
    bones on an armature that is moved, turned or scaled. On a mirrored
    armature (negative scale) Track mode leaves the twist out and says so,
    instead of turning the bones half a turn; a bone that does not inherit
    its parent's rotation gets the right twist.
  - With bones of several armatures selected in pose mode each rig gets the
    setup, with a controller of its own, and one bake back restores all of
    them. Before, a second rig with the same bone names followed the wrong
    controls, could get wrong keys from the bake back, and kept constraints
    after it.
  - Temp IK keeps the motion of a chain whose bones have an animated scale,
    or no keys of their own while their parent moves. With Smart Bake its
    controllers are fitted between the keys like the other setups, and follow
    a strip that repeats or fades.
  - "WorldSpace Empties" is greyed out in object mode, where it raised an
    error.
- NLA
  - Temp Ctrls, paste matrix, the inbetweener, the keyframe offset, share
    keyframes, convert rotation mode, the motion path and Multikey work on a
    strip that is edited in tweak mode, also when the strip is moved, scaled
    or reversed, and on an action on top of strips in every blend mode.
  - "Paste to Selected Keyframes" holds the pose between the keys.
  - Share Keyframes shares keys on the frames of the scene: between rigs
    whose actions are played on other frames (a strip moved in tweak mode on
    one of them) each bone gets a key wherever one of them is played.
  - Temp Ctrls bake every cycle of a strip that repeats its action, and
    every frame where a strip fades in or out, also with Smart Bake. In tweak
    mode on a repeating strip the bake back writes the one cycle that is
    stored in the action; the others repeat it.
  - A strip inside a meta strip is found by Temp Ctrls, the markers retimer
    and the motion path.
  - The markers retimer moves the keys that are played under a marker, also
    in a strip that is moved, scaled or edited in tweak mode. It no longer
    raises an error when it is stopped after being started outside the 3D
    viewport.
- Linked rigs
  - Every tool works on a library override like on a local rig.
  - A Temp Ctrls setup on a library override is kept when the file is saved
    and opened again, also when the rig file was made without the add-on,
    and in an autosave that Blender writes before the file was ever saved.
    A file saved while the add-on was switched off gets the setup back when
    it is opened with the add-on on.
    Before, the bake back left the constraints and the controllers behind.
  - A rig that is only linked, and an action that is linked, are left alone:
    the buttons are greyed out and their tooltip says why. Blender does not
    save changes to linked data.
  - The Rigger Toolbox is greyed out on an override, because the armature of
    an override stays linked.
- Copy and paste matrix
  - Pasting over the selected keys keeps the matrix (or for the relative
    paste, the offset) between the keys too: the frames between two whole
    frames that the paste fits the curve through were evaluated on the whole
    frame (relative paste) or, before frame 0, a frame late (both), and the
    curve was up to 0.2 units off there.
  - Pasting to a bone or an object with constraints ends at the copied matrix
    whenever the constraints allow it, also when the rig is not at the world
    origin.
  - What was copied survives an undo and a change of scene.
  - Pasting several bones where one has a constraint ends with every bone at
    its copied matrix, also when its parent or the bone its constraint
    follows is pasted with it. Before, such a bone could end far off and be
    reported as held back by its constraint.
  - When constraints keep a bone or an object from the pasted pose, a warning
    names it and says how far off it stayed. Temp Ctrls warn the same way when
    a bone could not follow its controller during the bake back.
- The inbetween world matrix slider blends toward the right pose when a key
  plays between two frames before frame 0 (it took -10.5 for -9.5).
- Inbetween sliders no longer write keys that are not numbers. The world
  space inbetween works on a frame before the first key or after the last,
  and with an object without animation selected; it raised an error there,
  after which no slider of the add-on worked until Blender was restarted.
  Dragging it back to zero, or cancelling with Esc, puts the pose back, and
  with auto keying only the items it moved get a key.
- The keyframe offset slider handles bone names with quotes and is about
  twice as fast.
- Blend to Mirror finds the opposite bone with Blender's naming rules.
- Motion path
  - A failed start leaves nothing switched on.
  - Moving the mouse over a long path is about eight times faster, and
    dragging a key or a handle redraws the path 5 to 15 times faster: a path
    with a key on every frame stays smooth. Releasing a drag of many
    selected keys in a heavy scene is several times faster when the bone's
    parents and the object do not move (40 keys: 115 ms before, 15 ms), and
    about twice as fast for keys in an NLA layer.
  - The selection and smooth brushes no longer stop the motion path when keys
    of another path are under the brush, and one stroke of the selection
    brush is one undo step.
  - On a rotation path, selecting the first or the last key no longer stops
    the motion path, and their handles are drawn next to them.
  - A key or a handle dragged on the path lands where it was dropped, also
    when the bone's parents move (an arm in FK) and when the action is
    blended in the NLA: an action on top in any blend mode and influence, or
    a strip in tweak mode that is moved, scaled, reversed, repeated or fades.
    Before, a dragged key could land a fifth of a unit away from the mouse.
    In the NLA the handles are drawn where the key's blend puts them.
  - On a rotation path a dragged key turns the bone to where it was dropped in
    the NLA too, an euler key turned past 180 degrees stays on its side, and
    the handles stay on the path of an armature that is moved or turned. A
    bone in axis-angle mode whose keys turn by a negative angle no longer
    turns the wrong way when its key is dragged.
  - A key that a scaled strip plays between two frames has handles and takes
    a new handle type; a handle type chosen with no key selected is no longer
    applied to the next key; Shift pressed outside the view counts.
  - Choosing an interpolation with no key selected no longer stops the
    motion path, and a key set back to Bezier shows its handles again.
  - The left handle of a key whose handle reaches before frame 0 is placed
    with the parents of its own time, not those of the frame after it, and
    the handles of an object with a delta location are drawn on its path.
  - On a bone or object with a constraint that turns or scales it (Copy
    Rotation, Damped Track, Track To, Stretch To, a rotation or scale limit)
    the handles are drawn on its path and a dragged key lands where it was
    dropped.
  - Under a constraint that can move the bone (Copy Location at part
    influence, a limit, a blended Child Of) a dragged key is settled until
    the bone is where it was dropped; where a limit keeps it away, the key
    stays at the closest place and the tool says so. Its handles are drawn
    where the bone is with their values, and a dragged handle lands where
    it was dropped.
  - On a rotation path, a key of a bone that its own constraints turn
    (Copy Rotation at part influence, a track, a limit) is settled until the
    bone points where the key was dropped.
  - A dragged handle of a rotation path stays where it was dropped: on the
    handle's frame the bone points there. Before, a handle moved the path by
    less than half of the drag.
  - Cursor Offset draws the path from the 3D cursor also on a rig that is
    moved, turned or scaled; it was off by the rig's own transform.
  - A key or handle dragged on the path moves by how far the mouse travels;
    grabbed away from its centre it no longer jumps to the mouse first.
  - Where a handle lies on its key on the screen (a view along the handle)
    the mouse takes the key, and of several points in reach the nearest.
  - In a view split in four every region can be edited, not only one, and
    with more than one window the path takes the region under the mouse in
    the window it runs in.
  - Camera space draws the path where the camera sees the motion on Blender
    5.2 too, and a key or a handle dragged in camera space moves the bone to
    where the camera of its frame sees the point it was dropped on.
  - The handles are drawn where the keys put them after an undo and after
    the keys were changed in another editor. The path follows a change of
    the influence of the action on top and a track played solo, and a drag in
    a layer no longer recalculates the whole path afterwards. Pressing on one
    of many selected keys, or adding one with Shift, no longer places the
    handles of all of them again (with 40 keys in a heavy scene 73 ms became
    under 2 ms).
  - With linked data in the selection the motion path starts on the rest and
    says what it leaves out and why, instead of failing with an error; it no
    longer starts on the bones of an override whose action is linked, and it
    does not write keys into an action that is linked while it runs. It also
    starts without an active object.
- Relative cursor: switching it off, or disabling the add-on, removes its
  handlers and gives the pivot point back.
- Multikey
  - A selected key gets the difference once, also when the key on the current
    frame is not selected.
  - It works on a channel that is at its default value, on a pose that is put
    back to zero, and on an armature in object mode.
  - The sliders skip objects without animation.
  - The scale slider keeps scaling the keys it started with when keys are
    added to the curve during the drag, instead of losing track of them.
- Rigger Toolbox
  - Merge Rigs keeps every bone of the active rig once when more than two
    rigs are merged, and ends in the mode it started in instead of edit mode.
  - Bendy bone widgets added again after their bones were deleted reuse the
    old widget objects at the new size, and each driver reads only the new
    widget.
  - Running the bendy bone widgets or the chain controls again on bones that
    have them adds no second set: those bones keep theirs, the widget bones get
    none of their own, and a bone whose curve has drivers of the rig's own
    keeps them. A chain control whose name a bone of the rig has already is
    named apart, and the chain stretches to the new control instead of to that
    bone.
- Closing a Blender window no longer prints an error from the add-on in the
  console, and keeps the order in which bones and objects were selected.
- `eval()` on stored strings was replaced by literal parsing.
- `anim_tools.py`, `temp_ctrls.py` and `motion_path.py` became packages.
- Commented-out code, unused functions and debug output were removed: the
  copy matrix notification and the motion path no longer print to the
  system console while they run.

</details>

<details>
<summary>🏗️ Restructuring of v0.1.6</summary>

- The add-on is listed under its own name, AnimToolShed (extension id
  `animtoolshed`), with CloudyTabzy as maintainer and Tal Hershkovich
  credited as the original author of AnimToolBox.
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

</details>

## 🙏 Credits

AnimToolBox was created by **Tal Hershkovich**. AnimToolShed is a fork of
AnimToolBox v0.1.6, maintained by **CloudyTabzy**. Credit for the original
design, code and icons belongs to the original author. The icons the fork
added (Smart Bake to Keys, Error Margin, the bake settings, chains,
controllers, and the motion path's editing and display) are drawn in the
style of the original ones, partly from their artwork.

## 📄 License

GNU General Public License, version 2 or later, as stated in the header of
each source file and in [LICENSE](LICENSE).
