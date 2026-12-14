import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {decode,snapshot,compact,sidebar} from './desk.mjs'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'

const fixture = tasks => JSON.stringify({format:'common-ground/members-v1',name:'ALS',tip:'a'.repeat(40),time:'2026-01-01T12:00Z',tasks})
test('sidebar counts a pending decision once, follows time and distinguishes missing data',()=>{
  const active={id:'A',goal:'m/a',owner:'Lin',blocked:[],status:'active',question:{text:'input?'},
    check:'2026-01-01T13:00Z',expires:'2026-01-01T14:00Z'}
  const raw=fixture([active,{id:'B',goal:'m/b',blocked:[],status:'review'}])
  assert.deepEqual(sidebar(decode(raw,Date.parse('2026-01-01T12:00Z'))),
    ['ALS','1 人在领','1 项待决策','1 项待复核'])
  assert.deepEqual(sidebar(decode(raw,Date.parse('2026-01-01T14:00Z'))),
    ['ALS','0 人在领','1 项待决策','1 项风险','1 项待复核'])
  assert.deepEqual(sidebar({title:'未发现项目索引或快照',children:[]}),[])
})
test('sidebar keeps counts on distinct rows and does not manufacture team counts',()=>{
  const s={title:'示例项目',indexed:true,children:[{title:'模块',detail:'21'},{title:'缓冲区',detail:'11'}]}
  assert.deepEqual(sidebar(s),['示例项目','21 个模块','11 个缓冲项','暂无协作快照'])
  assert.deepEqual(sidebar({...s,unavailable:true,title:'快照不可用'}),['快照不可用','21 个模块','11 个缓冲项'])
  assert.deepEqual(sidebar(decode(fixture([]))),['ALS','0 人在领','暂无决策、风险或复核项'])
  const src=fs.readFileSync(new URL('./tui.tsx',import.meta.url),'utf8')
  assert.match(src,/sidebar\.content/)
  assert.doesNotMatch(src,/home\.footer|session\.composer\.top|prompt\.footer/)
})
function cache(root){
  const dir=path.join(root,'.git','cg-local')
  fs.mkdirSync(dir,{recursive:true})
  return path.join(dir,'status.json')
}
const task = {id:'M',goal:'map/test',blocked:[],status:'done'}
test('one signature with mixed urgency and a private mirror',t=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'cg-private-'))
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}))
  const folder=path.join(root,'.git','cg-local')
  fs.mkdirSync(folder,{recursive:true})
  const active={...task,status:'active',owner:'Lin',check:'2026-01-02T00:00Z',expires:'2026-01-03T00:00Z'}
  fs.writeFileSync(path.join(root,'board.html'),fixture([task]))
  fs.writeFileSync(cache(root),fixture([active,
    {...active,id:'Q',expires:'2026-01-01T11:00Z'},
    {...active,id:'U',owner:'Kai',blocked:['Q']}]))
  const s=snapshot(root,Date.parse('2026-01-01T12:00Z'))
  assert.equal(s.holding,2)
  assert.match(s.summary,/在领2 推进0 待确认0 等待1 到期1/)
  assert.equal(s.sections[0].children[0].children.length,2)
  assert.match(compact(s),/在领2/)
  assert.equal(s.byModule[0].children.length,3)
  assert.ok(s.sections[0].children[0].children[0].children.length)
  fs.writeFileSync(cache(root),'manual')
  assert.match(snapshot(root).title,/不可用/)
})
test('module roots, nested repos, index-only, symlinks and snapshot precedence', t=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'cg-index-'))
 t.after(()=>fs.rmSync(root,{recursive:true,force:true}))
 for(const sub of ['.cg','src','buffer']) fs.mkdirSync(path.join(root,sub))
 const f=path.join(root,'.cg','project.json')
 fs.writeFileSync(f,JSON.stringify({version:1,modules:{code:'src'}}))
 for (const name of ['README.md','~syncthing~transfer.tmp','file.txt'])fs.writeFileSync(path.join(root,'buffer',name),'x')
 const sub=path.join(root,'src')
 assert.match(snapshot(sub).detail,/仅索引.*模块 1.*缓冲区 1/)
 fs.mkdirSync(path.join(sub,'.git'))
 assert.equal(snapshot(sub).indexed,undefined)
 fs.writeFileSync(cache(root),fixture([task]))
 assert.equal(snapshot(root).children[0].title,'已验收')
 assert.equal(snapshot(root).children.find(x=>x.title==='模块').children[0].detail,'src')
 fs.writeFileSync(f,JSON.stringify({version:1,modules:{code:'../not-local'}}))
 assert.equal(snapshot(root).children.at(-1).title,'索引不可用')
})
test('terminal and Claude agree without exposing task text or using a fallback directory', t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(),'cg 项目 '))
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}))
  const run = (arg,input='') => spawnSync(process.execPath,
    [fileURLToPath(new URL('./status.mjs',import.meta.url)),arg],
    {cwd:root,input,encoding:'utf8',timeout:4000})
  assert.equal(run('.').status,1)
  fs.writeFileSync(cache(root),fixture([
    task,{...task,id:'P',question:{text:'private'}},{...task,id:'X',blocked:['P']}
  ]))
  const shell = run('.')
  assert.equal(shell.status,0)
  assert.match(shell.stdout,/快照 .*aaaaaaaaa 待决策1 依赖受阻1 已验收1/)
  assert.doesNotMatch(shell.stdout,/ALS|map|private/)
  const claude = run('--claude',JSON.stringify({workspace:{project_dir:root,current_dir:'ignored'}}))
  assert.equal(claude.stdout,shell.stdout)
  for (const input of ['bad','{}','{"workspace":{"project_dir":"."}}']) {
    assert.match(run('--claude',input).stdout,/无法确定项目/)
  }
})
test('prioritize decisions, hide stale results from accepted totals', () => {
  const data = decode(fixture([
    task,{...task,id:'N',verifyCurrent:true},{...task,id:'O',blocked:['N']},
    {...task,id:'P',question:{text:'<script>\\n'},blocked:['N']},
    {...task,id:'Q',status:'review'},{...task,id:'R',status:'open'}
  ]))
  assert.deepEqual(data.children.map(x=>x.title),['待决策','依赖受阻','需核对','待复核','可认领','已验收'])
  assert.deepEqual(data.children.map(x=>x.detail),Array(6).fill('1'))
  assert.match(compact(data),/快照/)
  assert.ok(data.children[0].children[0].children.some(node=>node.title.includes('<script>')))
})
test('evaluate deadlines at view time', () => {
  const html = fixture([{...task,status:'active',check:'2026-01-01T12:00Z',expires:'2026-01-01T13:00Z'}])
  const show = h => decode(html, Date.parse('2026-01-01T'+h+':00Z'))
  assert.equal(show(11).children[0].title,'进行中')
  assert.equal(show(12).children[0].title,'待确认')
  assert.equal(show(13).children[0].title,'核查接管')
  assert.equal(show(13).next,Infinity)
})
test('missing, changed, invalid and linked files', t => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(),'desk-'))
  const file = cache(directory)
  t.after(()=>fs.rmSync(directory,{recursive:true,force:true}))
  assert.match(snapshot(directory).title,/未发现/)
  fs.writeFileSync(file,fixture([task]))
  assert.equal(snapshot(directory).title,'ALS')
  fs.writeFileSync(file,'hello')
  assert.match(snapshot(directory).title,/不可用/)
  fs.writeFileSync(file,fixture([task]))
  fs.renameSync(file,file+'.copy')
  fs.symlinkSync(file+'.copy',file)
  assert.match(snapshot(directory).title,/不可用/)
})
