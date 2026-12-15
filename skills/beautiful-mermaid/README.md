# Beautiful Mermaid for Codex

让 Codex 在对话里直接展示高清流程图、时序图、状态图、类图和 ER 图。渲染在本机完成，每张图同时保留 PNG、可缩放的 SVG 和可编辑的 Mermaid 源码。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="examples/login-dark.png">
  <img src="examples/login-light.png" alt="用户登录流程。凭据无效时提示重新输入，需要二次验证时检查动态码。">
</picture>

[查看上图源码](examples/login.mmd) · [浅色效果](examples/login-light.png) · [深色效果](examples/login-dark.png)

## 在 Codex 里安装

准备好 [Node.js](https://nodejs.org/) 和 npm。推荐 Node.js 24，首次安装需要访问 GitHub 和 npm 软件源。把下面这段话发给 Codex 即可。

```text
$skill-installer 请从 https://github.com/sorelferris/awesome-scripts/tree/main/skills/beautiful-mermaid 安装技能，然后在安装后的技能目录执行 node install.mjs --with-rules，确认渲染测试通过。
```

**`--with-rules` 会启用跨项目的绘图偏好。** 简单流程用原生 Mermaid，复杂图和明确要求美化的图用本技能。若只需安装技能和依赖，请去掉 `--with-rules`，保留 `node install.mjs`。

安装通过后，在新对话里试试下面的请求。

```text
$beautiful-mermaid 画一张登录流程图，包含密码错误、二次验证和登录成功三个分支。请展示图片并附 SVG 和源码。
```

## 从终端安装

如果已经通过 `$skill-installer` 安装，请在该技能目录运行 `node install.mjs --with-rules`。也可以在终端直接获取仓库并安装。两种方式任选一种。

```sh
git clone --depth 1 https://github.com/sorelferris/awesome-scripts.git
node awesome-scripts/skills/beautiful-mermaid/install.mjs --with-rules
```

安装器使用锁文件下载匹配当前平台的依赖，生成一张临时测试图，检查 PNG、SVG 和 MMD 三种输出。安装完成后可以离线渲染。

| 项目 | 行为 |
| --- | --- |
| 安装位置 | 复用 `$skill-installer` 已安装的同版本目录。从仓库直接安装时，默认放在 `~/.agents/skills/beautiful-mermaid/`。 |
| 可选的全局规则 | 将 [绘图规则](mermaid-rules.md) 追加到 `~/.codex/AGENTS.md`。原有指令保留，已有 Mermaid 规则或全局覆盖文件生效时提示手动合并。 |
| 图片与源码 | 默认保存在 `~/.codex/visualizations/mermaid/` 下的独立目录。若设置了 `CODEX_HOME`，全局指令和输出位置中的 `~/.codex` 会替换为该目录。 |
| 配色 | macOS 默认跟随渲染时的系统外观，其他系统默认浅色。可以在请求中指定深色或浅色。 |

## 常见问题

- **技能没有出现**。重新打开 Codex，再输入 `$beautiful-mermaid`。可对照 [Codex 技能说明](https://learn.chatgpt.com/docs/build-skills) 检查技能目录。
- **依赖未装好**。确认 `node --version` 和 `npm --version` 均正常。在技能的 `scripts/` 目录运行 `npm ci --include=optional --ignore-scripts --no-audit --no-fund`，再回到技能目录运行 `node install.mjs` 验证。
- **中文显示不完整**。确认系统安装了中文字体，如思源黑体或 Noto Sans CJK SC。已在 Apple Silicon Mac 上验证，Windows 与 Linux 尚未实机测试。
- **切换版本或卸载**。安装程序会保留不同版本的同名目录。先将旧目录移到技能目录之外备份，按需重新安装。卸载时可同时移除全局指令中由本技能追加的“Mermaid 图表”小节。

图表布局由 [Beautiful Mermaid](https://www.npmjs.com/package/beautiful-mermaid) 生成，PNG 由 [resvg-js](https://www.npmjs.com/package/@resvg/resvg-js) 渲染。
