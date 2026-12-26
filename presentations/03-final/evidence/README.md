# 第11组终期证据索引

## 终期材料 v1.2，应用 ae93537

12 月 26 日运行验收脚本。12 月 27 日用相同程序和新建临时库重录交接操作。下表区分原来核对的样稿、本次下载的新简报和历史实验。

| 任务 | 入口 | 核对方式 |
| --- | --- | --- |
| R01—R08 的验收与缺陷复测 | [11 组验收表](tests/README.md) · [实测 JSON](tests/observations.json) · [178 项通过清单](tests/suites.json) | TC01 对比两版程序对追问的处理。TC04 另附[逐句核对](tests/claim-review.json)，其中旧版结果为留存记录。 |
| R06 追溯证据 | [归档原稿](../../02-midterm/evidence/module-prices/report.pdf) · [原始证据](../../02-midterm/evidence/module-prices/evidence.json) · [三年价格摘录](../../../code/data/studies/china-module-prices.csv) | 对照三个年份的典型价。2024 年原稿 E5 对应 PDF 第 13 页表 6。 |
| R07 新旧稿交接 | [实录](../video/第11组_项目展示_v1.2.mp4) · [确认前的对照](demo/revision.json) · [确认后的对照](demo/approved-revision.json) | 两次的任务 ID 和数值对照相同。确认后状态及正文摘要变化。9 条数值中 3 条沿用，6 条本稿未引用。另有 E4、E8、E12 三条非数值依据。 |
| R05 核对与导出 | [简报 PDF](demo/brief.pdf) · [正文](demo/brief.md) · [证据](demo/evidence.json) | 新简报正文的 SHA-256 以 c43a2458f1e0 开头，和证据及确认后的对照记录一致。TC05 核对的是旧稿，其正文指纹以 fca3c0addbb6 开头。 |
| 分工与过程 | [过程总结](../report/过程总结报告.md) · [归档中期交接](../../02-midterm/README.md) | 对照供稿、合并记录和独立复跑。[六轮纪要](../report/会议纪要汇编.md)按组员发言、组长确认及交付物整理。 |

[归档研究对话](../ppt/media/discussion.png) · [参考报告与入库状态](../ppt/media/library.png) · [逐月问题拦截](tests/check-scope.png) · [同一价格与两段变化](tests/trial.png) · [新旧稿对照](tests/price-comparison.png) · [最新离线录像](../video/第11组_项目展示_v1.2.mp4)

## 2026-11-21　中期补充试验归档

2026-11-21，在中期光伏简报和按章恢复基础上验证三项改动。中期报告与展示仍对应当时的实现和测试记录。 [中期证据](../../02-midterm/evidence/README.md)

以下“补充 E9 至 E12”是实验记录编号。中期目录的 E9 是独立复跑记录。报告正文中的 E1、E2 等是本篇引用号，需在各自稿件中查找。

| 编号 | 输入和预期 | 实际结果与证据 |
| --- | --- | --- |
| 补充 E9 | 公开光伏资料加一条合成的装机记录。两条数值分开显示。 | 把装机标为待核实，保留两份资料和原文位置。篡改候选值后无法确认导出。未改动的 PDF 保留待核实状态。 [输入](../../../code/tests_midterm/fixtures/pv-conflict.json) · [运行记录](pv-conflict-trace.json) · [PDF 样张](光伏简报_冲突演示.pdf) |
| 补充 E10 | 本机 Chat Completions 测试服务发出 HTTP 200 响应头后，延迟返回第二章写作的正文。第一章含另一组人工构造的冲突。 | 首轮发出四个请求，第二章写作读超时。第一章只把可用的价格指标交给模型。恢复轮只发出第二章的两个请求，保留第一章冲突记录并导出 PDF。 [复现测试](../../../code/tests_midterm/test_final_options.py) |
| 补充 E11 | 对接真实 GLM-5.3-Flash，人为把客户端网络等待设为 0.1 秒。 | 第一次在第一章检索阶段超时，CLI 提示已保存 0 章。恢复默认等待时长后继续，导出 PDF。两次命令耗时分别为 0.488 秒和 23.429 秒，是单次观测。 [运行记录](glm-timeout.json) |
| 补充 E12 | 同一 CLI 改用风电模板和国家能源局风电资料，调用真实 GLM。 | 复用检索、生成、核对和导出流程。两章包含 3 个指标，每项都有出处。PDF 中的来源链接可点击。 [模板](../../../code/templates/wind-brief.json) · [资料](../../../code/examples/wind-2024.json) · [运行记录](wind-live-trace.json) · [PDF 样张](风电简报_GLM联调.pdf) |

E9 与 E10 的冲突值用于检验程序。对同一指标，系统按输入记录中的统计期、数值、单位原字段比较。任一字段表述不同就保留不同记录供人工判断，暂不做单位换算或自动裁决。E11 验证客户端超时后的恢复路径，未观测到服务商自然故障。E12 验证一组固定风电资料的复用。

当时通过 18 项网页基线测试和 12 项简报测试，单独统计。DeepSeek Harness 和 Pi 原有两个工具探针也各自复跑通过，均通过本机模拟模型完成两次请求与资料回传。

## 复现方式

在仓库根目录执行。按中期证据说明安装依赖及 Typst 后，用离线模式复现冲突和风电两个样张。

```sh
mkdir -p .build
sample=$(mktemp -d .build/final-demo-XXXXXX)
.venv/bin/python code/pv_brief.py run "$sample/conflict" --mode fixture --corpus code/tests_midterm/fixtures/pv-conflict.json
.venv/bin/python code/pv_brief.py approve "$sample/conflict" --confirm
.venv/bin/python code/pv_brief.py run "$sample/wind" --mode fixture --template code/templates/wind-brief.json --corpus code/examples/wind-2024.json
.venv/bin/python code/pv_brief.py approve "$sample/wind" --confirm
(cd code && ../.venv/bin/python -m unittest discover -s tests_midterm -v)
```

失败退出且有检查点时，保留任务目录及输入参数，以同一个模型地址和模型名运行原命令并追加 `--resume`。如原先指定了很短的 `--request-timeout`，恢复时可删除或调高该参数。尚未完成的章节可能重新发出模型请求。

风电数据取自国家能源局公开统计。 [2024 年可再生能源并网运行情况](https://www.nea.gov.cn/20250221/e10f363cabe3458aaf78ba4558970054/c.html)
