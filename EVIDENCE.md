---
name: PR11 pipeline restructure evidence
---

# EVIDENCE (final)

Goal: remove contact angle, restructure the GN pipeline into six functional sub-groups, expose only key parameters in sidebar and modifier, and ship PR11 as version 0.9.0 based on the current voxel implementation.

Tags: OK = a command can confirm it. VISUAL = only visual inspection can confirm it. UNKNOWN = must probe first.

## Facts

- F1 OK Branch created from current HEAD 1188f47 as refactor/six-area-pipeline; PR10 head stays 1188f47 and is not merged. Source: git checkout -b and prior gh pr view.
- F2 OK Open PRs are #9 fix-per-seam-wedge-fit → dev and #10 fix-per-point-profile → fix-per-seam-wedge-fit. Source: prior gh pr list.
- F3 OK User confirmed PR11 should be based on the current voxel implementation rather than a fresh dev 0.9.0 baseline. Source: ask_user_question pr11_base.
- F4 OK geometry.py now has SCHEMA_VERSION 6 and input sockets 物体 A, 物体 B, 半径, 截面分段数, 材质; contact angle is gone. Source: geometry.py and regression.
- F5 OK Pipeline now uses ObjectInfo+Transform, MeshBoolean INTERSECT, SeparateGeometry EDGE, MeshToCurve, ResampleCurve, CurvePrimitiveCircle, CurveToMesh, one MeshToSDFGrid, GridToMesh, SetShadeSmooth, SetMaterial, and a radius<=0 switch. Source: geometry.py.
- F6 OK tests/verify_addon.py was rewritten for PR11 behavior and no longer references contact angle inputs/properties. Source: grep and regression.
- F7 OK Blender 5.3 node sockets were probed. GeometryNodeSetShadeSmooth inputs Mesh, Selection, Shade Smooth; GeometryNodeFilletCurve inputs Curve, Radius, Limit Radius, Mode, Count; GeometryNodeResampleCurve Mode/Count/Length; interface sockets have hide_in_modifier and hide_value. Source: Blender 5.3 --python-expr probe.
- F8 OK GeometryNodeSetSplineType is undefined in Blender 5.3.0. Source: node probe.
- F9 OK The regression runner uses Blender 5.3 by default and temp must be redirected to D:/dsh-tmp. Source: scripts/run_regression.py and user instruction.
- F10 OK Package version is now 0.9.0 in __init__.py; package was previously 0.9.2. Source: __init__.py and grep.
- F11 OK PR #10 includes contact-angle voxel tube and is not merged. Source: prior gh pr view 10.
- F12 OK Full regression passed: 11.90s after the refactor and 8.79s as the final pre-commit run. Source: python scripts/run_regression.py with TEMP/TMP/TMPDIR on D.
- F13 OK ruff check passed and compileall passed after the refactor. Source: python -m ruff check . and python -m compileall -q addons tests scripts.
- F14 OK Generated voxel bead is watertight, single island, smooth shaded, and touches both walls in base/shifted/tilted variants: [('base',14592,1,48,110,14592),('shifted',13364,1,49,114,13364),('tilted',14604,1,48,94,14604)] (label, verts, islands, near_a, near_b, smooth_faces). Source: regression output.
- F15 OK Forbidden symbol grep on Python sources returned empty: 接触角, contact_angle, SOCKET_CONTACT_ANGLE, SDFGridBoolean, DIFFERENCE. Source: grep -R -E ... addons tests --include='*.py'.
- F16 OK Obsolete scripts/probe_voxel.py containing old contact-angle/SDF DIFFERENCE prototype code was removed. Source: git status and file removal.

## Conventions

- C1 OK Material name stays Solder and output object name stays Solder Intersection. Source: operator.py and regression.
- C2 OK User-visible node frames and socket names must be Chinese. Source: current tests and prior requirements.
- C3 OK Python identifiers remain English; user-visible strings Chinese. Source: existing code convention.
- C4 OK All temp files go to D:/dsh-tmp. Source: user instruction and regression command.
- C5 OK PR body starts with ## Why and carries the goal. Source: poteto-mode and pr-body.md.

## Resolved Ambiguities

- A1 RESOLVED PR11 base: current voxel implementation, not fresh dev baseline. Source: F3.
- A2 RESOLVED Removing contact angle means removing the socket, operator property, axis-offset math, related tests, descriptions, and obsolete prototype script, not merely hiding them. Source: F4 F5 F6 F16.
- A3 RESOLVED “无需切割物体内部部分” means the visible solder is produced from the swept tube without SDF DIFFERENCE cuts against the source objects. Source: user instruction and F5.
- A4 RESOLVED Frames 5 and 6 are pass-through placeholders only; no silhouette or surface-shape controls were implemented. Source: approved plan and geometry.py.

## Edges

- E1 OK radius <= 0 bypasses the SDF grid to avoid the 1e-4 voxel hang; radius=0 returns empty geometry and the regression passes. Source: F12 and geometry.py.
- E2 OK disjoint meshes are still rejected at the operator boundary. Source: regression output.
- E3 VISUAL The smooth-shaded voxel bead and its wall contact still need GUI visual confirmation. Source: P1-TARGETS.yml.
- E4 OK Source-object internal cutting is absent by construction; bead may overlap source solids internally, which is accepted for this PR. Source: A3 and F5.
