# 参与贡献

先搜索现有 [Issues](https://github.com/wudi341/SHUCampusGuard/issues) 和 [PR](https://github.com/wudi341/SHUCampusGuard/pulls)。一个 PR 尽量只解决一个可复现的问题。文档改进也欢迎。

## 本地验证

在 Windows 上使用 Python 3.10 或更高版本，以及 Node.js 20 或更高版本。在源码根目录执行：

```powershell
python.exe -B -m unittest -v test_guard test_status
node.exe test_extension.cjs
```

这两条命令使用合成数据和临时目录，无需安装守护程序或登录校园网。Windows CI 也使用这两条命令。安装后的“一键自检.cmd”还会检查个人电脑上的本地文件，不适合作为 CI 入口。

## 提交前检查

- 行为修改请附回归测试，说明改动前后的可见差异和没有验证的部分。
- 测试请使用虚构数据，不向真实认证页面提交表单。不要提交运行目录、浏览器配置、完整日志或截图中的个人信息。
- 保持用户可随时停用或移除程序。更改网络请求、权限或本地存储时，请同步更新[隐私说明](PRIVACY.md)。
- 使用 AI 辅助时，建议说明涉及的部分及实际验证方法。提交前请确认自己理解修改内容。
- 请确保你有权按项目的 [MIT 许可](LICENSE) 提交相关内容。

涉及敏感信息时请先阅读 [SECURITY.md](SECURITY.md)。
