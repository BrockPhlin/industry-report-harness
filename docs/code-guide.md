# 光伏研究室使用与代码指南

## 运行与检查

先看[运行说明](../README.md)。答辩用 `code/demo.py`，打开归档旧稿，离线完成一页简报。做新研究或保留任务记录时，用 `code/run.py` 启动完整工作台，按需配置模型。

两种离线任务用的流程不同。价格简报按旧稿取数，在本机计算。缺资料实验用 LangGraph 运行固定简报的检索、补查和写作步骤。自定义研究由 Python 分阶段调度，SQLite 保存进度。[中期验证记录](../presentations/02-midterm/evidence/README.md)里的 DeepSeek Harness 和 Pi CLI 实验使用真实框架、只读查询和模拟模型回复。

## 从旧稿交接一条价格记录

1. 网页从样稿已引用的证据生成预览。确认时只提交年份和价格列，后端 [create_price_brief](../code/report_app/price_brief.py) 根据原稿版本重新取数。至少选两年，原表找不到唯一记录时停止。程序按年份排序，用 Decimal 做减法。跨年选择显示“较上个所选年份变化”，不推算中间年份。
2. 新稿独立保存，沿用原来的核对和导出步骤。[compare_with_parent](../code/report_app/report_revision.py) 读取已保存的原稿关系，按两稿正文实际引用的观测配对。只有显示值且无法还原原值，或同稿命中多个版本时，列为“待核对”。非数值来源在 JSON 的 text_refs 中单列。
3. GET /api/research/{id}/revision 显示对照，加 .json 可下载。草稿和确认稿都有自己的正文摘要，确认后重新下载对照件，以便同证据文件及 Markdown 的 SHA-256 一起校验。找不到原稿、缺少对应证据或正文已经过期时，先检查原稿和保存状态。

用[浏览器回归](../code/web/tests/final-handoff.cjs)对照[录制时导出的材料](../presentations/03-final/evidence/README.md)。E 编号只在本稿内有效，不能跨稿直接连接。

## 智能体怎样调用工具

![光伏研究工作台的 Harness 循环与两条执行路径](figures/pv-agent-harness.png)

[可缩放的 SVG 原图](figures/pv-agent-harness.svg) · [可直接用于投影的 PNG](figures/pv-agent-harness.png)

自定义研究按已接入的来源联网取材。模型拟定检索范围，Python 按地区、年份、指标和已选来源安排任务。查装机时可从国家能源局发布目录筛出相关年份的原文。查组件价格时读取登记的 IEA PVPS 年度调查，核对文件指纹。尚未接入通用网页搜索。[联网调度与目录检索](../code/report_app/solar_data.py) · [价格表及版本核对](../code/report_app/module_prices.py)

固定简报的模型工具入口是 `search_evidence`，在本次选定的本地资料里查指标。自定义研究的联网采集、分省比较和引用检查由程序调度。DeepSeek Harness 和 Pi CLI 的接入实验分别验证了调用编号回传和检索工具扩展，日常写作由本组的 Python 流程运行。[固定简报编排](../code/report_app/pv_agent.py) · [自定义报告生成](../code/report_app/long_report.py) · [工具接入实录](../presentations/02-midterm/evidence/README.md)

## 完整工作台联调，用模型研究一个新问题

1. 配置模型后，在首页提出年度价格问题，再改问月度现货价。查看任务书如何更新。若手里只有年度表，先核对缺项，再决定是否改回年度问题。[可复跑的年度任务参数](../code/examples/module-price-scope.json)
2. 在[归档价格样稿](http://127.0.0.1:8765/#sample-price)中找到“2024 年典型价 0.70 元/W”，点引文查看 IEA PVPS 中国调查 PDF 第 13 页表 6。无密钥时也能阅读和下载这份样稿。
3. 点“接着研究”，在新任务中选择要沿用的证据并确认范围。生成后，两份稿里的 E 编号可以不同。核对原文位置和版本，再一起下载 Markdown、证据 JSON 和 PDF。课堂上的[90 秒演示](../presentations/03-final/README.md)另走“制作离线价格简报”。

## 终期交接从哪里看代码

- **启动与原表**　`demo.py` 在临时目录创建 SQLite 库，只监听本机。样稿仍来自中期归档。打开 E5 时，`showPriceTable` 读取三年摘录，核对原表指纹、定位和原值。三者有一项对不上，就不把截图当作这次引用的依据。
- **讨论与限制**　新问题经 `research.py` 保存任务书修订。年度问题改成月价时，不能继续执行旧任务。离线简报另用 `check_price_scope` 检查选项。页面禁用按钮后，服务端仍会独立检查。缺月度报价或成交权重时生成接口返回 409。
- **对照与计算**　`knowledge.py` 区分观测和版本，`report_revision.py` 比较实际引用。原稿 E5 和新稿 E2 指向同一个 2024 年典型价。对能逐行核实的价格简报，`brief_uses` 关联实际句子和相邻价差。只选 2023、2025 两年时，结果表示两年间的变化。
- **试算与确认**　`code/web/report-revision.js` 在浏览器中按整数分试算。原表和导出结果保持原值。另有主动切换来源版本的研究流程。两者分别由 TC07 和 TC11 检验。

[操作实录](../presentations/03-final/video/第11组_项目展示_v1.2.mp4) · [演示原始下载件](../presentations/03-final/evidence/demo/approved-revision.json) · [验收步骤](../presentations/03-final/evidence/tests/README.md)

## 交互与竞品参考

我们把产品定位为可接手的光伏研究工作台。一个同学做完年度报告，另一个同学打开它，就能找到上次采用的价格列，决定新一年的简报该沿用哪条数据。为这个场景，我们参考了三种已有产品。

| 参考产品 | 我们借鉴的做法 | 在工作台里的具体选择 |
| --- | --- | --- |
| DeepSeek Chat Demo | 对话有独立记录，手机和桌面都能从提问开始。示例采用 React 和 Zustand。[项目说明](https://github.com/deepseek-ai/chat-demo) · [前端依赖](https://github.com/deepseek-ai/chat-demo/blob/main/package.json) | 保留现有 HTML、CSS 和 JavaScript。首页用一个输入框，研究记录放在侧栏，参考报告和证据选择放进“研究选项”。 |
| Gemini Deep Research | 研究开始前，用户能修改或确认计划。[官方介绍](https://blog.google/products-and-platforms/products/gemini/google-gemini-deep-research/) | 例如把“这几年组件便宜了吗”聊成“中国标准晶硅组件的年度典型价”。若改问逐月现货价，任务书会指出年表缺少逐月报价，研究员确认范围后才开始写。 |
| Google 的资料笔记工具（NotebookLM） | 读者能从回答中的引用跳回来源，查看对应原文。[官方帮助](https://support.google.com/gemininotebook/answer/16179559) | 把数字连同产品、统计期、单位、原表位置和来源版本一起保存。更新报告时可以选择上次用过的数值版本，新稿里的引用编号独立分配。 |

## 从提问到 PDF

| 步骤 | 代码位置 | 数据变化 |
| --- | --- | --- |
| 确定范围 | `Research.start_long`、`long_report.make_plan` | 接收问题、读者、地区、年份、篇幅、章名和资料选择。网页讨论保存谈妥的条件、章名和资料缺口，用户确认后启动写作。已有脚本仍可显式使用 direct 模式。 |
| 联网取数 | `SolarLibrary.collect`、`ingest` | 从登记的发布页和接口读取数据，按发布方、统计期、指标和单位写进 SQLite。用户指定资料时只访问对应来源。 |
| 逐章写作 | `long_report.choose_evidence`、`write_part` | 给每章选同口径的跨年记录和原文段落。模型返回带证据编号的段落，程序核对编号、数值和单位。 |
| 复核与排版 | `long_report.review_scope`、`assemble` | 按证据检查年份、地域、指标、因果和适用范围，从核过的正文选摘要。附表读取观测值，图按附表生成。 |
| 下载与确认 | `Research.task`、`Research.approve`、`pv_brief.py` | 网页展示正文、引用和生成过程。Markdown 与证据 JSON 可直接下载。用户核对后确认并导出 PDF。 |

分省计算工具有两条入口。网页传入用户选择的期间、指标和地区；普通研究由 `infer_comparison` 检查用户原话是否明确给出同一组参数。参数含糊时继续原有研究流程。`build_comparison` 从已核对指纹的 CSV 取两期数值，用十进制计算差额与名次。`Research.create_comparison` 在同一笔 SQLite 事务中保存正文、计算记录和历史条目。`calculation_evidence` 把这份冻结结果交给后续写作，`reconcile_comparison` 用两期排位复核模型写出的比较句。正文中的计算引用可回到两期原表。[演示及离线复算](分省数据对比.md)

对一条数字，可以从报告正文点开证据编号，核对证据的地区、时间、单位、原发布地址和内容指纹。资料库按地区、年份、指标和机构筛选，可下载原始精度的 CSV。证据 JSON 包含本次 Markdown 下载内容的 SHA-256，用于核对两个文件是否来自同一稿。

接续研究时，系统从旧稿引用及本机资料快照中推荐数值观测。每条观测按来源、发布方、地区、年份、指标和单位辨认，同一观测另按来源版本、原值与定位区分版本。研究员勾选的版本随任务保存，取证时用它替换重复观测，再为本稿重新分配 E 编号。一份稿的 E5 与另一份稿的 E5 需要分别查各自的证据文件。原稿继续使用生成时的版本。[版本匹配及取证实现](../code/report_app/knowledge.py)

“资料库”供找材料和参考报告，“证据库”供查已经在定稿中引用过的数值。旧报告只有显示值时，程序要能从同版快照唯一找回原值，才把它列为可复用证据。团队可用两种方式复核。离线用例在临时库中把样稿的典型价由 0.70 调成 0.71，检查新任务的选择和原稿的三个文件。联网用例在隔离的工作台中写两份新稿，检查同一数值重新编号后仍能查回原表，并导出两份 PDF。[离线版本切换](../code/web/tests/knowledge-versions.cjs) · [两份真实模型报告的浏览器验收](../code/web/tests/research-workspace-live.cjs)

资料库还有一份独立于本机取数历史的[参考报告目录](../code/templates/reference-reports.json)。每份报告都有用途、章节页码和阅读摘记。用户选书后，`long_jobs.reference_ids` 保存这次的选择，写作开始时将对应卡片存进检查点。规划器按章选用摘记，中断后继续使用同一版。在任务记录和下载的证据 JSON 中，`writing_references` 保存选用的卡片，`writing_notes_offered` 列出系统写每一章时提供的摘记编号。要验证正文中的事实，还需回到 `evidence` 中的统计值或原文。

选择行业报告还会让 `studies.jobs` 检索符合任务地区和统计年度的原件。用户若把事实来源限定为国家能源局原表，IEA PVPS 的章节仍可供参考，取数只查原表。跨领域写法参考没有取数接口。

## 资料怎样入库

- `solar_sources`记录发布页、实际取数地址、发布时间版本对应的内容指纹和本次访问时间。`solar_observations`存地区、年份、指标、单位和原始数值。`solar_passages`存可定位的原文段落或 PDF 页码摘记。
- 分省年表、上半年表与前三季度表分别解析。国家统计局月表将发电和光伏电池产量按单月、累计各自入库。1—2 月保留为合并期，原表同比单列。光伏利用率保留统计分区。欧洲进口按原产地和欧元统计，完整月份才能生成窗口累计。
- 同一地址发布内容更新时另存快照。解析补列时可使用新的内部解析标识，旧报告仍可查到生成时的值。套用旧快照时记录原因。
- 对照样张与取数出处见[迭代记录](光伏工作台迭代记录.md)、[国家能源局数据说明](../code/data/nea/README.md)和 [IRENA 数据说明](../code/data/irena/README.md)。

## 中断和回查

| 情况 | 工作台行为 |
| --- | --- |
| 来源访问失败 | 尝试已取得的匹配快照，并在取数记录说明使用的版本。关键证据缺失时提示调整问题。 |
| 章里出现无依据的数字 | 先要求模型更正，仍无法核对时用可定位的事实句打底。复核会删掉无法支持的解释。 |
| 写作超时或服务重启 | `long_jobs.checkpoint`保存提纲、证据和已完成章节。重新打开同一任务可继续。任务租约阻止重复写入，重启前正在执行的步骤单列为中断。 |
| 需要核对模型调用 | 打开「生成过程」或下载证据 JSON。记录各阶段耗时、模型请求数和服务商返回的用量。 |
| PDF 排版失败 | Markdown 草稿仍可下载。检查 Typst 环境后重新确认导出。 |

数值和单位检查可以发现引用没有提供某个值，年份与地区的对应关系仍需审查。产业推断也需要回到原始材料和人工核对。模型密钥保存在本机 `code/.env`，提交代码或分享验证材料时只提供公开来源及生成结果。
