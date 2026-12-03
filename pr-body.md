## Why

用户报三个问题。第一，Contact Angle 及后续参数要用中文。第二，Sphere+Cube 一边贴合、一边巨缝。第三，移动物体后夹角变化，贴合变差，某些角度下焊锡突变成一根线或一个巨球。

本 PR 解决第一条。第二条和第三条的根因已在运行时确认，但未修，见下方「未做」。

## 做了什么

节点组接口与全部界面文案中文化。schema 由 2 升到 3。

- 输入 socket：`物体 A`、`物体 B`、`半径`、`截面分段数`、`接触角`、`材质`。
- 输出 socket 由 `Geometry` 改为 `几何`。
- 每个输入 socket 补中文 `description`。
- 六个节点 frame 标签改为 `输入`、`世界坐标几何`、`交界线`、`焊锡截面`、`焊锡环`、`输出`。
- F9 面板：`bl_label` 为 `交界线焊锡`，`bl_description` 与 `接触角` 描述为中文。
- 材质枚举首项由 `Default (Solder)` 改为 `默认（焊锡）`，描述改为 `使用默认焊锡材质。`。
- 修改器名由 `Solder Ring` 改为 `焊锡环`。
- 报错文案：`请选择恰好两个网格物体。`、`{obj} 不是闭合流形网格。`、`所选网格没有相交。`。
- 回归脚本改用 UTF-8 解码，此前中文输出会让 harness 抛 `UnicodeDecodeError`。

## 故意没改

材质名 `Solder` 保持英文。它是 `bpy.data.materials.get("Solder")` 的查找键，老场景已有该材质。改名会让旧文件静默新建一个重复材质，属性丢失。

## 未做

凹弧贴合度没修。根因是 `geometry.py` 用 `SampleCurve factor=0.5` 在整条交界线上取单点楔角，再用全局 `profile_flip` 铺同一个截面。实测倾斜场景拟合角跨 **24.08° 到 53.03°**、弧半径 0.02945 到 0.05071，所以会出现一侧贴合、一侧巨缝，以及焊锡突变成线或巨球。

本 PR 只做中文化，不动几何。修复方案需另开 PR。

## 验证

`python scripts/run_regression.py` 全过，5.02s。

```
REGRESSION: syntax OK (9 files)
VERIFY: PASS node group sockets and descriptions are localized
VERIFY: PASS operator labels, descriptions and enum text are localized
VERIFY: PASS closed concave profile stays watertight at contact angles (10.0, 20.0, 40.0) faces [360, 360, 360]
VERIFY: PASS fitted contact angle error under 2 degrees (0.06, 0.07, 0.119) arc radius error (5.5e-05, 8.4e-05, 0.00029)
VERIFY: ALL PASS
REGRESSION: ALL PASS in 5.02s
```

`ruff check .` 全过。`python scripts/package_addon.py` 产出 `Blender_AutoSolder-0.9.0.zip`，5 个文件，6.97s。

新增两条回归守卫，锁住 socket 名与描述全中文、frame 标签全中文、operator 文案与枚举首项。

远端 CI 在 `c519893` 上四绿：`python` 9s、`blender` 38s、`security` 5s、`ci` 3s。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
