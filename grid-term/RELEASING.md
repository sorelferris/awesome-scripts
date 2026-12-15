# 发布 grid-term

[GitHub Actions](https://github.com/sorelferris/awesome-scripts/actions/workflows/grid-term.yml) 在与 grid-term 有关的 PR 和 main 提交上构建并测试。只有推送形如 `grid-term-v0.1.0` 的版本标签才会发布。其他工具的标签不会触发这个流程。

## 首次绑定 PyPI

在 [PyPI 的 Publishing 页面](https://pypi.org/manage/account/publishing/) 添加 GitHub Pending Publisher。以下字段对应 [工作流](../.github/workflows/grid-term.yml)。

| 字段 | 填写内容 |
| --- | --- |
| PyPI Project Name | `grid-term` |
| Owner | `sorelferris` |
| Repository name | `awesome-scripts` |
| Workflow name | `grid-term.yml` |
| Environment name | `pypi` |

首次发布成功后 PyPI 会创建项目并保留绑定。无需在仓库中保存 PyPI API Token。建议在 GitHub 仓库的 Environments 设置中将 `pypi` 的部署来源限定为 `grid-term-v*` 标签。[PyPI 首次发布说明](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

## 发布一个版本

1. 更新 [版本号](src/grid_term/__init__.py) 中的 `__version__`，采用 `主版本.次版本.修订号` 格式。将改动合入 main，确认测试通过。
2. 在仓库根目录切换到需要发布的提交，运行以下命令。标签从当前提交的版本号生成。

```bash
version=$(git show HEAD:grid-term/src/grid_term/__init__.py | sed -n 's/^__version__ = "\(.*\)"$/\1/p')
test -n "$version" && git tag "grid-term-v$version" && git push origin "refs/tags/grid-term-v$version"
```

3. 查看 Actions。构建任务会核对标签与 wheel、源码包的版本，Linux 和 macOS 测试安装同一个 wheel。通过后，独立任务分别将这两个文件上传到 GitHub Releases 和 PyPI。最后一个任务从公开索引安装指定版本并检查命令行。

若首次发布因尚未绑定 PyPI 而失败，完成绑定后在该次 Actions 运行页面选择 **Re-run failed jobs**。已发布的版本不能覆盖，修正代码后应使用新版本号。
