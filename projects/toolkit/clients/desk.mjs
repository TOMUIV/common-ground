import * as fs from 'node:fs'
import * as path from 'node:path'

const titles = ['待决策','依赖受阻','需核对','核查接管','待确认','待复核','进行中','可认领','已验收']
function bucket(t, now) {
  if (t.question) return 0
  if (!Array.isArray(t.blocked)) throw Error('Missing dependency information')
  if (t.blocked.length) return 1
  if (t.verifyCurrent) return 2
  if (t.status === 'active') {
    if (!Number.isFinite(Date.parse(t.expires)) || !Number.isFinite(Date.parse(t.check))) return 2
    if (Date.parse(t.expires) <= now) return 3
    if (Date.parse(t.check) <= now) return 4
    return 6
  }
  return ({review: 5, open: 7, done: 8})[t.status] ?? 2
}
function clean(value) {
  return String(value ?? '').replace(/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/gu,' ').trim().slice(0,500)
}
function decode(raw, now = Date.now()) {
  const data = JSON.parse(raw)
  if(data.format!=='common-ground/members-v1')throw Error('Unknown format')
  if (!Array.isArray(data.tasks) || !Number.isFinite(Date.parse(data.time)) ||
      !/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(data.tip)) throw Error('Missing checkpoint')
  const groups = titles.map(title => ({title, children: []}))
  const owners=new Map()
  const modules=new Map()
  let risks=0
  let next = Infinity
  for (const t of data.tasks) {
    if (!t.id || !t.goal) throw Error('Invalid task')
    if (t.status === 'active') {
      if (typeof t.owner==='string' && t.owner) {
        const end=Date.parse(t.expires), check=Date.parse(t.check)
        const level=end<=now?3:(!Number.isFinite(end)||!Number.isFinite(check)||check<=now)?1:
          (t.question||t.blocked?.length)?2:0
        const m=owners.get(t.owner) || {state:0,children:[],holding:false}
        const urgency=[0,2,1,3]
        if(urgency[level]>urgency[m.state])m.state=level
        m.holding||=level!==3
        m.children.push({title:clean(t.goal),detail:clean(t.id)+' · '+titles[bucket(t,now)]})
        owners.set(t.owner,m)
      }
      for (const time of [Date.parse(t.check),Date.parse(t.expires)]) if (time > now) next = Math.min(next,time)
    }
    const info = [
      ['任务', t.id], ['轮次',t.epoch], ['成员',t.status === 'open' ? null : t.owner],
      ['待决策',t.question?.text], ['阻塞', t.blocked?.join(' / ')],
      ['待核对',t.verifySources?.join(' / ')], ['输入', t.required_base || t.base],
      ['证据',t.evidence], ['记录',t.note]
    ]
    const row={
      title: clean(t.goal), detail: clean(t.id),
      children: info.filter(([,v]) => v !== undefined && v !== null && v !== '')
                    .map(([label,v]) => ({title: label + ' · ' + clean(v)}))
    }
    const slot=bucket(t,now)
    if ([1,2,3,4].includes(slot) || (slot===0 && t.status==='active' &&
        !(Date.parse(t.check)>now && Date.parse(t.expires)>now))) risks++
    groups[slot].children.push(row)
    const group=clean(t.goal.split('/')[0])
    if(!modules.has(group))modules.set(group,[])
    modules.get(group).push(row)
    if(t.status==='active' && owners.has(t.owner))owners.get(t.owner).children.at(-1).children=row.children
  }
  const stamp = new Date(data.time).toLocaleString('zh-CN',{hour12:false})
  const counts=[0,0,0,0]
  const roster=Array.from(owners,([name,m])=>{
    counts[m.state]++
    return {title:clean(name),detail:['推进中','待确认','等待','已到期'][m.state]+' · '+m.children.length,children:m.children}
  })
  const holding=[...owners.values()].filter(m=>m.holding).length
  const summary='在领'+holding+' 推进'+counts[0]+' 待确认'+counts[1]+' 等待'+counts[2]+' 到期'+counts[3]
  const pending=Object.values(data.briefing?.groups||{}).flatMap(g=>g.incoming||[])
  const routes=pending.map(([s,t])=>({title:clean(s)+' → '+clean(t)}))
  const overlaps=(data.briefing?.overlaps||[]).map(ids=>({title:clean(ids.join(' / '))}))
  const sections=[{title:'在领成员',detail:String(holding),children:roster},
    {title:'跨组待确认',detail:String(routes.length),children:routes},
    {title:'待查重',detail:String(overlaps.length),children:overlaps}].filter(g=>g.children.length)
  const byModule=Array.from(modules,([title,children])=>({title,detail:String(children.length),children}))
  const countsForSidebar={decisions:groups[0].children.length, risks, review:groups[5].children.length}
  return {title: clean(data.name), detail: '快照 ' + stamp + ' · ' + data.tip.slice(0,9), next,summary,holding,sections,byModule,countsForSidebar,
          children: groups.filter(group => group.children.length).map(group => ({
            ...group, detail: String(group.children.length)
          }))}
}

function board(directory, now) {
  let fd
  try {
    const file = path.join(directory,'status.json')
    const info = fs.lstatSync(file)
    if (!info.isFile() || info.nlink !== 1 || info.size > 16*1024*1024) throw Error('Invalid snapshot')
    fd = fs.openSync(file,'r')
    const opened = fs.fstatSync(fd)
    if (opened.dev !== info.dev || opened.ino !== info.ino || opened.size !== info.size) throw Error('Changed')
    const bytes = Buffer.alloc(info.size)
    if (fs.readSync(fd,bytes,0,bytes.length,0) !== bytes.length) throw Error('Changed')
    return decode(bytes.toString('utf8'),now)
  } catch (error) {
    return {title: '客户端数据不可用，请重新同步', unavailable:true, children: []}
  } finally {
    if (fd !== undefined) fs.closeSync(fd)
  }
}

// Only walk local ancestors, and never look through a nested Git checkout.
function projectRoot(directory) {
  if (!path.isAbsolute(directory) || /^[/\\]{2}/.test(directory)) return undefined
  let dir = path.resolve(directory)
  for (let depth=0;depth<20;depth++) {
    try {
      const s = fs.lstatSync(dir)
      if (!s.isDirectory() || s.isSymbolicLink()) return undefined
      if (fs.existsSync(path.join(dir,'.cg'))) return dir
      if (fs.existsSync(path.join(dir,'.git'))) return privateDir(dir)?dir:undefined
      if (fs.existsSync(path.join(dir,'.bigproject.json'))) break
    } catch { return undefined }
    const parent=path.dirname(dir)
    if(parent===dir) break
    dir=parent
  }
}
function indexed(root) {
  const target=path.join(root,'.cg','project.json')
  if (!fs.lstatSync(path.dirname(target)).isDirectory()) throw Error('Invalid directory')
  const st=fs.lstatSync(target)
  if (!st.isFile() || st.nlink!==1 || st.size>262144) throw Error('Invalid index')
  const descriptor=fs.openSync(target,'r')
  let value
  try {
    const info=fs.fstatSync(descriptor)
    if (info.ino!==st.ino || info.dev!==st.dev || info.size!==st.size) throw Error('Changed')
    const raw=Buffer.alloc(st.size)
    if (fs.readSync(descriptor,raw,0,raw.length,0)!==raw.length) throw Error('Changed')
    value=JSON.parse(raw.toString('utf8'))
  } finally {fs.closeSync(descriptor)}
  if (value.version!==1 || !value.modules || Array.isArray(value.modules) || typeof value.modules!=='object') throw Error('Bad map')
  const children=Object.entries(value.modules).map(([name,rel])=>{
    if (typeof rel!=='string' || !/^[\p{L}\p{N}_-]+$/u.test(name) ||
        rel.split('/').some(x=>!x || x==='.' || x==='..' || /[\\:\x00-\x1f]/.test(x))) throw Error('Bad entry')
    return {title:clean(name),detail:clean(rel)}
  })
  const result=[{title:'模块',detail:String(children.length),children}]
  try {
    const dir=path.join(root,'buffer')
    if(fs.lstatSync(dir).isDirectory()){
      const entries=fs.readdirSync(dir).filter(n=>n!=='README.md' && !/^(?:\.|~syncthing~|~\$)/i.test(n))
      result.push({title:'缓冲区',detail:String(entries.length),children:[]})
    }
  } catch(e){ if(e.code!=='ENOENT')result.push({title:'缓冲区',detail:'未读取'}) }
  return result
}
function privateDir(root) {
  try {
    const git=path.join(root,'.git'), local=path.join(git,'cg-local')
    if(fs.lstatSync(git).isDirectory() && fs.lstatSync(local).isDirectory()) {
      fs.lstatSync(path.join(local,'status.json'))
      return local
    }
  } catch { /* Optional local view */ }
}
function snapshot(directory,now) {
  const root=projectRoot(directory)
  if(!root)return {title:'未发现项目索引或快照',children:[]}
  const source=privateDir(root)
  const hasBoard=!!source
  const card=hasBoard?board(source,now):{title:clean(path.basename(root)),detail:'仅索引 · 未同步任务',children:[]}
  if(card.sections)card.children.push(...card.sections)
  if(card.byModule?.length)card.children.push({title:'按模块查看',detail:String(card.byModule.length),children:card.byModule})
  if(!fs.existsSync(path.join(root,'.cg')))return card
  try {
    const groups=indexed(root)
    if(!card.detail) card.detail='任务快照不可用'
    if(!hasBoard) card.detail+=' · '+groups.map(g=>g.title+' '+g.detail).join('  ')
    card.children.push(...groups)
    card.indexed=true
    return card
  } catch {
    return hasBoard ? {...card,children:[...card.children,{title:'索引不可用',detail:'请核对'}]} : {title:'索引不可用，请核对',unavailable:true,children:[]}
  }
}
function compact(snapshot) {
  const lines = [snapshot.title, snapshot.detail]
  if(snapshot.summary)lines.push(snapshot.summary)
  for (const group of snapshot.children) {
    if(group.title==='在领成员')continue
    if (snapshot.detail?.startsWith('仅索引') && ['模块','缓冲区'].includes(group.title)) continue
    lines.push(group.title + '  ' + group.detail)
    if (lines.length < 7 && group.children?.length) lines.push('  ' + group.children[0].title)
  }
  return lines.filter(Boolean).join('\n')
}
// The host owns the sidebar width. Keep each figure with its unit on one row.
function sidebar(s) {
  const rows=[]
  if(s.countsForSidebar || s.indexed || s.unavailable)rows.push(s.title)
  if(s.countsForSidebar) {
    const {decisions,risks,review}=s.countsForSidebar
    rows.push(s.holding+' 人在领')
    if(decisions)rows.push(decisions+' 项待决策')
    if(risks)rows.push(risks+' 项风险')
    if(review)rows.push(review+' 项待复核')
    if(!decisions && !risks && !review)rows.push('暂无决策、风险或复核项')
  }
  for(const g of s.children) {
    if(g.title==='模块')rows.push(g.detail+' 个模块')
    if(g.title==='缓冲区')rows.push(g.detail==='未读取'?'缓冲区未读取':g.detail+' 个缓冲项')
    if(g.title==='索引不可用')rows.push(g.title)
  }
  if(s.indexed && !s.countsForSidebar && !s.unavailable)rows.push('暂无协作快照')
  return rows
}
export {decode, snapshot, compact, projectRoot, sidebar}
