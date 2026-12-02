# -*- coding: utf-8 -*-
"""按落地页实际用到的字符裁剪得意黑与 Inter 字体子集。

源字体只在开发机本地，路径通过命令行参数传入，不在脚本里写死本机路径。
用法（仓库根）：
    py -3.12 tools/site/subset_fonts.py --src design/prototype/workbench-2026-11/fonts
"""
# @author Env0i
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from fontTools import subset as ft_subset

ROOT = Path(__file__).resolve().parents[2]
SMILEY_LIMIT_BYTES = 150 * 1024
ASCII_PRINTABLE = "".join(chr(code) for code in range(0x20, 0x7F))
INTER_EXTRA = "·×–—…｜“”‘’°"


def collect_page_chars(site_dir: Path) -> str:
    """收集 index.html 与 landing.js 中出现的全部非控制字符与可打印 ASCII。"""
    chars = set(ASCII_PRINTABLE)
    for name in ("index.html", "landing.js"):
        text = (site_dir / name).read_text(encoding="utf-8")
        for ch in text:
            if ord(ch) >= 0x20 and ch != "\uFEFF":
                chars.add(ch)
    return "".join(sorted(chars, key=ord))


def collect_inter_chars(page_chars: str) -> str:
    """Inter 只保留 ASCII 与页面用到的拉丁/通用标点符号，不塞汉字。"""
    chars = set(ASCII_PRINTABLE) | set(INTER_EXTRA)
    for ch in page_chars:
        if ord(ch) < 0x2E80:
            chars.add(ch)
    return "".join(sorted(chars, key=ord))


def subset_font(src: Path, dst: Path, text: str) -> tuple[int, int]:
    """用 fontTools 裁剪单个字体为 woff2，返回（裁剪前字节数，裁剪后字节数）。"""
    options = ft_subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["*"]
    options.desubroutinize = False
    font = ft_subset.load_font(str(src), options)
    try:
        subsetter = ft_subset.Subsetter(options=options)
        subsetter.populate(text=text)
        subsetter.subset(font)
        dst.parent.mkdir(parents=True, exist_ok=True)
        ft_subset.save_font(font, str(dst), options)
    finally:
        font.close()
    return src.stat().st_size, dst.stat().st_size


def copy_licenses(src_dir: Path, out_dir: Path) -> None:
    """把两份字体的 OFL 许可证一同复制到输出目录，随站点入库。"""
    for name in ("SmileySans-LICENSE.txt", "Inter-LICENSE.txt"):
        src = src_dir / name
        if not src.is_file():
            raise FileNotFoundError(f"缺少字体许可证文件：{src}")
        shutil.copy2(src, out_dir / name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="裁剪落地页得意黑与 Inter 字体子集")
    parser.add_argument("--src", required=True, type=Path, help="源字体目录路径")
    parser.add_argument("--site", type=Path, default=ROOT / "site", help="站点源码目录")
    parser.add_argument("--out", type=Path, default=None, help="子集输出目录（默认 <site>/fonts）")
    args = parser.parse_args(argv)

    src_dir = args.src.resolve()
    site_dir = args.site.resolve()
    out_dir = (args.out or (site_dir / "fonts")).resolve()
    smiley_src = src_dir / "SmileySans-Oblique.ttf.woff2"
    inter_src = src_dir / "InterVariable.woff2"
    for p in (smiley_src, inter_src):
        if not p.is_file():
            print(f"找不到源字体：{p}", file=sys.stderr)
            return 2

    page_chars = collect_page_chars(site_dir)
    inter_chars = collect_inter_chars(page_chars)
    s_before, s_after = subset_font(smiley_src, out_dir / "SmileySans-subset.woff2", page_chars)
    i_before, i_after = subset_font(inter_src, out_dir / "Inter-subset.woff2", inter_chars)
    (out_dir / "chars.txt").write_text(page_chars + "\n", encoding="utf-8")
    copy_licenses(src_dir, out_dir)

    print(f"SmileySans: {s_before / 1024:.1f} KB -> {s_after / 1024:.1f} KB ({len(page_chars)} chars)")
    print(f"Inter:      {i_before / 1024:.1f} KB -> {i_after / 1024:.1f} KB ({len(inter_chars)} chars)")
    if s_after > SMILEY_LIMIT_BYTES:
        print(f"错误：得意黑子集超过 150 KB 上限（{s_after} 字节）", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
