# -*- coding: utf-8 -*-
"""设计令牌防漂移守卫：校验 DESIGN.md 与三端 CSS / 预览页的色值、圆角与引用一致性。

只用标准库，不依赖 PyYAML，供命令行与 local/tests/architecture/test_ui_layers.py 共用。

用法（仓库根）：
  py -3.12 tools/code_shape/design_tokens_check.py
  py -3.12 tools/code_shape/design_tokens_check.py --json

@author Env0i
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF_RE = re.compile(r"\{([a-z]+)\.([a-z0-9-]+)\}")
ROOT_BLOCK_RE = re.compile(r":root\s*\{([^}]*)\}", re.DOTALL)
CSS_VAR_RE = re.compile(r"--([a-z0-9-]+)\s*:\s*([^;]+);")
HEX3_RE = re.compile(r"^#([0-9a-f]{3})$")
HEX6_RE = re.compile(r"^#[0-9a-f]{6}$")

# 各端 CSS 变量名与 DESIGN.md frontmatter colors 键的别名映射
SURFACE_SPECS = (
    ("desktop", "local/ui/styles.css", {}),
    ("mobile", "local/ui/m/styles.css", {
        "on": "on-board", "on-2": "on-board-2", "on-3": "on-board-3-mobile",
    }),
    ("landing", "site/landing.css", {"line": "line-landing"}),
    ("preview", "design/design-preview.html", {}),
)
RADIUS_KEYS = ("xs", "sm", "md", "lg", "xl")


def _strip_quotes(text: str) -> str:
    val = text.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1]
    return val


def normalize_hex(value: str) -> str:
    low = str(value or "").strip().lower()
    m3 = HEX3_RE.match(low)
    if m3:
        h = m3.group(1)
        return "#" + h[0] * 2 + h[1] * 2 + h[2] * 2
    return low if HEX6_RE.match(low) else ""


def parse_design_md(text: str) -> tuple[dict[str, dict[str, str]], list[str], str]:
    """解析 DESIGN.md 的 YAML frontmatter 键值段、sources 列表与正文。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, [], text
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), -1)
    if end < 0:
        return {}, [], text
    sections: dict[str, dict[str, str]] = {}
    sources: list[str] = []
    current = ""
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" ") and ":" in line:
            key, _, rest = line.partition(":")
            current = key.strip()
            if not rest.strip():
                sections.setdefault(current, {})
            continue
        stripped = line.strip()
        if current == "sources" and stripped.startswith("- "):
            sources.append(_strip_quotes(stripped[2:]))
        elif current and ":" in stripped:
            k, _, v = stripped.partition(":")
            sections.setdefault(current, {})[k.strip()] = _strip_quotes(v)
    return sections, sources, "\n".join(lines[end + 1:])


def extract_root_vars(text: str) -> dict[str, str]:
    """提取 CSS（或 HTML 内联 style）首个 :root 块里的全部 --var 声明。"""
    match = ROOT_BLOCK_RE.search(text)
    if not match:
        return {}
    block = re.sub(r"/\*.*?\*/", "", match.group(1), flags=re.DOTALL)
    return {name.strip(): val.strip() for name, val in CSS_VAR_RE.findall(block)}


def _check_surface(label: str, path: Path, aliases: dict[str, str],
                   colors: dict[str, str], rounded: dict[str, str]) -> tuple[list[str], int]:
    if not path.is_file():
        return [f"[{label}] 缺少样式文件：{path.as_posix()}"], 0
    vars_map = extract_root_vars(path.read_text(encoding="utf-8"))
    errors: list[str] = []
    checked = 0
    for var_name, raw_val in vars_map.items():
        if var_name.startswith("r-") and var_name[2:] in RADIUS_KEYS:
            rk = var_name[2:]
            want = rounded.get(rk, "")
            if want:
                checked += 1
                if raw_val.strip().lower() != want.strip().lower():
                    errors.append(f"[{label}] --{var_name}={raw_val} 与 DESIGN.md rounded.{rk}={want} 不一致")
            continue
        color_key = aliases.get(var_name, var_name)
        if color_key not in colors:
            continue
        got_hex = normalize_hex(raw_val)
        want_hex = normalize_hex(colors[color_key])
        if got_hex and want_hex:
            checked += 1
            if got_hex != want_hex:
                errors.append(f"[{label}] --{var_name}={got_hex} 与 DESIGN.md colors.{color_key}={want_hex} 不一致")
    return errors, checked


def check_all(root: Path = ROOT) -> dict:
    """执行全部设计令牌防漂移检查，返回结构化报告。"""
    design_path = root / "DESIGN.md"
    if not design_path.is_file():
        return {"ok": False, "errors": ["缺少仓库根目录 DESIGN.md"], "counts": {}}
    sections, sources, body = parse_design_md(design_path.read_text(encoding="utf-8"))
    colors = sections.get("colors", {})
    rounded = sections.get("rounded", {})
    errors: list[str] = []

    broken_refs = sorted({
        f"{sec}.{key}" for sec, key in REF_RE.findall(body)
        if key not in sections.get(sec, {})
    })
    for ref in broken_refs:
        errors.append(f"[DESIGN.md] 失效令牌引用：{{{ref}}}")

    for rel in sources:
        if not (root / rel).exists():
            errors.append(f"[DESIGN.md] sources 路径不存在：{rel}")

    surface_counts: dict[str, int] = {}
    for label, rel, aliases in SURFACE_SPECS:
        errs, count = _check_surface(label, root / rel, aliases, colors, rounded)
        errors.extend(errs)
        surface_counts[label] = count
    return {
        "ok": not errors,
        "errors": errors,
        "counts": {
            "colors": len(colors),
            "rounded": len(rounded),
            "sources": len(sources),
            "refs": len(REF_RE.findall(body)),
            "surfaces": surface_counts,
        },
    }


def main(argv: list[str] | None = None) -> int:
    report = check_all(ROOT)
    if argv and "--json" in argv:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif report["ok"]:
        c = report["counts"]
        print("设计令牌检查通过：DESIGN.md（%d 色 / %d 圆角 / %d 处引用 / %d 份来源）与四端 :root 校验 %s 全部一致"
              % (c["colors"], c["rounded"], c["refs"], c["sources"], c["surfaces"]))
    else:
        for err in report["errors"]:
            print("[FAIL] " + err, file=sys.stderr)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
