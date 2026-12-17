/*
 * 纯前端演示 mock —— 让整套界面在没有后端的情况下跑起来。
 *
 * 做法：在应用 JS 之前注入本文件，替换 window.fetch 与 window.WebSocket：
 *   - fetch 拦截 /api/*，返回内存里的假设备 / 假任务队列（增删改排序都会真实生效）
 *   - WebSocket 用 canvas 现画「手机屏幕」，按 0.65s 一帧推 screenshot 消息，
 *     顺便周期性推 ANSI 彩色日志（与真后端消息格式一致）
 *
 * 只在 GitHub Pages 静态演示里使用；真实部署走 backend，不加载本文件。
 */
(function () {
  'use strict'

  var VERSION = window.__DEMO_VERSION__
  var BASE = (window.__DEMO_BASE__ || '/').replace(/\/$/, '') // 例如 /coin11-control
  var now = function () {
    var d = new Date()
    return [d.getHours(), d.getMinutes(), d.getSeconds()]
      .map(function (n) { return String(n).padStart(2, '0') })
      .join(':')
  }

  // ---------------------------------------------------------------- 假数据

  var DEVICES = [
    { serial: 'demo01', model: '小米 13', status: 'online', connection_type: 'wifi', android_version: '14' },
    { serial: 'demo02', model: 'Redmi Note 12', status: 'busy', connection_type: 'wifi', android_version: '13' },
    { serial: 'demo03', model: 'Pixel 7', status: 'online', connection_type: 'usb', android_version: '14' },
    { serial: 'demo04', model: 'vivo X90', status: 'offline', connection_type: 'wifi', android_version: '13' }
  ]

  var SCRIPTS = [
    { name: 'taobao_signin', path: 'scripts/taobao_signin.py', description: '淘宝每日签到领金币' },
    { name: 'alipay_checkin', path: 'scripts/alipay_checkin.py', description: '支付宝签到 + 蚂蚁森林' },
    { name: 'xianyu_daily', path: 'scripts/xianyu_daily.py', description: '闲鱼每日擦亮 / 签到' },
    { name: 'taobao_browse', path: 'scripts/taobao_browse.py', description: '淘宝浏览任务（15 秒/个）' },
    { name: 'jd_signin', path: 'scripts/jd_signin.py', description: '京东签到（演示用，未接入）' }
  ]

  var seq = 2000
  function makeTask(deviceId, script, status, log) {
    seq += 1
    var d = new Date()
    var ts = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') +
      ' ' + now()
    return {
      id: 't-' + seq,
      device_id: deviceId,
      script_name: script,
      status: status,
      position: 0,
      created_at: ts,
      log: log || ''
    }
  }

  var QUEUES = {
    demo01: [
      makeTask('demo01', 'taobao_signin', 'completed', '[00:00:11] 启动 App: com.taobao.taobao\n[00:00:19] 已进入「签到中心」\n[00:00:26] 签到成功，金币 +20'),
      makeTask('demo01', 'alipay_checkin', 'running', '[00:00:03] 启动 App: com.eg.android.AlipayGphone\n[00:00:09] 正在定位「签到」入口'),
      makeTask('demo01', 'taobao_browse', 'pending'),
      makeTask('demo01', 'xianyu_daily', 'pending'),
      makeTask('demo01', 'jd_signin', 'failed', '[00:00:05] 未找到脚本文件，任务终止')
    ],
    demo02: [makeTask('demo02', 'taobao_signin', 'running')],
    demo03: [],
    demo04: []
  }
  Object.keys(QUEUES).forEach(function (k) {
    QUEUES[k].forEach(function (t, i) { t.position = i })
  })

  // ---- 网络与加速 / 脚本依赖（设置页用；演示里只改内存，不发真实请求）----
  var NETWORK = {
    settings: {
      proxy: { enabled: false, http_proxy: '', https_proxy: '', no_proxy: 'localhost,127.0.0.1,::1,host.docker.internal' },
      github: { enabled: false, mirror: 'https://ghfast.top/' },
      pip: { enabled: true, index_url: '' }
    }
  }

  function networkSnapshot() {
    var s = NETWORK.settings
    var defaults = {
      github_mirror: 'https://ghfast.top/',
      pip_index_url: 'https://pypi.tuna.tsinghua.edu.cn/simple',
      no_proxy: 'localhost,127.0.0.1,::1,host.docker.internal'
    }
    return {
      settings: s,
      effective: {
        proxy_enabled: !!s.proxy.enabled,
        proxy_env: s.proxy.enabled ? ['HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY'] : [],
        pip_index_url: s.pip.enabled
          ? (s.pip.index_url || defaults.pip_index_url)
          : 'https://pypi.org/simple',
        pip_accelerated: !!s.pip.enabled,
        github_mirror: s.github.enabled ? s.github.mirror : '',
        defaults: defaults
      },
      repo: {
        repo_url: 'https://github.com/czl0325/coin11-tb.git',
        effective_repo_url: s.github.enabled
          ? s.github.mirror + 'https://github.com/czl0325/coin11-tb.git'
          : 'https://github.com/czl0325/coin11-tb.git',
        origin_url: 'https://github.com/czl0325/coin11-tb.git'
      },
      applied: []
    }
  }

  var DEMO_DEPS = {
    profile: 'coin11-tb', status: 'ready', message: '已内置（演示）',
    auto_install: true, python: 'python3.12',
    deps_root: '/app/data/py-deps', target_dir: '/app/data/py-deps/site-packages',
    requirements: ['requirements-coin11tb-docker.txt'], missing: [],
    installing: false, started_at: null, finished_at: null, log: []
  }

  function allQueues() {
    return DEVICES.map(function (d) { return { device_id: d.serial, tasks: QUEUES[d.serial] || [] } })
  }

  function json(data, status) {
    return new Response(JSON.stringify(data), {
      status: status || 200,
      headers: { 'content-type': 'application/json' }
    })
  }

  function pathOf(input) {
    var raw = typeof input === 'string' ? input : (input && input.url) || ''
    var p = new URL(raw, location.href).pathname
    if (p.indexOf(BASE) === 0) p = p.slice(BASE.length)
    return p || '/'
  }

  // ---------------------------------------------------------------- fetch

  // 工作台仅在当前页面内模拟。所有规则和轨迹都随刷新重置。
  var ruleVersions = new Map()
  var studioRuns = new Map()
  var debugging = new Set()

  function studioApi(path, method, body, input) {
    var parts = path.split('/')
    var section = parts[3]
    var key = decodeURIComponent(parts[4])
    var script = new URL(typeof input === 'string' ? input : input.url, location.href).searchParams.get('script')
    if (section === 'rules') {
      var versions = ruleVersions.get(key) || [{ revision: 0, saved: '', rules: [] }]
      if (method === 'PUT') {
        versions.unshift({ revision: versions[0].revision + 1, saved: new Date().toLocaleString(), rules: body.rules })
        ruleVersions.set(key, versions.slice(0, 20))
      }
      return json({ warning: '', versions: versions.slice(0, 20) })
    }
    if (section === 'device') {
      if (body.action === 'acquire') {
        debugging.add(key)
        return json({ token: 'demo-only' })
      }
      if (body.action === 'release') debugging.delete(key)
      if (body.action === 'renew' || body.action === 'release') return json({})
      var nodes = [
        ['签到中心', [24, 140, 230, 190]],
        ['我的金币', [44, 248, 145, 290]],
        ['立即签到', [348, 312, 496, 374]],
        ['去完成', [100, 775, 196, 805]]
      ].map(function (item, index) {
        return { text: item[0], bounds: item[1], depth: 1, desc: '', resource: '', enabled: true,
          package: 'com.taobao.taobao', klass: 'android.widget.TextView', clickable: index > 1 }
      })
      return json({ image: drawPhone(0), nodes: nodes, message: '演示模式，仅模拟设备操作' })
    }
    if (section === 'run') {
      var config = ruleVersions.get(script)
      studioRuns.set(key, { script: script, time: Date.now(), version: config ? config[0].revision : 0 })
      return json({ success: true })
    }
    if (section === 'trace') {
      var run = studioRuns.get(key)
      var trace = { busy: false, locked: debugging.has(key), run: null }
      if (!run) return json(trace)
      var seconds = Math.floor(((run.stop || Date.now()) - run.time) / 1000)
      var last = Math.min(8, Math.floor(seconds / 2))
      trace.busy = !run.stop && last < 8
      if (trace.busy) trace.active = run.script
      if (run.script === script) {
        trace.run = {
          id: String(run.time), version: 'v' + run.version, started: new Date(run.time).toISOString(),
          status: run.stop ? 'failed' : trace.busy ? 'running' : 'completed', seconds: seconds % 2,
          stages: Array.from({ length: last + 1 }, function (_, i) {
            return { index: i, round: 1, at: new Date(run.time + i * 2000).toISOString() }
          }),
          log: ['[工作台] 模拟执行 ' + script, '[流程] ' + (run.stop ? '已停止' : trace.busy ? '执行中' : '已完成')]
        }
      }
      return json(trace)
    }
    return json({ detail: '未提供此演示操作' }, 404)
  }

  var realFetch = window.fetch.bind(window)
  window.fetch = function (input, init) {
    var method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase()
    var p = pathOf(input)
    var body = {}
    try { body = init && init.body ? JSON.parse(init.body) : {} } catch (e) { body = {} }

    if (!p.startsWith('/api/')) return realFetch(input, init)
    if (p.startsWith('/api/studio/')) return Promise.resolve(studioApi(p, method, body, input))
    if (/^\/api\/devices\/[^/]+\/screenshot$/.test(p)) {
      return Promise.resolve(json({ screenshot: drawPhone(Math.floor(Date.now() / 1000) % 40) }))
    }

    // 设备
    if (p === '/api/devices' && method === 'GET') return Promise.resolve(json(DEVICES))
    if (p === '/api/devices/network-info') return Promise.resolve(json({ subnet: '192.168.31', host_ip: '192.168.31.10' }))
    if (p === '/api/devices/connect') {
      var addr = body.address || 'demo-new'
      var existing = DEVICES.find(function (d) { return d.serial === addr })
      if (existing) existing.status = 'online'
      else {
        DEVICES.push({ serial: addr, model: '新接入设备', status: 'online', connection_type: 'wifi', android_version: '14' })
        QUEUES[addr] = []
      }
      return Promise.resolve(json({ success: true, message: '已连接 ' + addr }))
    }
    if (p === '/api/devices/pair') return Promise.resolve(json({ success: true, message: '配对成功（演示）' }))
    var devMatch = p.match(/^\/api\/devices\/([^/]+)$/)
    if (devMatch && method === 'DELETE') {
      var serial = decodeURIComponent(devMatch[1])
      DEVICES = DEVICES.filter(function (d) { return d.serial !== serial })
      delete QUEUES[serial]
      return Promise.resolve(json({ success: true }))
    }

    // 脚本
    if (p === '/api/scripts') return Promise.resolve(json(SCRIPTS))

    // 任务总览
    if (p === '/api/tasks/history') return Promise.resolve(json(
      (QUEUES.demo01 || []).filter(function (t) { return ['completed', 'failed'].includes(t.status) })
        .map(function (t) {
          return { device_id: t.device_id, script_name: t.script_name, status: t.status,
            finished_at: t.created_at, duration: t.status === 'completed' ? 26 : 5, attempt: 1 }
        })
    ))
    if (p === '/api/tasks' && method === 'GET') return Promise.resolve(json(allQueues()))

    // 队列
    var queueMatch = p.match(/^\/api\/devices\/([^/]+)\/queue$/)
    if (queueMatch) {
      var dev = decodeURIComponent(queueMatch[1])
      QUEUES[dev] = QUEUES[dev] || []
      if (method === 'GET') return Promise.resolve(json(QUEUES[dev]))
      if (method === 'POST') {
        QUEUES[dev].push(makeTask(dev, body.script_name || 'unknown', 'pending'))
        QUEUES[dev].forEach(function (t, i) { t.position = i })
        return Promise.resolve(json({ success: true }))
      }
    }

    var taskMatch = p.match(/^\/api\/devices\/([^/]+)\/queue\/([^/]+)$/)
    if (taskMatch && method === 'DELETE') {
      var dv = decodeURIComponent(taskMatch[1])
      var tid = decodeURIComponent(taskMatch[2])
      QUEUES[dv] = (QUEUES[dv] || []).filter(function (t) { return t.id !== tid })
      QUEUES[dv].forEach(function (t, i) { t.position = i })
      return Promise.resolve(json({ success: true }))
    }

    var reorderMatch = p.match(/^\/api\/devices\/([^/]+)\/queue\/reorder$/)
    if (reorderMatch) {
      var rd = decodeURIComponent(reorderMatch[1])
      var byId = {}
      ;(QUEUES[rd] || []).forEach(function (t) { byId[t.id] = t })
      QUEUES[rd] = (body.task_ids || []).map(function (id) { return byId[id] }).filter(Boolean)
      QUEUES[rd].forEach(function (t, i) { t.position = i })
      return Promise.resolve(json({ success: true }))
    }

    // 开始 / 停止：点一次「前进一格」，方便体验状态流转
    var startMatch = p.match(/^\/api\/devices\/([^/]+)\/queue\/start$/)
    if (startMatch) {
      var sd = decodeURIComponent(startMatch[1])
      var q = QUEUES[sd] || []
      q.forEach(function (t) {
        if (t.status === 'running') {
          t.status = 'completed'
          t.log = (t.log ? t.log + '\n' : '') + '[demo] 任务执行完成'
        }
      })
      for (var i = 0; i < q.length; i++) {
        if (q[i].status === 'pending' || q[i].status === 'failed') { q[i].status = 'running'; break }
      }
      return Promise.resolve(json({ success: true }))
    }

    var stopMatch = p.match(/^\/api\/devices\/([^/]+)\/queue\/stop$/)
    if (stopMatch) {
      var td = decodeURIComponent(stopMatch[1])
      var run = studioRuns.get(td)
      if (run && !run.stop && Date.now() - run.time < 16000) run.stop = Date.now()
      ;(QUEUES[td] || []).forEach(function (t) { if (t.status === 'running') t.status = 'pending' })
      return Promise.resolve(json({ success: true }))
    }

    // 批量
    if (p === '/api/tasks/batch-enqueue') {
      ;(body.device_ids || []).forEach(function (id) {
        QUEUES[id] = QUEUES[id] || []
        QUEUES[id].push(makeTask(id, body.script_name || 'unknown', 'pending'))
      })
      return Promise.resolve(json({ succeeded: (body.device_ids || []).length, failed: 0, errors: [] }))
    }
    if (p === '/api/tasks/batch-start' || p === '/api/tasks/batch-stop') {
      return Promise.resolve(json({ succeeded: (body.device_ids || []).length, failed: 0, errors: [] }))
    }

    // 设置
    if (p === '/api/settings/auto-tasks') {
      return Promise.resolve(method === 'GET'
        ? json({ auto_tasks: ['taobao_signin', 'alipay_checkin'] })
        : json({ success: true, auto_tasks: body.auto_tasks || [] }))
    }

    // 网络与加速：演示里允许改，但只改内存状态、不发起真实请求
    if (p === '/api/network') {
      if (method === 'GET') return Promise.resolve(json(networkSnapshot()))
      if (method === 'PUT') {
        NETWORK.settings = body || NETWORK.settings
        return Promise.resolve(json(networkSnapshot()))
      }
    }
    if (p === '/api/network/test') {
      var target = (body && body.target) || 'pip'
      return Promise.resolve(json({
        ok: true, target: target, url: networkSnapshot().effective.pip_index_url,
        elapsed_ms: 42, detail: 'HTTP 200（静态演示，未真正联网）'
      }))
    }

    // 脚本依赖：演示固定为「已内置」
    if (p === '/api/deps') return Promise.resolve(json(DEMO_DEPS))
    if (p === '/api/deps/install') {
      return Promise.resolve(json({ started: false, reason: '演示环境依赖已内置，无需安装', status: DEMO_DEPS }))
    }

    // 版本管理：永远「已是最新」
    if (p === '/api/update/status') {
      return Promise.resolve(json({
        repo_url: 'https://github.com/hurttttr/coin11-control',
        origin_url: 'https://github.com/hurttttr/coin11-control',
        repo_url_source: 'settings',
        default_repo_url: 'https://github.com/hurttttr/coin11-control',
        branch: 'master', branch_source: 'auto', repo_path: '/app', is_git_repo: true,
        current_commit: 'demo', remote_commit: 'demo', commits_behind: 0,
        dirty: false, dirty_files: [], deployment: 'source', app_version: VERSION,
        repo_status: 'ready', repo_error: '', last_checked_at: new Date().toISOString()
      }))
    }
    if (p === '/api/update/settings') {
      return Promise.resolve(json({
        repo_url: 'https://github.com/hurttttr/coin11-control',
        branch: 'master',
        default_repo_url: 'https://github.com/hurttttr/coin11-control',
        effective_repo_url: 'https://github.com/hurttttr/coin11-control'
      }))
    }
    if (p === '/api/update/progress') {
      return Promise.resolve(json({
        id: '', mode: '', status: 'idle', stage: '', stage_label: '', progress: 0, message: '',
        branch: 'master', previous_commit: 'demo', current_commit: 'demo', commits_pulled: 0,
        started_at: null, finished_at: null, elapsed_seconds: 0, logs: [], result: null
      }))
    }
    if (p === '/api/update/check') {
      return Promise.resolve(json({
        has_update: false, current_commit: 'demo', latest_commit: 'demo', commits_behind: 0,
        commit_messages: [], checked_at: new Date().toISOString(), branch: 'master',
        repo_url: 'https://github.com/hurttttr/coin11-control', fetch_ok: true
      }))
    }
    if (p === '/api/update/project') {
      return Promise.resolve(json({
        image: 'hurttttr/coin11-control',
        current_version: VERSION, latest_version: VERSION,
        has_update: false, checked_at: new Date().toISOString(),
        deployment: 'source', notes: '', warning: '', disabled: false
      }))
    }

    if (p.indexOf('/api/update/') === 0) {
      return Promise.resolve(json({ started: false, reason: '静态演示不执行更新' }))
    }

    return Promise.resolve(json({ detail: 'Not Found' }, 404))
  }

  // ---------------------------------------------------------------- 画面

  var W = 540, H = 1170
  var canvas = document.createElement('canvas')
  canvas.width = W
  canvas.height = H
  var ctx = canvas.getContext('2d')
  var FONT = '"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif'

  function roundRect(x, y, w, h, r, fill) {
    ctx.beginPath()
    ctx.moveTo(x + r, y)
    ctx.arcTo(x + w, y, x + w, y + h, r)
    ctx.arcTo(x + w, y + h, x, y + h, r)
    ctx.arcTo(x, y + h, x, y, r)
    ctx.arcTo(x, y, x + w, y, r)
    ctx.closePath()
    ctx.fillStyle = fill
    ctx.fill()
  }

  function drawPhone(tick) {
    var t = new Date()
    var hh = String(t.getHours()).padStart(2, '0')
    var mm = String(t.getMinutes()).padStart(2, '0')

    ctx.fillStyle = '#f5f6f8'
    ctx.fillRect(0, 0, W, H)

    // 顶部红区 + 状态栏
    ctx.fillStyle = '#ff4433'
    ctx.fillRect(0, 0, W, 300)
    ctx.fillStyle = '#fff'
    ctx.font = '500 20px ' + FONT
    ctx.fillText(hh + ':' + mm, 24, 32)
    ctx.textAlign = 'right'
    ctx.fillText('5G  ▮', W - 24, 32)
    ctx.textAlign = 'left'

    ctx.font = 'bold 34px ' + FONT
    ctx.fillText('淘宝', 28, 96)
    roundRect(140, 72, W - 168, 46, 23, '#fff')
    ctx.fillStyle = '#b8b8be'
    ctx.font = '18px ' + FONT
    ctx.fillText('搜索：签到领金币', 162, 102)

    ctx.fillStyle = '#fff'
    ctx.font = 'bold 28px ' + FONT
    ctx.fillText('签到中心', 30, 176)
    ctx.font = '18px ' + FONT
    ctx.fillStyle = '#ffe0d8'
    ctx.fillText('连续签到 ' + (7 + Math.floor(tick / 40)) + ' 天', 30, 212)

    // 金币卡
    roundRect(24, 240, W - 48, 230, 22, '#fff')
    ctx.fillStyle = '#8c94a0'
    ctx.font = '18px ' + FONT
    ctx.fillText('我的金币', 52, 276)
    ctx.fillStyle = '#ff7800'
    ctx.font = 'bold 60px ' + FONT
    ctx.fillText(String(1280 + tick * 3), 50, 344)
    ctx.fillStyle = '#8c94a0'
    ctx.font = '18px ' + FONT
    ctx.fillText('金币', 254, 344)

    // 签到按钮（呼吸）
    var pulse = 0.5 + 0.5 * Math.sin(tick / 5)
    ctx.font = 'bold 26px ' + FONT
    var label = '立即签到'
    var tw = ctx.measureText(label).width
    var bx2 = W - 44
    var bx1 = bx2 - tw - 44
    roundRect(bx1, 312, bx2 - bx1, 62, 31, 'rgb(255,' + Math.round(140 + 30 * pulse) + ',0)')
    ctx.fillStyle = '#fff'
    ctx.font = 'bold 26px ' + FONT
    ctx.fillText(label, bx1 + 22, 352)

    // 七日格
    for (var i = 0; i < 7; i++) {
      var x = 52 + i * 64
      var done = i < 4
      roundRect(x, 386, 48, 48, 12, done ? '#ffecd6' : '#f2f3f5')
      if (done) {
        ctx.beginPath()
        ctx.arc(x + 24, 410, 6, 0, Math.PI * 2)
        ctx.fillStyle = '#ff8c00'
        ctx.fill()
      } else {
        ctx.fillStyle = '#8c94a0'
        ctx.font = '18px ' + FONT
        ctx.fillText('一二三四五六日'[i], x + 16, 416)
      }
    }

    // 今日任务
    ctx.fillStyle = '#20242c'
    ctx.font = 'bold 24px ' + FONT
    ctx.fillText('今日任务', 28, 512)
    var tasks = [
      ['浏览「百亿补贴」15 秒', '+30', true],
      ['收藏 3 个商品', '+20', true],
      ['分享给好友', '+10', false],
      ['逛一逛「购物车」', '+10', false]
    ]
    var offset = 6 * Math.sin(tick / 12)
    for (var k = 0; k < tasks.length; k++) {
      var top = 540 + k * 96 + offset
      roundRect(24, top, W - 48, 80, 18, '#fff')
      roundRect(44, top + 18, 44, 44, 12, tasks[k][2] ? '#e8f6ec' : '#fff4eb')
      ctx.fillStyle = tasks[k][2] ? '#109a5a' : '#ff4433'
      ctx.font = '18px ' + FONT
      ctx.fillText('淘', 56, top + 46)
      ctx.fillStyle = '#20242c'
      ctx.font = '22px ' + FONT
      ctx.fillText(tasks[k][0], 104, top + 34)
      ctx.fillStyle = tasks[k][2] ? '#8c94a0' : '#ff8c00'
      ctx.font = '17px ' + FONT
      ctx.fillText(tasks[k][2] ? '已完成' : '去完成', 104, top + 62)
      ctx.fillStyle = '#ff7800'
      ctx.font = 'bold 24px ' + FONT
      ctx.textAlign = 'right'
      ctx.fillText(tasks[k][1], W - 44, top + 46)
      ctx.textAlign = 'left'
    }

    // 底部导航
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, H - 96, W, 96)
    var navs = ['首页', '逛逛', '消息', '我的']
    ctx.font = '18px ' + FONT
    for (var n = 0; n < navs.length; n++) {
      ctx.fillStyle = n === 3 ? '#ff4433' : '#8c94a0'
      ctx.fillText(navs[n], 52 + n * 132, H - 56)
    }

    // 水印
    var wm = 'DEMO 模拟画面'
    ctx.font = '18px ' + FONT
    var wmw = ctx.measureText(wm).width
    roundRect(18, H - 140, wmw + 24, 36, 8, '#000')
    ctx.fillStyle = '#00ffc8'
    ctx.fillText(wm, 30, H - 116)

    return canvas.toDataURL('image/jpeg', 0.68).split(',')[1]
  }

  // ---------------------------------------------------------------- 日志

  var LOGS = {
    taobao_signin: ['[INFO] 启动 App: com.taobao.taobao', '[INFO] 等待启动完成 (1.8s)', '[UI] 找到控件「签到中心」→ 点击', '[UI] 检测到签到按钮，执行点击', '[OK] 签到成功，金币 +20'],
    alipay_checkin: ['[INFO] 启动 App: com.eg.android.AlipayGphone', '[UI] OCR 定位「签到」入口 (0.42)', '[UI] 进入蚂蚁森林，收取能量 12g', '[OK] 支付宝签到完成'],
    taobao_browse: ['[INFO] 打开「百亿补贴」频道', '[UI] 模拟滑动 1/3', '[UI] 模拟滑动 2/3', '[OK] 浏览任务完成 +30 金币'],
    xianyu_daily: ['[INFO] 启动 App: com.taobao.idlefish', '[UI] 擦亮商品 3 件', '[OK] 闲鱼每日任务完成']
  }
  var IDLE = ['[ADB] screencap 帧率 1.4 fps', '[ADB] 心跳正常 (latency 8ms)', '[INFO] 设备空闲，等待任务']
  var COLORS = { INFO: '\u001b[36m', UI: '\u001b[33m', OK: '\u001b[32m', ADB: '\u001b[90m' }

  function colorize(line) {
    var m = line.match(/^\[([A-Z]+)\]/)
    var color = (m && COLORS[m[1]]) || ''
    return '\u001b[90m[' + now() + ']\u001b[0m ' + color + line.replace(/\]/, ']\u001b[0m')
  }

  // ---------------------------------------------------------------- WebSocket

  var RealWS = window.WebSocket

  function MockWebSocket(url) {
    var self = this
    this.url = url
    this.readyState = 0
    this.onopen = null
    this.onmessage = null
    this.onclose = null
    this.onerror = null
    this._timers = []

    var deviceId = decodeURIComponent((String(url).match(/\/ws\/device\/([^?/]+)/) || [])[1] || 'demo01')
    var tick = 0
    var logIdx = 0

    function send(obj) {
      if (self.readyState !== 1 || !self.onmessage) return
      self.onmessage({ data: JSON.stringify(obj) })
    }

    this._timers.push(setTimeout(function () {
      self.readyState = 1
      if (self.onopen) self.onopen({ type: 'open' })
      if (String(url).includes('/ws/tasks')) {
        self._timers.push(setInterval(function () {
          if (self.onmessage) self.onmessage({ data: 'changed' })
        }, 10000))
        return
      }
      var dev = DEVICES.filter(function (d) { return d.serial === deviceId })[0]
      send({ type: 'status', device_id: deviceId, data: dev && dev.status === 'busy' ? 'running' : 'idle' })

      self._timers.push(setInterval(function () {
        send({ type: 'screenshot', device_id: deviceId, data: drawPhone(tick) })
        if (tick % 3 === 0) {
          var running = (QUEUES[deviceId] || []).filter(function (t) { return t.status === 'running' })[0]
          var lines = (running && LOGS[running.script_name]) || IDLE
          send({ type: 'log', device_id: deviceId, data: colorize(lines[logIdx % lines.length]) })
          logIdx += 1
        }
        tick += 1
      }, 650))
    }, 30))
  }

  MockWebSocket.prototype.send = function (raw) {
    // 心跳 ping 直接回 pong，其他控制指令忽略
    if (String(raw).indexOf('ping') >= 0 && this.onmessage) {
      this.onmessage({ data: JSON.stringify({ type: 'pong', device_id: 'demo', data: 'pong' }) })
    }
  }

  MockWebSocket.prototype.close = function () {
    if (this.readyState === 3) return
    this.readyState = 3
    this._timers.forEach(function (t) { clearTimeout(t); clearInterval(t) })
    if (this.onclose) this.onclose({ type: 'close', code: 1000 })
  }

  MockWebSocket.prototype.addEventListener = function (type, fn) {
    if (type === 'open') this.onopen = fn
    if (type === 'message') this.onmessage = fn
    if (type === 'close') this.onclose = fn
    if (type === 'error') this.onerror = fn
  }

  MockWebSocket.prototype.removeEventListener = function () {}

  MockWebSocket.CONNECTING = 0
  MockWebSocket.OPEN = 1
  MockWebSocket.CLOSING = 2
  MockWebSocket.CLOSED = 3
  MockWebSocket.prototype.CONNECTING = 0
  MockWebSocket.prototype.OPEN = 1
  MockWebSocket.prototype.CLOSING = 2
  MockWebSocket.prototype.CLOSED = 3

  window.WebSocket = MockWebSocket
  window.__DEMO_STATIC_MOCK__ = true
  void RealWS
})()
