# Rays Bridge

A Blender costume model exporter and importer for **Tales of the Rays**. Export a costume from a decrypted Unity AssetBundle, edit it in Blender, and import the mesh back into the original bundle using its existing rig and materials.

## Installation

1. Download the repository (**Code → Download ZIP**) and extract it.
2. Install [Python](https://www.python.org/downloads/) 3.10+ and [Blender](https://www.blender.org/download/) 4.3+.
3. Run `Install_Dependencies.cmd` on Windows, or install the requirements from a terminal:

   ```sh
   python -m pip install -r requirements.txt
   ```

4. In Blender, go to **Edit → Preferences → Add-ons → Install from Disk**, select `Rays_Bridge_Addon_v0_1_1.zip` and enable **Rays Bridge**.

Linux users may need to install Tkinter separately to use the exporter GUI.

## Exporting a model to Blender

Run `Open_Exporter.cmd` (Windows) or `python launch.py`.

1. Select the decrypted character model bundle and your Blender executable. LZ4- and LZMA-compressed UnityFS bundles are supported.
2. Click **Scan** and choose a costume.
3. Choose where to save the Blender file and click **Export to Blender**.

## Editing the model

The exported file includes the original bone palette, packed textures, and the editable `RAYS_BODY` mesh. The eyes, mouth and interchangeable hands are locked references.

- Use the donor's original bone groups and material slots. All vertices must be weighted to at least one donor bone. Up to four influences per vertex are retained.
- For replacement geometry, weight the new mesh to the donor rig and assign the corresponding donor materials.
- Preserve `Rays UV2` and `Rays Color` if present.
- Keep the original rig, rest pose, scale and coordinate system. Apply any desired geometry modifiers before exporting, but leave the armature modifier unapplied.
- Save an edited body texture atlas as a PNG if you want to replace it. Keep the UVs for the reference hands intact.

## Importing a model back into Rays

1. In the Blender viewport, press **N** and open the **Rays** tab.
2. Set **Original bundle** to the same decrypted bundle you originally exported from.
3. Set **Output bundle** to a new filename or folder.
4. Leave **Editable body** blank to use `RAYS_BODY`, or select a replacement mesh.
5. Optionally select a body atlas PNG.
6. Click **Export to Rays**.

The resulting bundle is LZ4-compressed. Back up the original game files before replacing them.

If the add-on cannot find Python, set the **Python** field to the executable used to install the dependencies. On Windows, you can find it with:

```bat
py -3 -c "import sys; print(sys.executable)"
```

## Command-line usage

```sh
python rays_bridge/worker.py list "character.unity3d"
python rays_bridge/worker.py export "character.unity3d" --costume asbel00 --blender "/path/to/blender" --out "donor.blend"
blender -b "donor.blend" --python-exit-code 1 --python rays_bridge/blender_io.py -- --geometry "edited.json"
python rays_bridge/worker.py patch "character.unity3d" "edited.json" --out "character_patched.unity3d"
```

To replace the body texture, add `--texture "body.png"` to the patch command.

## Supported models and limitations

- Tested offline with Asbel's `asbel00`, `asbel27` and `asbel28` costumes, including secondary UVs and vertex colours.
- Supports up to 65,535 vertices, four bone influences per vertex and triangle submeshes.
- The preview rig includes the deformation bones; Unity-specific helper bones and controllers are retained in the original bundle.
- Models with multiple body renderers, blend shapes or unsupported vertex layouts may require additional support.
- Skeletons, animation controllers, physics and costume IDs are not editable through the tool.
- Uses Unity version 2021.3.23f1 as the fallback for stripped bundles.

## Reporting issues

Include your Blender and Python versions, the costume ID, the steps to reproduce the problem and the full error message.

## Credits

Uses [UnityPy](https://github.com/K0lb3/UnityPy), [Blender](https://www.blender.org/), NumPy and Pillow.

**Disclaimer**: GPT-6 Dot assisted in creating this tool.
