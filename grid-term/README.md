# grid-term

Open a grid of independent terminal windows with one command. Give each window its own working directory and optional startup command. Run it again to restore the layout and reopen only the missing windows.

Requires Python 3.9+ and either GNOME Terminal on X11 or macOS Terminal.app.

```bash
pip install grid-term
grid-term --config
grid-term
```

## 快速上手

直接运行 `grid-term`，默认在主屏幕上打开四个独立的空白终端，起始目录为家目录。布局完成后程序退出，窗口可以自由移动和关闭。

运行 `grid-term --config` 可设置窗口数（1–16）、每行列数、每个窗口的启动命令和工作目录。Linux 还可以指定缩放。按回车保留方括号里的值，命令留空会打开普通 Shell。输入单个 `-` 清除已保存的命令。最后预览布局并确认保存，随时可按 Ctrl+C 取消。

例如，把前两个窗口的命令设为 `abtop` 和 `btop`，其余留空，就能得到下面的布局。请先安装所用的监控工具，或换成自己的命令。

| 左列 | 右列 |
| --- | --- |
| ① `abtop` | ② `btop` |
| ③ 空白 Shell | ④ 空白 Shell |

**每个新窗口只运行一次命令。** 命令退出或失败后仍会保留交互式 Shell。再次运行会重新排列这套窗口，补开已关闭的窗口，保留其他会话。改了命令、目录或缩放后，关闭对应窗口再运行即可生效。减少数量时，工具会保留多出的窗口，避免中断任务。

## 为不同工作场景保存布局

```bash
grid-term --config -p dev    # 创建或编辑 dev
grid-term -p dev --dry-run   # 只看行列、目录和命令
grid-term -p dev             # 打开 dev
grid-term --list             # 列出所有方案
grid-term --help
```

不指定 `-p` 时使用 `default`。名称支持 1–40 个英文字母、数字、下划线和连字符。自动列数取窗口数平方根向上取整，最后一行的窗口会平分整行。例如 5 个窗口排成上 3 下 2，也可以指定两列排成 2、2、1。

## 分享一套配置

```bash
grid-term -p dev --export > dev.json
grid-term -p shared --import dev.json
grid-term -p shared
```

导出只包含所选方案。导入时会先显示内容、检查目录并请求确认，导入本身不会执行命令。可以把下面的内容保存成 `monitor.json`，用 `grid-term -p monitor --import monitor.json` 导入。

```json
{
  "columns": 2,
  "windows": [
    {"command": "abtop"},
    {"command": "btop"},
    {},
    {}
  ]
}
```

每个窗口可加 `"cwd": "~/project"`。目录须存在，建议使用 `~` 或绝对路径。预设命令支持管道和引号，由交互式 Shell 执行。命令中的环境变更只在该命令运行期间生效。若登录后找不到程序，试试完整路径。

**只导入你理解并信任的命令。** 配置、导出文件和终端历史可能包含命令原文。请勿把密码或令牌写入命令，分享前检查个人路径。所有方案保存在 `~/.config/grid-term/config.json`，支持 `XDG_CONFIG_HOME`。

## 登录桌面后自动启动

默认关闭。先手动运行一次确认布局和权限，再按需启用。一次只会注册一套方案。

```bash
grid-term -p dev --autostart on
grid-term --autostart status
grid-term --autostart off
```

登录项使用当前 Python 解释器的绝对路径。移动虚拟环境后请重新开启，卸载前请关闭。Linux 使用用户目录下的 XDG 自启动项，macOS 使用用户级 LaunchAgent。启用后在下次图形登录生效，不会修改系统的自动登录设置。

## 平台说明

- **Linux** 需要 GNOME、X11 和 GNOME Terminal。Ubuntu 如缺少终端可运行 `sudo apt install gnome-terminal`。默认按主屏逻辑分辨率自动缩放，2560×1440 对应 90%，自动范围为 60%–180%。手动缩放输入 `0.9` 表示 90%。窗口过多、字体过大或终端最小尺寸过大时可减少列数或降低缩放。
- **macOS** 使用自带 Terminal.app，建议使用默认的 zsh 或 Bash。首次运行可能需要在“系统设置 → 隐私与安全性 → 自动化”中允许控制终端。保留原有字体，窗口边缘可能因字符宽高取整而有小缝隙。
- **Wayland 和 Windows** 暂不支持开窗。在没有图形桌面的环境中仍可使用 `--config` 和 `--dry-run`。
- 如果系统 Python 限制直接安装软件包，可以在虚拟环境中执行安装命令，或使用 `pipx install grid-term`。
