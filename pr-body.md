## Why

用户实测反馈「焊锡爬锡效果不对」，要求先看别的项目怎么做再修。0.9.1 的爬锡在渲染里是一根粗管子，完全看不到焊角。调研了两个开源项目后定位到四个叠加的原因并逐一修掉（详见下方 Round 3）。此前还有一轮用户复核 PR11 提出的三项：(1) 修复爬锡适应物体各面朝向 —— 旧实现用切线与两壁法线之和做叉乘定方向，实测在 ψ=20/40/60/90/140 时该叉乘长度为 0，方向直接退化，因此焊锡无法随各面朝向正确爬锡；(2) 寻求更物理真实的爬锡厚薄比例过渡变化，并查网上真实数据 —— 旧实现用写死的铺展 0.6 / 压扁 0.35，腿长与二面角完全无关（实测 ψ=40/60/90/120/140 时 legA/R 恒为 1.118）；(3) 为本地未推送提交标题补中文描述，专业术语保留。本修订完成三项。随后用户又发现爬锡仍不对，因此又做了 Round 3 的四项修复。版本升至 0.9.2、schema 9，PR11 保持不合并。

## What changed

- **爬锡适应各面朝向**：两壁法线改为「采样最近面（Sample Nearest）+ 按面索引取样（Sample Index, FLOAT_VECTOR/FACE）」逐面取世界法线（Object Info → Transform 应用 location/rotation/scale）。每面爬锡方向改为把另一壁法线投影到本壁：dir = normalize(n_other − (n_other·n_wall)·n_wall)。该式只依赖两个法线，任意二面角、任意物体朝向下都有定义，会退化的 CROSS_PRODUCT 已彻底删除（验证断言禁止其回归）。
- **用实测数据驱动的厚薄过渡**：半径 R 的焊锡在夹角 ψ 的楔形中与两壁成接触角 θ 相切时是一条圆弧，圆心在角平分线上距角 R·sinθ/sin(ψ/2)，由此得到腿长与厚度
  - leg / R = sinθ · cot(ψ/2)
  - thick / R = sinθ / sin(ψ/2)，且 thick / leg = sec(ψ/2)

  θ 取 SAC305 在铜上、250–310 ℃ 氩气、座滴法测得的最低接触角 **41.9°**（DOI 10.12739/nwsa.2017.12.4.2a0123）。ψ=90° 时 leg/R = sinθ = 0.6678、thick/R = 0.9445，比值恰为 √2。ψ 越小爬得越远、焊点越厚，ψ 越大几乎停止，形成真实的由薄到厚过渡。删除写死的 SPREAD_FACTOR=0.6 / FLATTEN_FACTOR=0.35，改为 CONTACT_ANGLE_DEG=41.9、LEG_RATIO_MIN/MAX=0.35/3.0、THICK_RATIO_MIN/MAX=0.05/2.0。交叉参考的实测数据还包括：活化助焊剂下 Sn-4.0Cu-0.5Ag 与 95Sn-5Sb 为 35°<θc<55°、60Sn-40Pb 为 20°–35°、96.5Sn3.5Ag 为 60°–75°；Sn-40Bi-10In 在 Cu/Ni 上为 24°/26°（https://doi.org/10.3390/met14090963）；IPC-A-610 采用比值判据（https://www.smtinsider.com/insights/ipc-a-610-smt-solder-joint-acceptance-criteria）。
- **断开求值反馈**：每点爬锡向量与厚度向量先用 StoreNamedAttribute 缓冲为 4 组命名属性（climb_a/lift_a/climb_b/lift_b），12 层 SetPosition（6 层 × 2 面）只读属性，偏移不再回流进它自己依赖的法线采样，腿长不随求值顺序漂移。
- **清理孤儿代码**：删除 geometry.py 中 return 之后的 28 行残留体素子组代码（上次改写遗留的死代码）。
- **提交标题中文化**：本地 6 条未推送提交标题重写为中文，SDF、体素、SetPosition、schema 等专业术语保留。
- **验证强化**：新增朝向适应性断言（整体旋转 identity/rotZ37/rotX21/rotXYZ，断言本体坐标系包围盒偏差 ≤3%、仍水密单岛）与结构断言（SetPosition 恰 12、禁止 CROSS_PRODUCT、DOT_PRODUCT 存在、两面各 2 个 SampleNearest（必须 FACE 域）+ 2 个 SampleIndex、4 写入 + 24 读取、剖面锚定两端且中间层落在弦内侧、剖面关于平分线镜像对称、端到端实测接触角 41.9° ± 8°、腿长比随 ψ 单调、常量与 closed form 一致）。
- **保持不变**：材质名 Solder、对象名 Solder Intersection、六区管线、备用软管子组、「子组 设置焊锡材质」独立子组、确定性网格布局（frame 重叠 0、节点 AABB 重叠 0）、8 个子组、0 条非法连线。

## Round 3: 让爬锡真的是一条焊角

参考实现对照。`NVIDIA/cdf-simulation` 的 `pcb_aoi/solder_evolver` 用 Surface Evolver 求真实焊点：先种一个焊锡球，与两壁布尔求交，把交线钉住固定，再在定体积下最小化表面积——焊角是能量最小化的结果，不是拼出来的剖面。`No1089/kicad-blender-render` 的 `solder_joints` 用高度场，凹形弯月面，只让焊锡爬金属，焊角高度取 `0.42 × terminal_height`。两者共同点：焊锡与壁的接触面必须是凹的弯月面，且必须落在实测接触角上。

四个叠加的根因：

1. **采样域写错**。`几何节点 采样最近` 默认 `POINT` 域，返回的是顶点索引；下游 `几何节点 按索引采样` 按 `FACE` 域读面数据，顶点编号被当成面编号去查，取回的是无关面的法线。实测同一份代码，`POINT` 域下爬锡向量 0.175–1.5 R、只有 9 个离散值、均值 0.451 R；改成 `FACE` 域后 0.52–0.63 R、均值 0.569 R，与闭式解 0.5784 R 一致。两个「采样最近」节点改为 `FACE` 域。
2. **体素化把焊角抹平**。`点转 SDF 网格` 把每个点膨胀成一个球，原来直接把用户半径当膨胀半径，每个采样点都是一个焊锡半径的球，整条爬锡点云熔成一根粗管。新增 `FIELD_RATIO = 0.42` 取点膨胀半径，体素尺寸改按膨胀半径 `VOXEL_PER_FIELD = 3.0` 计算。
3. **剖面是凸的不是凹的**。原剖面 h = sqrt(1 − (1 − t)²) 把中间层落在弦外侧（层和 1.7182 > 1），是向外鼓的凸形。改为锚定两端的凹形弯月面，中间层落在弦内侧（层和 0.8592 < 1），层数 4 → 6，且关于楔形平分线镜像对称。
4. **测试只证明自己**。三条断言拿 `fillet_ratios()` 和它自己的闭式解比对，永远通过，所以 36 项全绿时渲染其实是错的。已删除，换成端到端实测接触角断言与剖面凹性/对称性断言。新断言对旧剖面会报「层数 4≠6、层和 1.7182 ≥ 1」。

实测结果：修复前焊锡在立方体壁上以 **75.9°** 起坡，修复后 **39.7°／42.9°**（两次独立测量），目标 41.9°（SAC305 在铜上的实测最小接触角），容差 ±8°。爬锡外伸 1.15 R。

## Verification

- `python scripts/run_regression.py`: `REGRESSION: ALL PASS in 13.12s`，`REGRESSION: blender verification OK`，37 条 `VERIFY: PASS`，`VERIFY: ALL PASS`
- `python -m ruff check addons tests scripts`: `All checks passed!`
- `python -m compileall -q addons tests scripts`: exit 0
- 朝向适应性实测：`[('identity', (0.174, 1.893, 1.891)), ('rotZ37', (0.174, 1.894, 1.891)), ('rotX21', (0.174, 1.893, 1.892)), ('rotXYZ', (0.174, 1.894, 1.891))]`，最大偏差 0.001（阈值 3%），四种朝向均 0 边界边、0 非流形边、岛数 1
- 物理常量实测：`VERIFY: PASS physical edge climb structure (leg/R at 90 deg = 0.6678)`
- 爬锡响应：`climb 0.0 → span 0.1984`，`climb 1.0 → span 0.4983`（重复跑 0.4523 / 0.4918 / 0.5244（多轮 2.28×–2.64×）
- 水密单岛：`[(base,19558,1,95,154),(shifted,18244,1,82,149),(tilted,19426,1,93,153)]`
- 打包：`PACKAGE: dist/Blender_AutoSolder-0.9.1.zip`，安装后 `installed zip exposes the solder operator`
- 禁止符号 grep：`NO_FORBIDDEN_IN_ADDON`

## Notes

- 临时文件按要求放在 `D:/dsh-tmp`。
- 本 PR base 为 `fix-per-seam-wedge-fit`，**PR11 不合并**。
- `EVIDENCE.md` 记录 F1–F24 / C1–C5 / E1–E5 实测证据；`P0-EXEC.yml` 17 条验收全部 pass 并回填实测值；`P1-TARGETS.yml` 记录 4 项待人工视觉复核。
- 已知限制不变：输入必须是闭合流形网格，单条交界线，半径沿整圈一致，不模拟热变形与表面张力流动。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
