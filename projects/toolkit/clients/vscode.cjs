'use strict'
const vscode = require('vscode')

async function activate(context) {
  const {snapshot,projectRoot} = await import('./desk.mjs')
  const {workspace,window,commands,TreeItem,TreeItemCollapsibleState: State} = vscode
  const changed = new vscode.EventEmitter()
  let watchers = [], timer, pending
  const status=window.createStatusBarItem(vscode.StatusBarAlignment.Left,20)
  status.name='Common Ground'
  status.command='commonGround.desk.focus'
  const refresh = () => {
    const folder=workspace.getWorkspaceFolder(window.activeTextEditor?.document.uri || vscode.Uri.file('/')) || roots()[0]
    if (folder && folder.uri.scheme==='file' && workspace.isTrusted) {
      const card=snapshot(folder.uri.fsPath,Date.now())
      const index=card.detail?.startsWith('仅索引')
      status.text='$(project) CG '+(index?card.detail.split(' · ').pop():card.detail?card.children.slice(0,3).map(g=>g.title+g.detail).join(' ') || '空看板':'未接入')
      if(card.summary)status.text='$(organization) 在领'+card.holding+' · '+status.text
      status.tooltip=['Common Ground',folder.name,card.detail||card.title,card.summary,'点击查看项目状态'].filter(Boolean).join('\n')
      status.show()
    } else status.hide()
    changed.fire(undefined)
  }
  const schedule=()=>{clearTimeout(pending);pending=setTimeout(refresh,250)}
  const roots = () => (workspace.workspaceFolders || []).filter(f => f.uri.scheme === 'file')
  function bind() {
    watchers.forEach(w => w.dispose())
    watchers = roots().map(folder => {
      const root=projectRoot(folder.uri.fsPath)||folder.uri.fsPath
      const w = workspace.createFileSystemWatcher(new vscode.RelativePattern(root,'{board.html,.git/cg-local/board.html,.cg/project.json,buffer/*}'))
      w.onDidChange(schedule)
      w.onDidCreate(schedule)
      w.onDidDelete(schedule)
      return w
    })
    refresh()
  }
  const provider = {
    onDidChangeTreeData: changed.event,
    getTreeItem(node) {
      const state = !node.children?.length ? State.None : node.expand ? State.Expanded : State.Collapsed
      const item = new TreeItem(node.title, state)
      item.description = node.detail
      item.tooltip = [node.title,node.detail].filter(Boolean).join('\n')
      return item
    },
    getChildren(node) {
      if (node) return node.children || []
      clearTimeout(timer)
      const now = Date.now()
      const cards = roots().map(folder => {
        const card = snapshot(folder.uri.fsPath,now)
        return {...card, title: folder.name + ' · ' + card.title, expand: true}
      })
      const next = Math.min(...cards.map(c => c.next ?? Infinity))
      if (Number.isFinite(next)) timer = setTimeout(refresh,Math.min(2147483647, next-now+1))
      return cards.length ? cards : [{title:'请打开本地项目目录'}]
    }
  }
  context.subscriptions.push(changed,window.registerTreeDataProvider('commonGround.desk',provider),
    commands.registerCommand('commonGround.refresh',refresh),
    status,workspace.onDidChangeWorkspaceFolders(bind),window.onDidChangeActiveTextEditor(schedule),
    {dispose(){clearTimeout(timer); clearTimeout(pending);watchers.forEach(w => w.dispose())}})
  bind()
  return provider
}
module.exports = {activate}
