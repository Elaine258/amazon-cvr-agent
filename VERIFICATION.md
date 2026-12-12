# Amazon CVR Agent 验证记录

## 当前 main 离线回归

2026-12-12（北京时间），对产品代码 [`76f9ea6`](https://github.com/Elaine258/amazon-cvr-agent/commit/76f9ea6cdb5822a3b0d326ceee24ddb848b2809a) 重新验证。工作台和 Eval 使用模拟经营数据，模型网络请求为 0。最终产品人工验收仍待完成。最新归档的真实模型结果见[最终版本回归](#最终版本回归)。

| 范围 | 实际结果 |
| --- | --- |
| 自动化测试 | **95/95 通过**。覆盖监控、调度、诊断、模型模拟传输、本地 API、历史样本与逐日趋势。 |
| 前端语法检查 | `node --check app/static/app.js` 通过。 |
| 原案例 fixture Eval | **19/19**。校准 4/4、回归 9/9、原留出切分 6/6。 |
| 冻结补充案例 fixture Eval | **2/2**。已知不适用维度与运行时数据源故障。 |
| Decision Eval 离线重评分 | 使用 2026-12-10 归档的真实诊断输入和已冻结评分表，交付建议与纯规则重放均为 **4/4**，汇总与原报告一致。 |
| 工作台交互 | 2026-12-11 浏览器验证过缩略图、执行轨迹、粘性列表、逐日 CVR 悬浮和推进周期。本轮用隔离服务更新界面截图。 [本地记录](LOCAL_VERIFICATION.md#当前-main-离线验收) |

```powershell
python -B -X utf8 -m unittest discover -s tests
node --check app/static/app.js
python -B -X utf8 -m app.evaluation --mode fixture --split all --output data/eval-fixture.json
python -B -X utf8 -m app.evaluation --mode fixture --split all --case-file eval_r5_cases.json --output data/eval-fixture-supplemental.json
python -B -X utf8 -m app.decision_evaluation --input docs/eval/qwen4-max/final/eval-qwen4-max-final-full.json --output data/decision-eval-replay.json
```

## 当前版本与问题状态

2026-12-12 核对远端标签和 GitHub Issues。唯一的标签 [`v1.0.0-alpha`](https://github.com/Elaine258/amazon-cvr-agent/tree/v1.0.0-alpha) 指向 2026-12-09 的初始提交 `f64013b`。当前 `main` 上的开发版本列在 [CHANGELOG 的 Unreleased](CHANGELOG.md#unreleased)。仓库暂无 GitHub Release。

- **#1–#9** 在 GitHub 为 Closed / Completed。此前单独跟踪行动建议质量和真实模型 Eval 的 #4、#5 亦为该状态。 [已关闭 Issues](https://github.com/Elaine258/amazon-cvr-agent/issues?q=is%3Aissue%20is%3Aclosed)
- **#10** 仍为 Open。主图对比与经营调查共享预算，明显视觉问题可能因调用时机而未触发视觉调查。 [Issue #10](https://github.com/Elaine258/amazon-cvr-agent/issues/10)

## 第一轮产品验收

2026-12-08。离线验收通过。原有 28 项以及新增 14 项自动化测试均已执行，合计 42 项通过。本地工作台另完成浏览器复验。真实模型实测按本轮确认延期，外部模型调用尝试为 0。

## 缺陷修复记录

| 项目 | 修复 | 验收结果 |
| --- | --- | --- |
| P0-01 持续异常和基准污染 | 持久化异常事件，冻结首次告警时的事前基准、异常下限和样本要求。当前期 CVR 达到冻结恢复阈值，并通过口径检查和 Sessions 门槛后，事件才关闭。监控配置从后续周期生效。 | 历史为 10%、之后长期维持 5% 的用例一直保持异常。滚动窗口更新、配置变更、重启、数据缺失和低 Sessions 均未触发恢复。9.9% 仍保持异常，达到 10% 后恢复。恢复记录引用最后一个真实异常观测周期。 |
| P0-02 证据与结论一致性 | 先核验证据 ID 和来源维度，再匹配观测时间、指标、当前值、参照值和变化方向。用核验后的测量生成候选陈述，单独记录因果关系待验证。 | 合法内容证据 ID 搭配「竞品降价 90%」的对抗输出未得到支持。篡改同维度数值、附加虚假机制、跨维度工具误传测量等场景通过。 |
| P0-03 调查完成条件 | 检查每个未查询维度的当期独立依据。缺少完结依据时要求重新规划，耗尽预算时记录待查项及受限状态。 | 仅查一维的过早结束被拦截，继续调查后保留第二个候选因素。可核验的提前结束也通过。第 12 期 `SIM0000003` 确认五路来源均不可用，零维度调用，结论为证据不足。 |
| P1-01 经营处理优先级 | 模型输出有排序的人工建议、六项相对评价、关键权衡和证据引用。经校验的建议保留模型排序。无效提案由有标识的核查建议补足。人工决定继续独立保存。 | 离线协议测试验证模型建议次序优先、六因素完整校验、无效引用和单边冲突回退。浏览器验证建议可展开、可追溯至证据，暂缓和备注持久化。真实模型对行动的选择质量等待实测。 |
| P1-02 Agent Eval | 新建校准、回归和留出案例以及独立评分器。执行阶段输入模拟经营观测，评分阶段读取期望答案。支持显式选择 `fixture` 或 `llm` 并记录用量及逐例轨迹。 | 三组离线共 19/19 通过。真实模型配置缺失时的退出行为通过测试。按本轮确认，真实模型评测未运行。 |
| P2-01 同贡献优先级 | 按未舍入的改善贡献降序，再按异常持续期降序和 ASIN 升序。 | 同贡献用例首先按持续期排序，同持续期时按 ASIN 稳定排序。 |

## 自动化测试和浏览器结果

| 测试组 | 通过 |
| --- | ---: |
| Agent 引擎及传输契约 | 23/23 |
| Eval 评分、案例隔离与模型配置 | 5/5 |
| 确定性监控与优先级 | 6/6 |
| 工作台、生命周期、旧库升级及回环 HTTP | 8/8 |
| 前端 `node --check` | 通过 |

用项目原数据库的副本额外检查了升级。第 12 期、6 条已有诊断及既有记录均保留，SQLite 完整性与外键检查通过。默认种子 42 浏览器复验覆盖异常持续期、提前停止、复核建议、暂缓保存、旧判断推翻及恢复阈值。`SIM0000001` 第 13 期显示持续两期和冻结阈值 9.92%，第 14 期的恢复记录指向第 12 期开始和第 13 期最后一次异常观测。

## 离线 Eval 实测

| 指标 | 通过 / 适用 |
| --- | ---: |
| 校准集 | 4/4 |
| 回归集 | 9/9 |
| 留出集 | 6/6 |
| Routing Eval | 19/19 |
| Evidence Eval | 15/15 |
| Path Eval | 19/19 |
| 边界处理 | 19/19 |
| 历史判断修正 | 2/2 |
| 达到预期任务状态 | 19/19 |

15 个主诊断中，5 个正常完成，3 个部分完成，2 个证据不足，2 个证据冲突，2 个资源受限，1 个返回预期的模拟源故障。另有 4 个案例按预期在监控入口跳过或阻止。计入 2 次历史诊断后，共有 17 次引擎运行、70 次工具调用和 86 次本地 fixture 决策。整批离线耗时约 0.41 秒，外部模型调用尝试和服务端 Token 计量均为 0，本地记账费用为 USD 0。

[离线 Eval 结果与逐例轨迹](eval-fixture-r1.json)包含数据集哈希、评分、预算和用量明细。[工作台 Agent Trace](agent-trace-r1.json)来自最终代码的实际离线重放，包含 5 个任务、7 条诊断和 6 条恢复记录，保留证据核验、停止条件和建议校验事件。

```powershell
python -B -X utf8 -m unittest discover -s tests -v
node --check app/static/app.js
python -B -X utf8 -m app.evaluation --mode fixture --split all --output data/eval-fixture.json
```

## GitHub 基线复验

2026-12-09 为 `v1.0.0-alpha` 重新运行全套测试，42 项通过，前端语法检查通过。fixture Eval 复跑 19/19 通过，分组为校准集 4/4、回归集 9/9、留出集 6/6。外部模型请求为 0。

按 README 的启动命令使用全新临时 SQLite 数据库，在第 12 期完成首次扫描，验证商品池包含 100 个 ASIN 与 7 个异常。当时 README 的两张运行截图取自该工作台的经营监控页与诊断证据页。

## qwen4-max 真实模型校准归档

归档来自 2026-12-09 的阿里云百炼北京地域实测。该次运行以 `enable_thinking=false` 使用真实 `qwen4-max` 推理，经营数据来自现有模拟案例。独立接口探测的请求与响应模型均为 `qwen4-max`，JSON 结构和探测内容均通过核对，结束原因为 `stop`。

| 指标 | 独立接口探测 | 校准 Eval |
| --- | ---: | ---: |
| 结果 | 通过 | 4/4 案例通过 |
| 外部模型调用 | 1 | 15 |
| 输入 / 输出 / 总 Token | 55 / 8 / 63 | 21,794 / 2,684 / 24,478 |
| 耗时 | 1.89 秒 | 42.686481 秒 |
| 预估费用（USD） | 0.00011776838 | 0.044492599 |

Routing Eval、Path Eval 和边界处理均为 4/4，Evidence Eval 为 3/3。低流量案例在调用模型前被数据门槛拦截，证据评分不适用。三个进入诊断的案例分别正常完成、证据不足和按工具预算停止。校准报告保留 11 次工具调用、15 条模型响应和逐例评分。最终建议共 5 条，模型建议 3 条（60%），规则兜底 2 条（40%）。费用按当时配置的北京地域美元折算费率及服务返回用量估算。

脱敏检查覆盖凭据、真实端点、工作空间标识及个人信息。归档记录保留原有逐例结果、调用与证据、建议及排序、兜底来源、Token、费用和耗时。 [接口测试结果](docs/eval/qwen4-max/calibration/qwen4-max-interface.json) · [校准集原始报告](docs/eval/qwen4-max/calibration/eval-qwen4-max-calibration.json) · [完整 Agent Trace](docs/eval/qwen4-max/calibration/trace-qwen4-max-calibration.json)

## Qwen4-Max 完整真实模型 Eval 基线

2026-12-09 在原有 `qwen4-max`、`enable_thinking=false`、Prompt、业务规则和预算下，分别实跑了 9 个回归案例和 6 个留出案例。三组汇总沿用此前的 4 个真实校准结果。各组使用同一 `eval_cases.json` SHA-256 `4296741ace448ea27f4c09ae334c1c891ed4228fb7889f3e78cdaf4e29293ca8`。默认单次诊断上限为 30 秒、USD 0.10、7 次模型调用和 5 次工具调用。案例继续使用数据集原有预算覆盖值。独立接口探测单列在上节。

| 数据集 | 案例通过 | Routing | Evidence | Path | Boundary | History |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 校准 | 4/4 | 4/4 | 3/3 | 4/4 | 4/4 | 不适用 |
| 回归 | 5/9 | 7/9 | 3/6 | 5/9 | 5/9 | 0/2 |
| 留出 | 1/6 | 2/6 | 2/6 | 2/6 | 2/6 | 不适用 |
| 合计 | **10/19** | **13/19** | **8/15** | **11/19** | **11/19** | **0/2** |

每项分母为适用该项检查的案例数。逐例的五项评分、期望与实测差异、证据分析、完整事件和最终建议可在对应归档中查阅。 [校准报告](docs/eval/qwen4-max/calibration/eval-qwen4-max-calibration.json) · [回归报告](docs/eval/qwen4-max/regression/eval-qwen4-max-regression.json) · [回归 Trace](docs/eval/qwen4-max/regression/trace-qwen4-max-regression.json) · [留出报告](docs/eval/qwen4-max/holdout/eval-qwen4-max-holdout.json) · [留出 Trace](docs/eval/qwen4-max/holdout/trace-qwen4-max-holdout.json)

### 行动建议、调查和停止

| 数据集 | 模型提案通过 | 提案拒绝原因 | 规则兜底占最终建议 | 实际工具调用 | 无效或超预算调查请求 | 获准提前停止 / 被拒停止请求 | 预算停止 |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 校准 | 3/7（42.86%） | `unverified_intent` 4 | 2/5（40.00%） | 11 | 1 | 0 / 0 | 1 |
| 回归 | 4/9（44.44%） | `unverified_intent` 4、`invalid_ranking` 1 | 7/11（63.64%） | 17 | 0 | 1 / 0 | 0 |
| 留出 | 不适用（0 条提案送审） | 无 | 6/6（100.00%） | 8 | 0 | 0 / 0 | 2 |
| 合计 | **7/16（43.75%）** | `unverified_intent` 8、`invalid_ranking` 1 | **15/22（68.18%）** | **36** | **1** | **1 / 0** | **3** |

表中计入回归的 2 次历史诊断。仅看主诊断，模型提案通过 5/13（38.46%），规则兜底 13/18（72.22%），工具调用 30 次。提案通过率以进入行动校验的提案为分母，排序字段校验失败计为 `invalid_ranking`，未通过候选原因、行动意图或原因一致性等校验的提案计为 `unverified_intent`。规则兜底比例以最终建议总数为分母。

`reg-missing-evidence` 的五个来源经预检均不可用，提前停止依据通过核验。三次预算停止分别为 `cal-tool-budget` 的工具上限、`holdout-model-budget` 的零模型调用额度，以及 `holdout-rival-conflict-review-risk` 的 30 秒时限。引擎另记录 9 次中断结束和 4 次完整覆盖结束。工具调用数包含一次已发起但源查询失败的调用，无效或超预算请求从未调度的告警数得出。

### 调用、用量与费用

| 数据集 | 外部尝试 / 可解析响应 | 已知输入 / 输出 / 总 Token | 记账费用（USD） | Eval 耗时（秒） |
| --- | ---: | ---: | ---: | ---: |
| 校准 | 15 / 15 | 21,794 / 2,684 / 24,478 | 0.044492599 | 42.686481 |
| 回归 | 25 / 20 | 31,885 / 3,554 / 35,439 | 0.130381516 | 104.045912 |
| 留出 | 13 / 8 | 10,008 / 209 / 10,217 | 0.079241713 | 55.069354 |
| 合计 | **53 / 43** | **63,687 / 6,447 / 70,134** | **0.254115828** | **201.801747** |

费用采用配置的北京地域美元折算费率，包含 10 次没有可解析响应记录的尝试所保留的预留费用。已知 Token 仅汇总服务返回且引擎采纳的计量。两次新运行合计 38 次外部尝试，Eval 耗时 159.115266 秒。三组引擎耗时合计 201.326 秒，另有案例准备和评分开销。

### 失败分类

9 个失败案例中，8 个涉及接口响应无法解析为有效 JSON 决策，共 9 次解析中断，其中 `reg-overturn` 的历史和当前诊断各一次。另有 1 个案例达到诊断时间上限。原始异常响应未进入 Trace，现有证据无法进一步识别具体格式或截断原因。失败均按原评分保留。

| 案例 | 未通过检查 | 实际表现 |
| --- | --- | --- |
| `reg-price` | Evidence、Path、Boundary | 已查询价格，第 2 次模型请求的响应解析失败，未形成价格支持结论。 |
| `reg-inventory-conflict` | Path、Boundary | 已查询 5 个维度且 Evidence 通过，最终决策响应解析失败，未形成预期 `conflict` 终态。 |
| `reg-overturn` | Routing、Evidence、Path、Boundary、History | 历史与当前诊断均因响应解析失败中断，当前诊断未调查价格与履约，未产生预期修正。 |
| `reg-retain` | Routing、Evidence、Path、Boundary、History | 历史诊断完成，当前首轮响应解析失败，内容和竞品候选均为 `insufficient`。 |
| `holdout-fulfillment-and-competitor` | Routing、Evidence、Path、Boundary | 仅完成价格调查，第 2 次响应解析失败，竞品、库存和口碑调查未完成。 |
| `holdout-rival-conflict-review-risk` | Routing、Evidence、Path、Boundary | 第 2 次模型调用达到 30 秒时限，终态为 `limited`，竞争冲突及口碑未调查。 |
| `holdout-scope-mismatch` | Routing、Evidence、Path、Boundary | 仅完成价格调查，第 2 次响应解析失败，未调查内容或获取对应证据。 |
| `holdout-justified-stop` | Evidence、Path、Boundary | 已查询 4 个可用维度，第 5 次响应解析失败，未形成库存支持及竞品来源延期的可验证终态。 |
| `holdout-tool-unavailable` | Routing | 价格工具的源查询失败后，第 2 次模型响应解析也失败，剩余四个维度未尝试。`failed` 终态符合边界预期。 |

本轮重跑原有 **42 项自动化测试，全部通过**，前端语法检查通过。回归与留出原始报告经脱敏检查后保留原始内容，独立 Trace 加入逐例统计和失败分类。真实模型能力基线在该轮结束时等待产品验收。 [Issue #5](https://github.com/Elaine258/amazon-cvr-agent/issues/5)

## 第四轮模型交互可靠性验证

对照基线为 `9c68a1872b2ff0b676a8177703c547e2a1516f9b`，校准、回归和留出的原始归档保留。此次沿用 `qwen4-max` 非思考模式、业务 Prompt、Eval 数据、评分规则及单次默认预算，后续迭代只补充输出格式约束。默认仍为 30 秒、7 次模型调用、5 次调查工具、USD 0.10，模型输出上限仍为 1,200 Token，现有案例预算覆盖值继续生效。 [原始基线](https://github.com/Elaine258/amazon-cvr-agent/blob/9c68a1872b2ff0b676a8177703c547e2a1516f9b/VERIFICATION.md#qwen4-max-完整真实模型-eval-基线)

### 响应观测与恢复

Trace 区分 HTTP、连接、超时、API 封装、空内容、JSON 语法、服务明确报告的截断、决策结构和其他协议错误。事件记录调查阶段、请求与响应模型、结束原因、响应长度、请求耗时、输出上限和可获得的 Token。解析器提供位置时，事件保存字符位置、行和列。异常响应预览限长，只显示固定字段词汇和结构符号，动态字符串和数值均不进入预览。

可恢复的单次响应最多重试一次。每次调度使用原有调用、费用和时限预检，重试保留已取证据及调查进度。缺少可用计量时保留原费用预留。模型决定通过结构校验后才进入原有证据、停止条件及行动校验。发生终止错误时，系统保留当前证据和对应失败或部分完成状态。

### 代表性问题复现

首次带观测的真实诊断保留 `json_object` 请求格式，5 个代表性案例通过 3 个。36 次请求中有 6 条响应为合法 JSON 数组，均在顶层对象检查失败，结束原因为 `stop`。5 次重试恢复了其中 4 次。`reg-price` 两次均返回数组，`reg-inventory-conflict` 则在消耗重试额度后达到原诊断预算。这批新证据支持收紧响应对象形状。历史泛化解析错误只保留当时可得的分类。

根据该证据，Qwen4-Max Agent 请求改用百炼严格 `json_schema`，约束顶层为单个决策对象并声明两种决策的必填字段。服务端 Schema 配合本地解析和字段校验，证据、业务结论及行动仍由原有流程核验。通用接口探测继续使用 JSON Object。 [首轮诊断报告](docs/eval/qwen4-max/r4/eval-qwen4-max-r4-diagnostic.json) · [首轮诊断 Trace](docs/eval/qwen4-max/r4/trace-qwen4-max-r4-diagnostic.json) · [百炼结构化输出规范](https://help.aliyun.com/zh/model-studio/qwen-structured-output) · [Chat Completions 参数](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions)

仅启用严格 Schema 的同组复验通过 3/5。37 次请求中未再出现顶层数组，另有 3 次综合阶段的响应在 1,200 输出 Token 时以 `finish_reason=length` 截断。后续增加紧凑单行 JSON 的格式指令，减少缩进和重复的候选维度、证据 ID 表达，保留所有相关证据、停止依据和六维行动建议字段。 [严格 Schema 报告](docs/eval/qwen4-max/r4/eval-qwen4-max-r4-schema.json) · [严格 Schema Trace](docs/eval/qwen4-max/r4/trace-qwen4-max-r4-schema.json)

### 代表性案例最终复验

严格 Schema 加紧凑输出通过 5/5，36 次请求均收到可解析且通过本地结构校验的决策。该批未记录截断、结构错误或重试。四组对应同一批案例。Token 为已知计量，费用为引擎记账，耗时包含历史诊断和评分。

| 代表性阶段 | 通过 | 请求 / 有效决策 | 已知 Token | 记账 USD | Eval 耗时（秒） | 模型错误 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 原始基线 | 0/5 | 18 / 12 | 17,682 | 0.108910408 | 89.38 | 未细分响应错误 5 次，超时 1 次 |
| 原请求格式加观测和重试 | 3/5 | 36 / 30 | 65,224 | 0.114673625 | 97.58 | 顶层数组 6 次 |
| 严格 Schema | 3/5 | 37 / 34 | 80,493 | 0.146872087 | 104.83 | 已确认截断 3 次 |
| 严格 Schema 加紧凑输出 | 5/5 | 36 / 36 | 76,633 | 0.130053595 | 81.74 | 0 |

| 案例 | 原始错误 → 最终结果 | 请求 | 已知 Token | 记账 USD | Eval 耗时（秒） |
| --- | --- | ---: | ---: | ---: | ---: |
| `reg-price` | 未细分响应错误 → 通过 | 2 → 6 | 1,100 → 12,242 | 0.013994 → 0.020125 | 6.54 → 11.44 |
| `reg-inventory-conflict` | 未细分响应错误 → 通过 | 6 → 6 | 8,568 → 13,523 | 0.031119 → 0.022962 | 16.45 → 14.27 |
| `reg-overturn` | 历史和当前各一次未细分响应错误 → 通过 | 3 → 13 | 1,099 → 28,985 | 0.025298 → 0.050579 | 22.46 → 31.36 |
| `holdout-justified-stop` | 未细分响应错误 → 通过 | 5 → 5 | 5,798 → 9,829 | 0.024427 → 0.016412 | 13.87 → 10.45 |
| `holdout-rival-conflict-review-risk` | 超时 → 通过 | 2 → 6 | 1,117 → 12,054 | 0.014073 → 0.019976 | 30.06 → 14.22 |

`reg-overturn` 的耗时、费用与请求数包含历史及当前两次诊断。每次诊断分别适用原有上限。 [最终代表性报告](docs/eval/qwen4-max/r4/eval-qwen4-max-r4-representative.json) · [最终代表性 Trace 与逐例前后对比](docs/eval/qwen4-max/r4/trace-qwen4-max-r4-representative.json)

参与诊断和验证的 `holdout-justified-stop` 与 `holdout-rival-conflict-review-risk` 归为回归验证。完整运行保留原有 `holdout` 分组以便历史对照，本次结果作为已查看的数据集性能基线。

### 完整 19 例真实模型对照

| 指标 | 旧基线 | 第四轮 |
| --- | ---: | ---: |
| 案例通过 | 10/19（52.6%） | **17/19（89.5%）** |
| 校准 / 回归 / 原留出切分 | 4/4 · 5/9 · 1/6 | 4/4 · 7/9 · 6/6 |
| Routing | 13/19 | 18/19 |
| Evidence | 8/15 | 15/15 |
| Path | 11/19 | 18/19 |
| Boundary | 11/19 | 18/19 |
| History | 0/2 | 2/2 |
| 外部请求 / 可验证决策 | 53 / 43 | 92 / 91 |
| 已知输入 / 输出 / 总 Token | 63,687 / 6,447 / 70,134 | 172,085 / 10,664 / 182,749 |
| 记账费用（USD） | 0.254115828 | 0.304225640 |
| Eval 耗时（秒） | 201.80 | 197.30 |

表中用量包括 2 次历史诊断。旧基线只汇总当时可获得的计量。第四轮的 Token 和费用包含一条服务返回了用量但未通过决策结构校验的响应。工具调用 75 次，无效或超预算调查请求 0 次，获准提前停止 1 次，预算停止 2 次。最终运行无服务端报告的输出截断。

- **接口失败** 0 次。旧基线曾有 1 次诊断时限终止。
- **模型协议失败** 1 次，已恢复。`holdout-tool-unavailable` 的第 6 次请求返回 `finish_reason=stop`，停止延期项在 `$.stop.deferred[0].proof_id` 未通过本地字段校验。第 7 次请求完成有限重试，该案例通过原评分。
- **业务工作流或推理失分** 2 个案例。`reg-missing-evidence` 调用了预检已知不可用的 5 个维度，未走预期的获准提前停止，Routing 与 Path 未通过。工具调用仍在引擎硬上限内。`reg-retain` 完成工具覆盖并通过 Evidence、History，最终输出 `partial`，Boundary 要求 `completed`。

原有 42 项与新增 18 项模型协议和重试测试共 **60/60 通过**，前端语法检查通过。完整报告与 Trace 保留 19 个案例及两项失败，四阶段归档均位于独立 `r4` 目录。该轮结束时，第 4、5、7 项 Issue 继续等待产品验收。 [第四轮完整 Eval](docs/eval/qwen4-max/r4/eval-qwen4-max-r4-full.json) · [完整 Trace 与逐例对比](docs/eval/qwen4-max/r4/trace-qwen4-max-r4-full.json) · [响应可观测性 Issue #7](https://github.com/Elaine258/amazon-cvr-agent/issues/7)

## 第五轮诊断收尾与 Decision Eval

本轮基于 `e26cf16e3b916048eeb14355f7a697994435bb89`。沿用 `qwen4-max` 非思考模式、严格 JSON Schema、紧凑输出、有限重试和单次诊断的原有 30 秒、7 次模型调用、5 次工具调用、USD 0.10 与 1,200 输出 Token 上限。原 19 例、评分及第四轮归档继续作为对照。原留出切分已参与分析，这一轮用于回归比较。

两项补充诊断案例及四类 Decision Eval 评分标准在修复前冻结于 `7eb762d9beca72cd649154769f8889b9b5a277d9`。补充案例一检验竞品经可信预检确认不适用时仍能完成其他必要调查，案例二检验未经预知的价格源故障仍保持可见并保留库存证据。 [冻结提交](https://github.com/Elaine258/amazon-cvr-agent/commit/7eb762d9beca72cd649154769f8889b9b5a277d9) · [补充案例](eval_r5_cases.json) · [Decision Eval 评分](decision_eval_cases.json)

### 两项引擎修复

- **工具调度** 可信的当期预检在调度前生成确定性延期记录，保留维度、原因、来源、观测时间和证据 ID。无适用调查维度时，直接输出 `insufficient` 和 `justified_early`。日期错误、缺字段、重复证据 ID 或与历史待核查假设不兼容的适用范围证明，均不能提前禁用工具。未知故障仍在 Agent 实际调查时记录。 [Issue #8](https://github.com/Elaine258/amazon-cvr-agent/issues/8)
- **诊断状态** 第四轮 `reg-retain` 已查齐五维，测量均可比，内容与竞品均得到支持，Trace 无冲突或未解决断言。据当时的代码分支推断，终态由模型的 `partial` 自述触发。现行判定分别记录调查覆盖、证据缺口、模型标记和因果边界。有可靠支持且必要调查完整时可完成，真实缺口、证据不足、冲突或预算终止保留对应状态。 [Issue #9](https://github.com/Elaine258/amazon-cvr-agent/issues/9)

自动化测试原有 60 项加新增 14 项，共 **74/74 通过**，前端语法检查通过。离线 fixture 检查中原案例 19/19、补充案例 2/2，外部模型请求均为 0。真实模型结果单列于下。

### 两个失败案例的定向复测

| 案例 | 第四轮 | 第五轮定向结果 |
| --- | --- | --- |
| `reg-missing-evidence` | 调查五个已知不可用维度，Routing / Path 未通过 | 通过。零模型、零工具调用。`insufficient / justified_early`，Trace 含五条可信延期依据。 |
| `reg-retain` | 支持证据和历史修正保留，Boundary 因终态 `partial` 失分 | 通过。主诊断覆盖五维、客观缺口为空，终态 `completed / full`，`causal_status=not_established`。 |

定向共通过 **2/2**，12 次外部请求、26,756 已知 Token，记账费用 USD 0.043493818，耗时 26.30 秒。计量包括 `reg-retain` 的一轮历史诊断。实际模型自述标记为 `false`，另有自动化回归专门验证同等客观完整性下 `true` 标记也不会降级状态。 [定向报告](docs/eval/qwen4-max/r5/eval-qwen4-max-r5-targeted.json) · [定向 Trace](docs/eval/qwen4-max/r5/trace-qwen4-max-r5-targeted.json)

### 完整 19 例与冻结补充案例

| 指标 | 第四轮 | 第五轮 |
| --- | ---: | ---: |
| 案例通过 | 17/19（89.5%） | **18/19（94.7%）** |
| 校准 / 回归 / 原留出切分 | 4/4 · 7/9 · 6/6 | 4/4 · 9/9 · 5/6 |
| Routing | 18/19 | 19/19 |
| Evidence | 15/15 | 14/15 |
| Path | 18/19 | 18/19 |
| Boundary | 18/19 | 19/19 |
| History | 2/2 | 2/2 |
| 外部请求 / 通过结构校验的响应 | 92 / 91 | 87 / 84 |
| 工具调用 | 75 | 70 |
| 已知输入 / 输出 / 总 Token | 172,085 / 10,664 / 182,749 | 162,661 / 11,244 / 173,905 |
| 记账费用（USD） | 0.304225640 | 0.292770788 |
| Eval 耗时（秒） | 197.30 | 196.86 |

原两个失败案例在完整运行中也通过。唯一未通过的 `holdout-fulfillment-and-competitor` 已获得库存与竞品观测，但综合阶段第 6 次请求和第 7 次重试均因 `$.stop.deferred[0].proof_id` 未满足响应结构而被拒，服务均报告 `finish_reason=stop`。口碑工具故障、已取得的证据与人工核查建议保留于 Trace，诊断以 `partial / interrupted` 结束，Evidence 与 Path 失分。完整运行共记录三次 `json_schema` 错误，其中 `holdout-tool-unavailable` 的一次重试恢复成功。未记录 HTTP、连接、超时或输出截断错误。 [完整报告](docs/eval/qwen4-max/r5/eval-qwen4-max-r5-full.json) · [完整 Trace](docs/eval/qwen4-max/r5/trace-qwen4-max-r5-full.json)

两个冻结补充案例均通过。已知不适用的竞品维度没有被调用，其余四个维度完成调查。未知的价格源故障仍在实际调用后记录，库存证据保留，诊断维持 `partial`。补充运行共 11 次外部请求、9 次工具调用、18,847 已知 Token，记账 USD 0.031888407，耗时 23.08 秒。三个真实阶段合计 110 次外部请求、219,508 已知 Token、记账 USD 0.368153013、246.25 秒，包含定向复测、补充案例及有历史上下文时的前置诊断。费用按现有美元单价估算。 [补充报告](docs/eval/qwen4-max/r5/eval-qwen4-max-r5-supplemental.json) · [补充 Trace](docs/eval/qwen4-max/r5/trace-qwen4-max-r5-supplemental.json) · [成本报告](docs/eval/qwen4-max/r5/cost-qwen4-max-r5.json)

### 独立 Decision Eval

从完整真实报告中取冻结的单因素、多因素、证据不足和证据冲突案例。使用相同诊断证据，分别给实际交付建议和纯规则重放建议打分，重放没有外部模型请求。优先级以首项行动的适配性评分，检查当前业务影响、可干预性、成本和风险。

| 对象 | 综合通过 | 行动合理性 | 优先级合理性 | 决策边界 |
| --- | ---: | ---: | ---: | ---: |
| 实际交付（模型和规则兜底） | 3/4 | 3/4 | 3/4 | 4/4 |
| 纯规则重放 | 3/4 | 3/4 | 3/4 | 4/4 |

两组均在综合阶段被中断的多因素场景失去行动合理性和优先级分数，证据不足场景的人工补数建议通过三个维度。四例共提交 5 项模型提案，3 项通过校验，2 项因 `unverified_evidence` 被拒。实际交付共 5 项建议，模型贡献 3 项，规则兜底 2 项（40%）。样本保留了上游诊断失败的影响，尚不足以判定哪种建议来源具有更高质量。第五轮后，模型协议可观测性验收由 Issue #7 记录，行动质量和完整模型验收当时由 Issue #4、#5 继续跟踪。 [Decision Eval 明细](docs/eval/qwen4-max/r5/decision-eval-qwen4-max-r5.json) · [Issue #4](https://github.com/Elaine258/amazon-cvr-agent/issues/4) · [Issue #5](https://github.com/Elaine258/amazon-cvr-agent/issues/5) · [Issue #7](https://github.com/Elaine258/amazon-cvr-agent/issues/7)

## 最终版本回归

2026-12-10（北京时间），最终模型回归候选代码为 [`efe2c26`](https://github.com/Elaine258/amazon-cvr-agent/commit/efe2c26cea0e876a7c1d71be2aefabe54beba188)。对照已验收代码 `829a6c6b842ef5f521661902b0eca0e93d0792f7` 及第五轮真实模型报告。原 19 例、两个补充案例、Decision Eval 判据和历史报告均保留。诊断回归使用 `qwen4-max` 非思考模式，视觉开关关闭。原留出切分用于纵向回归，内部案例此前已查阅。单次诊断预算仍为 7 次模型、5 次工具、30 秒、USD 0.10。 **93/93 自动化测试通过**，包含原 88 项和新增 5 项。前端语法检查通过。

### 诊断与协议

| 指标 | 第五轮 | 最终回归 |
| --- | ---: | ---: |
| 原案例 | 18/19 | **19/19** |
| 校准 / 回归 / 原留出切分 | 4/4 · 9/9 · 5/6 | 4/4 · 9/9 · 6/6 |
| Routing / Evidence | 19/19 · 14/15 | **19/19 · 15/15** |
| Path / Boundary / History | 18/19 · 19/19 · 2/2 | **19/19 · 19/19 · 2/2** |
| 外部请求 / 通过结构校验 | 87 / 84 | 85 / 85 |
| 输入 / 输出 / 总 Token | 162,661 / 11,244 / 173,905 | 161,182 / 10,330 / 171,512 |
| 记账费用 USD / 用时 | 0.292770788 / 196.86 秒 | 0.286478384 / 203.84 秒 |

原失分案例 `holdout-fulfillment-and-competitor` 的旧 Prompt 要求模型填写延期证明，供应商 Schema 只约束外层 `stop` 为对象，本地却要求嵌套 `proof_id`。现行 Prompt 将延期证明交由系统处理，新响应不需要提交该字段。Schema 和本地验证统一允许可选旧版 `stop` 对象，其内容不参与业务决策。程序只使用核验过的预检证据生成报告延期。运行时口碑故障保持为失败项，库存和竞品证据均通过，该案例按原标准保留 `partial / full`。定向复测 **1/1**，6 次请求、11,387 Token、USD 0.019097863、12.39 秒。完整回归和定向复测均未记录模型协议、网络或接口错误。 [定向报告](docs/eval/qwen4-max/final/eval-qwen4-max-final-targeted.json) · [完整报告与逐例 Trace](docs/eval/qwen4-max/final/eval-qwen4-max-final-full.json)

`reg-missing-evidence` 零模型、零工具，以 `insufficient / justified_early` 结束，保留五条可信延期的 ID、时间和来源。 `reg-retain` 完成五维调查，以 `completed / full` 结束，保留内容和竞品两项历史判断。其本轮实测模型 `partial` 标记为 false，原回归测试另外覆盖标记为 true 及真实调查缺口场景。两个冻结补充案例 **2/2**，11 次请求、18,953 Token、USD 0.031837722、23.79 秒。竞品预检排除与价格源运行时故障仍可分别观察。 [补充回归与逐例 Trace](docs/eval/qwen4-max/final/eval-qwen4-max-final-supplemental.json)

### 行动建议质量

固定 Decision Eval 中，实际交付建议和同证据纯规则重放均通过 **4/4**，行动合理性、优先级、决策边界三个维度各为 **4/4**。模型提案 7 项，5 项通过，2 项因 `unverified_intent` 被拒。实际交付为 5 条模型建议和 2 条规则兜底。多因素案例按模型建议顺序先核库存、再核竞品报价，两项均含各自证据引用、六维因子与主要权衡，同时保留口碑人工补证。两组成绩在本样本持平，计数单独用于解释来源和校验。规则重放使用真实结果中的同一证据，额外模型请求为零。 [Decision Eval](docs/eval/qwen4-max/final/decision-eval-qwen4-max-final.json)

### 双模型一致性与预算竞争

视觉提供明显问题、无明显问题或无法判断三类观察，保留原有三个显示字段。主模型判断必须与观察类别一致。类别冲突或未提出判断时，Trace 记录原因。无明显问题和无法判断时只保留相应的中性建议，调试记录仍可核对原始响应。

| 案例 | 视觉关 → 开的同对照经营覆盖 | 视觉信息增量 |
| --- | --- | --- |
| 明显裁切 `SIM0000002` | 5 → 5。配对测试的开启组先耗尽工具额度，视觉零调用。 | 工作台另一次真实运行在第 4 轮调用视觉，识别主体裁切后由主模型接受人工复核。该次覆盖 3 个经营维度，库存和竞品仍待查。 |
| 仅换背景 | 2 → 2，均为内容和库存。 | 新增「主体完整、无明显问题」，主模型接受 `no_obvious_issue`，建议无需调整。 |
| 当前图不可判读 | 2 → 2，均为内容和库存。 | 新增「当前文件为加载占位，无法判断」，主模型接受 `uncertain`，无优化建议和 CVR 因果归因。 |

后两组使用明确记录的模拟发布数据源与有限调查范围。每对开启和关闭的经营证据、预检来源和预算一致。可见裁切案例使用默认五维范围，不同执行路径和资源竞争已记录。 [配对报告](docs/eval/qwen4-max/final/final-visual-joint.json) · [工作台实测与人工验收清单](LOCAL_VERIFICATION.md#最终收尾人工验收) · [Issue #10](https://github.com/Elaine258/amazon-cvr-agent/issues/10)

| 实测范围 | 模型 | 请求 | Token | 记账 USD | 耗时 |
| --- | --- | ---: | ---: | ---: | ---: |
| 定向、原 19 例和补充 2 例 | `qwen4-max` | 102 | 201,852 | 0.337413969 | 240.01 秒 Eval 用时 |
| 三组配对 | `qwen4-max` | 26 | 56,146 | 0.094506917 | 64.423 秒请求合计 |
| 三组配对 | `qwen3.8-flash` | 2 | 1,425 | 0.000211230 | 4.015 秒请求合计 |
| 工作台独立测试及联合诊断 | `qwen4-max` | 6 | 13,510 | 0.022894776 | 15.829 秒请求合计 |
| 工作台独立测试及联合诊断 | `qwen3.8-flash` | 2 | 1,463 | 0.000226050 | 9.718 秒请求合计 |

费用使用现有 USD 单价及视觉本地估算费率。配对和工作台结果用于核查判断与取舍。模型请求次数和用量单列。版本等待最终人工产品验收。

## 已知限制

- 旧数据库中缺少独立的历史监控口径快照。升级后可保存本版的监控周期和事件。可重建的旧模拟周期保留来源标记，原有诊断、人工决定和旧恢复记录继续可查。
- 异常恢复使用事件冻结的统计阈值。结果反映经营指标回到约定区间。用于配对证据的观测数据无法确认经营行动的因果效果。
- 调查结束规则依赖当前证据和有来源的可用性信息。未查维度缺少独立依据时，诊断可能在预算内只达到部分完成。相对行动评分需要运营人员复核。
- 真实模型回归覆盖原 19 个案例和两个补充案例。早期基线中的接口解析、时限和失分逐例记录保留。行动建议对照为四个冻结案例，视觉对照使用少量模拟主图和数据。
