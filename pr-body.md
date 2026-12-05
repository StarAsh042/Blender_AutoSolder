## Why

用户复核 PR11 后指出五项未完成：子组未真正建立、节点缺用途标签、体素不应走软管、侧栏参数应直接显示、爬锡与预留子组未做。本修订逐项补齐，保持版本 0.9.0 且不合并。

## What changed

- 六个功能区改为真实嵌套 GeometryNodeGroup 子组，主图以六个子组节点串联；每个节点补中文用途标签。
- 体素路径改为 CurveToPoints -> PointsToSDFGrid -> GridToMesh -> SetShadeSmooth，不再走 CurveToMesh；软管逻辑保留为独立备用子组，未接入输出。
- 侧栏用 Scene 属性直接显示半径、截面分段数、爬锡强度、材质；删除算子 invoke 弹窗。
- 爬锡子组用两壁最近表面法线合成方向，按半径与爬锡强度偏移交界线采样点；不切割物体内部。
- 剪影与表面形态两个后续功能区改为真实预留子组，带标注并透传几何。
- 节点组 schema 升至 7，新增爬锡强度 socket；保留半径非正旁通与半径/分段数钳制。
- 回归测试覆盖真实子组、节点标签、曲线直出体素、备用软管、侧栏直显、爬锡响应、预留子组以及原有几何行为。

## Verification

- python scripts/run_regression.py: REGRESSION: ALL PASS in 6.55s
- python -m ruff check .: All checks passed!
- python -m compileall -q addons tests scripts: COMPILE_OK
- 禁止符号 grep：无匹配
- Blender 5.3 端到端：六个真实子组、节点全标签、曲线直出体素、软管备用、侧栏直显、爬锡响应（span 0.1984 -> 0.2560）、预留子组、水密单岛、0 非流形边、相离拒绝、radius=0 空结果

## Notes

- 临时文件按要求放在 D:/dsh-tmp。
- 本 PR 基于当前体素实现（PR10 头 1188f47），base 为 fix-per-seam-wedge-fit。
- PR11 不合并。
- EVIDENCE.md 记录实测与视觉目标；P0-EXEC.yml 记录 12 项验收结果；P1-TARGETS.yml 记录待人工视觉复核项。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
