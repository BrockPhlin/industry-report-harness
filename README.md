# 第11组 · 光伏产业报告生成系统

给产业研究员的本地工作台。输入问题，和模型定好研究范围，再让系统查公开资料、分章写报告。读者可以从正文的数字点回原表，核对后导出 PDF。中期演示从一个问题开始：“这几年，中国光伏组件变便宜了吗？” [中期 PPT、报告与逐页讲稿](presentations/02-midterm/README.md)

## 启动工作台

需要 Python 3.12，导出新 PDF 还需要 Typst（终端运行 `typst --version` 可检查）。在仓库根目录执行：

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r code/requirements-midterm.txt
.venv/bin/python code/run.py --port 8765
```

打开 <http://127.0.0.1:8765/>。第一次体验可以直接看[保存好的组件价格报告](http://127.0.0.1:8765/#sample-price)，无需模型密钥。找到 2024 年典型价 0.70 元/W，点旁边的来源编号，再打开 IEA PVPS 原文 PDF 第 13 页表 6。页面可以下载同一稿的 Markdown、证据记录和 PDF。[三份原表的核对记录](code/data/studies/china-module-prices.csv)

在[资料库](http://127.0.0.1:8765/#library)的“参考报告”里可以按标题、机构或主题搜索，例如“组件回收”“中国市场”或“装机成本”。展开“可参考的章节”能看到具体页码；勾选报告后可用于本次写作。

## 自己生成一份

把 `code/.env.example` 复制为 `code/.env`，填写本机的 Chat Completions 完整地址、模型名和密钥，重启工作台。已有配置文件时，启动命令可追加 `--env-file 本机文件路径`。

1. 在首页选择组件价格研究题，也可以自己输入问题。选“先聊一聊”，在任务书里核对地区、年份、指标、允许的资料来源和篇幅。
2. 确认范围后开始写作。系统按章取证，保存已完成的步骤。报告里的来源卡会显示本次取到的数值、原表位置和发布方链接。
3. 核对正文后导出 PDF。若要让组员复查，连同 Markdown 和证据 JSON 一起交接。课堂展示可以在现场确认范围后切到预先生成的同范围样张。[运行原理](docs/code-guide.md)

离线简报可以演示另一种情况：两份来源齐全时，新增装机有数字；拿掉国家能源局资料后，报告会留下“待核实”。分省数据对比也可离线使用，选择地区、时期和指标即可查看差值并下载计算明细。[来源对照记录](presentations/02-midterm/evidence/README.md) · [分省数据说明](docs/分省数据对比.md)

## 小组协作

成员按任务提交分支和 PR，组长负责联调和课堂展示。中期材料列有六人的交接件、四份供稿 PR、离线复跑和真实模型样张。[中期材料与分工](presentations/02-midterm/README.md) · [命令行复跑步骤](presentations/02-midterm/evidence/README.md)
