## Why

PR11 按用户批准的方案把 PR10 的体素管实现重排为六功能区管线，版本定为 0.9.0。它不合并，只作为独立 PR 交付。目标：去掉接触角逻辑；把节点图整理成「获取物体交界线→清理并改为平滑曲线→转换为体素（默认为平滑光影）→控制沿着物体面爬锡→控制焊锡剪影变化（后续开发）→控制焊锡表面形态（后续开发）」；侧栏和修改器只暴露关键参数。

## What changed

- 删除接触角 socket、算子属性、逐点法线/楔角/ACOS 轴偏移链以及相关测试与旧原型脚本，节点组 schema 从 5 升到 6。
- 节点图按六个中文功能区重组，使用 Set Shade Smooth 输出平滑光影；剪影与表面形态两个功能区保留为后续开发的直通占位。
- 删除两个源物体的 SDF DIFFERENCE 内部裁切；焊锡直接由交界线扫掠圆管并体素化，不在源物体内部做裁剪。
- 修改器只显示半径、截面分段数、材质；物体 A/B 在修改器面板隐藏但供算子赋值。侧栏保持单一操作入口，不暴露中间量。
- 保留半径/分段数非负钳制和半径非正的几何节点旁路，避免退化为 1e-4 体素卡死。
- 回归测试改为验证六功能区、无接触角/无内部裁切、平滑光影、水密单岛、贴两壁、相离拒绝、零半径空结果、半径加宽。
- 插件版本从 0.9.2 改回 0.9.0。

## Verification

- python scripts/run_regression.py: REGRESSION: ALL PASS in 8.79s (final; 11.90s earlier run)
- python -m ruff check .: All checks passed!
- python -m compileall -q addons tests scripts: COMPILE_OK
- grep 接触角/contact_angle/SOCKET_CONTACT_ANGLE/SDFGridBoolean/DIFFERENCE on addons and tests: no matches
- Blender 5.3 end-to-end: six Chinese frames, socket schema 6, 0 open edges, 0 crowded edges, 1 island, all polygons smooth, disjoint rejection, radius=0 empty.

## Notes

- 临时文件按要求放在 D:/dsh-tmp。
- 本 PR 基于当前体素实现（PR10 头 1188f47），base 为 fix-per-seam-wedge-fit。
- PR11 不合并。
- EVIDENCE.md 记录实测与视觉目标；P0-EXEC.yml 记录 10 项验收；P1-TARGETS.yml 记录待人工视觉复核项。

<!-- dsh-badge:start -->
<p align="center"><a href="https://github.com/deepseek-ai/DeepSeek-Harness"><img src="https://raw.githubusercontent.com/deepseek-ai/DeepSeek-Harness/main/assets/dsh-badge.svg" alt="Powered by DeepSeek Harness" /></a></p>
<!-- dsh-badge:end -->
