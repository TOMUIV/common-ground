# 单文件接入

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
