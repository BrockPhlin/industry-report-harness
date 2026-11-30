# 产业智能报告生成系统
## 系统设计报告

《软件工程管理》第11组 · 中期交付

**日期**：2026-12-01　**版本**：v1.2

**统筹与中期汇报**：程文博　**设计报告原稿**：田亦洁

**组员**：田亦洁、李佳雨、许子萌、崔大元、郭润航

去年简报中的“每瓦七毛”指的是哪种组件、哪一种价格？本组为接手续写年度简报的研究员设计了光伏报告工作台。研究员与系统约定比较范围，按章节查证据、起草，再从正文回到原表。报告以三年组件价格和一次删除装机资料的对照，说明系统如何支持核对与交付。

<!-- pagebreak -->

# 1　接手年度简报的人要核对什么

上一版写着“每瓦七毛”，接手的研究员要回答两个问题：去年取的是哪种组件、哪一列价格？今年的数还能按同一口径比较吗？开题后，我们按老师的建议把范围收窄到中国光伏。工信部有制造统计，国家能源局有并网统计，IEA PVPS 的中国年度调查又连续给出了同类组件的三档价格。组员可以先翻原表确定答案，再检查系统找对了什么、漏了什么。

![图1　光伏研究工作台的提问入口。研究员可以从价格问题开始，再限定产品、时间和资料来源。](../ppt/media/workbench-start.png){width=95%}

## 中期范围与验收

| 需求 | 实现位置 | 交付时怎样核对 |
| --- | --- | --- |
| M1 明确范围 | 工作台保存读者、地区、时期、指标和来源，确认后逐章取证。 | 比较三年组件典型价时，产品和单位一致，每个数能回到对应年表。 |
| M2 保留缺项 | 固定简报逐项核对必查指标，在原资料包内补查一次。 | 拿掉能源局资料后，装机栏保留“待核实”，制造指标仍有出处。 |
| M3 审阅并导出 | 研究员查看正文和来源，确认后导出 Markdown 和 PDF。 | 打开交付件，可以看见核对过的数、单位和仍缺的项。 |
| M4 可追踪与恢复 | 工具事件保留请求与结果，检查点记录已完成章。 | 检查中断后的运行记录，确认已完成的章可以复用。 |

设计面向年度产业简报。资料覆盖、计量口径和可验收的缺项由项目组按公开案例确定；实际研究员的使用频率与节省的工时还需另行调查。

<!-- pagebreak -->

# 2　资料库与三年价格原表

工作台收录43份参考报告，其中41份为行业报告、2份供跨行业写作参考。最近扩充的35份包括15份国别市场调查、20份专题报告；13条装机观测保留了原表的统计期、单位和交流侧或直流侧口径。研究员可以按机构或主题筛选，展开页码摘记，再决定本题用哪些材料。写作参考帮助组织章节；正文里的产业数字须另有证据编号。

![图2　资料库的报告选择界面节选。选中报告后，对应的写作摘记随任务保存。](../ppt/media/reference-selection.png){width=86%}

## 资料有43份，这道题实际取哪三份？

| 调查对应的年份 | 最低／典型／最高（人民币元/W） | IEA PVPS 中国年度调查的原表位置 |
| --- | --- | --- |
| 2023 | 0.90／1.00／1.80 | 印刷页8，表6；PDF第9页。 |
| 2024 | 0.62／0.70／0.98 | 印刷页11，表6；PDF第13页。 |
| 2025 | 0.60／0.69／0.90 | 印刷页12，表7；PDF第13页。 |

![图3　2024年中国调查 PDF 第13页表6。最右列是典型价0.70元/W，中间一列是最高价0.98元/W。](../ppt/media/pvps-2024-table6.png){width=88%}

归档稿中的 E5 指向表6的典型价，文件指纹标识采用的 PDF 版本。明年发布方换版后，仍可核对这次读的是哪一格。三份年表支持年度对比；逐月涨跌、现货成交均价和降价原因需要另外取证。

<!-- pagebreak -->

# 3　智能体怎样把问题送到工具，再把结果交给人

![图4　展示使用的智能体架构图。上方是任务循环，左侧是自定义研究，右侧是固定简报，底部是人工审阅与导出。](../../../docs/figures/pv-agent-harness.png){width=100%}

## 自定义研究：先商定范围，再按章写

工作台借鉴 chat-demo 的多轮对话。用户确认国家、年份、指标和章节后，Python 服务调用 long_report.generate，先拟提纲，再到已接入的机构目录或数据接口定向检索。程序将可用证据按章交给模型，并保存 Markdown 草稿与来源版本。若指定范围取不到可核对资料，研究员需要调整条件。演示采用2023—2025年中国标准晶硅组件这一范围，归档的两章报告使用9条价格和3条原表说明。

## 固定简报：预先规定必查项

固定简报的章节稳定，适合用 LangGraph 显式安排初查、补查和写稿。模型从本章允许的指标中提出查询，宿主程序运行只读工具。首次未命中时只补查缺失指标；同一批材料仍缺来源时，程序把缺项交给研究员。两条路径最终都保留供人核对的原文位置。系统默认部署在本机，模型密钥取自私有配置，导出文件不包含密钥。

<!-- pagebreak -->

# 4　开源框架的两项借鉴

## DeepSeek Harness：每个结果回到对应的请求

同一章会出现模型主动查到的数，也会出现程序补查的数。我们借鉴 DeepSeek Harness 的工具回传，把初查结果连同原调用编号送入下一轮，把补查结果另列。本组用真实 SDK 和 MCP 工具运行装机查询，模拟模型指定指标；第二轮请求收到同号结果、2.78亿千瓦和能源局原文位置。

![图5　DeepSeek Harness 的 MCP 工具桥接代码。工具名和参数传到宿主执行，结果回到该次调用。](../ppt/media/dsh-github-call.png){width=82%}

## Pi CLI：同一段取数程序可以供另一智能体调用

我们在 Pi 扩展中注册 search_evidence，参数只接受产量、价格或新增装机。扩展调用已有的 Python 查询；这样，两个入口沿用同一指标定义。实验使用真实 CLI 和工具、模拟模型回复。我们先看执行起止，再检查下一轮请求确实带回原值及出处。日常工作台运行本组的 Python 流程；这两次接入实验验证了工具往返，没有测量模型自主选工具的准确率。

![图6　Pi 官方 JSON 事件表节选。开始事件记录输入，结束事件记录结果；是否进入下一轮另查会话记录。](../ppt/media/pi-github-events.png){width=54%}

<!-- pagebreak -->

# 5　核心流程与接口

![图7　固定简报的一章。对照模板检查数据，初查有缺项时补查，再保存证据和进度。](figures/section-flow.pdf){width=95%}

| 接口与模块 | 输入 | 输出、约束与错误处理 |
| --- | --- | --- |
| 固定简报生成（run） | 新任务目录、模板、来源与事实；可排除某一来源 | 新任务写出草稿和运行记录。缺资料写入缺项；目录冲突报错。 |
| 证据查询（search_evidence） | 章节允许查询的指标编号 | 返回命中条目的原值、单位、时段和定位。未知或越界的工具请求不能进入章内结果。 |
| 模型适配（ChatWriter） | 章要求、允许的工具；第二次请求附工具结果 | 首轮请求查询，次轮给出选用编号和可选观察。编号不属于本章命中集时校验失败。 |
| 网页研究（/api/research） | 研究问题、范围、章节、来源与参考报告 | 返回任务编号和状态。先讨论的任务须确认才能写；缺可核对资料时提示调整。 |
| 人工确认（approve） | 任务编号或目录、显式确认 | 检查受保护字段，调用 Typst 编排 Markdown，保存 PDF、定稿和正文指纹。 |
| 分省比较（/api/comparisons） | 同期、指标、所选地区 | 返回两期值、差额、相对变化率和名次。口径变化的地区列入缺口。 |

自定义研究支持在网页修改待确认草稿，保存时带上所见版本的指纹；遇到另一窗口已保存新稿，系统提示刷新。固定简报的修订稿从命令行提交并显式确认。对缺项或冲突的修改须经过校验，以免润色时丢失原本要交给研究员判断的内容。

<!-- pagebreak -->

# 6　数据如何留存、复核和恢复

| 实体 | 关键字段或文件 | 关联与一致性 |
| --- | --- | --- |
| 简报模板、来源、事实 | 章节的必查编号；事实的 source、period、value、unit；来源的公开链接与 locator | 编号连接章节与事实，来源 ID 连接事实与发布方。同一页面可记录多项指标，各有自己的原文定位。 |
| 工作台任务与来源版本 | SQLite 保存任务、规划、来源 URL、内容指纹及解析出的数据或摘录 | 每项观测关联一个来源版本。同一 URL 内容更新后，可对照两次使用的记录。 |
| 报告引用与写作参考 | trace.json 中的证据编号、原文定位与来源版本；参考报告 ID 和章节摘记 | 正文中的引文回查本次使用的证据。参考摘记只描述写作维度，单独保存。 |
| 已完成章与确认件 | 输入指纹、已完成章节、进行中章；reviewed 中的定稿、PDF 和确认记录 | 同一输入可恢复完成章。确认记录中的 SHA-256 对应定稿文字，可用来检查文件配对。 |

![图8　展示中的证据详情。读者由本稿的编号找到发布方和原文定位，再与原表逐项对照。](../ppt/media/demo-source.png){width=70%}

来源的文件指纹回答“取到的是不是同一版”，报告内的证据编号回答“这一句用了哪条记录”。同一份资料可以供多章引用；一份报告也会用到多份资料。三年价格表的原件发生变化后，需要重新核对才能把新版数值写入库。联网暂时失败但已有快照时，程序注明历史来源。

固定简报的任务指纹涵盖模板、来源、事实、运行模式和模型路由。检查点按章保存，写齐草稿和运行记录后才发布任务目录。中断恢复实验在第二章开始前退出，重启后复用第一章、重跑第二章。未完成的外部请求可能重复计次。当前部署为单机审阅；多人远程写入仍需设计身份和权限。

<!-- pagebreak -->

# 7　用导出的 PDF 验证设计

我们给同一道2024年光伏简报题两组输入，只改变是否提供国家能源局资料。图9、图10截取两次 GLM 导出的同一栏。原始两份 PDF 和调用记录见末页证据索引。

![图9　完整输入。装机栏给出2024年全国光伏发电新增装机2.78亿千瓦及来源编号。](../evidence/glm-full-excerpt.png){width=78%}

![图10　取走能源局资料后，装机栏显示待核实。工信部支持的组件产量和价格变化仍可查。](../evidence/glm-missing-excerpt.png){width=78%}

## 几类错误，各用什么办法核对

| 验收问题 | 实际观察 | 据此作出的调整或判断 |
| --- | --- | --- |
| 资料少一份会怎样？ | 装机初查、补查均未命中；定稿保留缺项。郭润航用固定离线决策独立复跑，同一栏结果一致。 | 在这一组输入上可以复现缺项处理；样本尚不足以估计普遍准确率。 |
| 附表有出处，是否就答对了题？ | 一次联网试写问组件产量，附表却选了同一发布中的多晶硅。 | 按题目和正文已引指标选表，用原记录重算并重新生成，附表均落到组件产量588 GW。 |
| 数字都对，分母是否选对？ | 一份稿把年度新增与累计装机的增长都写成16.2%。后者从1049升至1464 GWdc，实际约39.6%。 | 能唯一确定指标与首末值时再复算；涉及因果解释或分母不明时，提示人工复核。 |

这些核对分别针对来源、题意和计算口径。最后的审阅仍要回到原表，确认“用了哪个数”和“这个数能否回答研究问题”。

<!-- pagebreak -->

# 8　小组交接与下一轮验收

六位成员围绕同一个问题交接：缺少能源局资料时，读者最后收到的 PDF 应该写什么？崔大元整理指标与原文位置，许子萌梳理工具初查和补查，郭润航独立跑出完整、缺源两套样张。田亦洁将条件写入设计报告，李佳雨对照样张，程文博合并修改、联调并核对最终交付件。对应文件和 PR 可从参考资料页回查。

## 两项需求以换人复跑验收

| 用户任务 | 中期基础与后续改动 | 验收办法 |
| --- | --- | --- |
| 接续团队旧稿 | 目前支持手选参考报告。下一步按题目和年份推荐相关旧章节，并保留当时的出处。 | 换一位组员接手，看他能否找到旧稿采用的价格列，并用本期原表更新。 |
| 把产业链原图交给审稿人 | 目前可以根据数据绘制价格图。下一步允许研究员选取原图、指定段落并随文保存图题和来源页码。 | 只发导出的 PDF，请另一位同学按图题和出处找回同一张原图。 |

![图11　当前导出件中的组件年度价格图。系统从数据绘图；选取产业链原图及随文标注出处列入下一轮需求。](../ppt/media/sample-pdf-price-chart.png){width=93%}

每周一课后，小组用同一份样稿约定验收条件，再按本轮需要分别改检索、写作或导出，提交 PR 后由组长合并联调。参考摘记能否省时，将在相同题目、提纲、证据与模型配置下比较两份稿，记录修改内容和核查用时。

## AI 使用与修订记录

GLM 参与章节取证请求和起草，人工按原表、运行记录及导出件核对来源和缺项。Codex 辅助整理接口说明与排版；此前 Carbon、Opus 的文字及界面建议用于准备展示。本次在11月30日定稿基础上合并重复章节，沿用展示实图说明设计。

<!-- pagebreak -->

# 参考资料与复核入口

资料库可对照[35份新增报告的来源与页码](https://github.com/BrockPhlin/industry-report-harness/blob/ea7e37e/code/data/studies/report-excerpts.json)。产品比较参考 [GPT Researcher 项目说明](https://docs.gptr.dev/docs/gpt-researcher/getting-started/introduction)和 [Stanford STORM 官方仓库](https://github.com/stanford-oval/storm)。

本次运行的[会话与确认范围](https://github.com/BrockPhlin/industry-report-harness/blob/codex/midterm-delivery/presentations/02-midterm/evidence/module-prices/session.json)、[证据与定位](https://github.com/BrockPhlin/industry-report-harness/blob/codex/midterm-delivery/presentations/02-midterm/evidence/module-prices/evidence.json)和[确认后的价格报告](https://github.com/BrockPhlin/industry-report-harness/blob/codex/midterm-delivery/presentations/02-midterm/evidence/module-prices/report.pdf)配套归档。IEA PVPS 中国年度调查的标准晶硅组件价格分别见[2023年调查表6](https://iea-pvps.org/wp-content/uploads/2025/01/IEA-PVPS-Task-1-NSR-China-2023.pdf#page=9)、[2024年调查表6](https://iea-pvps.org/wp-content/uploads/2025/10/IEA-PVPS-Task-1-NSR-China-2024.pdf#page=13)和[2025年调查表7](https://iea-pvps.org/wp-content/uploads/2026/11/IEA-PVPS-NSR-China-2025.pdf#page=13)。页码链接定位到 PDF 的物理页，正文同时列出了印刷页码。

[工信部《2024年全国光伏制造行业运行情况》](https://wap.miit.gov.cn/gyhxxhb/jgsj/dzxxsnew/xyyx/art/2025/art_1717bf6fa0a34311a2c347fb9623e607.html)与[国家能源局《2024年可再生能源并网运行情况》](https://www.nea.gov.cn/20250221/e10f363cabe3458aaf78ba4558970054/c.html)支持三项统计。报告只摘取对应段落中的数字及口径。

[DeepSeek Harness SDK](https://github.com/deepseek-ai/deepseek-harness/tree/dsh-v0.2.2-rc.5/packages/bundle/sdk-minimal)、[Pi coding agent](https://github.com/earendil-works/pi/tree/v1.6.0/packages/coding-agent)、[DeepSeek chat-demo](https://github.com/deepseek-ai/chat-demo)与[LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)用于设计对照。两版原生接口分别见 [DeepSeek MCP 工具桥接代码](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/mcp/mcp-client/src/tools.ts#L126-L177)与 [Pi 扩展文档](https://github.com/earendil-works/pi/blob/v1.6.0/packages/coding-agent/docs/extensions.md)。本组接入方式与原始运行结果可核对 [E4 的 SDK 与 MCP 收据](https://github.com/BrockPhlin/industry-report-harness/blob/ae07f1d/presentations/02-midterm/evidence/deepseek-harness.json)及 [E5 的 CLI 扩展收据](https://github.com/BrockPhlin/industry-report-harness/blob/ae07f1d/presentations/02-midterm/evidence/pi-cli.json)。对话交互借鉴 DeepSeek chat-demo；研究范围的确认和按章取证由本组实现。

[中期 E1–E9 记录、样张与复跑命令](https://github.com/BrockPhlin/industry-report-harness/tree/cbbb1df/presentations/02-midterm/evidence)与[补充验证 E9–E12](https://github.com/BrockPhlin/industry-report-harness/tree/7876b7c/presentations/03-final/evidence)按阶段编号。中期 E9 为郭润航的离线复跑；补充 E9 为合成的资料冲突。自定义研究可对照[联网试写的制造与价格原稿](https://github.com/BrockPhlin/industry-report-harness/blob/ae07f1d/presentations/02-midterm/evidence/工作台联网研究_2024年制造与价格.md)。

[资料核查与定向评测](https://github.com/BrockPhlin/industry-report-harness/blob/d41a7c7/docs/报告核查与修订.md)对照错省、错年、错指标等错误；[期间变化率回归](https://github.com/BrockPhlin/industry-report-harness/blob/d41a7c7/code/tests_midterm/test_series_growth.py)使用 E1 与 E2 两个中国光伏直流侧序列，原件可回查[IEA PVPS 全球趋势报告](https://iea-pvps.org/trends_reports/trends-2026/)。

[PR #10 设计报告](https://github.com/BrockPhlin/industry-report-harness/pull/10)、[PR #11 展示交接](https://github.com/BrockPhlin/industry-report-harness/pull/11)、[PR #12 来源表](https://github.com/BrockPhlin/industry-report-harness/pull/12)与[PR #13 技术供稿](https://github.com/BrockPhlin/industry-report-harness/pull/13)提供团队交付记录。各项课程要求见[课程评分细则](https://github.com/BrockPhlin/industry-report-harness/blob/7876b7c/materials/references/课程报告与评分细则.md)。
