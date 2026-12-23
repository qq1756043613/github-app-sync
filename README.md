# github-app-sync

一个用于 Antigravity / AI Agent 的通用 Skill：为轻量 Windows 本地软件（Node / Python / 独立 EXE / 静态 HTML 等）一键配置 **GitHub 多电脑发布与自动升级** 工作流。

## 包含能力

- 自动生成并合并 `.gitignore`，严格隔离程序代码与个人数据/本机缓存
- 生成纯 ASCII + CRLF 壳脚本 `发布更新.bat` 与 `更新程序.bat`（规避 Windows `cmd.exe` UTF-8 中文断行乱码）
- 底层使用 Windows 原生 PowerShell（UTF-8 BOM）脚本 `sync-scripts/app-sync.ps1`，零额外运行时依赖
- 更新前自动安全关闭运行中的程序进程（防 `.exe`/`.dll` 占用），拉取后自动重启
- 自动生成跨盘符自适应的 `创建桌面快捷方式.vbs`
- 内置「双仓库分离（程序仓库 + 个人数据私有仓库）」设计参考

## 在新电脑上安装此 Skill

将本仓库克隆到 Antigravity 全局 Skills 目录即可自动生效：

```powershell
git clone https://github.com/qq1756043613/github-app-sync.git "$env:USERPROFILE\.gemini\config\skills\github-app-sync"
```

安装后，在任意新项目中直接对 Agent 说：
> 用 `github-app-sync` 帮我给这个项目配上多电脑 GitHub 发布和更新脚本
