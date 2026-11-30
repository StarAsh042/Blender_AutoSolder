# EVIDENCE for 凹弧贴合与中文化修复

本文件列出实现所依赖的全部 FACT / CONVENTION / AMBIGUITY / EDGE，每条带可验证性标签。
标签含义：✅可命令 = shell 命令可确认；👁只能看图 = 只有视觉确认；🤷不知道 = 必须先探测。

## FACT

- F1 ✅可命令 : geometry.py 的 get_node_group 用 GeometryNodeSampleCurve factor=0.5 在单点算 half_angle 与 profile_flip，同一 profile curve 供整条 seam 使用。来源：read geometry.py:209-240。
- F2 ✅可命令 : 旋转平移场景实测拟合角 27.88 到 52.96 度，弧半径 0.02847 到 0.05077，基线为 40 度与 0.05。来源：Blender 后台 /tmp/repro_geom.py 输出。
- F3 ✅可命令 : 基线场景拟合角 40.00 到 40.12 度，半径 0.05000 到 0.05029。来源：同上。
- F4 ✅可命令 : SCHEMA_VERSION=2，socket 名为 Object A/Object B/Radius/Resolution/Contact Angle/Material。来源：read geometry.py:14,83-89。
- F5 ✅可命令 : socket_identifier(group, name) 按 socket.name 线性查找，改名必升 schema。来源：read geometry.py:21-25。
- F6 ✅可命令 : tests/verify_addon.py 已有接触角拟合断言，角度误差阈值 2 度，半径 1e-3，边界边 0。来源：read verify_addon.py:475-517。
- F7 ✅可命令 : Blender 5.3 可执行文件在 E:/Program Files/Blender Foundation/Blender-5.3.0/blender.exe。来源：fl_bash ls。
- F8 ✅可命令 : operator Python 属性名 radius/resolution/contact_angle/material_name 被 scripts/verify_zip_install.py 断言，不能改。来源：子代理 i18n-scope 报告。
- F9 ✅可命令 : run_regression.py 先 py_compile 再跑 Blender 端到端，要求输出含 VERIFY: ALL PASS。来源：read run_regression.py。
- F10 ✅可命令 : 当前 git 分支 dev，工作树仅一个未跟踪脚本，版本 0.8.0。来源：git status/log。

## CONVENTION

- C1 ✅可命令 : 提交标题用中文，原子化小提交。来源：README.md 参与开发节与历史 log。
- C2 ✅可命令 : 功能分支基于 dev，PR 目标为 dev。来源：README.md。
- C3 ✅可命令 : bl_info version 与 CHANGELOG 顶部版本一致，每个功能提交升一版。来源：read __init__.py 与 CHANGELOG.md。
- C4 ✅可命令 : schema_version 不等则删除旧组重建，用于 socket 改名迁移。来源：read geometry.py:74-79。
- C5 ✅可命令 : 打包前必须跑 run_regression，post-commit 自动打包。来源：README.md。

## AMBIGUITY

- A1 ✅可命令 : socket 是否中文化已决断为中文化并升 schema 3，不建旧名兼容层。来源：批准的计划。
- A2 ✅可命令 : 中文措辞采用子代理建议：半径/截面分段数/接触角/材质/物体 A/物体 B/交界线焊锡/焊锡。来源：i18n-scope 报告。
- A3 ✅可命令 : 变截面拓扑采用 Mesh Grid (K+1)x(R+1) 加 Merge By Distance 成环面。来源：批准的计划。

## EDGE

- E1 ✅可命令 : 楔角接近 0 或 pi 时 H 钳位 5 到 85 度，替代 MIN_WEDGE_SINE 除法。来源：批准的计划。
- E2 ✅可命令 : toward_b 或 T x nA 长度小于 1e-6 时 sign 取 1。来源：批准的计划。
- E3 ✅可命令 : 旧 schema 2 节点组升级时重建，丢失手工编辑。来源：批准的计划。
- E4 ✅可命令 : 两输入闭合流形且单条闭合交线为显式假设。来源：README 已知限制与批准计划。
