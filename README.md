# Rays Bridge

A donor-based Blender costume model exporter and importer for **Tales of the Rays**.

Rays Bridge extracts an existing decrypted Unity AssetBundle into an editable Blender scene, then injects edited geometry into the original mesh object. It retains the game's original skeleton, bone indices, bind poses, materials, animations, physics setup, and asset references. No Unity Editor or FBX/DAE round trip is required.

**Current version: 0.1.1 (experimental).** The workflow is designed for local, offline model modding and works without any AI service.

## Download and install

1. Download this repository using **Code → Download ZIP**, and extract it.
2. Install [Python](https://www.python.org/downloads/) (3.10 or later) and [Blender](https://www.blender.org/download/) (4.3 or later).
3. On Windows, run `Install_Dependencies.cmd`. Alternatively, from the repository folder run:

   ```sh
   python -m pip install -r requirements.txt
   ```

4. In Blender, go to **Edit → Preferences → Add-ons → Install from Disk**, select `Rays_Bridge_Addon_v0_1_1.zip` from the extracted folder and enable **Rays Bridge**.

The desktop exporter uses Tkinter, included with most Windows Python installations. On Linux, a separate Tk package may be required.

## 1. Export a donor costume to Blender

You will need a decrypted original Rays character-model AssetBundle. It should start with the `UnityFS` signature. The bundle may still be LZ4- or LZMA-compressed; do not decompress it manually. Encrypted cache wrappers and game manifest changes are outside the tool's scope.

Run `Open_Exporter.cmd` on Windows (or `python launch.py` from a terminal).

- Browse to the original bundle and your Blender executable.
- Click **Scan**, then select the costume ID.
- Choose a destination `.blend` and click **Export to Blender**.

The resulting scene contains packed textures, the editable body mesh, a preview skeleton and locked reference geometry.

## 2. Edit the costume

- Edit `RAYS_BODY`. Eyes, mouth and interchangeable hands are kept as locked references and are preserved in the game bundle rather than re-exported.
- Keep the donor's bone group names and material slots. All vertices used by faces must have at least one valid donor bone influence; the exporter retains up to four strongest influences, normalized to sum to one.
- New geometry can be imported into Blender and weighted to the existing donor groups. If a donor has multiple editable material slots, assign those original materials to the new faces. If it has a second UV layer or vertex colors, retain its named `Rays UV2` and `Rays Color` attributes.
- Do not modify the original skeleton, bake a pose into the body, or apply the armature modifier. Apply other geometry modifiers you want included before export. The tool reads the base mesh, not the animated or modifier-evaluated mesh.
- Use the original scale and coordinate system. The tool converts Unity and Blender axes automatically.
- For texture edits, save the new primary body atlas as a PNG. Keep the UV layout compatible with the original reference hands. The face texture and any additional effect textures remain unchanged.

The Blender rig is a preview of the original deformation palette, not a reconstruction of every Unity helper bone or custom animation controller.

## 3. Export the edited model back to Rays

1. Hover over the 3D viewport and press **N** to show the sidebar.
2. Open the **Rays** tab.
3. Set **Original bundle** to the same original decrypted donor. A SHA-256 check prevents accidental injection into another or previously modified bundle.
4. Set **Output bundle** to a new filename (e.g. `asbel_patched.unity3d`) or an output folder. The source bundle must not be overwritten.
5. Leave **Editable body** blank for `RAYS_BODY`, or choose a different weighted replacement mesh object.
6. Optionally select a body atlas PNG.
7. Click **Export to Rays**.

The tool builds a new LZ4 UnityFS bundle and validates its serialized objects before writing it to disk.

If Blender cannot find Python, set **Python** in the Rays panel to the exact executable used to install the dependencies. On Windows, this command prints its path:

```bat
py -3 -c "import sys; print(sys.executable)"
```

## 4. Test locally

Back up the original game bundle. Use your existing offline/decrypted asset replacement workflow, renaming the result to the corresponding original filename as needed. First test an unchanged Blender round trip, then a small mesh edit. Restore the original to revert.

This project does not encrypt bundles, change catalog hashes, distribute assets, or provide game data.

## Command-line workflow

```sh
python rays_bridge/worker.py list "character.unity3d"
python rays_bridge/worker.py export "character.unity3d" --costume asbel00 --blender "/path/to/blender" --out "donor.blend"
blender -b "donor.blend" --python-exit-code 1 --python rays_bridge/blender_io.py -- --geometry "edited.json"
python rays_bridge/worker.py patch "character.unity3d" "edited.json" --out "character_patched.unity3d"
```

Optional texture override: append `--texture "body.png"` to the patch command.

## What is preserved and validated?

- Original Mesh path ID, donor bone-name hashes, root-bone hash and bind matrices.
- Original renderer material slots, original face geometry and hand switching.
- Vertex positions, normals, tangents, UVs, supported secondary UVs and RGBA colors.
- Normalized bone influences, index buffers, submesh bounds, per-bone bounds and renderer culling bounds.
- Shared meshes used by other costumes are isolated when their preload references can be identified safely.
- Original objects unrelated to the edit are checked byte-for-byte on readback.

Three Asbel costume layouts were validated offline: `asbel00` (38 bones, 3,522 triangles), `asbel27` (48 bones, 4,922 triangles, second UV layer) and `asbel28` (21 bones, 4,530 triangles, vertex colors). Unchanged round trips preserved per-corner positions, UVs, effective weights and extra channels exactly. A real coat mesh edit, an added-topology test and a primary texture replacement also passed serialization checks. These tests do not replace in-game validation.

## Known limitations

- Targets conventional Rays character meshes with inline body vertex data, triangle submeshes and supported vertex layouts. Models with different shader/material conventions, multiple body renderers, blend shapes, or unsupported streams may require additional support.
- Supports a maximum of 65,535 rebuilt vertices and four normalized influences per vertex.
- Does not add bones, change animation controllers, edit skin physics or create costume IDs.
- Uses UnityPy's fallback Unity version **2021.3.23f1** for stripped-version bundles.
- Unsupported or unsafe layouts are rejected instead of silently rebuilding incompatible assets.

## Reporting problems

Include the tool version, Blender version, Python version, costume ID, the steps you took, and the complete error text. Please do not attach proprietary game bundles, extracted assets or account information to public issues.

## Acknowledgements

Built for Tales of the Rays preservation and local costume modding using [UnityPy](https://github.com/K0lb3/UnityPy), [Blender](https://www.blender.org/), NumPy and Pillow. This is an unofficial fan tool; no affiliation with Bandai Namco or the original developers is implied. No game content is included.
