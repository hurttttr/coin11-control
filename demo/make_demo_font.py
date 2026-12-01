"""生成演示站需要的中文字体子集（只保留 mock 画面里用到的字符）。

用法：
    python make_demo_font.py
需要 fonttools（`pip install fonttools`）。产物写入 fonts/cjk-regular.ttf 与 fonts/cjk-bold.ttf，
供 server.py 在缺少系统中文字体的环境（如部署容器）里渲染模拟手机画面。
"""

from __future__ import annotations

import string
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SRC_REGULAR = Path(r"C:\Windows\Fonts\msyh.ttc")
SRC_BOLD = Path(r"C:\Windows\Fonts\msyhbd.ttc")
EXTRA = "，。：；、！？「」（）·—…％淘宝签到金币中心立即今日任务完成去浏览收藏分享好友逛购物车首页消息我的模拟画面天数连续"


def char_set() -> str:
    chars = {ch for ch in (HERE / "server.py").read_text(encoding="utf-8") if ord(ch) > 127}
    chars |= set(string.printable) | set(EXTRA)
    return "".join(sorted(chars))


def subset_font(src: Path, dst: Path, text: str) -> None:
    opts = subset.Options()
    opts.drop_tables += ["DSIG"]
    opts.hinting = False
    # msyh.ttc / msyhbd.ttc 都是 TrueType Collection，取第 0 号字面
    font = TTFont(str(src), fontNumber=0)
    subsetter = subset.Subsetter(options=opts)
    subsetter.populate(text=text)
    subsetter.subset(font)
    dst.parent.mkdir(parents=True, exist_ok=True)
    subset.save_font(font, str(dst), opts)
    print(f"{dst.name}: {dst.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    text = char_set()
    print(f"字符数 {len(text)}")
    subset_font(SRC_REGULAR, HERE / "fonts" / "cjk-regular.ttf", text)
    subset_font(SRC_BOLD, HERE / "fonts" / "cjk-bold.ttf", text)
