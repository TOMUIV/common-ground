import fs from 'node:fs'
import path from 'node:path'
import {snapshot} from './desk.mjs'

function project() {
  if (process.argv.length !== 3) throw Error('Expected a root or --claude')
  const target = process.argv[2]
  if (target !== '--claude') return path.resolve(target)
  const root = JSON.parse(fs.readFileSync(0, 'utf8'))?.workspace?.project_dir
  if (typeof root !== 'string' || !path.isAbsolute(root) ||
      (process.platform === 'win32' && !/^[a-z]:[\\/]/i.test(root))) {
    throw Error('Expected a local project directory')
  }
  return root
}

try {
  const card = snapshot(project())
  if (card.detail) {
    const counts = card.children.map(group => group.title + group.detail)
    console.log(card.detail.startsWith('仅索引') ? 'CG '+card.detail : ['CG',card.detail,...(counts.length ? counts : ['无任务']),card.summary].filter(Boolean).join(' '))
  } else {
    console.log('CG ' + card.title)
    if (process.argv[2] !== '--claude') process.exitCode = 1
  }
} catch {
  console.log('CG 无法确定项目')
  if (process.argv[2] !== '--claude') process.exitCode = 2
}
