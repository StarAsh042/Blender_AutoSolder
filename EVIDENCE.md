---
name: PR11 link-fix and layout evidence
---

# EVIDENCE (planning)

Goal: fix the red link warnings in the climb sub-group shown in the user's screenshot, and make every geometry-node graph evenly spaced, aligned, and fully labeled. Keep PR11 open/unmerged at version 0.9.0.

Tags: ✅可命令 = command-confirmable; 👁只能看图 = visual-only; 🤷不知道 = must probe first (none remain).

## Facts

- F1 ✅可命令 Branch is refactor/six-area-pipeline; PR11 is OPEN and unmerged with base fix-per-seam-wedge-fit. Source: git status / gh pr view 11.
- F2 ✅可命令 Blender 5.3 probe: GeometryNodeSampleNearestSurface inputs are Mesh(Geometry), Value(Float), Group ID(Int), Sample Position(Vector), Sample Group ID(Int). GeometryNodeInputPosition.Position is Vector. Geometry->Sample Position link is_valid=false; Position->Sample Position is_valid=true. Source: D:/dsh-tmp/probe.py Blender run.
- F3 ✅可命令 Before the fix, a full-graph diagnostic found exactly 2 invalid links, both in 子组 控制沿着物体面爬锡: group-input 几何 (NodeSocketGeometry) -> Sample Position (NodeSocketVector) of sample_a and sample_b. All other 6 groups had zero invalid links. Source: D:/dsh-tmp/diag_links.py.
- F4 ✅可命令 After the fix, all 7 groups (77 links total: 18+16+5+27+9+1+1) have zero invalid links. Source: same diagnostic re-run.
- F5 ✅可命令 climb subgroup now has GeometryNodeInputPosition (label 采样点位置（向量）) feeding both Sample Position inputs. Source: geometry.py / tests/verify_addon.py.
- F6 ✅可命令 Before the layout work, no node had node.width set; positions were ad-hoc (-900, -660, -420, ...) with default widths. Source: geometry.py grep.
- F7 ✅可命令 Layout is now deterministic: GRID_STEP=20, grid(col,row) -> (60+200*col, 60+160*row) local coordinates, node.width >= NODE_WIDTH_MIN=150 and ceil-snapped so full labels fit, fit_frame() sizes each frame to contain its children. Source: geometry.py.
- F8 ✅可命令 tests/verify_addon.py now asserts: all links valid; climb Sample Position fed exactly by GeometryNodeInputPosition (NodeSocketVector); every node x/y snapped to GRID_STEP and width >= min; label_width(node.label, cap=False) <= node.width. Source: tests/verify_addon.py.
- F9 ✅可命令 Full verification passes: VERIFY: ALL PASS, with new markers PASS all links valid / climb sample position vector / node layout grid / full node labels. Climb response span 0.1983 -> 0.2561. Source: Blender 5.3 verify_addon.py run.
- F10 ✅可命令 Version stays (0,9,0) and schema stays 7; material Solder and object Solder Intersection unchanged; six active subgroups + backup soft-tube group preserved. Source: __init__.py / geometry.py / operator.py.
- F11 ✅可命令 Temp files must stay on D:/dsh-tmp; regression runner honors TEMP/TMP/TMPDIR. Source: user rule / scripts/run_regression.py.

## Conventions

- C1 ✅可命令 User-visible strings Chinese; Python identifiers English. Source: existing code.
- C2 ✅可命令 PR body starts with ## Why and uses the official shields.io dsh badge. Source: pr-body.md / dsh-badge skill.
- C3 ✅可命令 PR11 must not be merged. Source: user rule.
- C4 ✅可命令 Equal spacing/alignment must be code-deterministic, not manual GUI arrangement. Source: user request item 2.

## Ambiguities

- None remaining. The screenshot's red triangles were confirmed by F2/F3 to be Geometry->Vector link type mismatches; layout intent is satisfied by F7 deterministic grid.

## Edges

- E1 ✅可命令 Radius<=0 must bypass voxel work; disjoint meshes rejected; bead watertight single island. Source: verify_addon.py existing assertions, still passing.
- E2 ✅可命令 Old .blend with cached schema-7 groups would not rebuild; current change does not bump schema, so layout fix applies only to newly built groups. Accepted: PR11 is unmerged and users regenerate groups from the addon; documented as a known limitation if an old cached group is reused. Source: geometry.py get_node_group cache branch.
- E3 👁只能看图 Final visual confirmation that the node editor shows equal spacing, aligned columns and full labels, and that the red triangles are gone in the GUI, needs human review. Source: screenshot feedback.
