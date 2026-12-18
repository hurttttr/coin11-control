"""
任务引擎核心回归测试

覆盖：
1. 停止队列后不再启动下一个任务（最严重缺陷回归）
2. 停止后子进程被真正杀死（进程树终止）
3. 任务超时：标记失败并继续执行下一个任务
4. log_lines 内存上限生效
5. 入队白名单校验（防回归）

环境约定：不依赖真实 ADB / coin11-tb 仓库。
- 使用工作区内的临时目录（.test-tmp/...），避免沙箱禁止写系统 TEMP
- 通过环境变量 COIN11_TB_PATH + get_settings.cache_clear() 重定向脚本目录
"""

import asyncio
import os
import time

import pytest

# 哑脚本内容（在伪 coin11_tb 目录中由 launcher 执行）
SLEEP_FOREVER = '\n'.join([
    "import time",
    "print('TASK1_STARTED', flush=True)",
    "time.sleep(3600)  # 长时间挂起，用于测试停止/超时",
    "",
])
QUICK = '\n'.join([
    "print('QUICK_OK', flush=True)",
    "",
])
UTILS_STUB = '\n'.join([
    "def set_terminal_title(*args, **kwargs):",
    "    pass",
    "def select_device(*args, **kwargs):",
    "    return 'FAKE'",
    "",
])
FAKE_SCRIPTS = {
    "sleep_forever.py": SLEEP_FOREVER,
    "quick.py": QUICK,
    "utils.py": UTILS_STUB,
}


@pytest.fixture()
def engine(monkeypatch, tmp_path):
    """构造独立 TaskEngine：伪 coin11_tb 目录 + 独立配置 + 小超时"""
    test_dir = str(tmp_path)
    tb_dir = os.path.join(test_dir, "coin11_tb")
    os.makedirs(tb_dir, exist_ok=True)
    for name, content in FAKE_SCRIPTS.items():
        with open(os.path.join(tb_dir, name), "w", encoding="utf-8") as f:
            f.write(content)

    settings_file = os.path.join(test_dir, "auto_task_settings.json")
    with open(settings_file, "w", encoding="utf-8") as f:
        f.write('{"auto_tasks": []}')

    monkeypatch.setenv("COIN11_TB_PATH", tb_dir)
    monkeypatch.setenv("AUTO_TASK_SETTINGS_FILE", settings_file)

    # 清除 settings 缓存，让新的 TaskEngine 读到 COIN11_TB_PATH
    from app.core.config import get_settings

    get_settings.cache_clear()

    from app.services.task_engine import TaskEngine

    eng = TaskEngine(task_timeout=None)  # 默认不限时；超时测试内单独设置
    yield eng

    # 释放本次执行的队列和配置缓存
    eng._queues.clear()
    eng._running.clear()
    eng._current_task.clear()
    get_settings.cache_clear()


async def _wait_until(cond, timeout=10.0, interval=0.05):
    """轮询等待条件成立，超时则断言失败"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return
        await asyncio.sleep(interval)
    raise AssertionError(f"等待条件超时（{timeout}s）: {cond}")


async def test_stop_queue_does_not_start_next_task(engine):
    """核心回归：停止队列后绝不启动下一个任务"""
    from app.services.task_engine import TaskEngine

    assert isinstance(engine, TaskEngine)
    DEV = "test-device-stop"
    t1 = await engine.enqueue(DEV, "sleep_forever.py")
    t2 = await engine.enqueue(DEV, "quick.py")

    started = await engine.start_queue(DEV)
    assert started is True
    # 等待任务1进入 running（子进程已启动）
    await _wait_until(
        lambda: engine._current_task.get(DEV) is t1 and t1.status == "running",
        timeout=10.0,
    )

    # 关键：停止队列，等待 runner 完全退出
    await engine.stop_queue(DEV)

    # 1) 任务1被标记失败（手动停止）
    assert t1.status == "failed"
    # 2) 任务2必须仍是 pending，且从未被启动
    assert t2.status == "pending", f"停止队列后任务2不应被启动，实际 status={t2.status}"
    assert not t2.log_lines, "任务2不应产生任何日志"

    # 3) run 状态已清理，可再次启动
    assert engine._running.get(DEV) is None
    assert engine._current_task.get(DEV) is None


async def test_stop_queue_kills_subprocess(engine):
    """回归：停止队列后子进程被真正杀死"""
    DEV = "test-device-kill"
    t1 = await engine.enqueue(DEV, "sleep_forever.py")
    await engine.start_queue(DEV)
    await _wait_until(
        lambda: engine._current_task.get(DEV) is t1 and t1.status == "running"
        and t1._process is not None,
        timeout=10.0,
    )
    # running 先于异步进程创建，等句柄就绪后再验证终止行为。
    assert t1._process is not None, "子进程句柄应已被记录"
    proc = t1._process

    await engine.stop_queue(DEV)
    # 等一小会儿让 taskkill 生效（stop_queue 内部已等待终止任务完成）
    await _wait_until(lambda: proc.poll() is not None, timeout=10.0)
    assert proc.poll() is not None, "停止队列后子进程必须已被杀死"
    assert t1.status == "failed"


async def test_task_timeout_fails_and_continues(engine):
    """回归：任务超时 → 标记 failed + 超时日志，且继续执行下一个任务"""
    DEV = "test-device-timeout"
    t1 = await engine.enqueue(DEV, "sleep_forever.py")
    t2 = await engine.enqueue(DEV, "quick.py")

    # 仅此测试启用短超时（0.8s），且只作用于任务1
    engine.task_timeout = 0.8
    await engine.start_queue(DEV)
    # 任务1先 running，随后因 0.8s 超时
    await _wait_until(
        lambda: engine._current_task.get(DEV) is t1 and t1.status == "running",
        timeout=10.0,
    )
    # 关键：任务1尚未超时（其 0.8s 超时已提交），此时把引擎超时关掉，
    # runner 启动任务2时会快照到 None —— 避免任务2被误杀
    engine.task_timeout = None
    await _wait_until(lambda: t1.status != "running", timeout=10.0)
    assert t1.status == "failed", f"超时后任务1应为 failed, 实际 {t1.status}"

    log1 = "\n".join(t1.log_lines)
    assert "[系统] 任务执行超时" in log1, f"任务1日志应含超时提示:\n{log1}"

    # 队列继续执行任务2（quick.py 立即打印 QUICK_OK 后正常退出）
    await _wait_until(
        lambda: engine._current_task.get(DEV) is t2 and t2.status == "running",
        timeout=10.0,
    )
    await _wait_until(lambda: t2.status in ("completed", "failed"), timeout=10.0)
    assert t2.status == "completed", f"任务2应正常完成, 实际 {t2.status}"
    assert any("QUICK_OK" in line for line in t2.log_lines), "任务2日志应含 QUICK_OK 标记"


async def test_task_idle_timeout_detects_hang(engine):
    """脚本既不打印也不退出（while True 转死）→ 空闲阈值触发，不必等总时长

    这是"中途卡住"的正确检测方式：脚本里 check_verify / find_farm_btn /
    "升级赛车" 等循环在条件不满足时会永远转下去且不打印任何东西。
    """
    DEV = "test-device-idle"
    t1 = await engine.enqueue(DEV, "sleep_forever.py")
    t2 = await engine.enqueue(DEV, "quick.py")

    engine.task_idle_timeout = 0.5  # 仅此测试启用极短空闲阈值
    engine.task_timeout = None
    await engine.start_queue(DEV)

    await _wait_until(lambda: t1.status == "failed", timeout=10.0)
    log1 = "\n".join(t1.log_lines)
    assert "长时间无输出" in log1, f"应按卡死处理:\n{log1}"
    assert t1.last_summary == "长时间无输出"

    # 卡死不等同于用户取消：队列继续执行下一个任务
    await _wait_until(lambda: t2.status == "completed", timeout=10.0)
    assert any("QUICK_OK" in line for line in t2.log_lines)


async def test_wifi_auto_assignment_remembers_phone_after_restart(engine, monkeypatch):
    from app.services import auto_task_runner as runner
    from app.services.auto_task_history import AutoTaskHistory

    first, second = "192.168.1.5:36101", "192.168.1.6:42102"
    async def adb(*args, timeout):
        assert args[2:] == ("shell", "getprop", "ro.serialno")
        return "PHONE123", "", 0

    monkeypatch.setattr(runner, "_auto_task_triggered", set())
    monkeypatch.setattr(runner.device_manager, "run_adb", adb)
    monkeypatch.setattr(runner.auto_task_settings, "get_auto_tasks", lambda: ["quick.py"])
    monkeypatch.setattr(runner, "task_engine", engine)
    monkeypatch.setattr(runner, "start_device_queue", engine.start_queue)
    await runner.run_auto_tasks(first)
    await _wait_until(lambda: not engine.is_running(first))
    assert (await engine.get_queue(first))[0]["status"] == "completed"

    restarted = AutoTaskHistory()
    monkeypatch.setattr(runner, "auto_task_history", restarted)
    await runner.run_auto_tasks(second)
    assert await engine.get_queue(second) == []

    runner.forget_device(second)
    monkeypatch.setattr(AutoTaskHistory, "_today", staticmethod(lambda: "2099-01-01"))
    await runner.run_auto_tasks(second)
    await _wait_until(lambda: not engine.is_running(second))
    assert (await engine.get_queue(second))[0]["status"] == "completed"


async def test_auto_assignment_reuses_unfinished_task(engine):
    task = await engine.enqueue("phone", "quick.py")
    for status in ("pending", "running", "failed"):
        task.status = status
        await engine.ensure_auto_task("phone", "quick.py", "phone")
        assert len(await engine.get_queue("phone")) == 1


async def test_success_records_daily_completion(engine):
    """成功完成的任务记入当日完成记录"""
    from app.services.auto_task_history import auto_task_history

    DEV = "test-device-history"
    ok = await engine.enqueue(DEV, "quick.py")
    engine.task_timeout = None
    await engine.start_queue(DEV)
    await _wait_until(lambda: ok.status == "completed", timeout=10.0)

    assert auto_task_history.is_completed_today(DEV, "quick.py")


async def test_failure_does_not_record_daily_completion(engine):
    """超时的任务不算做完，不写当日完成记录"""
    from app.services.auto_task_history import auto_task_history

    DEV = "test-device-failed-history"
    failed = await engine.enqueue(DEV, "sleep_forever.py")
    engine.task_timeout = 0.3
    await engine.start_queue(DEV)
    await _wait_until(lambda: failed.status == "failed", timeout=10.0)

    assert not auto_task_history.is_completed_today(DEV, "sleep_forever.py")


async def test_rerun_resets_state_and_logs(engine):
    """重跑必须清掉上一轮日志与结束时间。

    旧实现保留 log_lines / finished_at：上一轮的"[系统] 任务执行超时"留在
    新一轮日志中间，看起来就像"本轮中途超时"；finished_at 还会早于 started_at。
    """
    DEV = "test-device-rerun"
    t1 = await engine.enqueue(DEV, "sleep_forever.py")

    engine.task_timeout = 0.3
    await engine.start_queue(DEV)
    await _wait_until(lambda: t1.status == "failed", timeout=10.0)
    assert t1.finished_at is not None
    assert t1.run_count == 1

    # 重跑：总时长放开，避免再次超时
    engine.task_timeout = None
    await engine.start_queue(DEV)
    await _wait_until(lambda: t1.status == "running", timeout=10.0)

    # 运行中就不能残留上一轮的结束时间（否则 finished_at < started_at）
    assert t1.finished_at is None, "重跑开始后必须清空 finished_at"
    assert t1.run_count == 2
    assert t1.log_lines[0] == "[系统] 第 2 次执行（上次：任务执行超时）"
    assert "[系统] 任务执行超时" not in list(t1.log_lines)[1:], "上一轮超时标记必须被清掉"

    await engine.stop_queue(DEV)


async def test_log_lines_capped(engine):
    """回归：log_lines 使用 deque 有上限，to_dict/get_replay_logs 切片仍正确"""
    from app.services.task_engine import Task

    DEV = "test-device-capped"
    t1 = await engine.enqueue(DEV, "quick.py")

    # 直接灌入超过上限的日志（模拟长跑任务疯狂输出）
    for i in range(Task.MAX_LOG_LINES + 3000):
        t1.log_lines.append(f"line {i}")

    assert len(t1.log_lines) == Task.MAX_LOG_LINES, "log_lines 长度应被限制在上限"

    d = t1.to_dict()
    lines = d["log"].split("\n")
    assert len(lines) == 200, "to_dict 应只暴露最近 200 行"
    # 总共追加了 MAX_LOG_LINES + 3000 行，deque 只保留最后 MAX_LOG_LINES 行：
    # 保留行号区间 [3000, MAX_LOG_LINES + 2999]；其中最后 200 行是 [4800, 4999]
    assert lines[0] == "line 4800", f"第一个保留行应为 4800, 实际 {lines[0]}"
    assert lines[-1] == f"line {Task.MAX_LOG_LINES + 2999}"  # 4999 = 最后追加的行号

    replay = await engine.get_replay_logs(DEV)
    assert len(replay) == 1
    assert replay[0]["lines"][0] == "line 4800"
    assert replay[0]["lines"][-1] == f"line {Task.MAX_LOG_LINES + 2999}"


async def test_enqueue_rejects_unknown_script(engine):
    """回归：白名单校验拒绝不存在/未收录的脚本名"""
    from app.services.task_engine import TaskEngine

    assert isinstance(engine, TaskEngine)
    DEV = "test-device-whitelist"
    with pytest.raises(ValueError):
        await engine.enqueue(DEV, "not_on_disk.py")
    # 队列保持为空
    assert await engine.get_queue(DEV) == []


async def test_deps_unavailable_fails_task_and_continues(engine, monkeypatch):
    """脚本依赖不可用 → 该任务标记失败（日志给出原因），队列继续跑下一个任务。

    镜像默认不预装 torch/easyocr（约 1.5 GB），依赖在任务启动前按需下载；
    下载失败必须让任务明确失败，而不是让子进程抛 ImportError 让人摸不着头脑，
    也不能因此把整条队列卡死。
    """
    from app.services import runtime_deps as deps_mod

    async def fake_ensure(log=None, force=False):
        if log is not None:
            await log("[依赖] 模拟安装失败")
        deps_mod.runtime_deps._message = "模拟：依赖安装失败"
        return False

    monkeypatch.setattr(deps_mod.runtime_deps, "ensure", fake_ensure)

    DEV = "test-device-deps"
    t1 = await engine.enqueue(DEV, "quick.py")
    await engine.start_queue(DEV)

    await _wait_until(lambda: t1.status == "failed", timeout=10.0)
    log_text = "\n".join(t1.log_lines)
    assert "[依赖] 模拟安装失败" in log_text
    assert "脚本依赖不可用" in log_text
    assert t1.last_summary == "依赖不可用"
    # 从未真正启动子进程
    assert t1._process is None


async def test_stop_queue_while_deps_installing_marks_failed(engine, monkeypatch):
    """停止队列恰逢依赖下载中：任务必须落在 failed，不能永远停在 running。

    依赖安装可能持续十几分钟，用户此时点「停止队列」很常见；安装等待被取消后
    如果跳过 CancelledError 分支，任务状态会永久停在 running（队列也无法再启动）。
    """
    from app.services import runtime_deps as deps_mod

    async def slow_ensure(log=None, force=False):
        await asyncio.sleep(30)  # 模拟正在下载
        return True

    monkeypatch.setattr(deps_mod.runtime_deps, "ensure", slow_ensure)

    DEV = "test-device-deps-cancel"
    t1 = await engine.enqueue(DEV, "quick.py")
    await engine.start_queue(DEV)
    await _wait_until(lambda: engine._current_task.get(DEV) is t1, timeout=10.0)

    await engine.stop_queue(DEV)

    assert t1.status == "failed", f"停止后任务应为 failed，实际 {t1.status}"
    assert t1.last_summary == "手动取消"
    assert engine._running.get(DEV) is None


async def test_completed_run_persisted_and_removed_snapshot_skipped(engine):
    from app.services.task_history import RunHistory

    engine.history.load()
    changed = asyncio.Event()
    engine.listeners.add(changed)
    first = await engine.enqueue("dev", "quick.py")
    second = await engine.enqueue("dev", "quick.py")
    assert changed.is_set()
    changed.clear()
    statuses = []

    async def on_status(device, task_id, status):
        statuses.append(status)
        if status == "running":
            await engine.dequeue(device, second.id)

    await engine.start_queue("dev", status_callback=on_status)
    await _wait_until(lambda: not engine.is_running("dev"))
    await engine.history.flush()
    assert statuses == ["running", "completed"]
    assert first.finished_at and second.started_at is None
    assert changed.is_set()
    history = RunHistory()
    history.load()
    assert len(history.rows) == 1
    assert history.rows[0]["status"] == "completed"
    assert history.rows[0]["duration"] >= 0
    assert "log" not in history.rows[0]
    assert (await engine.get_queue("dev", include_log=False))[0]["log"] == ""


async def test_repeated_task_ids_and_empty_queues(engine):
    task = await engine.enqueue("dev", "quick.py")
    assert await engine.reorder("dev", [task.id, task.id]) == [task]
    await engine.dequeue("dev", task.id)
    assert not engine._queues
    assert not await engine.dequeue("unknown", "unknown")
    assert not engine._queues


async def test_stop_during_process_creation_waits_for_handle(engine, monkeypatch):
    import threading

    from app.services import task_engine as module

    entered = threading.Event()
    release = threading.Event()
    original = module.create_launcher_script

    def delayed_launcher(**kwargs):
        entered.set()
        release.wait(3)
        return original(**kwargs)

    monkeypatch.setattr(module, "create_launcher_script", delayed_launcher)
    task = await engine.enqueue("slow-start", "sleep_forever.py")
    await engine.start_queue("slow-start")
    await _wait_until(entered.is_set)
    stop = asyncio.create_task(engine.stop_queue("slow-start"))
    await asyncio.sleep(0.05)
    release.set()
    await asyncio.wait_for(stop, timeout=10)
    assert task._process is not None and task._process.poll() is not None
    assert task.status == "failed"
    assert len(engine.history.rows) == 1
