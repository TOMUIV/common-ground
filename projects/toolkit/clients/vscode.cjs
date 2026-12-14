'use strict'
const vscode = require('vscode')

async function activate(context) {
  const {snapshot} = await import('./desk.mjs')
  const {workspace,window,commands,TreeItem,TreeItemCollapsibleState: State} = vscode
  const changed = new vscode.EventEmitter()
  let watchers = [], timer
  const refresh = () => changed.fire(undefined)
  const roots = () => (workspace.workspaceFolders || []).filter(f => f.uri.scheme === 'file')
  function bind() {
    watchers.forEach(w => w.dispose())
    watchers = roots().map(folder => {
      const w = workspace.createFileSystemWatcher(new vscode.RelativePattern(folder,'board.html'))
      w.onDidChange(refresh)
      w.onDidCreate(refresh)
      w.onDidDelete(refresh)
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
    workspace.onDidChangeWorkspaceFolders(bind),
    {dispose(){clearTimeout(timer); watchers.forEach(w => w.dispose())}})
  bind()
  return provider
}
module.exports = {activate}
