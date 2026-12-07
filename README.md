# DesignX

DesignX 是一套面向 Codex 的设计工作流 Skills。它从模板库中检索与设计简报匹配的参考，推荐可预览的候选方案，并在你选定模板后按需生成视觉稿。你也可以把参考图整理成可复用的模板，维护自己的模板库。

[快速开始](#快速开始) · [模板推荐与生成](#模板推荐与生成) · [Skills](#skills) · [维护与分享模板](#维护与分享模板)

## 快速开始

### 1. 克隆仓库

有仓库访问权限后，运行以下命令。终端示例使用 macOS 或 Linux，建议使用 Python 3.11。

```bash
git clone https://github.com/JIA-Lab-research/DesignX.git
cd DesignX
python3 -m venv .venv
source .venv/bin/activate
python -m pip install Pillow huggingface_hub
```

`Pillow` 用于运行检索脚本。`huggingface_hub` 用于从 Hugging Face 下载目录，使用本地目录时可省略。

### 2. 准备模板目录

模板检索需要一个采用 `5.0` 版七级分类结构的 `catalog.json`。如果已有本地模板库，使用现有的 `catalog.json`，并保留模板相对于该文件的原有路径。[目录结构与示例](classify-design-figure/references/archive-schema.md)

如果目录托管在 Hugging Face，把下面的示例地址替换成你有权访问的 Dataset 或 Dataset 文件夹链接。脚本会固定源版本，只下载目录记录，在 `./designx-library/` 中建立工作副本。如果目录记录使用其他文件名，可用 `--record` 指定。

```bash
python designx-dataset-release/scripts/fetch_catalog.py \
  --directory ./designx-library \
  --source https://huggingface.co/datasets/YOUR-ACCOUNT/YOUR-DATASET
```

默认数据集 `xiabs/DesignX` 目前尚未提供 `catalog.json`。如果手头只有参考图，可以先[从参考图建立模板库](#维护与分享模板)。[默认数据集](https://huggingface.co/datasets/xiabs/DesignX)

### 3. 试一次检索

在仓库根目录运行以下命令。使用本地模板库时，把 `--catalog` 的值替换成你的目录文件路径。

```bash
python classify-design-figure/scripts/search_catalog.py \
  --catalog ./designx-library/catalog.json \
  --type Poster \
  --limit 10
```

命令会输出匹配的模板路径和分类信息。可以用 `--scenario`、`--visual-style` 或 `--color-palette` 缩小范围。预览和设计生成请使用下面的 Codex 工作流。

## 模板推荐与生成

在 Codex 中打开克隆的仓库，把设计简报和 `catalog.json` 路径一起交给 Codex。简报可以包含用途、受众、必须保留的文案、素材、画幅和页数。检索脚本可使用 `.venv/bin/python` 运行。

预览和评估需要候选模板的 `SKILL.en.md`、`metadata.json` 和参考图。若只有从 Hugging Face 下载的目录记录，请按其中记录的来源和版本获取候选素材，保留它们相对于目录文件的路径。[素材下载说明](designx-dataset-release/references/protocol.md#template-access)

> 请按 `classify-design-figure/SKILL.md` 的流程，用 `./designx-library/catalog.json` 为一张 4:5 的中文户外咖啡节海报推荐模板。海报要突出日期、地点和报名方式。如果候选素材还在 Hugging Face，请按 `designx-dataset-release/references/protocol.md` 的素材访问流程获取。请展示候选预览并说明首选理由，我选定后再生成。

1. **看候选。** 有足够匹配项时，DesignX 会给出 10 个候选并标出首选。默认有 6 个依据当前简报、4 个同时参考已确认的选择历史。历史不足时，剩余名额由当前简报的候选补齐。
2. **选模板。** 回复「用第 3 个」或给出确切的模板 ID。DesignX 只记录你确认的选择，便于以后在相似场景中提供更贴合的推荐。
3. **按需出稿。** 如果任务包含生成，DesignX 会用选定模板的 `SKILL.en.md` 和你的简报撰写提示词，再用 GPT Image 出稿。模板参考图用于筛选和预览。

## Skills

- [`classify-design-figure`](classify-design-figure/SKILL.md) 检索和推荐模板，也负责参考图的分类与归档。
- [`summarize-design-preferences`](summarize-design-preferences/SKILL.md) 记录已确认的选择，按设计场景归纳视觉偏好。
- [`rewrite-reverse-image-prompt`](rewrite-reverse-image-prompt/SKILL.md) 将单张或多页参考图改写成逐图独立的文生图提示词。
- [`imagegen`](imagegen/SKILL.md) 生成和编辑图片，提供 Codex 内置工具与 CLI 的使用说明。
- [`add`](add/SKILL.md) 将模板加入作者自己的目录，并记录新增操作。
- [`designx-dataset-release`](designx-dataset-release/SKILL.md) 初始化和维护作者目录，支持发布与审核模板提案。

## 维护与分享模板

- **从参考图建库。** 将参考图交给 Codex，指定一个工作目录，请它按目录规范初始化 `5.0` 版 `catalog.json` 并运行归档流程。归档后的图像模板位于 `items/<type>/<template_id>/`，包含设计说明 `SKILL.en.md`、`metadata.json` 和参考图目录 `assets/`。[目录规范](classify-design-figure/references/archive-schema.md#catalog-json) · [归档流程](classify-design-figure/SKILL.md#archive-and-maintain)
- **素材访问。** 首次使用目录维护流程时，可以选择下载到本地素材库，或先保留目录、需要时再下载模板。访问设置和素材缓存保存在工作区的 `.designx/` 下，已确认的设计偏好保存在私有 SQLite 数据库中。[素材访问规则](designx-dataset-release/references/protocol.md#template-access)
- **提交模板。** 在自己的目录中添加模板并更新 `operations.json`。发布到自己的 Dataset 后，可以把 Dataset 或文件夹链接提交给维护者审核。[提交讨论](https://huggingface.co/datasets/xiabs/DesignX/discussions) · [审核流程](designx-dataset-release/references/template-proposals.md)

## 许可证

`imagegen/` 附带 [Apache License 2.0](imagegen/LICENSE.txt)。DesignX 仓库暂未声明统一许可证。
