# 项目快照

0.4 优先读取当前副本 .git/cg-local/board.html，其次读取项目根的 board.html。只在本机目录使用。向上查找已登记项目，到独立 Git 根为止。没有看板时只显示模块和缓冲区。
在可信的独立副本运行 python cg.pyz mirror --repo . --enable，重开客户端。通过 cg 在本副本写入时更新，拉取外部改动后用 mirror --repo . 刷新。文件监听受客户端排除规则影响。
在领按有效认领署名去重，未连接会话进程。成员按最紧急状态归类，依次为到期、待确认、等待、推进。成员详情仍列出逾期任务。

在项目根按需生成 board.html。面板只读取标准快照内的 JSON，不运行 HTML。请仅向有权查看历史的成员提供文件。缺文件、链接、超过 16 MiB 或解析失败时不沿用旧数据。

    python cg.pyz board --repo . --html board.html

显示的是上次导出时的记录。时钟可让任务转为待确认或核查接管。刷新面板只重读磁盘。更新 Git 后需要重新导出。重要决定先核对最新版本。完整看板在浏览器中打开受信任的本地生成文件。

## VS Code

从发布页下载并核对校验和，运行 code --install-extension common-ground.vsix。打开本地可信工作区。资源管理器中的 Common Ground 可展开任务、证据和阻塞项。每个工作区根目录单独显示。标题栏可手动刷新。卸载用 code --uninstall-extension TOMUIV.common-ground-desk。

## OpenCode 终端

核对校验和后解压 common-ground-opencode.zip。把解压出的 common-ground 目录的绝对 file URI 加入 cli.json 的 plugins 数组。示例为 file:///D:/Tools/common-ground。保留其他条目。在项目根启动独立本地客户端。首页显示分组计数，会话侧栏提供任务摘要。仅当当前会话目录与启动目录一致时显示。卸载时移除该条目并重开客户端。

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

node test.mjs 检查状态分类、时钟和文件读取。host-test.cjs 供 VS Code 扩展测试宿主使用，工作区指向 demo.py 创建的演示仓库。终端需另查插件加载、实际渲染和重导出后的时间变化。
