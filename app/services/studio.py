"""工作台的版本库和设备独占租约。与单进程任务调度器共用事件循环。"""

import json
import os
import secrets
import time
from datetime import datetime
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.data_paths import studio_dir
from app.services.studio_runtime import BLOCKED, SCRIPTS, STAGES

Script = Literal["淘金币任务.py", "淘宝芭芭农场.py"]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_max_length=256)
    kind: Literal["popup", "step", "button", "skip"]
    name: str = Field(min_length=1, max_length=60)
    enabled: bool = True
    guard: str = ""
    text: str = ""
    desc: str = ""
    resource: str = ""
    klass: str = ""

    @model_validator(mode="after")
    def validate_target(self) -> Self:
        if self.kind in ("skip", "button"):
            if not self.text:
                raise ValueError("请填写按钮文字或关键词")
            self.guard = self.desc = self.resource = self.klass = ""
        elif not self.guard or not (self.text or self.desc or self.resource):
            raise ValueError("需填写页面标识及至少一项定位条件")
        if self.kind != "skip" and (
            BLOCKED.search(self.text + self.desc + self.guard)
            or self.text in ("确认", "确定", "允许")
        ):
            raise ValueError("不能添加敏感操作或通用确认按钮")
        return self


class Version(BaseModel):
    revision: int = Field(ge=0)
    saved: str = ""
    rules: list[Rule] = Field(default_factory=list, max_length=60)


def versions(script: str) -> list[Version]:
    path = version_file(script)
    if not path.exists():
        return [Version(revision=0)]
    entries = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("规则文件内容异常")
    return [Version.model_validate(item) for item in entries]


def version_file(script: str) -> Path:
    if script not in SCRIPTS:
        raise ValueError("脚本尚未适配")
    return studio_dir() / (script + ".json")


def save(script: str, edit: Version) -> list[Version]:
    history = versions(script)
    if edit.revision != history[0].revision:
        raise ValueError("规则已在其他窗口更新，请重新加载后再编辑")
    version = Version(
        revision=edit.revision + 1,
        rules=edit.rules,
        saved=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    history = [version, *history[:19]]
    path = version_file(script)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps([v.model_dump() for v in history], ensure_ascii=False), encoding="utf8"
    )
    os.replace(tmp, path)
    return history


class Lease:
    def __init__(self):
        self.token = secrets.token_urlsafe(32)
        self.until = time.monotonic() + 90
        self.busy = False


leases: dict[str, Lease] = {}


def occupied(serial: str) -> bool:
    lease = leases.get(serial)
    if lease and not lease.busy and lease.until <= time.monotonic():
        del leases[serial]
        return False
    return lease is not None


def parse_stage(text: str) -> dict | None:
    parts = text.split(" ", 3)
    if len(parts) != 4 or parts[0] != "[流程]" or not parts[1].isdigit() or not parts[2].isdigit():
        return None
    if (
        not text.isprintable()
        or not parts[1].isascii()
        or not parts[2].isascii()
        or len(parts[1]) > 2
        or len(parts[2]) > 9
    ):
        return None
    index = int(parts[1])
    stage, _, detail = parts[3].partition(" · ")
    if index >= len(STAGES) or stage != STAGES[index]:
        return None
    return {
        "index": index,
        "round": int(parts[2]),
        "at": datetime.now().isoformat(),
        "detail": detail[:120],
    }
