"""由启动器和独立调试进程共用。只在操作真机时才导入 uiautomator2。"""

import ast
import base64
import io
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "com.taobao.taobao"
SCRIPTS = {
    "淘金币任务.py": ("find_coin_btn", "find_earn_btn"),
    "淘宝芭芭农场.py": ("find_farm_btn", "find_fertilizer_btn"),
}
STAGES = (
    "启动淘宝",
    "进入活动",
    "打开任务列表",
    "检查弹窗",
    "附加步骤",
    "查找任务",
    "执行任务",
    "返回列表",
    "结束",
)
BLOCKED = re.compile(
    "支付|购买|下单|付款|转账|授权|登录|验证码|密码|同意|充值|捐赠|开通|订阅|删除|人脸|签约|交易|验证身份|确认订单"
)
FIELDS = ("text", "desc", "resource", "klass")


def hierarchy(xml):
    """按文档顺序输出可见节点，保留父子关系，不传出密码内容。"""
    rows = []

    def walk(element, parent, depth):
        a = element.attrib
        if a.get("password") == "true" or a.get("visible-to-user") == "false":
            return
        box = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", a.get("bounds", ""))
        if box:
            x, y, r, b = map(int, box.groups())
            if x < r and y < b:
                rows.append(
                    dict(
                        text=a.get("text", ""),
                        desc=a.get("content-desc", ""),
                        resource=a.get("resource-id", ""),
                        klass=a.get("class", ""),
                        package=a.get("package", ""),
                        clickable=a.get("clickable") == "true",
                        enabled=a.get("enabled") != "false",
                        bounds=[x, y, r, b],
                        depth=depth,
                        parent=parent,
                    )
                )
                parent = len(rows) - 1
                depth += 1
        for child in element:
            walk(child, parent, depth)

    walk(ET.fromstring(xml), -1, 0)
    return rows


def resolve(rows, rule):
    """始终基于最新控件树匹配，不复用截图坐标。"""
    nodes = [n for n in rows if n["package"] == PACKAGE]
    guard = rule["guard"]
    if guard and not any(guard in (n["text"], n["desc"]) for n in nodes):
        raise ValueError("未找到页面标识")
    targets = [
        n for n in nodes if n["enabled"] and all(not rule[k] or n[k] == rule[k] for k in FIELDS)
    ]
    if len(targets) != 1:
        raise ValueError(f"匹配到 {len(targets)} 个目标，需唯一匹配，请调整定位条件")
    target = targets[0]
    if BLOCKED.search(target["text"] + target["desc"]) or target["text"] in (
        "确认",
        "确定",
        "允许",
    ):
        raise ValueError("敏感操作或通用确认按钮不支持自动点击")
    return target


def tap(device, rule, rows):
    target = resolve(rows, rule)
    if device.app_current().get("package") != PACKAGE:
        raise ValueError("当前前台应用不是淘宝")
    x, y, r, b = target["bounds"]
    device.click((x + r) // 2, (y + b) // 2)


class Studio:
    def __init__(self, rules):
        self.rules = [r for r in rules if r["enabled"]]
        self.round = 0
        self.hits: dict[int, int] = {}

    def stage(self, index, title=None):
        if index == 3:
            self.round += 1
        detail = " · " + " ".join(str(title).split())[:120] if title else ""
        print(f"[流程] {index} {self.round} {STAGES[index]}{detail}", flush=True)

    def before_tasks(self, device):
        if self.round == 1 and any(r["kind"] == "step" for r in self.rules):
            self.stage(4)
            self.apply(device, "step")
        self.stage(5)

    def skip(self, original, name):
        if original(name):
            return True
        if any(r["kind"] == "skip" and r["text"] in name for r in self.rules) or (
            any(r["kind"] == "button" for r in self.rules) and BLOCKED.search(name)
        ):
            print("[工作台] 跳过", name)
            return True
        return False

    def apply(self, d, kind):
        candidates = [
            (i, r)
            for i, r in enumerate(self.rules)
            if r["kind"] == kind and self.hits.get(i, 0) < (3 if kind == "popup" else 1)
        ]
        if not candidates:
            return
        try:
            rows = hierarchy(d.dump_hierarchy())
            for i, rule in candidates:
                try:
                    tap(d, rule, rows)
                except ValueError as exc:
                    if kind == "step" or str(exc) not in ("未找到页面标识",):
                        print("[工作台]", rule["name"], str(exc))
                    continue
                self.hits[i] = self.hits.get(i, 0) + 1
                print("[工作台] 已点击", rule["name"])
                time.sleep(1)
                rows = hierarchy(d.dump_hierarchy())
        except Exception as exc:
            print("[工作台] 暂停本次规则检查", str(exc))


def adapt(source, script, studio):
    """按函数和调用语义匹配两个版本。只修改内存中的语法树，保留原行号。"""
    entry, listing = SCRIPTS[script]
    tree = ast.parse(source)
    funcs = {f.name: f for f in tree.body if isinstance(f, ast.FunctionDef)}
    loops = [n for n in tree.body if isinstance(n, ast.While)]
    if len(loops) != 1 or not {entry, listing, "back_to_task"} <= funcs.keys():
        raise ValueError("入口函数或主循环已变化")
    loop = loops[0]
    calls = [n for n in ast.walk(loop) if isinstance(n, ast.Call)]
    patterns = [
        kw
        for n in ast.walk(loop)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "to_btn" for t in n.targets)
        and isinstance(n.value, ast.Call)
        for kw in n.value.keywords
        if kw.arg == "textMatches"
    ]
    if (
        len(patterns) != 1
        or not isinstance(patterns[0].value, ast.Constant)
        or not isinstance(patterns[0].value.value, str)
        or not any(ast.unparse(c.func) == "need_click_view.click" for c in calls)
        or not all(
            any(isinstance(c.func, ast.Name) and c.func.id == name for c in calls)
            for name in ("task_loop", "check_popup", "check_chars_exist")
        )
    ):
        raise ValueError("任务筛选或执行逻辑已变化")
    labels = [re.escape(r["text"]) for r in studio.rules if r["kind"] == "button"]
    if labels:
        patterns[0].value.value += "|" + "|".join(labels)

    def code(expr, anchor):
        return ast.increment_lineno(ast.parse(expr), anchor.lineno - 1).body

    class Hooks(ast.NodeTransformer):
        def visit_Call(self, node):
            if isinstance(node.func, ast.Name) and node.func.id == "check_chars_exist":
                if len(node.args) != 1 or node.keywords:
                    raise ValueError("任务过滤器参数已变化")
                node.args.insert(0, node.func)
                node.func = ast.Attribute(
                    value=ast.Name(id="_studio", ctx=ast.Load()), attr="skip", ctx=ast.Load()
                )
            return node

        def visit_Expr(self, node):
            call = node.value
            if isinstance(call, ast.Call):
                if ast.unparse(call.func) == "need_click_view.click":
                    return [*code("_studio.stage(6, locals().get('task_name'))", node), node]
                if ast.unparse(call.func) == "check_popup":
                    return [*code("_studio.apply(d,'popup')", node), node]
            return node

    Hooks().visit(tree)
    for name, index in ((entry, 1), (listing, 2), ("back_to_task", 7)):
        body = funcs[name].body
        body[:0] = code(f"_studio.stage({index})", body[0])
        if index == 2:
            body[1:1] = code("_studio.apply(d,'popup')", body[0])
        if index != 7:
            for block in body:
                if isinstance(block, ast.While):
                    block.body[:0] = code("_studio.apply(d,'popup')", block)
    loop.body[:0] = code("_studio.stage(3)", loop)
    # 两个脚本均在主循环内 check_popup 之后判断领取和可执行项目。
    checks = [n.body for n in loop.body if isinstance(n, ast.Try)]
    anchors = [
        (body, i)
        for body in checks
        for i, n in enumerate(body)
        if isinstance(n, ast.Expr)
        and isinstance(n.value, ast.Call)
        and isinstance(n.value.func, ast.Name)
        and n.value.func.id == "check_popup"
    ]
    if len(anchors) != 1:
        raise ValueError("主循环弹窗检查点已变化")
    body, i = anchors[0]
    body[i + 1 : i + 1] = code("_studio.before_tasks(d)", body[i])
    tree.body[:0] = code("_studio.stage(0)", tree.body[0])
    tree.body.extend(code("_studio.stage(8)", tree.body[-1]))
    return ast.fix_missing_locations(tree)


def prepare(source, path, namespace, rules, revision):
    studio = Studio(rules)
    try:
        tree = adapt(source, Path(path).name, studio)
        compiled = compile(tree, path, "exec")
    except (ValueError, TypeError, SyntaxError) as exc:
        print("[工作台] 当前脚本不兼容", str(exc))
        if studio.rules:
            raise RuntimeError("已停止执行，请重新检查工作台规则") from exc
        return compile(source, path, "exec")
    namespace["_studio"] = studio
    print(f"[工作台] 版本 v{revision} · 已启用 {len(studio.rules)} 条规则")
    return compiled


def inspect_device(serial, request):
    from importlib import import_module

    d = import_module("uiautomator2").connect(serial)
    action = request["action"]
    if action == "back":
        d.press("back")
    elif action in ("up", "down"):
        d.swipe_ext(action, scale=0.55)
    elif action == "tap":
        tap(d, dict(request["target"], guard=""), hierarchy(d.dump_hierarchy()))
    elif action == "test":
        rule = request["rule"]
        nodes = hierarchy(d.dump_hierarchy())
        if rule["kind"] == "skip":
            count = sum(n["package"] == PACKAGE and rule["text"] in n["text"] for n in nodes)
            return {"message": f"当前页面有 {count} 个控件包含该关键词，未点击"}
        if rule["kind"] == "button":
            rule = dict(rule, klass="android.widget.Button", desc="", resource="", guard="")
        tap(d, rule, nodes)
    if action != "capture":
        time.sleep(0.7)
    image = d.screenshot()
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="JPEG", quality=87)
    return dict(
        nodes=hierarchy(d.dump_hierarchy()),
        image=base64.b64encode(buf.getvalue()).decode(),
        message="已发送点击，请核对新画面" if action in ("test", "tap") else "已捕获当前页面",
    )


if __name__ == "__main__":
    try:
        result = inspect_device(sys.argv[1], json.load(sys.stdin))
    except Exception as error:
        result = {"error": str(error)[:250]}
    print(json.dumps(result))
