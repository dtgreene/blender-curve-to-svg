Simple Blender script for converting selected 2D curve objects into SVGs.
This was based on the [blender-curve-to-svg](https://github.com/aryelgois/blender-curve-to-svg) extension which no longer seems to work.

## Install
1. In Blender, open Edit > Preferences > Add-ons.
2. Open the dropdown in the top right, choose "Install from Disk...", and pick `curve_to_svg.py`.
3. Make sure "Curve to SVG" is checked.

The add-on is now available in every project. To update it, install the new version of the file the same way.

## Usage
1. In Object Mode, select the curves you want to convert.
2. Choose File > Export > Curves to SVG (.svg).
3. Pick the output path, change the unit scale or precision in the sidebar if needed, and export.

### Some important notes:
- There's no support for NURBS curve types since there hasn't been a need yet.
- 2D and 3D curves both work. They're viewed from above (the world XY plane) and the z-axis is dropped.
- Location, rotation, and scale are included in the export, so they don't need to be applied first.
- The default unit scale of 1000 converts meters to millimeters. The SVG's size is always written in millimeters.

![image](https://github.com/user-attachments/assets/55b6a648-01b3-41f2-b595-45b2e57b1874)
