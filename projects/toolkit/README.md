# 看板

会话结束后核对交付。先从开工前的 board --json 保留完整 tip。

python projects/toolkit/scripts/receipt.py T1 --repo 项目路径 --by Lin --since 开工前的tip

只核对指定成员在检查点后提交的当前仓内附件。submitted 待审，accepted 已验收。两者退出码为 0。
missing 没有匹配提交，superseded 已退回或替换，held 暂停使用，external 需要另查外部证据。退出码为 1。
其他非零退出码表示核验失败。先查任务和在途工作，不能据此直接重跑。
署名不证明身份。附件存在也不能证明读过原件或结果正确。有远端时会刷新跟踪分支。

核对 Git 提交时加 --branch main，按实际本地分支名替换。off-branch 表示分支历史不包含候选。
需要完整候选号、可解析的基线和不超过 64 KiB 的普通文本差异。输出分支快照和差异摘要。
只检查本地历史。远端是否同步、后续是否撤销和实际效果需另查。

只想试用时，运行 python projects/toolkit/scripts/demo.py ../practice。
打开 ../practice/board.html，点待决策，展开任务。筛选会保留草稿，刷新会丢失。
默认仅留言。确认输入不变才关闭问题。修改输入时留言并按下文重开。
下载包含所有已填写的答复。文件中有原问题和答复，按项目权限保管。

python projects/toolkit/scripts/decide.py 答复.json --repo ../practice --by Lead

先核对仓库、署名、问题和处理方式，再给原命令追加 --apply 和预览码。
正式使用时改为项目根路径。有 origin 会推送协调分支。署名和预览码不验证身份。
任一任务或上游有新记录就整批退回。重新生成看板后核对再填。
提交后刷新看板。提问人用 inbox 查答复。

接入 MCP 客户端见 mcp.md。默认只读。
review_queue.py 检查本地证据可读性。receive.py 用于导入已核验的离线意见。用法见 mcp.md。

在项目根运行。下文 cg 代表 python projects/toolkit/scripts/cg.py。
示例中的姓名、任务号、轮次和版本按实际替换。

cg board
cg log T1
cg new T1 --by Lin --goal map/unit --required-base v2 --note 核对计价单位
cg claim T1 --by Lin --epoch 0 --base v2 --note 查报价原文
cg progress T1 --by Lin --epoch 1 --note 原文第3行按人计 --check 10 --ttl 30
cg note T1 --by An --epoch 1 --note 前端等待核对
cg submit T1 --by Lin --epoch 1 --base v2 --evidence rev-a --note 见候选
cg accept T1 --by An --epoch 1 --base v2 --evidence rev-a --checked --note 已复算

# 例外

提交者可用 withdraw 撤回待审稿。附当前 --epoch、--base、--evidence、--by 和 --note。
撤回后重新认领、提交并独立复核。历史记录保留，旧轮次的复核意见不能用来验收新候选。

handoff 沿用 progress 参数并释放任务。写清检查点。
接管前用 board --json 保存完整 tip。核查到期、授权、在途作业和未同步成果。
take 沿用 claim 参数，另加 --checked --since 核查时的完整tip。旧命令需更新。
本任务或任一上游有新记录时重新核查。无关更新不影响接管。
检查点只覆盖协作分支，外部作业和本地未提交文件仍需另查。
return 沿用 accept 参数并写明退回理由。
复查和有效期单位为分钟，默认 15 和 45。progress 会重新计时。

# 回来先看什么

cg inbox --by Lin --json
cg inbox --by Lin --since 上次读完的完整提交号

首次列出本人在做的全部任务和关联更新。之后按 tip 筛选增量。普通消息每项展示最近三条，更多看 log。
active 表示在做。resumed 表示上次查看时受阻，同一轮现在可以继续。按 needs 核对上游原件。
阻塞、到期和待决策一直显示。无后台、无已读写入。只在读完全部页后自行保存 tip。
旧检查点失效时重新查看全量。改名或更换成员后不要沿用旧检查点。
带 --since 时，认领后上游的当前轮次有新裁决，即使已解除阻塞也会通知下游负责人和已验收项的复核人。
upstream-decision 表示有上游裁决。已有暂停、恢复等提示时保留原提示，另附 upstreamDecisions。
每个来源列出裁决数和最新答复前 200 个字符。changes 只计本任务的更新。看 log 来源任务号 核对完整历史。
首次全量读取只给原有条目附加裁决。提示不替代核对原件，也不会自动撤销成果。
个人视图按当前责任人、已验收项的复核人、提问人及转交记录筛选。找新任务仍看 board。

pause 暂停旧工作。hold-review 暂停验收。hold-release 暂停使用成果。wait 等依赖。
临时问题先等决定。确定换版才交接或重开。decision-pending 交有权成员裁决。
check 需要复查。expired 停止写入。rework 提醒原作者重新核查，认领前先看最新记录。

# 存储

每次操作在 coordination 的 events.jsonl 追加一条记录。无需切换分支。
无 origin 时只更新本地引用。有 origin 时读取远端，写入会推送协调分支。
首次联网前经授权发布 main 和 coordination。每人独立克隆。
0.6 的 CLI 和 MCP 仅在无关任务追加时重试。最多尝试六次，45 秒后不再开始新尝试。
同项或上游有新记录时，刷新后重判。回执不明先查提交号，避免重复交付。
仅支持单个读写一致的 origin。禁止强推。时钟、身份和证据由团队核实。
每个成员使用独立副本。并发越高，单一分支等待越长。小组应合并零碎进展。
目标忽略大小写、兼容字符与多余空格。同义请求仍需查重。

# 接入现有项目

在每个命令后加 --repo 和目标 Git 根目录。工具留在本仓即可。
首次用 cg init --repo 路径 创建独立本地协调分支。不会改项目文件。
已有远端协调分支时直接读看板。新建分支需要获准发布后团队才能看到。
有 origin 时每次写入都会推送。仅本地演练请使用无远端的仓库。
cg board --json 供其他客户端按需获取快照。

# 依赖

发布任务时用 --required-base 指定输入版本。认领和交付必须匹配。交接不改变版本要求。
任务未指定时按原始要求核对输入。tip 是协调记录的检查点，不代表输入版本。

创建任务时加 --needs T1 T2。只能引用已有任务。
认领时固定上游轮次。未验收或失效的依赖会阻止认领、提交与验收。
来源变化时独立复核人用 reopen 重开旧成果，参数同 accept。
先更新上游，再按依赖顺序重做。活动任务用 handoff，待审用 return，已通过用 reopen。
旧任务默认没有依赖。工具无法自动发现外部文件已变。
reopen 可加 --next-base v3。接手者必须以该版本认领。

# 文件交接

cg submit T1 --by Lin --epoch 1 --base v2 --file report.sql --note 修正缺价处理
cg get T1 --epoch 1 --out review.sql

用 --file 替代 --evidence。上限 1 MiB。提交返回 sha256 摘要。
接收端只写新文件。先核对内容，再用原摘要作为 accept 的 --evidence。
可给 get 追加 --evidence 和预期摘要。轮次或摘要变化时取回失败。
待审和已通过的文件均可读取。阻塞和过期候选保留在历史里。
文件会进入协调分支的 Git 历史。私密资料用已有授权渠道，仓库只留版本引用。
裸仓库含 origin 时工具拒绝连接。复制实验从空仓库 fetch 固定版本。

# 决策和看板

HTML 看板的“可引用成果”按协作记录筛选，沿用 results --require-current 的裁决规则。还需核对原件和分支。
“已验收待核对”归入“需处理”。完整看板列出来源。单项看板只提示回到完整看板，不额外列出间接来源。
旧验收意见留在交接记录里。该提示不改变任务状态、命令行或 JSON 的 usable 字段。
看板含历史记录，只给项目成员。向其他设备分享选定内容用 results。

cg ask T1 --by Lin --epoch 1 --note 选哪个版本
cg resolve T1 --by An --epoch 1 --question 选哪个版本 --note 保留v2 --checked
cg board --html board.html

待决策事项暂停本项提交和验收，并阻止下游引用。仅获授权的成员可记录决定。
直接 resolve 和 decide 依赖团队自律。--checked 只记录声明。需要接收方验证时用 authority，见 authority.md。
若决策改变输入，先重开受影响的任务。决定本身不会改动候选。
看板包含所选任务的历史。文件仅按授权分享。重新导出后刷新页面。
cg board T1 --html single.html 只导出单项。快照不联网。

# 离线成果页

在项目根目录运行。用 board --json 查完整 evidence。
python projects/toolkit/scripts/results.py 成果.html 任务号=完整提交号 另一任务号=sha256:完整摘要

每次给出全部选择，最多 32 项。只选允许分享的任务、标题和正文。
已验收且依赖有效时，当前 HEAD 可达的提交显示标题，UTF-8 附件显示全文。
暂停、换版或未核实的项目只显示任务号和状态。讨论、日志和未选任务不导出。
页脚记录上次生成页面时的协作版本和该版本末条记录时间。
展示内容相同时不更新页脚或重写文件。它不能证明最近一次核查时间。
保留手工改过的文件。旧版页面首次导出会更新一次。

指定一个工作站写入。可把单个 HTML 放在已有的私有同步目录。
状态变化后重新导出，等同步完成再刷新。导出失败或离线时旧副本仍在。
导出前后核对版本，不能保证跨设备即时撤回。不要用它分享需随时撤销的资料。

# JSON 交付

新建任务时可加 --json-fields "yuan=int,end=str,ok=bool"。不指定时沿用原流程。
键名为 1 到 48 位 ASCII 字母、数字或下划线，首位不能是数字。最多 32 个键。
三种类型分别是整数、字符串和布尔值。全部必填，次序不限。不得增加或重复键。
交付一个 UTF-8 JSON 对象。命令行用 submit --file。外部编号不能代替附件。
字段要求随任务保留。退回后可重交。需要修改字段要求时新建任务并核对下游依赖。
提交和验收均使用新版工具。旧版写入或直接改 Git 能绕过检查。
字段检查只看结构。金额、时间和业务含义仍要复核。

# 会话突然退出

先核对在途写入。用 receipt 查交付，再读 inbox 和 board 核对轮次、归属和依赖。
missing 只说明检查点之后没查到该成员的提交。确认原会话停止、仍持有有效认领后再继续。
submitted 时交给复核者，accepted 时核对成果。其余状态先查任务历史，避免重复提交。
认领和提交回执丢失的实验见 projects/benchmark/output/crash.md。

# 分支版本

receipt 加 --branch main 时，candidateAtTip 表示候选是否恰好等于本地分支顶端。
默认允许候选是祖先。已验收的祖先不能证明后续版本正确。
需要完全一致时同时加 --require-tip。祖先返回 different-tip，历史不含候选返回 off-branch，均以 1 退出。
仅检查读取时的本地提交。不会检查工作区、远端分支、部署环境或锁定后续写入。

# 成果页的代码版本

results 默认允许 HEAD 历史中的提交。加 --branch release 可指定本地分支。页面会显示分支名。
可独立加 --require-current。所选成果和每个上游都须有本轮匹配证据的提交，且各自提交后没有新裁决。
按协作记录顺序判断。同秒、验收前或仅澄清的裁决也算，留言不算。缺记录就隐藏，不改变任务状态。
裁决指 resolve。提问、退回 return、重开 reopen 或未知动作都会清除旧提交的有效标记。
本协议没有 withdraw 命令。撤回已验收结果用 reopen。验收 accept 只确认有效提交，不会恢复失效标记。
确认裁决影响后按依赖顺序重开、重交、复核，重新选择摘要再导出。仅验收旧提交不会解除隐藏。
此项只查记录顺序，不能证明内容正确。与 --require-tip 合用可同时核对 Git 分支。
指定 --branch 并加 --require-tip 时，所选任务和全部上游的 Git 证据都须等于该分支顶端。
缺少分支、提交不匹配或有不认识的外部证据时，受影响项只显示编号和提示。
纯附件链不依赖分支。上游附件仅按摘要格式分类，不重新读取。仅所选附件核实正文。
若各模块固定在不同提交，严格模式会隐藏相关成果。可用普通模式回顾历史。
只检查导出时的本地记录。分支变化后需再次导出并等同步完成。不会自动删除离线副本。
coordination 保存协作记录，不能指定为成果分支。若成果分支恰好指向协作顶端，严格模式也会隐藏涉及 Git 提交的项，避免把协作记录当成果。
