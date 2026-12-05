---
name: PR11 revision evidence
---

# EVIDENCE (planning)

Goal: make PR11's six functional areas real nested sub-groups with per-node Chinese labels, generate voxels directly from the curve while keeping the soft-tube path as a labeled backup, show parameters inline in the sidebar, implement wall climbing, and create real reserved future sub-groups.

Tags: OK = command-confirmable; VISUAL = visual-only; UNKNOWN = probe first.

## Facts

- F1 OK Current branch is refactor/six-area-pipeline; PR11 is OPEN and unmerged with base fix-per-seam-wedge-fit. Source: git status / gh pr view 11.
- F2 OK geometry.py has six NodeFrames but zero GeometryNodeGroup nodes; frames 4/5/6 are NodeReroute pass-throughs. Source: geometry.py.
- F3 OK place() creates nodes without setting label; no per-node purpose labels exist. Source: geometry.py.
- F4 OK Current voxel path is CurvePrimitiveCircle + CurveToMesh + MeshToSDFGrid + GridToMesh. Source: geometry.py.
- F5 OK Blender 5.3 has GeometryNodePointsToSDFGrid (Points, Radius, Voxel Size) and GeometryNodeCurveToPoints (Curve, Count, Length). Source: Blender 5.3 --python-expr probe.
- F6 OK Blender 5.3 GeometryNodeGroup instances and nested group interfaces work. Source: Blender probe GROUP_OK.
- F7 OK GeometryNodeSampleNearestSurface (Mesh, Value, Sample Position) and GeometryNodeSetPosition (Geometry, Position, Offset) exist. Source: Blender probe.
- F8 OK Node.label is writable. Source: Blender probe PROBE_LABEL True.
- F9 OK panel.py only calls self.layout.operator(...); operator.py defines invoke() -> invoke_props_dialog(self). Source: panel.py / operator.py.
- F10 OK Current tests assert frames, sockets and behavior but not sub-groups, labels, panel props or climb. Source: tests/verify_addon.py.
- F11 OK Regression runner uses Blender 5.3 and honors TEMP/TMP/TMPDIR; temp must stay on D:/dsh-tmp. Source: scripts/run_regression.py and user rule.
- F12 OK GeometryNodeSetSplineType is undefined in Blender 5.3. Source: prior node probe.
- F13 OK Current schema_version is 6; changing graph shape requires bump to 7. Source: geometry.py.

## Conventions

- C1 OK Material name Solder and object name Solder Intersection stay unchanged. Source: operator.py.
- C2 OK User-visible strings Chinese; Python identifiers English. Source: existing code.
- C3 OK PR body starts with ## Why and uses the official shields.io dsh badge. Source: poteto-mode / dsh-badge skill.
- C4 OK All temp files go to D:/dsh-tmp. Source: user rule.
- C5 OK PR11 must not be merged. Source: user rule.

## Resolved Ambiguities

- A1 OK 子组 means real nested GeometryNodeGroup assets, not just NodeFrames. Source: user said frames/subgroups were not done.
- A2 OK 体素直接从曲线 means CurveToPoints -> PointsToSDFGrid -> GridToMesh; soft tube stays as a labeled backup sub-group.
- A3 OK 爬锡 is implemented by offsetting seam curve points along the bisector of the two nearest wall normals by radius * 爬锡强度 before voxelization; no source-object SDF cutting.
- A4 OK 预留后续子组 are real nested pass-through groups with labeled placeholder nodes.

## Edges

- E1 OK radius<=0 must bypass voxel work to avoid the 1e-4 voxel hang.
- E2 OK disjoint meshes must still be rejected at the operator boundary.
- E3 VISUAL Final bead appearance, wall contact and node-graph readability need visual review.
- E4 OK PointsToSDFGrid bead must be watertight single island; raise CurveToPoints Count if needed.
