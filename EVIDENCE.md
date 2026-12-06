---
name: PR11 revision: orientation-agnostic climb, measured fillet ratios, Chinese commit titles
---

# EVIDENCE (executed)

Goal: 用户复核 PR11 复核版三项——(1) 修复爬锡适应物体各面朝向，(2) 用网上真实数据把爬锡厚薄比例过渡变得更物理真实，(3) 为 4 条本地未推送提交标题补中文描述（专业术语保留）。版本 0.9.1、schema 8、PR11 保持 OPEN/unmerged。

Tags: ✅可命令 = command-confirmable; 👁只能看图 = visual-only; 🤷不知道 = probed before use (all resolved).

## Facts

- F1 ✅可命令 Blender 5.3 探针：ShaderNodeMath 含 SINE/COSINE/SQRT/POWER/ABSOLUTE/LESS_THAN/GREATER_THAN/MINIMUM/MAXIMUM，**无 DOT_PRODUCT**；ShaderNodeVectorMath 含 DOT_PRODUCT/CROSS_PRODUCT/SCALE/NORMALIZE/SUBTRACT；MapRange.interpolation_type 含 SMOOTHSTEP。Source: D:/dsh-tmp/probe_exec.py。
- F2 ✅可命令 旧实现的方向数学有真实缺陷：铺展方向用 normalize(tangent × normalize(n_a+n_b))，其叉乘长度在 ψ=20/40/60/90/140 时为 **0.0**（仅 120/160 为 0.7071），即绝大多数二面角下方向退化。Source: D:/dsh-tmp/diag_cross.py。
- F3 ✅可命令 旧实现的腿长与二面角无关：ψ=40 legA/R=1.118 legB/R=1.712；60→1.118/2.035；90→1.118/2.277；120→1.118/2.165；140→1.118/1.911，legA 恒定、legB 非单调。Source: D:/dsh-tmp/leg_probe.py。
- F4 ✅可命令 官方文档 API 探测：GeometryNodeSampleNearest (domain FACE) + GeometryNodeSampleIndex (data_type FLOAT_VECTOR, domain FACE) 可用；GeometryNodeStoreNamedAttribute / GeometryNodeInputNamedAttribute 可用；GeometryNodePointsToVertices 可用（爬锡子组输出点云，to_mesh() 不直接给出顶点）。Source: D:/dsh-tmp/api_probe.py、count_nodes.py。
- F5 ✅可命令 方向数学已改为与朝向无关：dir_wall = normalize(n_other − (n_other·n_wall)·n_wall)，只依赖两壁法线；旧 CROSS_PRODUCT 已删除。Source: geometry.py build_climb_subgroup；VERIFY: PASS physical edge climb structure。
- F6 ✅可命令 真实焊锡数据（网络检索，AnySearch 配额耗尽后改用 OpenAlex/Crossref/厂商资料）：SAC305 在铜上、250–310 ℃ 氩气、座滴法测得最低接触角 **41.9°**，DOI 10.12739/nwsa.2017.12.4.2a0123；活化助焊剂下 Sn-4.0Cu-0.5Ag 与 95Sn-5Sb 为 35°<θc<55°，60Sn-40Pb 为 20°–35°，96.5Sn3.5Ag 为 60°–75°（OpenAlex「Lead-free solders for electronics applications: Wetting analysis」）；Sn-40Bi-10In 在 Cu/Ni 上为 24°/26°，https://doi.org/10.3390/met14090963；IPC-A-610 用比值判据（趾部焊角 ≥ 引脚厚度、跟部 ≥ 引脚厚度 + 引脚到焊盘间隙、片式 ≥ min(焊球高度, 25% 元件高度)），https://www.smtinsider.com/insights/ipc-a-610-smt-solder-joint-acceptance-criteria。Source: 见上述 DOI/URL。
- F7 ✅可命令 由此得到的圆弧焊角关系（已写入 geometry.py 常量与节点链）：内角 ψ、cos(ψ) = −dot(nA,nB)，半径 R 且与两壁成接触角 θ 相切时，圆心在角平分线上距角 R·sinθ/sin(ψ/2)，于是 leg/R = sinθ·cot(ψ/2)、thick/R = sinθ/sin(ψ/2)，且 thick/leg = sec(ψ/2)。ψ=90° 归一化后 leg/R = sinθ = 0.6678、thick/R = 0.9445，比值恰为 √2。Source: geometry.py 注释与常量；VERIFY: PASS physical edge climb structure (leg/R at 90 deg = 0.6678)。
- F8 ✅可命令 旧写死参数已删除：SPREAD_FACTOR=0.6 / FLATTEN_FACTOR=0.35 不再存在，改为 CONTACT_ANGLE_DEG=41.9、CONTACT_SIN、LEG_RATIO_MIN=0.35、LEG_RATIO_MAX=3.0、THICK_RATIO_MIN=0.05、THICK_RATIO_MAX=2.0。Source: VERIFY: PASS physical edge climb structure 中 hasattr 断言。
- F9 ✅可命令 防反馈回流的缓冲：每点爬锡向量与厚度向量先用 StoreNamedAttribute 写 4 组命名属性（climb_a/lift_a/climb_b/lift_b），8 层 SetPosition 只读属性，避免偏移回流进它自己依赖的法线采样。Source: VERIFY: PASS physical edge climb structure（4 写入 + 16 读取）。
- F10 ✅可命令 朝向适应性实测：本体整体旋转后焊锡环在自身坐标系的包围盒 identity (0.181,1.888,1.903)、rotZ37 (0.181,1.888,1.902)、rotX21 (0.180,1.888,1.904)、rotXYZ (0.181,1.889,1.904)，最大偏差 0.002，四种朝向均 0 边界边、0 非流形边、岛数 1。Source: VERIFY: PASS climb adapts to face orientation。
- F11 ✅可命令 climb 响应：radius=0.10，climb 0.0→span 0.1984、climb 1.0→span 0.4523/0.4918/0.5244（多轮 2.28×–2.64×）。Source: VERIFY: PASS climb response。
- F12 ✅可命令 水密单岛：base/shifted/tilted 均 0 open、0 crowded、1 island、全 smooth（顶点数 19512/20130/19346）。Source: VERIFY: PASS watertight single smooth voxel bead。
- F13 ✅可命令 布局与材质子组未回归：8 frame 从左到右严格递增、frame 重叠 0、节点 AABB 重叠 0、invalid link 0、「子组 设置焊锡材质」独立存在。Source: VERIFY: PASS frame order / no node overlap / all links valid / dedicated material subgroup。
- F14 ✅可命令 geometry.py 中 return 之后的 28 行孤儿体素代码已删除（上次改写残留），文件由 702 行降为函数体连贯的版本，py_compile 通过。Source: D:/dsh-tmp/splice_climb.py 断言 + py_compile。
- F15 ✅可命令 版本与产物：version (0,9,1)、SCHEMA_VERSION=8、tests 断言同步为 8、dist/Blender_AutoSolder-0.9.1.zip 生成且安装后算子可用。Source: __init__.py / geometry.py / tests/verify_addon.py / package_addon.py。
- F16 ✅可命令 提交标题：本地未推送 6 条（e05da11、1188f47、9a9947b、8906a49、7033d2a、b5da657）标题全部改写为中文，专业术语（SDF、体素、schema、SetPosition 等）保留。Source: git log --oneline。
- F17 ✅可命令 远端 head c6082ed 与本地 b5da657 内容一致，唯一差异是 operator.py 的换行符（远端 CRLF、本地 LF，core.autocrlf=true、无 .gitattributes）；忽略换行符后 19 个文件逐一相同。Source: D:/dsh-tmp/cmp_tree.py、D:/dsh-tmp/eol.py。
- F18 ✅可命令 git push 与 git fetch 均不可用（凭证助手指向不存在的 C: 路径；HTTPS 443 经代理不可达），仅 gh api 可用，因此远端提交链须用 REST 的 git/commits 接口重建。Source: git push/fetch 失败输出；gh api 成功。

## Conventions

- C1 ✅可命令 用户可见字符串中文，Python 标识符英文。
- C2 ✅可命令 PR body 以 ## Why 开头并使用官方 dsh badge。
- C3 ✅可命令 PR11 保持 OPEN/unmerged，base 为 fix-per-seam-wedge-fit。
- C4 ✅可命令 节点布局由代码确定性生成；常量集中在 geometry.py 顶部。
- C5 ✅可命令 临时文件只落 D:/dsh-tmp，不落 C:。

## Ambiguities

- 无命令层面歧义。焊锡外观是否"够真实"只能靠视觉复核（P1 V1/V2/V3）。

## Edges

- E1 ✅可命令 radius<=0 返回空几何且不卡死。
- E2 ✅可命令 相离物体拒绝并报「所选网格没有相交。」。
- E3 ✅可命令 schema 8 触发旧缓存重建，不必手动删组。
- E4 ✅可命令 极端楔形：ψ→180°（两壁近共面）时 cot(ψ/2)→0，腿长被 LEG_RATIO_MIN 夹住；ψ→0 时被 LEG_RATIO_MAX=3.0 夹住，分母用 SIN_FLOOR 保底，不产生 NaN/Inf。
- E5 👁只能看图 边缘铺展与爬锡观感、节点图视觉整洁度、材质子组视觉确认需人工复核。
