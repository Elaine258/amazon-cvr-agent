# Amazon CVR Agent 项目开发规范

## 代码与文档同步

- 每次修改代码后，在提交前核对受影响的产品功能、界面、启动命令、配置参数、目录、测试和版本状态，并在本次交付同步对应的仓库文档。
- 涉及项目简介、功能、架构、运行和验收状态时，同时核对 [英文 README](README.md) 与 [中文 README](README.zh-CN.md)，保持信息一致。行为或界面有明显变化时更新 [CHANGELOG](CHANGELOG.md) 的 Unreleased 部分及受影响的 [界面截图](docs/screenshots/)。
- 执行与变更相称的验证，将实际日期、基线、范围和结果同步到 [VERIFICATION](VERIFICATION.md) 或 [LOCAL_VERIFICATION](LOCAL_VERIFICATION.md)。分别记录本地 fixture、离线重评分、真实模型运行和人工验收。
- 保留已有版本和验证归档。用新的记录说明变化，不覆盖原始 Eval、Trace 或历史事实。截图必须来自实际运行，使用可分发的模拟资产。凭据、原始调试日志和本地运行库保留在忽略路径。
- 以 Git 标签和 GitHub Issues 核实版本及缺陷状态。缺陷修复提交及 Pull Request 引用对应 Issue，人工验收前保持 Open。创建标签、Release 或变更 Issue 状态遵循当次授权。
