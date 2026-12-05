## Why

用户复核 PR11 后指出三点：边缘爬锡效果几乎没有，需按真实物理形态考虑体素与物体交界线往外扩展并稍微压扁边缘、边缘形变平滑过渡到焊锡中心；几何节点需按管线从左到右排序、组外框大小合适且节点无重叠；材质需单独设子组。本修订完成三项并加强验证，保持版本 0.9.0 且不合并。

## What changed

- 物理边缘爬锡：爬锡子组把清理后曲线采样为 320 点，输出 5 层截面点（中心 + 4 个对称偏移）。铺展方向 = 归一化(切线 × 归一化(两壁法线之和))，壁面法线分量按 0.35 压扁，铺展系数 0.6；每层权重用 SMOOTHSTEP 从中心 0.15 平滑增至边缘 1.0。体素子组改为直接接收点几何。实测 climb 响应 span 0.1984 → 0.4769（约 2.4×，旧版 0.1983 → 0.2561）。
- 确定性布局：grid 列步 200→320、FRAME_STEP 320→400、入口/出口/开关错行。8 个 frame 从左到右严格排列，实测 frame 重叠 0、节点 AABB 重叠 0、非法连线 0。
- 材质独立子组：新增「子组 设置焊锡材质」（内含 GeometryNodeSetMaterial），主图活动子组 6→7，材质由 group input 接入第 7 个实例，原内联 SetMaterial 移除。
- 验证强化：新增 frame 顺序/无重叠、节点无重叠、材质子组、物理爬锡结构 4 条断言；全部原有断言保留并通过。
- 版本 0.9.0、schema 7、材质名 Solder、对象名 Solder Intersection、六区管线与备用软管组均保持不变。

## Verification

- python scripts/run_regression.py: REGRESSION: ALL PASS
- python -m ruff check .: All checks passed!
- python -m compileall -q addons tests scripts: COMPILE_OK
- Blender 5.3 端到端：VERIFY: ALL PASS（新增 PASS frame order and no frame overlap / no node overlap / dedicated material subgroup / physical edge climb structure；爬锡响应 0.1984 → 0.4769；水密单岛三种场景、相离拒绝、radius=0 空结果）
- 禁止符号 grep：无匹配
- 连线诊断：8 组、非法连线 0

## Notes

- 临时文件按要求放在 D:/dsh-tmp。
- 本 PR 基于当前体素实现，base 为 fix-per-seam-wedge-fit；PR11 不合并。
- EVIDENCE.md 记录实测；P0-EXEC.yml 记录验收结果；P1-TARGETS.yml 记录待人工视觉复核项。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
