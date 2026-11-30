# 第11组中期汇报 · 光伏产业报告生成系统

**主讲人：程文博。** 全程 12 页、6 分 40 秒，含 90 秒产品操作。前四页从老师的建议讲到工作台的目标、光伏资料调研和材料复用。第 5 页现场商定组件价格的研究范围，再用同条件成稿核对 2024 年典型价的原表。随后展示两条写作路径，用装机查询说明 DeepSeek Harness 的调用回传、Pi CLI 的工具扩展。用 GPT Researcher、STORM 与 Codex 对照团队反复更新光伏报告的需要，最后提出旧稿优先和正文插图两项需求。

| 要做的事 | 打开什么 |
| --- | --- |
| 上台展示 | [纯图片 PPTX](ppt/第11组_中期展示_v1.2.pptx) · [展示 PDF](ppt/第11组_中期展示_v1.2.pdf) · [逐页讲稿](ppt/讲稿.md) |
| 提交系统设计报告 | [报告 PDF](report/第11组_系统设计报告_v1.2.pdf) · [可编辑 TeX](report/第11组_系统设计报告_v1.2.tex) · [正文源稿](report/report.md) |
| 演示前排练 | [启动工作台](../../README.md) · [完整讲稿](briefing/中期汇报完整讲稿.md) · [展示框架](ppt/中期PPT框架.md) |
| 现场操作与同题归档 | [打开本机工作台](http://127.0.0.1:8765/) · [同题归档入口](http://127.0.0.1:8765/#sample-price) · [归档 PDF](evidence/module-prices/report.pdf) · [会话和范围](evidence/module-prices/session.json) · [证据定位](evidence/module-prices/evidence.json) |
| 回答技术追问 | [技术供稿](briefing/许子萌_中期技术供稿.md) · [框架工具回传、模型运行与中断恢复记录](evidence/README.md) |
| 核对数据和缺项 | [三项指标及出处](evidence/中期来源表.md) · [真实 GLM 完整资料](evidence/光伏简报_GLM完整资料.pdf) · [真实 GLM 缺装机资料](evidence/光伏简报_GLM缺装机资料.pdf) · [独立离线同栏复跑](evidence/郭润航_样张说明.md) |

教室投影可以直接打开展示 PDF，文字与矢量图按提交版排好。纯图片 PPTX 附逐页讲稿。修改文字或图示请编辑[展示源稿](ppt/slides.json)，再运行 `tools/midterm/build_deck.py` 生成 PDF 和 PPTX。

## 架构图和仓库截图怎样读

| 展示页 | 图中要追的问题 | 可单独放大查看 |
| --- | --- | --- |
| 第 6 页 · 本组系统 | 固定简报和自定义联网研究分别从哪里取数？研究员何时核对并导出？ | [工作台智能体架构图](../../docs/figures/pv-agent-harness.svg) · [真实模型样张与运行记录](evidence/README.md) |
| 第 7 页 · DeepSeek Harness | 模型要求查装机时，谁执行检索？原始数据怎样回到下一轮请求？ | [固定版本仓库截图](ppt/media/dsh-github-call.png) · [本机工具回执 E4](evidence/deepseek-harness.json) |
| 第 8 页 · Pi CLI | 同一个检索怎样注册成工具？从哪些事件能看出它已执行并返回？ | [固定版本仓库截图](ppt/media/pi-github-events.png) · [本机工具回执 E5](evidence/pi-cli.json) |

## 谁交了什么

程文博负责范围、集成、应用联调和主讲。田亦洁把需求和验收写入系统设计报告，李佳雨完成展示供稿，崔大元核对原始数字和出处，许子萌整理智能体的流程和工具接口，郭润航用两种输入独立复跑，提交同栏样张。报告和讲稿都可以追到各自交接的材料。

| 交接件 | 可查记录 |
| --- | --- |
| 系统设计报告 | [田亦洁的 PR #10](https://github.com/BrockPhlin/industry-report-harness/pull/10) |
| 展示稿及演示证据 | [李佳雨的 PR #11](https://github.com/BrockPhlin/industry-report-harness/pull/11) · [郭润航的复跑对照图](evidence/发电新增装机_同栏对照_郭润航fixture.png) |
| 指标来源表 | [崔大元的 PR #12](https://github.com/BrockPhlin/industry-report-harness/pull/12) |
| 框架与流程技术稿 | [许子萌的 PR #13](https://github.com/BrockPhlin/industry-report-harness/pull/13) |

[组员准备手册](briefing/第11组_中期组员准备手册.pdf)和[原执行计划](../../team/中期执行计划.md)保留了交接前的安排。中期 E9 是郭润航的独立复跑；后续冲突、超时和跨领域试验在[补充验证](../03-final/evidence/README.md)单独编号。
