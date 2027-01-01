<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/DesignX-lockup-dark.svg">
    <img src="./docs/assets/DesignX-lockup.svg" alt="DesignX" width="320">
  </picture>
</h1>

<p align="center">
  <a href="https://github.com/Aixio-AI/DesignX"><img src="./docs/assets/designx-agent-skill-badge.svg" alt="DesignX Agent Skill"></a>
  <a href="https://github.com/Aixio-AI/DesignX/stargazers"><img src="https://img.shields.io/github/stars/Aixio-AI/DesignX?style=flat&label=GitHub%20Stars" alt="GitHub stars"></a>
  <a href="https://github.com/Aixio-AI/DesignX"><img src="https://img.shields.io/badge/GitHub-DesignX-181717?style=flat&logo=github&logoColor=white" alt="GitHub"></a>
  <a href="https://huggingface.co/datasets/AIXIO/DesignX"><img src="https://img.shields.io/badge/Hugging%20Face-Templates-FFD21E?style=flat&logo=huggingface&logoColor=black" alt="Hugging Face templates"></a>
  <a href="https://huggingface.co/spaces/AIXIO/DesignX-Image-Decomposition"><img src="https://img.shields.io/badge/Online%20Demo-Image%20Decomposition-FFD21E?style=flat&logo=huggingface&logoColor=black" alt="Online Demo"></a>
  <a href="https://huggingface.co/spaces/AIXIO/DesignX-Template-Gallery"><img src="https://img.shields.io/badge/Online%20Template-Gallery-FFD21E?style=flat&logo=huggingface&logoColor=black" alt="Online Template Gallery"></a>
  <a href="https://huggingface.co/datasets/AIXIO/DesignX-Visual-Design-benchmark"><img src="https://img.shields.io/badge/Visual%20Design-Benchmark-orange?style=flat&logo=huggingface" alt="Visual Design benchmark"></a>
  <a href="https://huggingface.co/datasets/AIXIO/DesignX-Decomposition-benchmark"><img src="https://img.shields.io/badge/Decomposition-Benchmark-orange?style=flat&logo=huggingface" alt="Decomposition benchmark"></a>
  <a href="https://arxiv.org/abs/2612.43775"><img src="https://img.shields.io/badge/Technical%20Report-arXiv-B31B1B?style=flat&logo=arxiv" alt="Technical Report"></a>
  <a href="https://aixio.app/"><img src="./docs/assets/aixio-online-mcp-badge.svg" alt="Aixio Online MCP"></a>
  <a href="https://zj-binxia.github.io/designx-project-page/#latest-cases"><img src="https://img.shields.io/badge/Example-Cases-4c6ef5?style=flat" alt="Example cases"></a>
</p>

<h3 align="center">Coding and Generation for Recommendation-Based Visual Design</h3>

<p align="center">
  <strong>做海报、信息图或演示文稿，先看版式，再让 AI 按你的内容出图。</strong>
</p>

<p align="center">
  <a href="https://huggingface.co/datasets/AIXIO/DesignX"><strong>36,306 套模板</strong></a> · 163 种设计类型 · 46,104 张参考图 · 1,560 套多页模板
</p>

<p align="center">
  <a href="./README.md">English</a> · 简体中文
</p>

<p align="center">
  <a href="#快速开始">快速开始</a> · <a href="#使用示例">使用示例</a> · <a href="#命令行">命令行</a> · <a href="#常见问题">常见问题</a> · <a href="#文档导航">文档导航</a>
</p>

<p align="center">
  <img src="./docs/assets/templates/iced-latte.webp" width="24%" alt="冰拿铁海报，产品照片叠在重复排列的标题上">
  <img src="./docs/assets/templates/electric-assembly.webp" width="24%" alt="Electric Assembly 活动海报，蓝色大字随纸张折叠">
  <img src="./docs/assets/templates/adoption.webp" width="24%" alt="猫咪领养海报，绿色标题和五只橘猫插画">
  <img src="./docs/assets/templates/ocean-friends.webp" width="24%" alt="海洋科普海报，以水彩插画围绕知识点">
  <br>
  <img src="./docs/assets/templates/keynote.webp" width="32%" alt="产品发布会封面，深色背景上有明亮的抽象光带">
  <img src="./docs/assets/templates/tennis.webp" width="32%" alt="网球入门课封面，网前接球的运动员插画">
  <img src="./docs/assets/templates/nature.webp" width="32%" alt="自然主题演示文稿封面，航拍照片配细衬线字">
</p>

<p align="center">
  <sub>上排是 4 张海报，下排是 3 套演示文稿的封面。可在 <a href="https://huggingface.co/datasets/AIXIO/DesignX">Hugging Face</a> 或 <a href="https://www.modelscope.cn/datasets/AIXIO/DesignX-MS">魔搭</a> 浏览模板库，也可以直接<a href="#模板编号">复制图中模板的 ID</a>。</sub>
</p>

**DesignX 是一个 AI 设计技能（Agent Skill），自带上万条高质量、种类多样的在线可检索模板，涵盖 PPT、海报、示意图、简历、电商详情页等多种设计类型。** 在对话里说清设计的使用目的、场景，并提供相关材料，AI 会从模板库中找出合适的版式，逐页展示预览。你选定模板后，DesignX 会参考它的构图、字体和配色，用你的内容重新设计。

你也可以把自己的参考图保存为模板。DesignX 会在本机记录你确认过的选择，逐渐了解你在不同场景下的偏好。例如，做活动海报时更喜欢醒目的大字，做报告时偏爱留白更多的版式。

## 快速开始

### 在对话里使用

打开能读写本地文件、运行命令的 AI 助手，例如 Codex 或 Claude Code。请在运行助手的电脑上安装 **Git** 和 **Python 3.11 或更高版本**。复制下面这段话就能开始选模板。

```text
用 https://github.com/Aixio-AI/DesignX 给新上市的冰拿铁找几款 2:3 竖版海报模板。
先给我看预览，等我选好再出图。
```

助手会先[查找已有模板库](skills/designx/SKILL.md#locate-the-checkout)。如果需要[首次安装](skills/designx/SKILL.md#first-installation)，它会建议一个目录，默认是 `~/DesignX`，等你确认后再下载并保存设置。你也可以指定其他位置。安装完成后，新对话里直接说“用 DesignX”即可。

**找模板无需生图工具。** 要生成成品，可以使用助手自带的生图工具，也可以[配置图像服务](imagegen/references/providers.md)。如果只能进行文字对话，助手可以根据你提供的参考资料整理出可直接使用的提示词。

### 手动安装

如果已经在 DesignX 仓库目录里，跳过前两行。下文的 `python` 指 Python 3.11 或更高版本。根据本机环境，Windows 可用 `py -3`，macOS 和 Linux 可用 `python3`。

```sh
git clone https://github.com/Aixio-AI/DesignX.git
cd DesignX
python skills/designx/scripts/install.py --checkout .
```

[安装脚本](skills/designx/scripts/install.py)会把当前目录写入 `~/.designx/config.json`，默认将 Skill 注册到 `~/.agents/skills/`。接下来可以新开对话试试上面的提示词，也可以[手动初始化模板库](#命令行)。

<details>
<summary><strong>在 Claude Code、Gemini CLI、Kimi CLI 等客户端共用模板库</strong></summary>

在安装命令末尾添加对应参数。重复使用 `--client` 即可为多个客户端注册同一个库。

| 客户端 | 安装参数 | Skill 目录 |
| --- | --- | --- |
| Codex 及兼容客户端 | `--client codex` | `~/.agents/skills` |
| Claude Code | `--client claude-code` | `~/.claude/skills` |
| Gemini CLI | `--client gemini-cli` | `~/.gemini/skills` |
| Kimi CLI | `--client kimi-cli` | `~/.kimi/skills` |

```sh
python skills/designx/scripts/install.py --checkout . --client codex --client claude-code
```

用 `--skills-dir "PATH"` 指定其他 Skill 目录。只保存库路径时，用 `--library-only`。如果本机已有模板库，注册原目录即可复用已下载的模板。[查看客户端配置指南](skills/designx/references/clients.md#register-one-shared-library)

</details>

<details>
<summary><strong>用 GitHub CLI 为单个项目安装 Skill</strong></summary>

在目标 Git 项目中运行下面的命令。按需将 `codex` 替换为 `claude-code`、`gemini-cli` 或其他[受支持的客户端](https://cli.github.com/manual/gh_skill_install)。

```sh
gh skill install Aixio-AI/DesignX designx --agent codex --scope project
```

GitHub CLI 只复制 Skill 入口。请把完整的 DesignX 仓库路径告诉助手，以便调用脚本和访问模板库。

</details>

## 使用示例

### 做一张冰拿铁海报

**第一步，挑版式。** 发送快速开始里的需求。DesignX 默认每轮推荐 10 套模板，每套都附有编号、模板 ID、逐页预览和推荐理由。匹配不足时，实际数量可能少于 10 套。

**第二步，选定模板。** 如果喜欢本页左上角那张海报，可以直接用它的 ID。即使检索结果的顺序变了，也能找到同一款。

```text
用 DesignX 模板 tpl-3a981c635e0512d11cbe 做一张 2:3 竖版海报。
保留前景的冰拿铁和杯子后面重复排列的「LATTE」，把粉色背景换成浅薄荷绿。
底部写「河畔咖啡」和「周六限定 · 18 元」。
```

如果这些模板都不合适，说“**换一批**”就能排除本次需求中已经看过的模板。也可以说“**原创生成**”，让助手检索后直接按需求创作。只有确认选择模板才会更新偏好记录。

**第三步，微调成品。** 出图后可以接着说“把价格移到杯子上方，其他部分保持不变”。

### 模板编号

| 首页预览 | 模板 ID | 可以借鉴的设计 |
| --- | --- | --- |
| 冰拿铁 | `tpl-3a981c635e0512d11cbe` | 产品照片与重复排列的标题交叠 |
| Electric Assembly | `tpl-dafff64dc9f0a6b62a40` | 折纸效果的大标题与编号日程表 |
| 猫咪领养 | `tpl-6bf3265f2fc9590f34fc` | 简短的行动号召搭配群像插画 |
| 海洋朋友 | `tpl-53c84b5e730027dd9afb` | 用水彩插图围出放置科普短句的空间 |
| 产品发布会 · 6 页 | `tpl-5191d05acbe90d418366` | 深色背景与明亮光带形成对比 |
| 网球入门 · 11 页 | `tpl-460827c943e10b2cf167` | 用人物插图讲解初学者需要掌握的规则 |
| 自然与可持续发展 · 9 页 | `tpl-7406c78aca635dc6b922` | 在大幅风景照片上排布简洁的标题 |

### 从演示文稿到讲解视频

> 用 DesignX 模板 `tpl-460827c943e10b2cf167` 做一套 16:9 的网球计分入门课。从 0 比 0 开始，演示一局比赛怎样打到平分。再做成 60 秒的中文讲解视频，旁白每报一次分，画面就显示对应的比分。

[Code2Video](code2video/SKILL.md) 也能从现有 PPTX 开始，复用可编辑的页面元素，按照旁白的实际时长安排动画和翻页，再导出 MP4。这个流程需要录音或语音生成工具，以及视频导出工具。仓库提供的 [Windows 方案](code2video/references/powerpoint.md)使用桌面版 PowerPoint。

> [!NOTE]
> 如果一页幻灯片由一张整图组成，里面的文字和图形无法直接单独修改。通过 [DesignX 图层拆分](skills/designx/SKILL.md#offer-design-vectorization-after-delivery)，可以把识别出的文字和简单形状转成 PPTX 里的可编辑对象，照片仍保留为图片。使用 Aixio 自动拆层需要你授权上传，可能消耗积分。你也可以自行上传到 [Hugging Face](https://huggingface.co/spaces/AIXIO/DesignX-Image-Decomposition) 或[魔搭](https://www.modelscope.cn/studios/AIXIO/DesignX-Image-Decomposition)处理。

### 建立个人模板库

> 把这三张参考图按顺序存成一套 DesignX 模板，写好下次可以复用的版式说明，返回模板 ID。只保存在本机。

助手会把原图、`metadata.json` 和 `SKILL.en.md` [一起归档](classify-design-figure/SKILL.md#archive-and-maintain)。下次可以直接指定 ID，也可以描述设计风格来查找。[传单示例](rewrite-reverse-image-prompt/references/example-flyer.md)展示了怎样把一张参考图整理成可复用的设计说明。

## 命令行

在 DesignX 仓库目录下运行以下命令。虚拟环境只需要创建一次，后续步骤都使用这个环境里的 Python。

<details>
<summary><strong>Windows · PowerShell</strong></summary>

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

如果无法激活，将下文的 `python` 替换为 `.\.venv\Scripts\python.exe`。

</details>

<details>
<summary><strong>macOS 和 Linux</strong></summary>

```sh
python3 -m venv .venv
. .venv/bin/activate
```

也可以直接使用 `.venv/bin/python`。

</details>

### 选择模板平台

```sh
python dx doctor --detect
```

查看结果中的 `platform` 字段。首次使用时，DesignX 会先检查 Hugging Face 上的公开目录和搜索索引，访问或校验失败时再尝试魔搭。根据检测结果或你的平台偏好，**选一行**，依次安装依赖、初始化模板库。

| 平台 | 安装依赖 | 初始化模板库 |
| --- | --- | --- |
| `hf` · [Hugging Face](https://huggingface.co/datasets/AIXIO/DesignX) | `python -m pip install Pillow huggingface_hub` | `python dx --platform hf clone` |
| `ms` · [魔搭 ModelScope](https://www.modelscope.cn/datasets/AIXIO/DesignX-MS) | `python -m pip install Pillow "modelscope-hub>=0.7.3"` | `python dx --platform ms clone` |

`git clone` 下载项目代码。`dx clone` 初始化模板目录、搜索索引和本地操作日志，已有的有效记录会继续使用。预览图和完整模板包按需下载。同时使用两个平台时，请为它们[分别设置工作目录](skills/designx/SKILL.md#choose-the-dataset-platform)。

<details>
<summary><strong>接入已有的个人数据集</strong></summary>

如果需要登录，请先登录对应平台。把命令中的 `YOUR-ACCOUNT` 改成你的账号，并选择一个新目录，和主模板库分开存放。

```sh
python dx --platform hf clone --source YOUR-ACCOUNT/DesignX-dev --directory ../DesignX-dev
python dx search "iced latte" --directory ../DesignX-dev --no-previews
```

魔搭用户请把第一行的 `--platform hf` 换成 `--platform ms`。后续操作同一个库时，请继续使用相同的 `--directory`。[Hugging Face 下载参数](DX-hf-command/commands/clone/SKILL.md) · [魔搭下载参数](DX-ms-command/commands/clone/SKILL.md)

</details>

### 检索并获取模板

```sh
python dx search "iced latte" --type Poster --aspect-ratio 2:3 --limit 3 --no-previews
```

查看 JSON 结果中的 `skill_path`，路径的最后一段就是模板 ID。去掉 `--no-previews` 可以缓存逐页预览。只想查看比例完全匹配的模板时，加上 `--strict`。默认情况下，候选不足时会补充相近比例的模板，结果中的 `relaxed_filters` 会标明放宽了哪些条件。

```sh
python dx retrieve tpl-3a981c635e0512d11cbe
```

打开命令返回的 `directory` 目录，查看 `SKILL.en.md` 里的设计说明。命令行负责获取模板，生成新作品还需要助手调用生图工具。

<details>
<summary><strong>更多检索方式、本地归档和工具接入</strong></summary>

| 任务 | 命令 |
| --- | --- |
| 用中英文同时检索 | `python dx search "iced latte" --variant "冰拿铁" --type Poster --no-previews` |
| 匹配不足时扩大搜索范围 | `python dx search "iced latte" --broader "iced coffee" --broader coffee` |
| 排除看过的模板 | `python dx search "iced latte" --exclude tpl-3a981c635e0512d11cbe` |
| 归档[已准备好的文件](classify-design-figure/references/archive-schema.md) | `python dx add --asset poster.png --record candidate.json --english-skill SKILL.en.md` |
| [批量归档](classify-design-figure/SKILL.md#add-multiple-templates) | `python dx add --batch jobs.json` |
| 写入推荐文件前创建或检查私有目录（默认 `.designx-state/`） | `python dx preferences init-state` |
| 对[已审阅的候选模板](classify-design-figure/references/personalized-ranking.md#example-input)排序 | `python dx recommend --input .designx-state/reviewed.json` |
| 查看产品推广海报的偏好记录 | `python dx preferences read --type Poster --scenario "Brand & Marketing Communication" --purpose "Product Promotion"` |
| 导出 JSON 工具定义 | `python dx tools` |
| 安装 `mcp>=1.12,<2` 后启动[本地 MCP 服务](skills/designx/references/clients.md#optional-mcp-server) | `python dx mcp --directory .` |

[JSON 和 MCP 接口](skills/designx/references/clients.md)提供四个只读工具，分别用于检查环境、读取 Skill 说明、搜索本地目录和查看本地模板。下载、生图和写入操作需要交给具备相应权限的客户端执行。

</details>

## 更新与贡献

### 检查更新

在**对话里**发送 `dx update`，即可预览 Skill、本地模板库和已有个人数据集的更新。具备本地执行能力时，Skill 也会每隔 15 天在下一次使用时检查更新，由你选择应用哪些改动。[更新和提醒设置](designx-update/SKILL.md)

如果只想查看官方模板库的变化，在终端运行 `python dx sync-local --dry-run`。去掉 `--dry-run` 即可执行同步，保留本地新增模板和操作记录。

<details>
<summary><strong>发布个人模板库或向官方提交模板</strong></summary>

本地归档不会自动发布。**通过 `dx fork` 或首次 `dx push` 新建的数据集默认公开。** 发布前请登录所选平台，核对目标账号和文件。需要私有库时，请查看 [Hugging Face 私有发布说明](DX-hf-command/commands/push/SKILL.md)。打包需要 `pyarrow`、`PyYAML` 和 Pillow，写入魔搭还需要 Git LFS。

| 任务 | 在哪里执行 | 操作 |
| --- | --- | --- |
| 从官方目录创建个人数据集 | 终端 | `python dx --platform hf fork` 或 `python dx --platform ms fork` |
| 把个人数据集的记录合并到本地 | 终端 | `python dx pull` |
| 预览官方更新对已有个人数据集的影响 | 终端 | `python dx --platform hf sync-upstream --dry-run`，魔搭使用 `--platform ms` |
| 发布模板到个人数据集，通常为 `<账号>/DesignX-dev` | 助手对话 | `dx push` |
| 将符合条件的新增模板提交官方审核 | 助手对话 | `dx submit` |
| 以维护者身份审核投稿 | 助手对话 | `dx merge <投稿链接>` |

已有本地模板库时，可以直接使用 `dx push` 在首次发布时创建个人数据集。写入远端时请遵循[对应平台的授权与核验流程](skills/designx/SKILL.md#remote-write-authorization)。投稿入口分别为 [Hugging Face Discussion](DX-hf-command/commands/submit/SKILL.md) 和[魔搭 Issue](DX-ms-command/commands/submit/SKILL.md)。

</details>

## 常见问题

**可以用中文沟通，做英文海报吗？**

可以。例如“做一张冰拿铁海报，标题原样保留 ‘A Little More Ice’”。助手会[结合中英文检索](classify-design-figure/SKILL.md#multilingual-template-search)，用中文回复，并按要求保留画面上的英文。

**当前客户端没有需要的生图工具怎么办？**

缺少相应工具时，DesignX 可以提供[接入 Aixio](aixio-fallback/SKILL.md) 的选项。你可以只使用一次，也可以允许它在以后缺少工具时启用。生成内容可能消耗积分。用 `python -B aixio-fallback/scripts/fallback.py status` 可以查看本机设置。

**可以离线使用吗？**

初始化完成后，用 `python dx doctor` 检查本地环境，给 `dx search` 加上 `--no-previews` 可以只查本地索引，给 `dx retrieve` 加上 `--local-only` 可以只读取已下载的模板。设置 `DESIGNX_OFFLINE=1` 可以关闭自动平台探测。能否离线出图取决于所用的生图工具。

**连不上模板库怎么办？**

如果新工作目录还没有绑定平台，换网络后可运行 `python dx doctor --refresh` 重新检测。如果已有模板库，请检查数据源和搜索结果中的 `warnings`。出现 `preview_error` 表示已找到匹配项，但未能获取预览图。

### 数据存在哪里

| 位置 | 内容 |
| --- | --- |
| `~/.designx/config.json` 和 `~/.designx/environment.json` | 默认库路径和平台检测结果 |
| `catalog.json`、`search-index.sqlite3` 和 `operations.json` | 工作目录里的模板目录、搜索索引和本地操作记录 |
| `items/` 和 `.designx-cache/` | 已下载或归档的模板、缓存的预览图与模板包 |
| `.designx-state/preferences.sqlite3` | 本机保存的已确认选择，不随模板发布 |

一轮推荐 10 套模板时，前 6 套只根据当前需求排序，最近的选择可以影响其余 4 套。你可以要求本轮忽略历史偏好，也可以查看[推荐排序原理](classify-design-figure/references/personalized-ranking.md)。

## 文档导航

| 主题 | 说明 |
| --- | --- |
| 助手接入 | [DesignX 主 Skill](skills/designx/SKILL.md) · [客户端、JSON 和 MCP](skills/designx/references/clients.md) |
| 模板管理 | [检索与选择](classify-design-figure/SKILL.md) · [编写提示词](rewrite-reverse-image-prompt/SKILL.md) · [移除本地模板](classify-design-figure/remove-template/SKILL.md) · [偏好记录](summarize-design-preferences/SKILL.md) |
| 图像与视频 | [生图与编辑](imagegen/SKILL.md) · [可选的 Aixio 接入](aixio-fallback/SKILL.md) · [Code2Video](code2video/SKILL.md) |
| 数据集命令 | [Hugging Face](DX-hf-command/commands/references/dx-commands.md) · [魔搭](DX-ms-command/commands/references/dx-commands.md) |
| 版本发布 | [Hugging Face 发布流程](DX-hf-command/designx-dataset-release/SKILL.md) · [魔搭发布流程](DX-ms-command/designx-dataset-release/SKILL.md) |

## 许可证

`imagegen/` 目录附有 [Apache 2.0 许可证](imagegen/LICENSE.txt)。目前仓库没有统一的项目级许可证。

## 联系与合作

如果你想参与合作、把 DesignX 集成到工作流，或者有使用问题，可以通过下面的入口联系。

- 💬 **问题与交流** — [GitHub Issues](https://github.com/Aixio-AI/DesignX/issues)
- 🐛 **Bug 报告与功能建议** — [GitHub Issues](https://github.com/Aixio-AI/DesignX/issues)

## Star History

<p align="center">
  <a href="https://www.star-history.com/#Aixio-AI/DesignX&Date">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Aixio-AI/DesignX&type=Date&theme=dark">
      <img src="https://api.star-history.com/svg?repos=Aixio-AI/DesignX&type=Date" alt="Aixio-AI/DesignX Star History" width="700">
    </picture>
  </a>
</p>
