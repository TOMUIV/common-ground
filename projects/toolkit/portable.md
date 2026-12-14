# 单文件接入

## 持续维护

开工先看 layout start 的 maintenance。改目录和交付前重新预览。只处理认领范围，补齐说明、输入版本、复现步骤和证据。把不确定项和下一步写在交接记录里。

新建项目默认启用交付检查。已有项目可在 maintain 预览和应用时都加 --enable-checks。启用前核对存量任务名。submit 和 accept 会核对当前工作副本的目标模块、非空说明和索引链接。CLI 和 MCP 走同一检查。其他模块有待办时可继续。此检查不验证文档语义、历史提交或直接 Git 写入。没有会话时不会自动改文件。

    python cg.pyz maintain --repo .
    python cg.pyz maintain --repo . --module report --purpose "汇总已核对的统计结果"

第一条检查已接入的项目。发现 projects 下有非空 README.md 或 README 的新模块时，列出登记建议。第二条可创建模块并写入你提供的职责。已有目录可用 --module 名称=相对路径。指定模块只登记该项。已有说明不会被覆盖。

优先使用非空 README.md，其次是非空 README。两者都无内容时，明确提供 --purpose 可补写空白说明。

核对 added、changes 和 review。在原命令末尾加 --apply TOKEN，替换为预览返回的 token。然后不带模块再查一次。changes 为空表示索引已更新，review 仍须逐项说明。目录名含空格时显式指定模块名。移动、改名、退役和缓冲文件另行核对。

只更新 .cg/project.json 和 projects/_index.md 中的生成段，保留旧备注。完整匹配旧模板的模块清单会升级。不要在生成段内写备注。项目内并发维护使用 .cg/maintain.lock，不能跨机器加锁。单文件替换，中断后检查已写文件，确认没有在途操作再处理残留锁并重跑预览。

## 项目文件与交接

以下用新版便携包。源码运行时把 python cg.pyz layout 换成 python projects/toolkit/scripts/layout.py。

    python cg.pyz layout create --repo ALS --module data --module analysis --module report
    python cg.pyz layout adopt --repo Existing --module analysis=src --module report=docs

二选一。先预览，核对目录和保留项后在原命令末尾加 --apply。新建只接受空目录或新路径，按需执行 git init。已有项目原地登记，不搬文件，不改已有 README.md 和 AGENTS.md。保留旧规则时需核对其中是否已有开工指引。接入不会创建提交、协作分支或发布远端。

.cg/project.json 是模块名到目录的映射。任务目标用 模块名/交付物。已接入后通过评审修改映射，重跑同一接入命令不会重写文件。入口和索引需随项目提交。首次协作另按下文初始化。

    python cg.pyz layout audit --repo ALS
    python cg.pyz layout start --repo ALS --by Lin
    python cg.pyz layout brief --repo ALS --summary
    python cg.pyz layout brief --repo ALS --impact DATA

audit 浅查根目录、projects、buffer 和登记的模块入口。对外部仓库和链接提示人工核对。结果为 JSON，audit 数组非空表示有待核对项。不会检查所有深层文件。

start 供新会话开工。先读入口与模块映射，再看未登记的目标、当前任务和本人收件箱提示。已验收任务在分组内只计数。无待办原因的已完成历史单列数量，完整记录用 inbox 和 log 核对。没有协调快照时仍给出入口和下一步。命令只读本地记录。

brief 只读本地 Git 快照。有 origin 时用已缓存的 origin/coordination。time 是读取时间，tip 标识实际版本。需要最新信息时先运行 board 刷新。模块路径按当前工作副本解析，未映射时为 null。

--summary 只列状态与任务号。--impact 包含指定任务及沿 needs 传递的下游，便于查找受影响的组。它不会自动发消息。已验收仅指协作记录，引用前仍需核对原件和分支。未登记的文件依赖无法自动推断。

## 整理 buffer

    python cg.pyz intake --repo ALS analysis-table.csv
    python cg.pyz intake --repo ALS analysis-table.csv --module analysis --role input

第一条仅根据文件名和后缀提示。结合任务、来源和授权确认用途。input、script、evidence、candidate 分别进入模块的 data、scripts、results、output。已批准共享的输入用 --role shared，省略模块，进入 shared/references。受限原件不放入共享目录。

第二条列出源摘要、目标和状态。仅 ready 可在原命令末尾加 --apply 和本次 token。duplicate 表示目标目录内已有相同内容。conflict 表示同名内容不同。inspect 需核对路径。改名、换版或改变用途后重新预览。

仅复制单个文件，保留 buffer 原件，不提交、不发布、不改变验收状态。记录来源、摘要和目标，交接时引用该记录。索引或目标目录存在并发改动时再次核对。

## 跨组交接

    python cg.pyz team --repo . --group report
    python cg.pyz team --repo . --ack RECEIPT --by Lin --note "已核对输入，报告第三图需重算"

用目标的第一个路径段分组。不指定 --group 时查看所有组。已有 origin 时显式加 --origin 读取共享记录，确认会推送。离线用 layout start 查看 teamUpdates。通知从任务历史计算，无需运行服务。

每个接收任务对同一来源只显示最近一条重要变化。提问、裁决、重开、验收、退回和撤回沿登记的依赖传递，多条路径合并。用 log 查看此前细节。普通留言留在本任务。未登记的跨组影响仍需主动留言。

接收人先核对来源、版本和适用范围。用当前通知的 receipt 留下影响说明。通知只能由有署名的当前负责人确认，认领轮次或来源变化后需重新读取。未认领时等待接手。验收后只追踪新的上游变化。确认留言只标记沟通，不会解除阻塞、刷新证据或替代验收。普通 Git 署名依赖成员守约。

## 客户端内看板

在会话中说「看团队」「查看模块 report」或「查看成员 Lin」。Agent 用 panel 读取本地协作记录，在会话内直接列出成员、决策、风险和待验收项。

    python cg.pyz panel --repo .
    python cg.pyz panel --repo . --member Lin
    python cg.pyz panel --repo . --module report
    python cg.pyz panel --repo . --task T1

按 nextOffset 继续加 --offset 读下一页。各页需核对 tip。projectCounts 为项目总量，matching 为筛选后的任务数。没有协作分支时只报告索引。
按成员查会列出其负责、待验收和已验收的任务，排除已释放的认领。在领人数仅统计未过期的认领署名。

在已有本地协作记录的独立副本中，核实 .git 不对外共享后可运行

    python cg.pyz mirror --repo . --enable

客户端数据缓存存于 .git/cg-local/status.json，包含当前任务，不复制历史和附件。启用后本副本通过 cg 写入协作记录时刷新。没有常驻进程。
从其他副本同步后运行 mirror --repo . 重建，只读本地引用。有 origin 时使用缓存的远端协作分支。
关闭时在没有写入的情况下移走这份缓存。刷新失败不撤销已完成的协作写入。旧版导出不再更新。

## 旧版手动导出

仅在用户明确要求时使用。

    python -I -X utf8 cg.pyz desk --repo . --open

省略 --open 时只打印临时地址，可由当前设备的浏览器打开。地址带随机路径，请勿转发、写入仓库或贴入共享会话。服务只监听 127.0.0.1，只读本地 Git。只在可信仓库启动。

前台页面每 15 秒查一次版本。存在 origin 时读取本机 origin/coordination 缓存，需先用 board 获取远端进度。筛选、展开或填写草稿时，新版可另开标签页核对。旧页仍可导出草稿。手动刷新或关闭页面会丢失未导出的内容。

服务在 180 秒没有有效请求后退出。页面隐藏时停止定时请求。--idle 可选 30 到 3600 秒。需要长期离线查看时生成 board.html。答复仍走导出、预览、核对和提交流程。

## 协作分支

准备 Python 3.10 以上、Git 和已配置提交署名的仓库。使用团队核对过摘要的 cg.pyz。
工具放在仓库外。下面从项目根运行，把路径和署名换成实际值。

python -I -X utf8 D:/Tools/cg.pyz board --repo .
python -I -X utf8 D:/Tools/cg.pyz inbox --repo . --by Lin

新项目首次建本地协调分支才运行下一条。已有共享分支直接读看板。
python -I -X utf8 D:/Tools/cg.pyz init --repo .

有 origin 时，先经授权发布 coordination。后续协作写入会推送。
每人使用独立克隆。只读 MCP 用以下命令。访问 origin 另加 --origin。
python -I -X utf8 D:/Tools/cg.pyz bridge --repo D:/demo --actor Lin

开发加 --mode work，复核加 --mode review。各会话分别配置，勿共用署名。
看板加 --html board.html。receipt、decide、results 放在 cg.pyz 之后，参数见各自 --help。
批量答复先预览。工具不含模型、凭据或常驻服务。
签名答复用 authority，另需支持 -Y 的 OpenSSH 和仓外可信授权表。见 authority.md。普通命令不会强制验签。
预览和应用均加 --embed 可把原件和签名放入 Git 历史。所有历史读者可见。默认分开交接。
多次提交一起接收时用 guard --since 可信起点 --until 新终点。默认只收线性历史。离线复核合并可加 --allow-receipts，见 authority.md。

# 给成员的约定

开工读 inbox 和 board。先检查重复目标和依赖，再认领。
并行时只报告自己核实的范围。结束前刷新看板，注明检查点。
交付附文件或完整提交号。另一位成员读原件、复算再验收。
遇到阻塞暂停使用。核查过期、授权和在途作业后才能接管。

# 从源码构建

在 Common Ground 根目录运行。输出用新路径。
python projects/toolkit/scripts/portable.py cg.pyz

核对打印的 SHA-256。发布者另行提供可信摘要。复制整个文件即可。

核查 Git 交付的当前版本时，在 receipt 命令后加 --branch main --require-tip。
different-tip 表示本地分支已超出该候选。不要把祖先的验收结果直接用于当前版本。

# 给轻薄本的成果页

python -I -X utf8 D:/Tools/cg.pyz results --repo . --branch release --require-tip 成果.html 任务号=完整证据

向轻薄本导出时，可在文件名前加 --require-current。
成果或任一上游在本轮提交后又有裁决，或缺少匹配的提交记录时，隐藏该成果。仅澄清也会隐藏。
需重新导出并等待同步。离线旧页不会自动撤回。

工作站上指定一人写入。分支名、任务号和选中的成果须可分享。只同步 HTML。
每次列出所有要保留的成果。所选任务或上游的 Git 提交与本地分支顶端不符时隐藏该项。
纯附件链不受分支限制。代码或协作状态有变后重新导出。离线页面可能过时。
不要选 coordination。与协作顶端相同的提交也不能作为成果发布。
