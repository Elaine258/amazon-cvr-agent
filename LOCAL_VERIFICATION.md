# 本地验证与人工验收

## 当前 main 离线验收

2026-12-12（北京时间），对应产品代码 [`76f9ea6`](https://github.com/Elaine258/amazon-cvr-agent/commit/76f9ea6cdb5822a3b0d326ceee24ddb848b2809a)。README 截图使用隔离 SQLite 数据库、种子 42、第 12 个模拟日及 `fixture` 策略。截图采用全新克隆可复现的商品占位图。本轮外部模型调用为 0。 [经营监控截图](docs/screenshots/monitoring.png) · [Agent 诊断截图](docs/screenshots/diagnosis.png) · [自动化与 Eval 结果](VERIFICATION.md#当前-main-离线回归)

从项目根目录运行以下 PowerShell 命令，打开 `http://127.0.0.1:18082`。若要复现第 12 个模拟日，使用新的数据库文件名。结束时在同一终端按 Ctrl+C。

```powershell
$env:DIAGNOSIS_MODE = 'fixture'
$env:VISION_ENABLED = 'false'
$env:LLM_DEBUG = 'false'
python -B -X utf8 -m app.server --port 18082 --db data/ui-review.sqlite3 --seed 42 --initial-cycle 12
```

用该启动命令和全新隔离库实际验证了第 12 日、100 个 ASIN 和 12 条逐日图表明细，回环 HTTP 返回 200。验证实例及临时库已清理。

### 当前界面人工验收

- [ ] **经营监控**。看「商品池 CVR 趋势」的计算公式与按日口径。检查月/日横轴、0.5 个百分点纵轴、最新 CVR 标签及逐日悬浮明细。推进周期后确认日期窗口与明细同步。
- [ ] **本地参考图**。在 `data/product-images/reference/` 提供有权使用的 `<ASIN>.jpg` 后刷新，检查占位或缩略图及大图。视觉诊断使用另外的周期图对。
- [ ] **执行轨迹**。在 Agent 诊断中心核查运行中默认展开、结束后默认收起、事件数、耗时、状态及展开后的事件数据。
- [ ] **桌面分栏**。在 Agent 诊断和决策辅助页滚动长详情，确认左侧列表避开顶栏，标题固定且列表末尾可选择。缩窄至单列时确认页面正常滚动。

## 最终收尾人工验收

2026-12-10（北京时间），最终模型回归候选版本 `efe2c26` 的双模型工作台测试在隔离端口 `18081`、隔离库 `data/final-local-verification.sqlite3` 上执行。通过 Windows 批处理启动并观察到 Chrome 自动打开。浏览器核查了两个上传控件、并排主图、主模型综合判断及七轮 Debug 的实际顺序，展开第 4 轮可见视觉 Prompt、原始输出、解析、校验和执行决定。读取与 JSON 下载逐项匹配，图片预览与输入哈希一致。跨站调试请求返回 `403`。关闭两开关后重启，100 个 ASIN、已有诊断和扫描仍可用，两个入口返回 `404`。验收实例已通过批处理停止。 [本地产品实测摘要](docs/eval/qwen4-max/final/local-product-verification.json)

### 操作清单

- [ ] **独立启动。** 在项目目录用已配置的 `.env`，开启 `VISION_ENABLED` 和 `LLM_DEBUG`，确认两项视觉 USD 费率。普通使用双击 `start.bat`。如果保留正在运行的工作台，使用下方隔离命令。确认终端显示 `qwen4-max`、`qwen3.8-flash` 和 Debug 开启，浏览器进入真实模型模式。
- [ ] **有明显问题。** 在 **系统管理 → 独立图片对比** 用 `app/static/vision/mug-before.png` 和 `mug-obscured.png`。核对当前裁切和主体不完整描述，优化建议应聚焦完整构图。
- [ ] **无明显问题。** 使用 `container-white.png` 和 `container-blue.png`。核对背景变化、主体仍清晰完整及“无需调整”。只选择一张图时，界面应要求补全。
- [ ] **无法判断。** 历史图用 `container-white.png`，当前图可用本机验收目录中的 `data/debug/final-visual-joint/uncertain-current-placeholder.png`。画面只有加载占位标记，应明确无法判断、暂不提供优化建议。
- [ ] **联合诊断与预算。** 在第 12 期打开 `SIM0000002` 的商品详情和手动诊断。若主模型选择视觉，确认图对来源、第 11/12 期、三个视觉字段和人工复核判断。若工具额度优先用在经营调查，确认 Trace 有预算跳过原因和已完成维度。查看本次已捕获的双模型阳性路径，可用下面的隔离库打开 `/#agent/1`。
- [ ] **证据和行动。** 在 **决策辅助** 核对行动引用、顺序、模型与规则标识及人工复核。口碑等运行时失败仍应保留为缺口。视觉描述只用于复核主图，经营归因仍需可比经营证据。
- [ ] **Debug 与导出。** 展开主模型和视觉模型各一轮，核对完整文字提示、主图来源、原始输出、解析、校验、执行和计量。点击 **导出 JSON**，检查最终报告及逐轮数据。导出中的图像为来源和预览引用。
- [ ] **关闭与恢复。** 运行 `stop.bat`。将 `VISION_ENABLED`、`LLM_DEBUG` 设为 false 后重启，确认诊断历史和商品池仍可用，视觉工具和完整调试入口关闭。

以下命令在 PowerShell 中使用最终验收库及原有服务端点。已有验收库保留过往记录，若要手动创建新记录可另指定库名。新克隆仓库需先自行创建隔离库。该流程使用真实模型并产生服务商用量。

```powershell
# 从仓库根目录运行
$env:CVR_LOCAL_PORT = '18081'
$env:CVR_LOCAL_DB = 'data/final-local-verification.sqlite3'
$env:VISION_ENABLED = 'true'
$env:VISION_INPUT_USD_PER_MILLION = '0.12'
$env:VISION_OUTPUT_USD_PER_MILLION = '0.39'
$env:LLM_DEBUG = 'true'
.\start.bat
# 验收完毕，在同一个 PowerShell 窗口执行
.\stop.bat
```

真实工作台运行的完整交互记录保存在 `data/debug/2686d30f7364b2970220f0a0/1.json`，独立对比的记录同目录可查。三组开关配对的完整本机记录保存在 `data/debug/final-visual-joint/`。远端归档保留脱敏的结果、用量与过程统计。若视觉调查因共享预算跳过，需按 [Issue #10](https://github.com/Elaine258/amazon-cvr-agent/issues/10) 区分未调用与模型判断。 [最终质量与成本对照](VERIFICATION.md#最终版本回归)

## 双模型初验记录

2026-12-10，北京时间。验收基线为 `303a6f75c7140436ee39a65f833215167001dd03`。测试使用模拟经营数据、原创主图和真实百炼北京地域 API。隔离实例使用 `18080` 和 `data/dual-model-verification.sqlite3`，保留已有 `.env`、数据库和原有服务。

## 本地启动和操作

正常启动使用 `start.bat`，默认端口为 `8080`。配置正确时会显示两个模型及 Debug 状态并打开本地浏览器。使用 `stop.bat` 关闭本项目启动的相应实例。Windows 批处理使用真实模型，要求已有 UTF-8 `.env` 并填写主模型名称、凭据、端点和两项美元费率。需使用 Python 3.12 或更高版本，且其 SQLite 版本至少为 3.35 并带 JSON 支持。运行时无需安装第三方 Python 模块。

在已有 `.env` 中配置所需开关。下面的视觉费率是本次验证用的 USD 估算值，其他地域请按实际费率填写。真实 `.env` 可留空 `VISION_API_KEY`、`VISION_BASE_URL` 以复用主模型端点和凭据。独立端点要求显式提供相应 Key。

```dotenv
VISION_ENABLED=true
VISION_MODEL=qwen3.8-flash
VISION_TIMEOUT=8
VISION_MAX_OUTPUT_TOKENS=320
VISION_INPUT_USD_PER_MILLION=0.12
VISION_OUTPUT_USD_PER_MILLION=0.39
LLM_DEBUG=true
```

- **独立对比**。在 **系统管理 → 独立图片对比** 上传同一商品的历史与当前主图，运行一次视觉请求查看三项观察。支持 PNG/JPEG，每张最大 2 MiB。缺一张图时停止。上传入口由用户提供同商品图对，独立入口没有 ASIN 身份信息可核对。
- **联合诊断**。在商品详情查看模拟图对及周期。主模型先调查商品内容，系统核对主图与 ASIN、角色、周期，然后由主模型选择是否对比。一次对比计入一次工具调用和一次模型调用，诊断总上限保持 5 次工具、7 次模型、30 秒、USD 0.10。视觉观察与经营证据分开保存，主模型可给出人工复核判断。
- **调试**。在 **Agent 诊断中心 → 诊断记录 → LLM 调试** 展开各轮。可复制文本和导出 JSON，查看模型、用途、完整文字提示、预览及来源、原始输出、解析和校验、拒绝或重试、系统执行结果、计量与最终诊断。独立对比结果内亦提供调试入口。两开关关闭后重启即可停止相应功能。

## 双模型初验实测

### 独立图片比较

| 场景 | 人工预期与实际输出 | 请求 / Token | 估算 USD / 请求耗时 |
| --- | --- | ---: | ---: |
| 主体被裁切 | 正确识别杯盖与手柄被裁切、主体不完整，建议调整构图展示全貌 | 1 / 719 | 0.00011868 / 2.438 秒 |
| 背景变化，主体清晰 | 识别浅白背景变蓝，主体清晰完整，未提出调整建议 | 1 / 655 | 0.00009372 / 1.594 秒 |
| 图片一致 | 判断无明显变化、无视觉问题、无需调整 | 1 / 639 | 0.00008748 / 1.266 秒 |
| 当前图缺失 | 标记 `unavailable / missing`，未调用模型 | 0 / 0 | 0 / — |

三个实际视觉请求均返回 `qwen3.8-flash`，`finish_reason=stop`，三字段 JSON 全部通过本地校验。请求采用 OpenAI 兼容 Chat Completions，包含两项 `image_url`、`response_format=json_object`、`enable_thinking=false`、`max_completion_tokens=320`。北京计费以 0.8 / 2.7 CNY 每百万 Token、假定汇率 7 CNY/USD 向上取整为 0.12 / 0.39 USD 进行本地记账，值用于预算估算。 [视觉模型能力与地域价格](https://help.aliyun.com/zh/model-studio/qwen3-8-flash) · [Chat Completions 参数](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions)

### 联合诊断

| 记录 | 场景 | 实际结果 | 主 / 视觉请求 | 诊断耗时 |
| --- | --- | --- | ---: | ---: |
| 1 | `SIM0000002` 主体裁切 | 第 6 轮调用视觉，第 7 轮主模型给出人工复核主图判断。保留四维经营观测，竞品维度因工具预算未覆盖，报告状态 `limited`，视觉结果 `completed`。 | 6 / 1 | 17.625 秒 |
| 2 | `SIM0000005` 只换背景 | 五维经营调查完成，无主图异常归因。主模型未在工具预算用尽前提出视觉请求，视觉标记 `unavailable / budget`。背景是否清晰的真实视觉输出见独立对比。 | 6 / 0 | 14.437 秒 |
| 3 | `SIM0000007` 缺当前主图 | 视觉标记 `unavailable / missing`，主模型继续调查并保留库存等五维证据，报告 `completed`。 | 6 / 0 | 15.031 秒 |
| 4 | `SIM0000002` 隔离预算测试 | 此例专用上限收紧为 4 次模型和 2 次工具。视觉标记 `unavailable / budget`，保留价格和内容证据，报告 `limited`。 | 3 / 0 | 6.750 秒 |

四份诊断的 `causal_status` 均为 `not_established`。视觉调用没有替代支持性经营证据。供应商故障保留经营证据及继续规划的分支通过离线 HTTP 503 测试，本轮真实回退场景使用预算限制。

| 范围 | 模型 | 次数 | 输入 / 输出 / 总 Token | 估算费用 USD | 模型请求耗时合计 |
| --- | --- | ---: | ---: | ---: | ---: |
| 联合诊断 | `qwen4-max` | 21 | 43,968 / 2,270 / 46,238 | 0.075696773 | 50.936 秒 |
| 联合诊断 | `qwen3.8-flash` | 1 | 599 / 101 / 700 | 0.000111270 | 2.109 秒 |
| 独立对比 | `qwen3.8-flash` | 3 | 1,797 / 216 / 2,013 | 0.000299880 | 5.298 秒 |
| 合计 | 两个模型 | **25** | **46,364 / 2,587 / 48,951** | **0.076107923** | **58.343 秒** |

### 启停、调试和回归

- 读取 Windows 批处理的启动状态并在 Chrome 确认其自动打开 `18080`。在实际浏览器打开记录 1，看到了历史、当前主图、人工复核判断、两个模型的七轮顺序、视觉轮文本提示、原始输出、解析、校验、执行决策、复制控件和导出入口。八份隔离记录均比较了 JSON 读取与下载内容，两张上传预览按字节哈希核验。
- 停止隔离实例后，以 `VISION_ENABLED=false`、`LLM_DEBUG=false` 重启。验证 100 ASIN 扫描、原有诊断历史可用，调试和独立图片对比接口均返回 `404`。隔离实例最后已停止。
- **88/88 自动化测试通过**，覆盖已验收的 74 项、前次本地调试新增的 3 项及本轮新增的 11 项。前端语法检查通过。原 19 例 fixture 回归 **19/19**，外部模型请求为零。历史真实 18/19 基线、原案例和评分标准保留。

## 双模型初验的本地证据

- 双模型原始文本输入、原始响应、解析、Trace、最终报告在 `data/debug/7df5c5ac275f0f6d267f5e2d/1.json` 到 `4.json`。同目录 `vision-*.json` 是四次独立入口记录。汇总见 `data/debug/dual-model-verification-summary.json`。
- 启用视觉和调试后以同一个隔离库启动，可打开 `/#agent/1` 至 `/#agent/4`。可用进程变量 `CVR_LOCAL_DB=data/dual-model-verification.sqlite3`、`CVR_LOCAL_PORT=18080` 启动。关闭备用端口时使用相同端口变量。
- 记录经过两套模型凭据匹配检查，图像仅以来源和本地预览引用出现在导出 JSON 中。原始调试文件、上传预览和 SQLite 库均保留在本地 Git 忽略目录。

## 双模型初验时的限制

- 只有四个示例 ASIN 有第 11/12 期的模拟主图关联。上传和模拟主图覆盖 PNG/JPEG。主图观察限于可见差异和主体清晰、完整、突出程度。
- 视觉调用占用统一预算。联合测试中，加入一次视觉调查后少覆盖一个经营维度；只换背景的案例没有观察到两个模型在同一次诊断内交换「无明显问题」结论。当前结果覆盖独立视觉无问题输出，以及联合链路的无强行归因行为。
- 双模型初验阶段尚未重跑原 19 个真实模型案例，`proof_id` 问题当时仍待修复。后续定向修复及完整复验已单独归档。 [最终版本回归](VERIFICATION.md#最终版本回归)
