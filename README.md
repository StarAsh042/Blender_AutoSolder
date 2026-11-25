# Blender 焊锡插件（最小版）

用 Blender 5.3 的几何节点沿两个物体的交界线生成管状焊锡环。

## 目标

选中两个相交的网格物体，运行一个命令，得到第三个物体。新物体沿两物体交界线生成可渲染的焊锡管。

## 当前状态


## 安装

把 `addons/Blender_AutoSolder` 目录复制到 Blender 的 `scripts/addons` 目录，然后在偏好设置的插件列表中启用 Blender_AutoSolder。

## 使用方式

1. 在 Blender 中创建两个相交的网格物体。
2. 同时选中这两个物体。
3. 从 Object 菜单选择 Solder on Intersection，或运行 `bpy.ops.object.solder_on_intersection()`。
4. 插件生成带几何节点修改器的焊锡环物体。两个输入物体保持不变。
5. 在修改器中调整 Radius 和 Material。半径使用世界单位。

## 运行要求

- Blender 5.3（已用 5.3.0 验证相关几何节点 API）。
- 仅用内置 `bpy` 模块，无第三方 Python 依赖。

## 已确认的选择

- 输入必须是闭合流形网格。
- 端点按曲线自动判断是否封口。
- 半径使用世界单位。
- 命令位于 Object 菜单。

## 打包

运行 `python scripts/package_addon.py`。脚本从插件 `bl_info` 读取版本号，写入 `dist/Blender_AutoSolder-<版本>.zip`，当前为 `dist/Blender_AutoSolder-0.1.0.zip`。包内顶层目录名必须是合法的 Python 模块名，因此用下划线替代点号和连字符，当前为 `Blender_AutoSolder_0_1_0`。这样 Blender 的插件安装器才能直接启用插件。`dist/` 已被 Git 忽略，不进入版本库。

## 验证

```bash
blender --background --python tests/verify_addon.py
```

脚本创建相交的立方体与球体，执行操作，断言结果几何只落在交界线平面上并带有 Solder 材质，同时检查非法选择被拒绝。

## 已知限制

输入必须是闭合流形网格。当前版本处理两个物体的单条交界线，不模拟润湿角、热变形或焊盘几何。

## 许可

MIT。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
