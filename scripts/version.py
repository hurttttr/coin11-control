"""同步或校验平台版本。仅依赖 Python 3.12 标准库。"""

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUMBER = r"(?:0|[1-9][0-9]*)"
VERSION = rf"{NUMBER}\.{NUMBER}\.{NUMBER}"


def replace_once(text: str, pattern: str, version: str) -> str:
    result, count = re.subn(pattern, lambda m: m[1] + version, text, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"版本字段匹配了 {count} 次，预期 1 次。请检查文件格式。")
    return result


def plan(root: Path, target: str | None = None) -> tuple[str, dict[Path, str]]:
    paths = ("pyproject.toml", "uv.lock", "frontend/package.json",
             "frontend/package-lock.json", "README.md")
    files = {name: (root / name).read_bytes().decode("utf-8") for name in paths}
    project = tomllib.loads(files["pyproject.toml"])["project"]
    version = target if target is not None else project["version"]
    if not re.fullmatch(VERSION, version):
        raise ValueError("请使用主版本.次版本.修订号，例如 0.6.5")

    updated = files.copy()
    updated["pyproject.toml"] = replace_once(
        files["pyproject.toml"], r'(^\[project\]\s+name = "coin11-control"\s+version = ")[^"]+', version
    )
    updated["uv.lock"] = replace_once(
        files["uv.lock"], r'(^name = "coin11-control"\s+version = ")[^"]+', version
    )
    for name in ("frontend/package.json", "frontend/package-lock.json"):
        updated[name] = replace_once(files[name], r'(^  "version": ")[^"]+', version)
        if name.endswith("-lock.json"):
            updated[name] = replace_once(
                updated[name], r'(^      "name": "coin11-control-frontend",\s+"version": ")[^"]+', version
            )
        doc = json.loads(updated[name])
        if doc["version"] != version or ("packages" in doc and doc["packages"][""]["version"] != version):
            raise ValueError(f"{name} 根包版本不一致")
    updated["README.md"] = replace_once(
        files["README.md"], r'(shields\.io/badge/版本-v)[^-\s?]+', version
    )
    return version, {root / k: v for k, v in updated.items() if files[k] != v}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="只检查，版本不一致时退出码为 1")
    mode.add_argument("--sync", action="store_true", help="按 pyproject.toml 同步所有文件")
    mode.add_argument("--set", dest="version", help="设置版本并同步，例如 0.6.6")
    parser.add_argument("--tag", help="额外校验发布标签，例如 v0.6.5")
    args = parser.parse_args()
    try:
        version, changes = plan(ROOT, args.version)
        if args.tag is not None and args.tag != f"v{version}":
            raise ValueError(f"发布标签 {args.tag} 与项目版本 v{version} 不一致")
        if args.check and changes:
            print("版本不一致，请运行 python scripts/version.py --sync", file=sys.stderr)
            for path in changes:
                print(path.relative_to(ROOT), file=sys.stderr)
            return 1
        for path, content in changes.items():
            path.write_bytes(content.encode("utf-8"))
            print(f"已更新 {path.relative_to(ROOT)}")
        print(f"Coin11 Control v{version}")
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
