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
function decode(html, now = Date.now()) {
  if (!html.startsWith('<!doctype html><!-- Common Ground snapshot -->')) throw Error('Unknown format')
  const found = html.match(/<script type="application\/json" id="data">([^<]+)<\/script>/)
  if (!found) throw Error('Missing data')
  const data = JSON.parse(found[1])
  if (!Array.isArray(data.tasks) || !Number.isFinite(Date.parse(data.time)) ||
      !/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(data.tip)) throw Error('Missing checkpoint')
  const groups = titles.map(title => ({title, children: []}))
  let next = Infinity
  for (const t of data.tasks) {
    if (!t.id || !t.goal) throw Error('Invalid task')
    if (t.status === 'active') {
      for (const time of [Date.parse(t.check),Date.parse(t.expires)]) if (time > now) next = Math.min(next,time)
    }
    const info = [
      ['任务', t.id], ['轮次',t.epoch], ['成员',t.status === 'open' ? null : t.owner],
      ['待决策',t.question?.text], ['阻塞', t.blocked?.join(' / ')],
      ['待核对',t.verifySources?.join(' / ')], ['输入', t.required_base || t.base],
      ['证据',t.evidence], ['记录',t.note]
    ]
    groups[bucket(t,now)].children.push({
      title: clean(t.goal), detail: clean(t.id),
      children: info.filter(([,v]) => v !== undefined && v !== null && v !== '')
                    .map(([label,v]) => ({title: label + ' · ' + clean(v)}))
    })
  }
  const stamp = new Date(data.time).toLocaleString('zh-CN',{hour12:false})
  return {title: clean(data.name), detail: '快照 ' + stamp + ' · ' + data.tip.slice(0,9), next,
          children: groups.filter(group => group.children.length).map(group => ({
            ...group, detail: String(group.children.length)
          }))}
}

function snapshot(directory, now) {
  let fd
  try {
    const file = path.join(directory,'board.html')
    const info = fs.lstatSync(file)
    if (!info.isFile() || info.nlink !== 1 || info.size > 16*1024*1024) throw Error('Invalid snapshot')
    fd = fs.openSync(file,'r')
    const opened = fs.fstatSync(fd)
    if (opened.dev !== info.dev || opened.ino !== info.ino || opened.size !== info.size) throw Error('Changed')
    const bytes = Buffer.alloc(info.size)
    if (fs.readSync(fd,bytes,0,bytes.length,0) !== bytes.length) throw Error('Changed')
    return decode(bytes.toString('utf8'),now)
  } catch (error) {
    return {title: error.code === 'ENOENT' ? '未生成 board.html' : '快照不可用，请重新生成', children: []}
  } finally {
    if (fd !== undefined) fs.closeSync(fd)
  }
}

function compact(snapshot) {
  const lines = [snapshot.title, snapshot.detail]
  for (const group of snapshot.children) {
    lines.push(group.title + '  ' + group.detail)
    if (lines.length < 7) lines.push('  ' + group.children[0].title)
  }
  return lines.filter(Boolean).join('\n')
}
export {decode, snapshot, compact}
