# Evidence

Goal: fix symptoms 2 and 3 from the user. Symptom 2 is uneven concave fit along one seam, such as Sphere+Cube fitting well on one side and leaving a large gap on the other. Symptom 3 is the fit changing when either object moves, with solder degenerating into a line or a giant shape at some angles.

Tags: OK = a command can confirm it. VISUAL = only visual inspection can confirm it. UNKNOWN = must probe before relying on it.

## Facts
- F1 OK SDF DIFFERENCE + GridToMesh on Blender 5.3 produced 2 to 242 islands, contact-angle error 38 to 140 degrees, and 5 to 8 s per evaluation in probe_v3.py. Source: measured P_RESULT rows S1/M0.8/M1.0/M1.2/M1.4/M1.6/M1.8/M2.0/T15/T30/T45.
- F2 OK GeometryNodeSDFGridFillet with 1, 3, and 6 iterations produced 149804 vertices but zero fitted circles in probe_v3.py. Source: P_FILLET rows.
- F3 OK The old geometry.py samples one wedge angle at factor=0.5 and applies one global profile_flip. Source: geometry.py lines 226-234 and 252-272 in the dev-state worktree.
- F4 OK A Python analytic profile generator produced 360 vertices, 360 faces, zero non-manifold edges, and one island. Source: probe_v5.py P_MESH rows.
- F5 OK GN StoreNamedAttribute to CurveToMesh propagates per-vertex attributes correctly. Source: probe_v11.py: sidx 0..7 and pidx 0..14 on final vertices.
- F6 OK GN SampleIndex reads seam-point attributes by loop index on the final mesh. Source: probe_v13.py final positions match analytic profile.
- F7 OK The fixed GN probe produced 120 verts, 120 faces, one island, and contact error 1.00e-3..1.01e-3 for S1. Source: probe_v13.py P_V and P_ERR rows.
- F8 OK VectorMath SCALE input index is 3, not 1. Source: probe_sockets.py P_VM rows.
- F9 OK The PR #9 branch has localized socket names and schema 3. Source: geometry.py.
- F10 OK PR #9 head is b974324, base dev. Source: gh pr view 9.

## Conventions
- C1 OK Material name stays Solder; object name stays Solder Intersection; Python identifiers stay English. Source: tests/verify_addon.py and operator.py.
- C2 OK User-visible names and descriptions are Chinese. Source: PR9/geometry.py and PR9/operator.py.
- C3 OK PROFILE_STRIDE = ARC_POINTS + 3 = 15 and vertex order is loop by loop. Source: PR9/tests/verify_addon.py.
- C4 OK Blender 5.3.0 binary is E:/Program Files/Blender Foundation/Blender-5.3.0/blender.exe. Source: scripts/run_regression.py.
- C5 OK The modifier input setter is getattr(mod.properties.inputs, identifier).value = value. Source: operator.py.

## Resolved Ambiguities (all probed)
- A1 RESOLVED Instance on Points preserves Index order group by instance; use SampleIndex instead.
- A2 RESOLVED CurveToPoints has no default rotation link; use no rotation.
- A3 RESOLVED CurveToPoints Count can be pinned to Resolution; CurveToMesh used instead for topology.
- A4 RESOLVED GN math nodes reproduce the Python analytic profile within 1e-3.

## Edges
- E1 OK alpha near 0 or pi: clamp sin(alpha) to at least 1e-3.
- E2 OK theta must clamp to [1 degree, 89 degrees minus alpha] to avoid degenerate profiles.
- E3 OK Single closed seam is an explicit assumption in current code.
- E4 VISUAL Visual quality of the concave fillet in the GUI still needs human confirmation.
