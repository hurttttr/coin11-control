"""在临时副本中验证版本变更，不改动工作区的发布文件。"""

import json
import shutil
import sys
import tomllib

import pytest

from app.core.runtime import app_version
from scripts import version


@pytest.fixture()
def project(tmp_path, monkeypatch):
    (tmp_path / "frontend").mkdir()
    for name in ("pyproject.toml", "uv.lock", "README.md", "frontend/package.json",
                 "frontend/package-lock.json"):
        shutil.copyfile(version.ROOT / name, tmp_path / name)
    monkeypatch.setattr(version, "ROOT", tmp_path)
    return tmp_path


def test_versions_are_aligned():
    current, changes = version.plan(version.ROOT)
    assert app_version() == current
    assert not changes


def test_set_sync_and_tag(project, monkeypatch):
    def run(*args):
        monkeypatch.setattr(sys, "argv", ["version.py", *args])
        return version.main()

    old = tomllib.loads((project / "uv.lock").read_text(encoding="utf8"))
    assert run("--set", "1.23.45") == 0
    assert run("--check", "--tag", "v1.23.45") == 0
    assert run("--check", "--tag", "v1.23.46") == 1
    new = tomllib.loads((project / "uv.lock").read_text(encoding="utf8"))
    for package in old["package"]:
        if package["name"] == "coin11-control":
            package["version"] = "1.23.45"
    assert old == new
    lock = json.loads((project / "frontend/package-lock.json").read_bytes())
    assert lock["version"] == lock["packages"][""]["version"] == "1.23.45"
    manifest = project / "frontend/package.json"
    manifest.write_bytes(manifest.read_bytes().replace(b"1.23.45", b"1.23.44", 1))
    assert run("--check") == 1
    assert b"1.23.44" in manifest.read_bytes()
    assert run("--sync") == 0
    assert run("--check") == 0


def test_bad_version_or_missing_field_does_not_partially_write(project, monkeypatch):
    original = (project / "pyproject.toml").read_bytes()
    with pytest.raises(ValueError):
        version.plan(project, "0.03.4")
    (project / "README.md").write_text("No badge", encoding="utf8")
    monkeypatch.setattr(sys, "argv", ["version.py", "--set", "1.2.3"])
    assert version.main() == 1
    assert (project / "pyproject.toml").read_bytes() == original
