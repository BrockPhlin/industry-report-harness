# 材料源码与构建

报告源在presentations/01-opening/report/report.md；幻灯片内容、坐标、讲述与用时在对应ppt/slides.json。当前版本见presentations/01-opening/README.md。工作目录仅放当前生成稿；新稿校验通过后删除旧PDF/PPTX，历史由Git保留。

## 数据与计算

- team/wbs.csv是三级WBS的21个叶子任务；semester-plan.csv是父工作包与分摊。两表逐包、逐人合计一致，共268计划人时。
- team/core-schedule.json保存6项活动、依赖、工期与PERT情景。`python3 tools/plan_math.py`先拓扑排序，前推最早时刻、后推最晚时刻，再计算总浮动；依赖循环、未知前置或非法工期直接失败。当前关键路径23工作日，缓冲3日；O/M/P为40/52/88人时，PERT期望56、标准差8。它是核心流程试排，未覆盖完整资源平衡。
- assets/opening/example-data.json保存公开例子的数值、单位和原始链接。图表使用小数比例0.135/-0.297并显示百分比，避免把13.5误当1350%。prototype-record.json记录截图模式、输入与源码版本，不证明真实模型效果。

## 生成与检查

`python3 tools/build_speech.py`读取slides.json的speech、cue、seconds字段，生成逐页演讲稿Markdown和4页打印PDF；正文同PPT备注，来源链接不混入朗读部分。每页最多安排3张幻灯片的讲稿，排版溢出会报错。

`python3 tools/build_pdfs.py`读取Markdown与slides.json，先生成三张技术图，再生成标题目录合页及至多10页正文的计划书，以及12页可选中文字的展示PDF，依赖requirements.txt。Markdown仅支持受控的标题、段落、表格、图片和HTTPS链接；篇幅或版面超限会停止。示例图、恢复流程与进度图复用幻灯片源码，避免另抄数值。

`node tools/build_slides.mjs`用@oai/artifact-tool生成可编辑PPTX。表格、柱状图及技术流程由原生对象组成，流程节点、连线和文字可编辑；图表内嵌当前公开数据快照。候选文件先检查几何、字体、原生对象及重新导入，成功后替换当前输出；私有逐页预览和收据位于.build/slides。

SDK属于材料构建依赖，业务运行不需要它。默认读取Codex托管环境；ARTIFACT_NODE_MODULES、ARTIFACT_TOOL_MODULE、PRESENTATION_SKILL_DIR、RUNTIME_PYTHON可指定路径。仓库附LXGW WenKai与Smiley Sans Oblique及许可。PPTX与展示PDF分别生成，发布前必须逐页检查两者；检查不能证明产业事实或原生PowerPoint渲染。

`python tools/build_deck.py`是python-pptx备选构建器，支持文字、表格、流程、图片和矩形（含分节标签）；加`--midterm`时读取presentations/02-midterm/ppt/slides.json，输出中期PPTX。它不支持开题稿中的原生图表，开题稿仍以build_slides.mjs为准。直接编辑PPTX后应同步slides.json或明确更换唯一内容源。

`python3 tools/check_package.py`检查当前版本文件、链接、分工、页数、WBS合计及排期。`python3 -m unittest discover -s tests -v`在code目录运行应用基线测试；模型响应为模拟值，不能替代真实模型与业务验证。

开题原型的资料列表体积测试保存在[当时的检查记录](../docs/优化检查记录.md)。光伏工作台的引用和资料修订评测见[报告核查与修订](../docs/报告核查与修订.md)。

PDF沿用组长改好的无版本号文件名，版本与日期在文档内标明；PPTX以版本号区分，更新检查通过后删旧稿。报告中的技术图按slides.json的id定位，插入协作页不会导致取错进度图。

team/semester-timeline.json保存第7页的阶段起止与工作内容；课表节点来源为课程介绍PDF文件顺序第47页《课时安排》。阶段内日期为组内暂排，示意条不按实际天数比例绘制。当前包检查会核对阶段数据与幻灯片文字一致。

计划书标题与目录合占1页；目录10个链接指向正文第1—10页（物理第2—11页），首页不编正文页码。PDF阅读器标签同步为标题与目录、1—10。受控图片标记可用{width=70%}等比例缩放，范围25%—100%；缩放图在页面中居中。成本表保留计划工时和实际费用记录方式，不填无依据现金上限。

`node tools/build_image_slides.mjs`把当前展示PDF逐页栅格化为2560×1440 PNG，再生成每页仅有一张图片的PPTX，备注来自slides.json。源PDF须先更新；页面数或宽高不符时终止。纯图片版和可编辑版用途不同，两者均作为当前交付保留。

CI包检查仅依赖Python标准库：`python -S tools/check_package.py`可验证未加载第三方包时仍能运行。图片版PPTX通过PNG签名和IHDR元数据核对2560×1440尺寸，不依赖Pillow；图片解码和视觉检查仍在材料构建环节完成。成功信息仅在全部检查完成后输出。

正文篇幅计数排除独立封面、目录与“可定位来源”参考文献部分；正文表格和图注仍计入保守字符统计，不能替代课程要求的编辑器字数。`build_report()`可单独生成报告而不改动已展示PPT；配对参考图使用Markdown表格中的两张图片，按比例限制高度，不裁剪。

计划书提交稿不显示文档版本号，构建读取日期，PDF标题与页眉不附加发布标识；历史修改由Git记录。业务中的资料、模板、产物版本管理术语保留。

## 重建终期材料

使用下节中期材料的依赖、XeLaTeX 和 LibreOffice Writer。在仓库根目录执行以下两条命令。按名称可只编译一份报告，例如在第一条命令后加 `软件需求规格书`。报告从 Markdown 编译，演示从 slides.json 生成 PDF、逐页图片 PPTX 和带操作提示的讲稿。

```sh
.venv/bin/python tools/final/build_reports.py
.venv/bin/python tools/final/build_defense.py
```

会议 Word 表是独立编辑件。改完后另存，核对日期、成员和决定再输出实际纪要。报告构建脚本只读取 Markdown，不会把 Word 改动写回底稿。视频及本次验收记录保留录制时的版本，[复验说明](../presentations/03-final/evidence/tests/README.md)中的脚本将新一轮结果写入独立目录。

从 Git 仓库执行 `python3 tools/final/package_delivery.py`，将当前 HEAD 的交付文件打包到 .build 目录。可追加新 ZIP 路径，已有文件不会覆盖。脚本排除个人配置、运行库和课件，核对程序指纹、讲稿及演示证据，写入版本记录、SHA-256 清单和解压后可打开的 index.html。未提交的修改不会进入包。

## 重新生成中期提交件

在仓库根目录运行。系统设计报告使用 XeLaTeX 排版，使用 LibreOffice Writer 统计正文字数，两者都须安装并能在命令行调用。报告字体随仓库提供。展示稿使用公开 Python 依赖，可在同一台机器上重新生成，无需模型密钥。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r tools/requirements.txt
.venv/bin/python tools/midterm/build_materials.py
.venv/bin/python -S tools/check_package.py
```

只改报告，可单独运行 `tools/midterm/build_design_report.py`。只改演示内容，用同一解释器运行 `tools/midterm/build_deck.py`。前者从 report.md 生成可编辑 TeX 和 PDF，后者从 slides.json 先生成 PDF，再以每页一张 2560×1440 图片生成带备注的 PPTX，并导出两份讲稿。最终文件在[中期材料目录](../presentations/02-midterm/README.md)。

中期展示的三幅技术图在 `ppt/slides.json` 中以节点、文字和带方向的折线描述。编辑这些源数据后重新生成展示稿，`ppt/media/` 中对应的独立 SVG 可插入其他文档。系统设计报告的流程图从 `report/figures/` 下的 TikZ 源文件编译为矢量 PDF。相关路径均相对于 [presentations/02-midterm](../presentations/02-midterm/README.md)。
