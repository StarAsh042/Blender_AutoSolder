# Blender 焊锡插件（最小版）

用 Blender 5.3 的几何节点沿两个物体的交界线生成管状焊锡环。

## 目标

选中两个相交的网格物体，运行一个命令，得到第三个物体。新物体沿两物体交界线生成可渲染的焊锡管。

## 当前状态

0.9.2。焊锡沿两壁按实测接触角爬锡：两壁法线逐面采样后，爬锡方向由另一壁法线投影到本壁得到，因此适应物体各面的朝向，任意旋转后焊锡形状不变。剖面是锚定在两壁上的凹形弯月面，焊锡在壁上以 42.9° 起坡（实测最小接触角 41.9°，容差 ±8°）。可调 半径、截面分段数 与 爬锡强度。输出水密、单连通、平滑着色的焊锡网格。

## 安装

把 `addons/Blender_AutoSolder` 目录复制到 Blender 的 `scripts/addons` 目录，然后在偏好设置的插件列表中启用 Blender_AutoSolder。

## 使用方式

1. 在 Blender 中创建两个相交的网格物体。
2. 同时选中这两个物体。
3. 选中物体后，在 3D 视图右键菜单选择 Solder on Intersection，或在侧栏 N 面板的 Solder 分类中选择同一操作，也可运行 `bpy.ops.object.solder_on_intersection()`。
4. 插件生成带几何节点修改器的焊锡环物体。两个输入物体保持不变。
5. 调用操作后按 F9 可在参数面板调整 Radius、Resolution、Climb 和 Material。生成后也可在修改器中调整这四项。半径使用世界单位，爬锡强度取 0 到 1。

## 运行要求

- Blender 5.3（已用 5.3.0 验证相关几何节点 API）。
- 仅用内置 `bpy` 模块，无第三方 Python 依赖。

## 已确认的选择

- 输入必须是闭合流形网格。
- 端点按曲线自动判断是否封口。
- 焊锡截面按圆弧焊角建模：半径 R 的焊锡在夹角 ψ 的楔形里与两壁成接触角 θ 相切，腿长 / R = sinθ · cot(ψ/2)，厚度 / R = sinθ / sin(ψ/2)，θ 取 SAC305 在铜上实测的 41.9°。夹角越小爬得越远、焊点越厚。
- 半径使用世界单位。
- 命令位于 3D 视图选中物体后的右键菜单，以及侧栏 N 面板的 Solder 分类。

## 打包

运行 `python scripts/package_addon.py`。脚本从插件 `bl_info` 读取版本号，写入 `dist/Blender_AutoSolder-<版本>.zip`，当前为 `dist/Blender_AutoSolder-0.9.2.zip`。包内顶层目录名固定为 `Blender_AutoSolder`，与版本号无关。这样新版本覆盖安装时不会留下并存的旧模块，也不会出现同一操作被重复注册。`dist/` 已被 Git 忽略，不进入版本库。

每次提交后，`.githooks/post-commit` 自动运行同一个打包命令。其他克隆先运行 `git config core.hooksPath .githooks`，启用该钩子。

打包先运行 `python scripts/run_regression.py`：它检查所有 Python 文件语法，再在干净的临时配置中执行端到端测试。任一步失败都不会生成 zip。zip 生成后，`scripts/verify_zip_install.py` 把它装进另一处临时 scripts 目录并断言焊锡操作可用；安装验证失败时打包命令返回非零。

## 验证

```bash
python scripts/run_regression.py
blender --background --python tests/verify_addon.py
```

脚本创建相交的立方体与球体，执行操作，断言结果几何只落在交界线平面上并带有 Solder 材质。脚本还检查新建 Solder 的金属 Principled BSDF、已有 Solder 不被覆盖、半径调整、截面分辨率、不相交拒绝与非法选择拒绝。

爬锡部分同时校验结构与物理：爬锡子组必须恰有 6 层 SetPosition（6 层 × 2 面）、禁止出现切线与法线叉乘、必须用两壁世界法线做 DOT_PRODUCT 定方向、`采样最近` 必须用 FACE 域（默认 POINT 域返回顶点索引，喂给按索引采样的 FACE 域会读到无关面）、4 组命名属性各写入一次并被 6 层读取；腿长比必须随楔形夹角 ψ 单调增大，且 ψ=90° 时腿长比为 0.6678（厚度/腿长恰为 √2）。剖面必须锚定两壁端点、中间层落在弦内侧且关于楔形平分线镜像对称，端到端实测焊锡在壁上以 41.9° ± 8° 起坡（0.9.1 实测 75.9°）。几何上分别以 base、shifted、tilted 以及 identity、rotZ37、rotX21、rotXYZ 四种整体朝向生成焊锡环，断言边界边与非流形边均为 0、岛数为 1、整体旋转后自身坐标系包围盒偏差不超过 3%。

## 已知限制

输入必须是闭合流形网格。当前版本处理两个物体的单条交界线。截面半径在整圈上保持一致，不支持沿交界线变化的截面。不模拟热变形、焊盘几何与表面张力下的流动。

## 参与开发

> **给外部贡献者的重要说明**
>
> `main` 分支受保护，且仅维护者可直接推送。
> **请向 `dev` 分支提交 Pull Request；直接向 `main` 提交的 PR 大概率不会受理。**

推荐流程：

1. Fork 本仓库到你自己账号
2. 从 `dev` 分支切出特性分支（`git checkout -b feature/xxx`）
3. 提交改动并推送到你的 Fork
4. 向本仓库的 **`dev` 分支**开 Pull Request，等待 CI 通过与合并

分支流向：`feature/xxx` → `dev`（日常集成）→ `main`（发布版本）

## 许可

MIT。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)