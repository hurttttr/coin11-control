export const scripts = ['淘金币任务.py', '淘宝芭芭农场.py']
export const kinds = { popup: '弹窗', step: '附加步骤', button: '任务按钮', skip: '跳过词' }
export type Kind = keyof typeof kinds
export interface Rule {
  name: string
  enabled: boolean
  kind: Kind
  guard: string
  text: string
  desc: string
  resource: string
  klass: string
}
export interface Version {
  revision: number
  saved: string
  rules: Rule[]
}
export interface Config {
  versions: Version[]
  warning: string
}
export interface NodeInfo extends Pick<Rule, 'text' | 'desc' | 'resource' | 'klass'> {
  package: string
  clickable: boolean
  enabled: boolean
  depth: number
  bounds: [number, number, number, number]
}
export interface Frame {
  image: string
  nodes: NodeInfo[]
}
export interface Run {
  id: string
  status: 'running' | 'completed' | 'failed'
  started: string
  version?: string
  seconds?: number
  stages: { index: number; round: number; at: string; detail?: string }[]
  log: string[]
}
export interface Trace {
  busy: boolean
  locked: boolean
  run: Run | null
  active?: string
}

export function studioError(e: unknown) {
  const text = e instanceof Error ? e.message : '操作失败'
  try {
    const validation = JSON.parse(text)
    if (Array.isArray(validation) && typeof validation[0]?.msg === 'string') {
      return validation[0].msg.replace(/^Value error, /, '')
    }
  } catch {
    /* 非校验错误直接使用后端消息 */
  }
  return text
}

export function blank(kind: Kind = 'popup'): Rule {
  return { kind, name: '', guard: '', enabled: true, text: '', desc: '', resource: '', klass: '' }
}

export function nodeAt(nodes: NodeInfo[], x: number, y: number) {
  let best = -1
  let score = -1
  nodes.forEach((n, i) => {
    const [l, t, r, b] = n.bounds
    if (x < l || y < t || x >= r || y >= b) return
    const rank = (n.text || n.desc || n.resource ? 10000 : 0) + n.depth
    if (rank >= score) {
      best = i
      score = rank
    }
  })
  return best
}

export function stageNames(script: string) {
  const coin = script === scripts[0]
  return [
    '启动淘宝',
    coin ? '进入淘金币' : '进入芭芭农场',
    coin ? '打开赚金币列表' : '打开集肥料列表',
    '检查弹窗',
    '附加步骤',
    '查找任务',
    '执行任务',
    '返回列表',
    '结束',
  ]
}
