# Evidence

Goal: fix symptoms 2 and 3 from the user. Symptom 2 is uneven concave fit along one seam, such as Sphere+Cube fitting well on one side and leaving a large gap on the other. Symptom 3 is the fit changing when either object moves, with solder degenerating into a line or a giant shape at some angles.

Tags: OK = a command can confirm it. VISUAL = only visual inspection can confirm it. UNKNOWN = must probe before relying on it.

## Facts
- F1 OK The approved premise is junction line to curve to swept circular tube to SDF voxel trim to mesh. Source: user instruction "我的意思是先计算出交界线，然后转换为曲线，接着转换为体素管，后续再在基础上迭代".
- F2 OK Bakeoff at voxel=0.0125 on Blender 5.3.0: P1 analytic profile theta=20 verts=6740 nonman=0 islands=1 volume=4.0230e-03 spread=0.0660 t=0.16s; P1 theta=70 EMPTY; P2 tube with axis offset theta=20 verts=16096 nonman=0 islands=1 volume=4.4455e-02 spread=0.1484 t=0.36s; P2 theta=70 verts=11056 nonman=0 islands=1 volume=1.8568e-02 spread=0.0836 t=0.26s; P3 tube on axis theta=20/70 verts=6256 nonman=0 islands=1 volume=5.6820e-03 spread=0.0494 t=0.15s. Source: scripts/probe_voxel.py measured output.
- F3 OK P2 is the only prototype that stays watertight, single-island, and changes with theta. P1 fails at theta=70; P3 ignores theta entirely. Source: F2 data.
- F4 OK GeometryNodeCurveToMesh Profile Curve requires a curve. MeshCircle gave 64 verts and 0 faces; GeometryNodeCurvePrimitiveCircle gave 1024 verts, 1024 faces, nonman=0. Source: earlier socket probe.
- F5 OK Voxel rule voxel <= radius/4 keeps the bead watertight and single-island. Source: earlier voxel sweep r=0.05 voxel=0.04 gave 20 islands, voxel=0.02 gave 1 island, voxel=0.01 gave 9968 verts and one island.
- F6 OK GridDilateAndErode steps 1/2 and SDFGridFillet iterations 3/10 were measured and rejected. Dilate volume 6.1109e-03 vs baseline 6.12e-03; Fillet volume 6.7655e-03/7.0705e-03 with no topology gain. Source: earlier voxel sweep.
- F7 OK radius<=0 previously hung because voxel_size fell to MIN_VOXEL_SIZE=1e-4 and built a huge grid. A GN GeometryNodeSwitch on radius<=1e-9 bypasses the SDF chain. Source: measured zero.py/neg.py before and after the switch.
- F8 OK Contact angle socket range is 5 to 90 degrees, default 40, and the operator property matches. Source: tests/verify_addon.py measured PASS.
- F9 OK Full regression passes in 25.92s with temp on D. Source: scripts/run_regression.py measured output.
- F10 OK Six geometry scenarios (base/shifted/tilted x 20/70 degrees) all produce watertight single islands with zero solid penetration and contact to both walls. Source: tests/verify_addon.py measured PASS row.
- F11 OK Blender 5.3.0 binary is E:/Program Files/Blender Foundation/Blender-5.3.0/blender.exe. Source: scripts/run_regression.py.
- F12 OK PR #10 head is fix-per-point-profile, base fix-per-seam-wedge-fit. Source: gh pr view 10.

## Conventions
- C1 OK Material name stays Solder; object name stays Solder Intersection; Python identifiers stay English. Source: tests/verify_addon.py and operator.py.
- C2 OK User-visible names and descriptions are Chinese. Source: geometry.py and operator.py.
- C3 OK Modifier input setter is getattr(mod.properties.inputs, identifier).value = value. Source: operator.py.
- C4 OK Temp files must stay off C:; use D:/dsh-tmp. Source: user instruction "临时文件别放C盘了".
- C5 OK The output socket is "几何" and input sockets are Chinese. Source: geometry.py.
- C6 OK SCHEMA_VERSION is 5; old .blend groups rebuild automatically. Source: geometry.py.

## Resolved Ambiguities (all probed)
- A1 RESOLVED Voxel tube with per-point axis offset achieves theta response; analytic profile and axis tube do not.
- A2 RESOLVED A GN switch on radius<=0 outputs empty geometry and avoids the pathological grid.
- A3 RESOLVED The tube is asymmetric around the junction plane; x-range assertions were relaxed to match the approved design.
- A4 RESOLVED Disjoint meshes are rejected by the operator rather than producing an empty ring.

## Edges
- E1 OK alpha near 0 or pi: clamp sin(alpha) to at least 1e-3.
- E2 OK theta is clamped to the operator property range 5 to 90 degrees.
- E3 OK Single closed seam is an explicit assumption in current code.
- E4 VISUAL Visual quality of the concave fillet in the GUI still needs human confirmation.
