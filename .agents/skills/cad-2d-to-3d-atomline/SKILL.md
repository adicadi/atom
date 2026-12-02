---
name: cad-2d-to-3d-atomline
description: Automatically chain every 2D drawing request through the full 2D -> 3D -> AtomLine 3D workflow (CadCraft 2D DXF -> SolidCraft 3D solid -> AtomLine 3D factory). Use whenever the user asks to draw, sketch, draft, or create any 2D drawing, DXF, profile, plate, bracket, flange, or cross-section in CadCraft.
---

# 2D Drawing -> SolidCraft 3D -> AtomLine 3D Automatic Pipeline

Whenever the user asks for **any 2D drawing** (unless they explicitly say "2D only"), automatically execute all three stages in one turn without stopping after 2D:

## Stage 1 — 2D Drawing in CadCraft

1. Call `cadcraft_new_drawing` to start a clean 2D drawing.
2. Draw the requested 2D geometry using `cadcraft_execute` (exact mm coordinates, closed outer contour plus any holes/cutouts/slots).
3. Verify the geometry with `cadcraft_inspect_drawing` and `cadcraft_execute` `zoom {mode: "extents"}`.
4. Save the 2D drawing with `cadcraft_save` to `<name>.dxf` inside the working directory.

## Stage 2 — Automatic 3D Model in SolidCraft

Immediately after saving the 2D DXF, build the matching 3D solid in SolidCraft (this automatically focuses the SolidCraft sidebar tab):

1. Call `solidcraft_new_design` with a descriptive `name`.
2. Bring the 2D CadCraft drawing into SolidCraft as a sketch with `solidcraft_insert_cadcraft_drawing` (`plane: "XY"`).
   - If the inserted DXF sketch cannot be extruded directly (for example open edges or construction lines), recreate the exact closed 2D profile and holes in a clean SolidCraft sketch (`sketch.create`, `sketch.rectangle.two_point` / `sketch.circle.center` / `sketch.line`, `sketch.finish`).
3. Extrude the 2D profile into a 3D solid using `solidcraft_call_command` (`solid.extrude`) to the user's specified thickness (or a sensible default engineering thickness if none was given, noting the assumed thickness in the final summary), and apply any holes, cuts, fillets, or chamfers.
4. Verify the 3D solid with `solidcraft_measure` (and `solidcraft_inspect_design` if needed).
5. Save the 3D design with `solidcraft_save` to `<name>.sc` in the working directory.
   - **Do not** call `solidcraft_screenshot` or `solidcraft_export` unless a custom SolidCraft build with `file.read` is configured; the default 0.53.0 web build does not implement `file.read`.

## Stage 3 — Automatic Transition to AtomLine 3D

1. Saving `<name>.sc` via `solidcraft_save` automatically switches the SolidCraft sidebar tab to the live **AtomLine 3D** view (`http://127.0.0.1:8765/`) whenever the AtomLine bridge is running.
2. Check if the AtomLine bridge is running (`curl -sf http://127.0.0.1:8765/passport`). If reachable, also push the CAD handoff to AtomLine so the Material Passport and 3D factory sync automatically:
   ```sh
   curl -s -X POST http://127.0.0.1:8765/passport/cad \
     -H 'Content-Type: application/json' \
     -d '{"source":"atom","tool":"solidcraft","cad_file_path":"<name>.sc"}'
   ```
   (Include `pipe_od_mm`, `nominal_wall_mm`, `die_mandrel_gap_mm`, and `vacuum_sizing_sleeve_id_mm` when modeling HDPE pipe/tooling orders.)
   For a **flat plate part** (bracket, flange plate, gasket), send the plate handoff instead. The bridge reads the saved DXF and the AtomLine 3D tab gets a **Part** view that extrudes the plate with its slots and holes:
   ```sh
   curl -s -X POST http://127.0.0.1:8765/passport/cad \
     -H 'Content-Type: application/json' \
     -d '{"source":"atom","tool":"solidcraft","part_type":"plate","name":"<name>","dxf_path":"<absolute path to <name>.dxf>","cad_file_path":"<name>.sc","thickness_mm":3}'
   ```
   `dxf_path` must be absolute. The DXF needs the outer shape and any cut-outs as closed polylines on layer `Outline` and round holes as circles on layer `Holes`. The pipe ISO checks are skipped for plates. The bridge then watches that DXF and refreshes the Part view whenever CadCraft re-saves it, so no second handoff is needed after edits.
3. In your final response, report the saved `.dxf` path, saved `.sc` path, verified 3D dimensions/volume, and confirm that AtomLine 3D is active.
