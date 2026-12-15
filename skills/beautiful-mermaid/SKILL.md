---
name: beautiful-mermaid
description: 使用 Beautiful Mermaid 在本机美化复杂的流程图、架构图、时序图、状态图、类图和 ER 图，生成高清 PNG、SVG 和可编辑的 Mermaid 源码。适用于多分组、多分支、较长交互或明确要求美化、导出图片的任务。简单图默认在对话中用原生 Mermaid 展示。
---

# Beautiful Mermaid

## 选择与排版

- 用户指定格式或只要源码时，遵循用户要求。普通短流程使用原生 Mermaid。需要图片、复杂布局或用户指定本技能时，按下面的步骤本地渲染。
- 每张图表达一个主题，优先突出主路径。短流程用 `flowchart LR`，分支多或横向过宽时改成 `flowchart TB`。过密时拆成总览和局部图。
- 流程图使用简短的节点 ID 和带引号的中文标签。分支条件放在连线上。保留普通节点的默认色，关键步骤用 `:::blue`，成功用 `:::green`，异常用 `:::orange` 和虚线。已有 `classDef` 优先。

## 本地渲染

以本文件所在目录为工作目录，用 Node.js 运行 `scripts/render.mjs`。若技能是手动复制或从 GitHub 安装的，首次缺少依赖时在本技能的 `scripts` 目录执行 `npm ci --include=optional --ignore-scripts --no-audit --no-fund`。安装包已完成这一步时直接渲染。

传入一个 UTF-8 格式的 `.mmd` 文件的绝对路径，或用标准输入传入单张图。以下示例适用于 macOS 和 Linux。Windows 可用 `node scripts/render.mjs "图表文件的绝对路径"`。

```sh
node scripts/render.mjs <<'MERMAID'
flowchart TB
    start["提交变更"] --> test["运行测试"]:::blue
    test -->|通过| deploy["部署预览"]:::green
    test -.->|失败| logs["查看日志"]:::orange
MERMAID
```

- macOS 默认以生成时的系统外观配色，其他平台默认浅色。可以传 `--theme light` 或 `--theme dark` 指定主题。
- 默认在 Codex 用户目录的 `visualizations/mermaid/` 下为每张图创建独立目录。用户指定位置或默认目录不可写时，用 `--out-dir` 指向合适的可写目录。临时预览放在项目外。
- 读取标准输出的 JSON，使用 `png`、`svg`、`mmd` 三个绝对路径。查看 PNG，核对中文、连线、分支和分组是否完整。必要时缩短标签、调整方向或拆图后重绘。
- 回复中用 `![简短图意](PNG绝对路径)` 内嵌图片，并用 Markdown 链接提供 SVG 和可编辑的 `.mmd`。用户需要文档时保留适合该文档的相对路径或 Mermaid 源码。
- 渲染器支持 `flowchart`、`graph`、`sequenceDiagram`、`stateDiagram`、`stateDiagram-v2`、`classDiagram` 和 `erDiagram`。遇到其他图种或无法准确还原的语法时，保留语义，改用原生 Mermaid 展示并简短说明。
