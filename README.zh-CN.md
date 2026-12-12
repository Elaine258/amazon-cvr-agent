# Amazon CVR Agent｜亚马逊商品转化异常诊断

[English](README.md) · 简体中文

面向亚马逊运营人员和电商分析师的本地工作台，用于确定转化下滑的复核顺序、审阅证据并记录处理决定。演示使用模拟商品、流量、订单和调查观测。

**当前状态**为 `main` 上的未发布开发版本。本文对应产品代码 [`76f9ea6`](https://github.com/Elaine258/amazon-cvr-agent/commit/76f9ea6cdb5822a3b0d326ceee24ddb848b2809a)。仓库唯一的 Git 标签 [`v1.0.0-alpha`](https://github.com/Elaine258/amazon-cvr-agent/tree/v1.0.0-alpha) 记录较早的初始基线 `f64013b`。最终产品人工验收仍待完成。

## 核心功能

- 监控 100 个模拟 ASIN。近 12 天商品池 CVR 趋势按日期显示，纵轴以 0.5 个百分点为间隔，标注最新实测值，悬浮可查看日环比和可比样本明细。
- 可选加载本地 ASIN 参考图，支持缩略图和大图预览。缺少本地图时显示占位图。
- 按潜在商品池 CVR 改善贡献排序诊断队列，支持运营人员针对单个商品主动发起调查。
- 提供价格与促销、商品内容、消费者口碑、库存与履约、竞品环境五个调查维度。
- 将观测关联到候选解释，标记证据不足或冲突，保存调查路径、处理建议和人工决定。
- 桌面端滚动时保持诊断记录和决策审阅列表可见。Agent 执行轨迹在运行时默认展开，结束后默认收起为摘要。
- 将未恢复的异常事件和历史假设带入下一模拟周期，保留操作历史并记录指标恢复。

运营人员可以按业务优先级安排复核，并沿调查轨迹核对结论依据。改善贡献是基于模拟观测的排序估计。

## 工作台截图

截图采集于 2026-12-12，使用实际运行的简体中文工作台、种子 42、第 12 个模拟日及本地 `fixture` 策略。界面中的商品占位图与全新克隆一致。

**经营监控中心**

![工作台实际运行截图，展示模拟商品、CVR 趋势和调查队列](docs/screenshots/monitoring.png)

**Agent 诊断中心**

![Agent 诊断中心，展示诊断记录、执行轨迹摘要和调查证据](docs/screenshots/diagnosis.png)

## 执行流程与架构

```mermaid
flowchart LR
    A[按种子生成商品和周期数据] --> B[数据校验和 CVR 监控]
    B --> C[异常事件和诊断队列]
    C --> D[预算约束下的 Agent 调查]
    M[主动发起调查] --> D
    D <--> E[五个模拟证据工具]
    D --> F[证据核验与建议]
    F --> G[人工决定与审计记录]
    G --> H[推进周期和复诊]
    H --> B
```

浏览器访问本地回环 HTTP 服务。Python 服务协调经营监控、队列调度、诊断预算和模型适配。SQLite 保存监控周期快照、异常事件、诊断、执行事件、决策备注和恢复记录。Eval 运行器复用监控与诊断引擎，并使用独立案例评分。

| 组件 | 技术栈 |
| --- | --- |
| Web 工作台 | HTML、CSS、原生 JavaScript、本地 JSON API |
| 工作流与统计 | Python 3.12 标准库 |
| 持久化 | SQLite 与 Python 内置 `sqlite3` |
| Agent 规划 | 可复现的 `fixture` 策略或 Chat Completions 兼容服务 |
| 验证 | Python `unittest`、本地 HTTP 联调、浏览器验收、独立 Eval 运行器 |

### 监控与调度

商品 CVR 等于订购件数除以详情页 Sessions。商品池每日 CVR 用可比样本订购件数除以可比样本 Sessions。可比记录使用美国站商品详情页日 Sessions 和订购件数口径，Sessions 须大于零，订购件数须有效。异常历史不足的 ASIN 仍可按当日可比记录纳入。趋势图沿用 `/api/state` 保存的日 CVR，通过只读接口 `GET /api/cvr-trend-details` 补充逐日可比商品数、Sessions 和订购件数。缺少日环比数据时显示破折号。

默认使用此前 8 个日周期识别新异常，要求至少 5 个有效样本及一对连续有效周期，每个样本至少 100 个 Sessions。下限为 `max(0, 历史 CVR 均值 − 2.66 × 平均移动极差)`。参考窗口只使用当前日之前的周期。可在 **系统管理** 调整默认设置。

异常事件保留首次告警时的基准和恢复阈值。恢复要求当前数据可比、Sessions 充足且 CVR 达到恢复阈值。队列使用 `商品 Sessions / 全池有效 Sessions × (参考 CVR − 当期 CVR)` 排序。同贡献时优先调查持续时间更长的异常，再按 ASIN 稳定排序。自动调度还检查影响门槛、每期名额和共享诊断预算。

### Agent 自主规划与人工复核

每轮规划输入包含异常背景、相关历史假设、可调查维度、已获取的观测和剩余预算。Agent 可以选取下一工具、补查新的方向，或提交结构化停止决定及未查维度的理由。执行器限制同一维度至多调用一次，核验停止依据，并记录覆盖缺口和预算限制。

证据层核验来源维度、观测日期、指标、测量值和变化方向。模型可提交关联证据的行动建议，并按业务影响、证据可靠性、可干预性、紧迫性、执行成本和风险排序。当模型建议缺失或未通过核验时，工作台标明规则生成的复核建议。运营人员可以保存采纳、暂缓或拒绝及备注，后续经营变更由人工在工作台外执行。

### 历史上下文与动态复诊

推进模拟周期会生成新的观测，并自动运行下一轮监控和调度。Agent 可以重新审视之前的候选解释，使用当期可比证据保留、修正或推翻判断。历史假设为调查提供上下文。恢复记录反映 CVR 与异常事件阈值的关系，干预效果需要单独进行因果评估。

## 目录结构

```text
app/
  server.py, static/                   本地 API 和 Web 工作台
  simulation.py, monitoring.py         种子模拟数据与 CVR 统计
  service.py, storage.py               工作流、预算和 SQLite 历史
  engine.py, config.py                 Agent 循环、证据核验及模型配置
  vision.py, llm_debug.py              主图对比与本地调试记录
  windows_launcher.py                  Windows 启停逻辑
  evaluation.py, decision_evaluation.py  案例评分与行动质量重放
tests/                                 自动化测试
eval_truth.json, eval_cases.json        监控与诊断案例
eval_r5_cases.json, decision_eval_cases.json  补充案例与行动评分标准
eval-fixture-r1.json, agent-trace*.json  历史 fixture 结果与轨迹
docs/eval/, docs/screenshots/           模型归档报告与工作台截图
data/                                  本地数据库、日志、调试记录及照片（已由 Git 忽略）
start.bat, stop.bat, .env.example        Windows 启停脚本和配置模板
VERIFICATION.md, LOCAL_VERIFICATION.md  验证历史与人工验收清单
CHANGELOG.md, AGENTS.md                 版本历史与开发规范
```

## 安装与启动

需要 Python 3.12 或更高版本，运行时使用标准库及其 SQLite 驱动。Windows 启动器会检查 SQLite 3.35 或更高版本以及 JSON 支持。

**离线启动**。在项目目录选择以下命令。使用进程变量明确启用 fixture 决策，并关闭视觉和调试，可与现有真实模型配置并存。

```powershell
$env:DIAGNOSIS_MODE = 'fixture'
$env:VISION_ENABLED = 'false'
$env:LLM_DEBUG = 'false'
python -B -X utf8 -m app.server --port 0 --db data/replay.sqlite3
```

```sh
DIAGNOSIS_MODE=fixture VISION_ENABLED=false LLM_DEBUG=false   python -B -X utf8 -m app.server --port 0 --db data/replay.sqlite3
```

打开终端打印的回环地址。固定端口可使用 `--port 8080`，按 Ctrl+C 停止。新数据库默认使用种子 `42`，从模拟第 12 期开始并执行首次扫描。省略 `--db` 时使用 `data/workbench.sqlite3`。从空历史重放或更换种子时，使用单独数据库，可指定 `--seed` 和 `--initial-cycle`。

**Windows 真实模型一键启停**。配置 UTF-8 编码的 `.env` 后双击 [start.bat](start.bat)。脚本选择 `llm` 模式，显示主模型、视觉模型和 Debug 状态，并在 `http://127.0.0.1:8080/` 就绪后打开默认浏览器。端口冲突和启动失败会提示并保留窗口。可在 `data/local-launch.log` 查看服务端错误。[stop.bat](stop.bat) 会等待正在执行的任务结束后关闭项目服务。若要单独启动真实模型实例，可在进程环境中设置 `CVR_LOCAL_DB` 和 `CVR_LOCAL_PORT`，停止时使用相同端口。

默认演示中，`SIM0000001` 和 `SIM0000002` 会进入首批自动诊断。手动调查 `SIM0000003` 和 `SIM0000004` 可查看证据不足和证据冲突。推进至第 13、14 期可查看 `SIM0000001` 的假设变化和指标恢复。

### 本地商品参考图

可按 `data/product-images/reference/<ASIN>.jpg` 放置 JPEG 参考图，例如 `data/product-images/reference/SIM0000001.jpg`。新克隆的仓库在添加图片前显示占位图。展示用参考图已由 Git 忽略。视觉工具使用 `app/static/vision/` 中独立的模拟周期图对，或使用独立对比时上传的两张图片。

### LLM 配置

使用真实推理服务时，将 [.env.example](.env.example) 复制为 `.env`，设置 `DIAGNOSIS_MODE=llm`，填写模型配置并重启。已验证的主模型为 `qwen4-max`。

| 环境变量 | 用途 |
| --- | --- |
| `DIAGNOSIS_MODE` | `fixture` 使用确定性的本地决策，`llm` 使用模型服务。未设置时，存在模型相关字段可触发真实模型配置校验。 |
| `LLM_BASE_URL` | 兼容服务地址，包含所需版本路径。适配器按需在末尾补 `/chat/completions`。 |
| `LLM_MODEL` | 服务端模型 ID。 |
| `LLM_API_KEY` | 模型服务的 Bearer 凭据。 |
| `LLM_ENABLE_THINKING` | 填 `true` 或 `false` 时发送给模型服务。`qwen4-max` 校准使用 `false`，留空时省略此参数。 |
| `LLM_DEBUG` | 默认 `false`。`true` 在真实模型诊断完成后保存本地逐轮调试记录。修改后重启服务。 |
| `LLM_INPUT_USD_PER_MILLION`、`LLM_OUTPUT_USD_PER_MILLION` | 每百万输入与输出 token 的美元费率。两项均需填写，费率为零可显式填 `0`。 |

进程环境变量优先于 `.env`。端点须接受 Bearer 认证和 `max_completion_tokens`，并以 JSON 字符串返回 `choices[0].message.content`。Qwen4-Max 诊断使用严格 JSON Schema，视觉比较使用 JSON Object 并在本地校验三个字段。

每次诊断默认最多调用 5 个工具、7 次模型，时长 30 秒，费用估计上限为 0.10 美元。自动和人工诊断共享周期限制。估算使用配置的服务费率和预留的输入输出 token 上界，实际费用取决于提供方账单。已到达服务端的请求可能在本地超时后继续处理。

### 查看真实模型调试记录

在现有 `.env` 中设置 `LLM_DEBUG=true`，重启服务并发起新诊断。完成后，在 **Agent 诊断中心** 选择对应诊断，打开 **LLM 调试 → 展开逐轮调试记录**。每轮展示系统和用户提示、原始模型输出、解析结果、校验与拒绝原因、实际执行决策、原始工具结果和费用等计量。最终用户报告独立展示，点击 **导出 JSON** 可保存完整调试记录。

调试记录保存在已由 Git 忽略的 `data/debug/` 中，写入前会脱敏，实际认证头不会采集，模型请求次数沿用诊断本身的调用。只有开启期间新完成的真实模型诊断才会生成记录。设回 `LLM_DEBUG=false` 并重启会隐藏入口并停用读取接口，本地已有文件仍保留。费用为按配置单价计算的记账估算。

### 可选主图对比

设置 `VISION_ENABLED=true` 可启用真实视觉对比。该功能默认关闭。启用时必须填写两项视觉费率，使用所在计费地域每百万 token 的美元单价。 [配置模板](.env.example)

| 环境变量 | 用途 |
| --- | --- |
| `VISION_MODEL` | 视觉模型 ID，默认 `qwen3.8-flash`。 |
| `VISION_API_KEY`、`VISION_BASE_URL` | 留空时复用主模型配置。不同端点须显式配置视觉 Key。 |
| `VISION_TIMEOUT`、`VISION_MAX_OUTPUT_TOKENS` | 请求超时秒数及输出 token 上限，默认 8 秒和 320 token。 |
| `VISION_INPUT_USD_PER_MILLION`、`VISION_OUTPUT_USD_PER_MILLION` | 输入和输出费率，用于预算与本地记账。 |

在 **系统管理 → 独立图片对比** 选择同一商品的历史主图和当前主图，支持单张不超过 2 MiB 的 PNG/JPEG。两图合并为一次视觉请求。商品详情和诊断报告可展示模拟图对、周期、视觉观察及主 Agent 的人工复核判断。在经营诊断中，视觉工具由主模型在内容维度内自主选用，每次诊断至多调用一次，计入原有诊断总预算。调试开启时可查看两种模型的实际输入、结果和图像预览，并复制文字或导出 JSON。 [本地实测记录](LOCAL_VERIFICATION.md)

## 测试与 Eval

```sh
python -B -X utf8 -m unittest discover -s tests -v
node --check app/static/app.js
python -B -X utf8 -m app.evaluation --mode fixture --split all --output data/eval-fixture.json
python -B -X utf8 -m app.evaluation --mode fixture --split all --case-file eval_r5_cases.json --output data/eval-fixture-supplemental.json
```

Node.js 仅用于可选的前端语法检查。自动化套件包含真实的本机回环 HTTP 测试。Eval 覆盖路由、证据、调查路径、边界、历史判断修正和资源用量，单独运行校准集、回归集和留出集。引擎从工具获取观测，评估器在执行后应用预期结果评分。

| 验证类型 | 结果与范围 |
| --- | --- |
| 当前自动化测试 | 2026-12-12，**95/95** 通过。覆盖模拟模型传输、逐日 CVR 样本明细及推进周期的回环 API 回归。前端语法检查通过。 |
| 离线 fixture Eval | 2026-12-12，原 **19/19** 例通过（校准 4 例、回归 9 例、原留出 6 例），补充案例 **2/2** 通过。外部模型请求为零。 |
| 归档真实模型回归 | 2026-12-10，非思考模式 `qwen4-max` 通过原 **19/19** 例和补充 **2/2** 例。开发过程中已查阅原留出案例。 |
| 归档 Decision Eval | 2026-12-10，实际交付建议和纯规则重放在同证据下均通过 **4/4**。2026-12-12 离线重评分复现同一组四例结果。 |

完成模型配置后，以下可选命令会发起真实请求。先做校准再跑回归，真正未查阅的案例留作独立评估。保留服务和模型名称、数据集哈希、逐例结果、token 用量及费用。

```sh
python test_qwen_max.py
python -B -X utf8 -m app.evaluation --mode llm --split calibration --output data/eval-qwen4-max-calibration.json
python -B -X utf8 -m app.evaluation --mode llm --split regression --output data/eval-llm-regression.json
python -B -X utf8 -m app.evaluation --mode llm --split holdout --output data/eval-llm-holdout.json
```

[验证历史](VERIFICATION.md) · [归档真实模型报告](docs/eval/qwen4-max/final/eval-qwen4-max-final-full.json) · [行动评分报告](docs/eval/qwen4-max/final/decision-eval-qwen4-max-final.json) · [历史 fixture 轨迹](agent-trace-r1.json)

## 当前状态与已知限制

当前界面和回环 API 已通过离线回归。真实模型归档对应 12 月 10 日的模型基线和模拟案例。最终产品人工验收仍待完成。 [当前界面验收](LOCAL_VERIFICATION.md#当前-main-离线验收) · [真实模型工作台验收](LOCAL_VERIFICATION.md#最终收尾人工验收) · [归档质量与用量对照](VERIFICATION.md#最终版本回归)

- 工作台是本地单实例模拟应用，店铺账号集成在当前范围之外。周期由运营人员主动推进。
- 证据覆盖或预算受限时，诊断可能返回部分结果、证据冲突或证据不足。
- 恢复使用异常事件冻结的统计阈值。由模拟数据重建的历史周期快照带有来源标记。单凭恢复记录无法判断干预效果。
- 视觉与经营调查共享工具、模型、时间和费用预算。经营调查用完可用预算时，视觉对比可能跳过。 [待验收 Issue #10](https://github.com/Elaine258/amazon-cvr-agent/issues/10)

## 后续版本管理

| 版本 | 交付门槛 |
| --- | --- |
| `v1.0.0-alpha` | 以 Git Tag 记录初始开发基线。 |
| `v1.0.0-beta` | 完成并验收第一轮缺陷修复。 |
| `v1.0.0-rc.1` | 完成真实 LLM Eval 和最终回归测试。 |
| `v1.0.0` | 通过最终产品验收并正式发布。 |
| `v1.1.0` | 下一轮产品功能迭代。 |

上表记录各版本的交付门槛。目前只有 alpha 已建立 Git 标签。缺陷使用 GitHub Issues 跟踪验收。修复提交和 Pull Request 都须关联对应 Issue，待验收时可使用 `Refs #<编号>`。代码变更后同步受影响的文档和截图。 [GitHub Issues](https://github.com/Elaine258/amazon-cvr-agent/issues) · [开发规范](AGENTS.md) · [变更日志](CHANGELOG.md)
