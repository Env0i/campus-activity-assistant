# -*- coding: utf-8 -*-
"""组装落地页静态产物并执行四项发布前自检（只用标准库）。

把 site/ 与 docs/images/、design/brand/ 的静态资产组装到输出目录（默认 dist/site/），
再检查：本地引用完整性、字体子集字符覆盖、SCHOOL_ORIGIN 主机名泄露、禁止产物。
用法（仓库根）：
    py -3.12 tools/site/build_site.py
    py -3.12 tools/site/build_site.py --out _site
"""
# @author Env0i
from __future__ import annotations

import argparse
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
SCREENSHOTS = ("main-window.png", "score.png", "auto-join.png", "phone.png")
FORBIDDEN_SUFFIXES = (".py", ".map", ".env")
CSS_URL_RE = re.compile(r"url\(\s*['\"]?([^)'\"\s]+)['\"]?\s*\)")


class _RefCollector(HTMLParser):
    """收集 index.html 中所有 href 与 src 属性值。"""

    def __init__(self) -> None:
        super().__init__()
        self.refs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for key, value in attrs:
            if key in ("href", "src") and value:
                self.refs.append(value.strip())


def _is_local_ref(ref: str) -> bool:
    lower = ref.lower()
    if not ref or ref.startswith("#"):
        return False
    return not lower.startswith(("http://", "https://", "mailto:", "data:", "javascript:"))


def assemble_site(site_dir: Path, images_dir: Path, brand_dir: Path, out_dir: Path) -> None:
    """清空输出目录并复制站点源码、截图、图标与分享图。"""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for item in site_dir.iterdir():
        if item.name == "README.md":
            continue
        dst = out_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dst)
        else:
            shutil.copy2(item, dst)

    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    for name in SCREENSHOTS:
        src = images_dir / name
        if src.is_file():
            shutil.copy2(src, assets_dir / name)

    og_src = images_dir / "og-card.png"
    if og_src.is_file():
        shutil.copy2(og_src, assets_dir / "og.png")

    favicon_src = brand_dir / "ico" / "favicon.ico"
    if favicon_src.is_file():
        shutil.copy2(favicon_src, out_dir / "favicon.ico")

    apple_src = brand_dir / "png" / "apple-touch-icon.png"
    if apple_src.is_file():
        shutil.copy2(apple_src, assets_dir / "apple-touch-icon.png")


def check_local_refs(out_dir: Path) -> list[str]:
    """检查 index.html 的本地 href/src 与 landing.css 的 url() 都在输出目录里存在。"""
    errors: list[str] = []
    index_path = out_dir / "index.html"
    if not index_path.is_file():
        return ["缺少 index.html"]
    parser = _RefCollector()
    parser.feed(index_path.read_text(encoding="utf-8"))
    for ref in parser.refs:
        if not _is_local_ref(ref):
            continue
        clean = ref.split("?", 1)[0].split("#", 1)[0]
        if not (out_dir / clean).is_file():
            errors.append(f"引用缺失：{clean}")

    css_path = out_dir / "landing.css"
    if css_path.is_file():
        for match in CSS_URL_RE.finditer(css_path.read_text(encoding="utf-8")):
            ref = match.group(1)
            if not _is_local_ref(ref):
                continue
            clean = ref.split("?", 1)[0].split("#", 1)[0]
            if not (out_dir / clean).is_file():
                errors.append(f"样式引用缺失：{clean}")
    return errors


def check_font_chars(site_dir: Path) -> list[str]:
    """检查 index.html 与 landing.js 中的每个字符都在 site/fonts/chars.txt 里。"""
    chars_path = site_dir / "fonts" / "chars.txt"
    if not chars_path.is_file():
        return ["缺少字体字符清单 site/fonts/chars.txt，请先运行 tools/site/subset_fonts.py"]
    covered = set(chars_path.read_text(encoding="utf-8"))
    missing: set[str] = set()
    for name in ("index.html", "landing.js"):
        src = site_dir / name
        if not src.is_file():
            return [f"缺少源文件：{name}"]
        for ch in src.read_text(encoding="utf-8"):
            if ord(ch) >= 0x20 and ch != "\uFEFF" and ch not in covered:
                missing.add(ch)
    if missing:
        sample = "".join(sorted(missing, key=ord)[:20])
        return [
            f"字体子集缺少 {len(missing)} 个字符（示例：{sample}），"
            "请重跑 py -3.12 tools/site/subset_fonts.py"
        ]
    return []


def check_school_origin(out_dir: Path) -> list[str]:
    """若环境里有 SCHOOL_ORIGIN，确保其主机名不出现在任何输出文件中（不打印原值）。"""
    raw = os.environ.get("SCHOOL_ORIGIN", "").strip()
    if not raw:
        return []
    parsed = urlparse(raw if "://" in raw else "https://" + raw)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return []
    needle = host.encode("utf-8")
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        if needle in path.read_bytes().lower():
            rel = path.relative_to(out_dir).as_posix()
            return [f"输出文件出现 SCHOOL_ORIGIN 主机名：{rel}"]
    return []


def check_forbidden_outputs(out_dir: Path) -> list[str]:
    """确保输出目录里没有 .py、.map、.env 文件或 data 目录。"""
    errors: list[str] = []
    for path in sorted(out_dir.rglob("*")):
        rel = path.relative_to(out_dir).as_posix()
        if path.is_dir() and path.name.lower() == "data":
            errors.append(f"出现禁止目录：{rel}")
        elif path.is_file():
            lower = path.name.lower()
            if lower == ".env" or lower.endswith(FORBIDDEN_SUFFIXES):
                errors.append(f"出现禁止文件：{rel}")
    return errors


def run_checks(site_dir: Path, out_dir: Path) -> list[str]:
    """顺序执行四项自检，返回全部失败原因。"""
    checks = [
        ("本地引用", check_local_refs(out_dir)),
        ("字体字符覆盖", check_font_chars(site_dir)),
        ("站点地址脱敏", check_school_origin(out_dir)),
        ("禁止产物", check_forbidden_outputs(out_dir)),
    ]
    failures: list[str] = []
    for label, errs in checks:
        if errs:
            for err in errs:
                failures.append(f"[{label}] {err}")
        else:
            print(f"[OK] {label}")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="组装落地页静态站点并执行自检")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "site", help="输出目录")
    parser.add_argument("--site", type=Path, default=ROOT / "site", help="站点源码目录")
    parser.add_argument("--images", type=Path, default=ROOT / "docs" / "images", help="截图目录")
    parser.add_argument("--brand", type=Path, default=ROOT / "design" / "brand", help="品牌资产目录")
    args = parser.parse_args(argv)

    site_dir = args.site.resolve()
    images_dir = args.images.resolve()
    brand_dir = args.brand.resolve()
    out_dir = args.out.resolve()

    assemble_site(site_dir, images_dir, brand_dir, out_dir)
    failures = run_checks(site_dir, out_dir)
    if failures:
        for item in failures:
            print(f"[FAIL] {item}", file=sys.stderr)
        return 1
    file_count = sum(1 for p in out_dir.rglob("*") if p.is_file())
    print(f"assembled {file_count} files -> {out_dir.relative_to(ROOT) if out_dir.is_relative_to(ROOT) else out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
