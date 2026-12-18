# 客户端内看板

OpenCode 和 VS Code 直接读本地 .git/cg-local/status.json 和项目索引。在独立 Git 根停止查找。无协作缓存时只显示模块和缓冲区。
在可信的独立副本运行 python cg.pyz mirror --repo . --enable，重开客户端。通过 cg 在本副本写入时更新，拉取外部改动后用 mirror --repo . 刷新。文件监听受客户端排除规则影响。
在领按有效认领署名去重，未连接会话进程。成员按最紧急状态归类，依次为到期、待确认、等待、推进。成员详情仍列出逾期任务。

时钟会让任务转为待确认或核查接管。重要决定先核对 Git 版本。缓存只供本机授权成员使用。

## Codex

本机摘要仅是按需的只读投影。只有用户或项目明确要求时，Agent 才运行一次 panel --desktop --repo 项目根 生成摘要（一次性退出，不得常驻或每会话自动拉起），并按需要把返回路径交给 open_in_codex 在右侧打开。面板依赖客户端的文件预览和刷新能力；用户关闭后不要自动重开。

摘要位于 ~/.common-ground 下按项目路径区分的目录。包含任务标识、目标和负责人，请保留在本机。本副本用 cg 写入协作记录后会更新。到期或外部同步后需重新读取。若手工编辑过摘要，工具会停止覆盖。关闭标签不影响文件更新，移走生成的文件可停止自动更新，直到下次生成。

安装 common-ground 后，在项目会话里说「看团队」「看成员 Lin」或「看任务 T1」。也可以将仓库 skills/cg/SKILL.md 复制到空闲的 ~/.codex/skills/cg/SKILL.md，在新会话用 $cg。已有同名 Skill 时保留原文件。移除时仅移走自己安装的副本。

Skill 用已安装的 cg.pyz panel --repo 项目根 直接读取本地 Git，按需在聊天中回答，不依赖缓存或侧栏。跟踪分支可能落后于远端。

## VS Code

从发布页下载并核对校验和，运行 code --install-extension common-ground.vsix。打开本地可信工作区。资源管理器中的 Common Ground 可展开任务、证据和阻塞项。每个工作区根目录单独显示。标题栏可手动刷新。卸载用 code --uninstall-extension TOMUIV.common-ground-desk。

## OpenCode 终端

会话右栏的 Common Ground 与 Context 共用主题和排版。模块、缓冲项各占一行。有快照时显示在领人数与非零的待决策、风险、待复核项。缺少快照时只显示索引和提示。点击摘要可查看详情。

首页和输入区不显示摘要。窄屏时跟随系统侧栏收起，可用 OpenCode 自带的侧栏开关展开。

输入 /cg，在客户端内搜索并选择状态、成员、模块和任务。Enter 展开，Esc 返回。会话中用 /cgpanel 打开团队面板，按 Esc 关闭，按 Enter 进入详情菜单。仅显示当前目录的项目信息，不向模型提交请求。

核对校验和后解压 common-ground-opencode.zip。把解压出的 common-ground 目录的绝对 file URI 加入 cli.json 的 plugins 数组。示例为 file:///D:/Tools/common-ground。保留其他条目。在项目根启动独立本地客户端。仅当当前会话目录与启动目录一致时显示。卸载时移除该条目并重开客户端。

## 终端和 Claude Code

解压 common-ground-terminal.zip。终端或有命令权限的 Codex 可以运行下列命令。需要 Node.js 18 以上。输出只有快照时间、版本短号和分类计数。

    node "/opt/common-ground-terminal/status.mjs" .

Claude Code 可选用[状态栏](https://code.claude.com/docs/en/statusline)。从项目根启动。按实际安装位置替换绝对路径，使用可信 Node 可执行文件。在个人 settings.json 合并这一项，已有状态栏时保留原设置。

    {
      "statusLine": {
        "type": "command",
        "command": "/usr/bin/node \"/opt/common-ground-terminal/status.mjs\" --claude"
      }
    }

从启动目录向上查找本地项目，在独立 Git 边界停止，不执行项目代码。状态栏刷新由客户端控制。移除时恢复原设置。Codex 通过终端或 Skill 展示，没有内嵌侧栏。

## 核验

在本目录运行 python package_views.py dist，输出到新目录。各包只包含各自的入口、必要元数据和读取快照所需的代码。开发时可用 Code 的 --extensionDevelopmentPath 指向本目录。

node test.mjs 检查状态分类、时钟和文件读取。host-test.cjs 供 VS Code 扩展测试宿主使用，演示仓库先启用 mirror。终端需另查插件加载、菜单和到期显示。
