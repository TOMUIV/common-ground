'use strict'
// Run only in a VS Code extension test host with a disposable demo repository.
const vscode = require('vscode')
const assert = require('node:assert/strict')
exports.run = async () => {
  const extension = vscode.extensions.getExtension('TOMUIV.common-ground-desk')
  assert.ok(extension)
  const provider = await extension.activate()
  const [root] = provider.getChildren()
  if(root.indexed){
    assert.ok(root.detail.includes('仅索引'))
    assert.equal(root.children.find(g=>g.title==='模块').detail,'3')
    assert.equal(root.children.find(g=>g.title==='缓冲区').detail,'0')
    await vscode.commands.executeCommand('commonGround.desk.focus')
    await vscode.commands.executeCommand('commonGround.refresh')
    console.log('CG indexed host PASS')
    return
  }
  assert.match(root.detail,/快照/)
  const groups = provider.getChildren(root)
  assert.equal(groups.find(g=>g.title==='待决策').detail,'2')
  assert.ok(groups.find(g=>g.title==='依赖受阻'))
  assert.ok(provider.getTreeItem(groups[0]).label)
  let refreshed = false
  const listener = provider.onDidChangeTreeData(()=>{refreshed=true})
  await vscode.commands.executeCommand('commonGround.refresh')
  assert.ok(refreshed)
  listener.dispose()
  console.log('CG desk extension host PASS')
}
