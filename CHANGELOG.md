# 变更记录

版本号与插件 `bl_info` 中的 `version` 一致。

## 0.7.0

- 在 F9 参数面板修改数值后，已有的焊锡环修改器跟随更新，不再新建第二个环。
- 焊锡环物体记录两个源物体名，再次运行操作时按名字找到已有环并复用。

## 0.6.0

- Radius 与 Resolution 的下限改为 0，不再接受负数。
- 节点组输入 socket 同步设置最小值，修改器面板不再允许输入负值。

## 0.5.0

- 加入 `scripts/package_addon.py`，按 `bl_info` 版本打包到 `dist/Blender_AutoSolder-<版本>.zip`，包内顶层目录固定为 `Blender_AutoSolder`。
- 加入 `scripts/run_regression.py`，一次运行语法检查与 Blender 端到端验证。
- 加入 `scripts/verify_zip_install.py`，打包后把 zip 装进临时目录并断言焊锡操作可用。
- 加入 `.githooks/post-commit`，每次提交后自动重新打包。

## 0.4.0

- 侧栏 N 面板新增 Solder 分类，提供与右键菜单相同的入口。

## 0.3.0

- 两个物体不相交时操作返回 CANCELLED，不生成空环。
- 新增 Resolution 属性，控制焊锡截面的圆周分段数，写入几何节点修改器输入。

## 0.2.0

- 新增 Radius 与 Material 属性，调用操作时弹出参数对话框。
- 新增 Solder 材质生成，使用 Principled BSDF，金属度 1，粗糙度 0.25。已存在的同名材质不被覆盖。

## 0.1.0

- 首个版本。选中两个相交的闭合流形网格，沿交界线生成管状焊锡环。
- 使用几何节点，布尔求交取出交线，转成曲线后用圆形截面扫掠成管。
- 操作位于 3D 视图右键菜单。
- 插件模块内部按 geometry、menu、operator 拆分。
- 插件包顶层模块名固定为 `Blender_AutoSolder`，同一会话内卸载后重新安装新版本无需重启 Blender。
