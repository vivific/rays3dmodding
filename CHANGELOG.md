# Changelog

## 0.1.1
- Use the correct stripped Unity version, 2021.3.23f1.
- Validate rebuilt bundles in memory before writing them, avoiding a locked temporary file on Windows.
- Accept output folders and extensionless output names.
- Keep a validated temporary file if the final atomic rename fails.

## 0.1.0
- Native Blender donor-scene exporter with packed textures and named bone groups.
- Blender add-on and command-line importer.
- In-place mesh updates with original rig, material and asset references retained.
- Support for secondary UVs and RGBA vertex colors in the tested formats.
- Isolate shared mesh references where safe, and validate unrelated object payloads.
