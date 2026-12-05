---
name: PR11 physical climb / layout / material subgroup evidence
---

# EVIDENCE (executed)

Goal: 用户复核 PR11 三项修改——(1) 边缘爬锡真实物理形态（外扩、压扁、平滑过渡），(2) 节点按管线从左到右排序、frame 无重叠，(3) 材质单独子组。版本 0.9.0、schema 7、PR11 OPEN/unmerged。

Tags: ✅可命令 = command-confirmable; 👁只能看图 = visual-only; 🤷不知道 = probed before use (all resolved).

## Facts

- F1 ✅可命令 Blender 5.3 探针：VectorMath 含 CROSS_PRODUCT；MapRange.interpolation_type 含 SMOOTHSTEP（非 SMOOTH_STEP）。Source: D:/dsh-tmp/probe_exec.py。
- F2 ✅可命令 修改前：主图 7 frame 中 4 处 AABB 重叠；每组 1 处节点重叠（grid 列步 200 < 节点宽 280，node_in 与首节点同位）。Source: D:/dsh-tmp/probe_exec.py 修改前输出。
- F3 ✅可命令 布局修复：grid 列步 200→320、FRAME_STEP 320→400、node_in grid(0,6)、group_output grid(0,5)、switch grid(0,4)。修改后 8 frame 从左到右严格递增，frame 重叠 0，节点 AABB 重叠 0。Source: verify_addon.py PASS frame order / no node overlap；diag2.py。
- F4 ✅可命令 爬锡物理形态：曲线采样 320 点，输出 5 层截面点（中心 + ±0.5/±1.0）；铺展方向 normalize(tangent × normalize(n_a+n_b))，法线方向压扁；每层 SMOOTHSTEP 权重从中心 0.15 增至边缘 1.0；铺展 0.6、压扁 0.35。体素子组直接接收点。Source: geometry.py。
- F5 ✅可命令 climb 响应：radius=0.10，climb 0.0→span 0.1984，climb 1.0→span 0.4769（约 2.4×，旧版 0.1983→0.2561）。Source: VERIFY: PASS climb response (0.1984, 0.4769)。
- F6 ✅可命令 材质独立子组「子组 设置焊锡材质」，内含 GeometryNodeSetMaterial；主图活动子组 6→7；原内联 SetMaterial 移除。Source: VERIFY: PASS dedicated material subgroup。
- F7 ✅可命令 8 个节点组全部 link.is_valid=true，invalid 0；Sample Position 仍由 GeometryNodeInputPosition 驱动。Source: VERIFY: PASS all links valid / climb sample position vector；diag2.py INVALID 0。
- F8 ✅可命令 水密单岛：base/shifted/tilted 均 0 open、0 crowded、1 island、全 smooth；相离拒绝；radius<=0 空；负值钳零。Source: verify_addon.py。
- F9 ✅可命令 version (0,9,0)、schema 7、Solder、Solder Intersection 不变；临时文件全在 D:/dsh-tmp；禁止符号未出现。Source: __init__.py / geometry.py / operator.py / grep。

## Conventions

- C1 ✅可命令 用户可见字符串中文，Python 标识符英文。
- C2 ✅可命令 PR body 以 ## Why 开头并使用官方 dsh badge。
- C3 ✅可命令 PR11 保持 OPEN/unmerged。
- C4 ✅可命令 节点布局由代码确定性生成。

## Ambiguities

- 无命令层面歧义；物理形态真实性只能人工视觉复核（P1 V1）。

## Edges

- E1 ✅可命令 radius<=0 空几何不卡死。
- E2 ✅可命令 相离物体拒绝并报「所选网格没有相交。」。
- E3 ✅可命令 旧缓存因新增子组名触发重建，不 bump schema。
- E4 👁只能看图 边缘铺展/压扁/平滑观感、节点图视觉整洁度、材质子组视觉确认需人工复核。
