## Why

用户复核 PR11 时指出：爬锡子组连线在 Blender 节点编辑器中显示红色报错三角，且几何节点排列不齐、对齐不佳、标签显示不完整。本修订修复非法连线并按确定性网格规范全部节点图，保持版本 0.9.0 且不合并。

## What changed

- 根因：子组 控制沿着物体面爬锡 把 group-input 的「几何」(NodeSocketGeometry) 连到两个 SampleNearestSurface 的「Sample Position」(NodeSocketVector)，Blender 判定连线无效。新增「采样点位置（向量）」节点(GeometryNodeInputPosition)，两条 Sample Position 改由 Position 向量驱动；几何仍走 SetPosition.Geometry，爬锡语义不变。
- 全图诊断：修复前仅爬锡子组有 2 条无效连线；修复后 7 个节点组共 77 条连线全部 is_valid=true。
- 布局规范化：新增 GRID_STEP=20 的 grid(col,row) 局部坐标、按中英文字宽计算并向上取整的节点宽度、fit_frame 自动撑框；主图与 7 个子组所有节点等距、对齐、标签单行完整显示。
- 测试强化：verify_addon.py 新增 4 条断言（全组连线有效 / 爬锡采样位置向量来源 / 节点网格吸附 / 标签宽度足够），原有全部断言保留。
- 版本、schema(7)、材质名 Solder、对象名 Solder Intersection、六区管线与备用软管组均保持不变。

## Verification

- python scripts/run_regression.py: REGRESSION: ALL PASS
- python -m ruff check .: All checks passed!
- python -m compileall -q addons tests scripts: COMPILE_OK
- Blender 5.3 端到端：VERIFY: ALL PASS（新增 PASS all links valid / climb sample position vector / node layout grid / full node labels）；爬锡响应 span 0.1983 -> 0.2561；水密单岛、相离拒绝、radius=0 空结果
- 禁止符号 grep：无匹配
- 全组连线诊断：7 组 77 条连线，0 条无效

## Notes

- 临时文件按要求放在 D:/dsh-tmp。
- 本 PR 基于当前体素实现，base 为 fix-per-seam-wedge-fit；PR11 不合并。
- EVIDENCE.md 记录实测与视觉目标；P0-EXEC.yml 记录验收结果；P1-TARGETS.yml 记录待人工视觉复核项。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
