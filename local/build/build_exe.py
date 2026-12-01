#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 PyInstaller 构建本机版 EXE；脚本只构建，不自动安装 PyInstaller。

构建产物支持两种形态：
- onedir（版本目录）：主程序排除重依赖，grab-worker 以目录形态（--contents-directory .）
  放在 <版本目录>/_internal/w/ 并清理驱动里运行时不读取的调试资源（见 _WORKER_PRUNED_RELS），
  同时生成 update-launcher.exe 及其输入指纹，并校验版本目录内相对路径长度上限。
- onefile（独立单 EXE）：先构建单文件 grab-worker，再把它作为普通数据资源与 VERSION
  一起打进主程序资源根，使单 EXE 拷到任何空目录都能自足，不依赖 EXE 旁外置 worker。
资源落点两种模式同源：onedir 在 <exe>/_internal/（PyInstaller 6.x 的 _MEIPASS），
onefile 在运行期解包根；主程序内执行的是完整既有 worker，不重新分析其依赖。

版本号来自仓库根的 VERSION（唯一来源），并随 --add-data 打进冻结资源根，
运行时 app.py 按 RESOURCE_ROOT/VERSION 读到同一个值。

@author Env0i
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


# 脚本在 local/build/：local/（运行模块、ui/、README）是上一级，仓库根再上一级
LOCAL = Path(__file__).resolve().parent.parent
PROJECT = LOCAL.parent
OUT = PROJECT / "dist" / "campus-grab-exe"
OUT_ONEDIR = PROJECT / "dist" / "campus-grab-exe-onedir"
WORK = PROJECT / "dist" / ".pyinstaller-work"
VERSION_FILE = PROJECT / "VERSION"
# component_packages._load_sibling 用 importlib 动态加载同级模块，PyInstaller
# 静态分析看不到这些 import；不显式 hidden-import，冻结后启动即 ModuleNotFoundError。
COMPONENT_SIBLING_MODULES = (
    "infrastructure.components.component_manifest",
    "infrastructure.components.component_storage",
    "infrastructure.components.component_transactions",
    "infrastructure.components.component_artifacts",
    "infrastructure.components.component_cloudflared",
)
# 以下模块仅给独立高级组件 helper 使用，主程序冻结态不直接加载；
# 若不排除，PyInstaller 会顺着源码态分支把百余 MB 的识别库打包进主程序。
MAIN_EXCLUDED_MODULES = ("ddddocr", "onnxruntime", "cv2", "numpy", "segno")
# onedir 装配后复核 _internal 下不得残留上述重依赖目录。
_FORBIDDEN_ONEDIR_DIRS = ("cv2", "onnxruntime", "numpy", "numpy.libs", "ddddocr")
# Windows 默认 260 字符路径上限，含结尾空字符即最多 259 字符。安装根在每用户目录下：
# C:\Users\<用户名>\AppData\Local\Programs\CampusActivityWatch\versions\，共 62 + 用户名长度
# 个字符（含结尾反斜杠）。按暂存工作目录名分三种口径，留给版本目录内相对路径的预算：
# - 旧版（1.3.3 及更早）客户端走增量：暂存工作目录三段叠拼——.staging-<请求号>（32 字符）
#   叠 .stage-<32 位十六进制> 再叠 .part-<32 位十六进制>，共 109 字符，
#   可用相对路径 = 259 − (62 + 用户名长度) − 109 − 1 = 87 − 用户名长度；
# - 旧版客户端走完整包回退（不经 apply_delta）：工作目录名 71 字符，可用相对路径
#   = 259 − (62 + 用户名长度) − 71 − 1，用户名 20 字符时为 105，门禁取 100 仍保证回退可用；
# - 修复后的客户端：暂存工作目录改用独立短名（.stage-/.part-/.backup- 加 12 位
#   十六进制，最长 20 字符），增量路径上最长的目录名是 staging 名本身（32 字符），
#   可用相对路径 = 259 − (62 + 用户名长度) − 32 − 1，用户名 20 字符时为 144。
MAX_VERSION_DIR_RELATIVE_PATH = 100
# 改启动器打包参数时加一
LAUNCHER_BUILD_REVISION = 2
LAUNCHER_FINGERPRINT_FILE = "update-launcher.fingerprint"
# 三个 EXE 在文件属性与「应用和功能」里的名字（决策 022）。这几个值必须与
# local/infrastructure/desktop/app_identity.py 同源：显示名在程序里走那个模块，
# 打包时只能写字面量——构建脚本不 import 运行时代码。
PRODUCT_NAME = "Admit 二课"
PUBLISHER = "Env0i"
VERSION_INFO_DESCRIPTIONS = {
    "campus-activity-watch": "Admit 二课",
    "grab-worker": "Admit 二课 后台进程",
    "update-launcher": "Admit 二课 启动器",
}
# 启动器自己的版本号与主版本脱钩：它只在打包方式变了时才变。
LAUNCHER_VERSION = "1.0.0"
# PyInstaller --version-file 的格式就是一段可 eval 的 Python 表达式。
_VERSION_INFO_TEMPLATE = """\
# 由 local/build/build_exe.py 生成，不要手改。
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=%(quad)s, prodvers=%(quad)s,
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
%(strings)s
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
# 只删报名链路用不到的调试资源：驱动核心（lib/coreBundle.js）只在录制器（recorder，
# 录制生成代码与 page.pause）、调试回放查看器（traceViewer）、调试面板（dashboard）
# 三处读取 lib/vite，htmlReport 在核心代码里没有引用；local/ 下的 Python 代码不调
# pause、tracing、codegen，也不设 PWDEBUG。lib/vite 有 40 个文件，把 1.3.3 版本目录
# 实测最长相对路径顶到 97 字符，删掉后约 80。只对 onedir 版本目录删
# （_prune_worker_docs 仅在 onedir 分支调用），onefile 独立 EXE 形态不变。
_WORKER_PRUNED_RELS = (
    Path("playwright") / "driver" / "package" / "lib" / "tools" / "skills",
    Path("playwright") / "driver" / "package" / "lib" / "vite",
)


def read_version() -> str:
    """构建前读 VERSION 并校验格式：版本不合法就不构建，不产出版本对不上号的包。"""
    try:
        text = VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise SystemExit("[exe] 读不到 VERSION（%s）：%s" % (VERSION_FILE, exc))
    if not re.fullmatch(r"\d+\.\d+\.\d+", text):
        raise SystemExit("[exe] VERSION 格式非法：%r（只允许 major.minor.patch）" % text)
    return text


def fail_if_missing() -> None:
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit(
            "未找到 PyInstaller；先在当前 Python 环境执行："
            "python -m pip install pyinstaller"
        )


def _version_quad(text: str) -> "tuple[int, int, int, int]":
    """把 1.2.3 补成 Windows 版本资源的四段元组（第四段缺省为 0）。"""
    parts = [int(part) for part in text.split(".")]
    parts += [0] * (4 - len(parts))
    return (parts[0], parts[1], parts[2], parts[3])


def version_info_path(name: str) -> Path:
    """版本信息文件按 EXE 名落一份：run_pyinstaller 写它，启动器指纹也读它。"""
    return WORK / "version-info" / (name + ".txt")


def write_version_info(name: str) -> Path:
    """按 PyInstaller 的 --version-file 格式写一份版本资源，返回路径。

    不写的话「应用和功能」与文件属性里只有 EXE 文件名、发布者为空。主程序与
    worker 的版本跟 VERSION 走；启动器只认 LAUNCHER_VERSION + 打包修订号，
    带上主版本号的话每次发版它的内容都变，指纹随之改变，已发布的启动器就永远
    复用不上（决策 022）。
    """
    description = VERSION_INFO_DESCRIPTIONS[name]
    if name == "update-launcher":
        version = "%s.%d" % (LAUNCHER_VERSION, LAUNCHER_BUILD_REVISION)
    else:
        version = read_version()
    quad = _version_quad(version)
    fields = (
        ("CompanyName", PUBLISHER),
        ("FileDescription", description),
        ("FileVersion", version),
        ("InternalName", name),
        ("LegalCopyright", "Copyright (c) %s" % PUBLISHER),
        ("OriginalFilename", name + ".exe"),
        ("ProductName", PRODUCT_NAME),
        ("ProductVersion", version),
    )
    text = _VERSION_INFO_TEMPLATE % {
        "quad": quad,
        "strings": "\n".join("        StringStruct(%r, %r)," % pair for pair in fields),
    }
    path = version_info_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def run_pyinstaller(name: str, source: Path, mode: str, add_ui: bool,
                    extra_data: "list[tuple[Path, str]] | None" = None) -> Path:
    stage = WORK / name
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    # EXE 图标：PyInstaller --icon 只对 windowed 程序有效，
    # 文件不存在就直接报错退出——绝不静默退回系统默认图标，
    # 免得发出去的包看起来像漏了品牌资源
    icon_path = LOCAL / "ui" / "brand" / "app.ico"
    if name != "grab-worker":
        if not icon_path.is_file():
            raise SystemExit(
                "[exe] 品牌图标不存在：%s\n"
                "      先把 design/brand/ico/app.ico 复制到 local/ui/brand/，"
                "或确认是否漏了 UI-C 计划" % icon_path)
    args = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--name", name, "--distpath", str(stage / "dist"),
        "--workpath", str(stage / "build"), "--specpath", str(stage),
        "--onefile" if mode == "onefile" else "--onedir",
        "--console" if name == "grab-worker" else "--windowed",
        "--version-file", str(write_version_info(name)),
    ]
    if name != "grab-worker":
        args += ["--icon", str(icon_path)]
    elif mode == "onedir":
        # onedir 报名进程与主程序共享 _internal/w/，避免自身再套一层 _internal 拉长相对路径
        args += ["--contents-directory", "."]
    if name == "campus-activity-watch":
        args += ["--hidden-import", "signup_plan", "--collect-all", "webview"]
        for module in COMPONENT_SIBLING_MODULES:
            args += ["--hidden-import", module]
        for module in MAIN_EXCLUDED_MODULES:
            args += ["--exclude-module", module]
        if add_ui:
            args += ["--add-data", str(LOCAL / "ui") + os.pathsep + "ui"]
        # 版本单一来源：同一份根 VERSION 放进冻结资源根，app.py 用 RESOURCE_ROOT 读
        for src, dest in (extra_data or []):
            args += ["--add-data", str(src) + os.pathsep + dest]
    args.append(str(source))
    print("[exe] $ " + " ".join(str(part) for part in args), flush=True)
    result = subprocess.run(args, cwd=str(LOCAL), text=True)
    if result.returncode != 0:
        raise SystemExit("PyInstaller 构建失败，退出码 %d" % result.returncode)
    if mode == "onefile":
        return stage / "dist" / (name + ".exe")
    return stage / "dist" / name / (name + ".exe")


def prune_output(out: Path, *, preserve_data: bool = True) -> None:
    """清掉旧构建产物；onefile 可保留 out/data，onedir 不保留运行时目录。

    data 里可能有上一版 EXE 留下的 session.json / storage_state.json，
    重建后由 runtime_paths 首次启动迁移到统一数据根——onefile 先删数据等于
    替用户注销登录。构建失败/文件锁定时同样不会碰保留中的 data（删除按条目
    进行，出错直接抛，不吞）。
    """
    if not out.exists():
        return
    for child in out.iterdir():
        if child.name == "data":
            if preserve_data:
                continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def _verify_onedir_exclusions(out: Path) -> None:
    """确认主程序 onedir 产物的 _internal 下未混入被排除的重依赖目录。"""
    internal = out / "_internal"
    if not internal.is_dir():
        return
    for name in _FORBIDDEN_ONEDIR_DIRS:
        if (internal / name).exists():
            raise SystemExit("[exe] onedir 产物 _internal 下存在不应打包的目录：%s" % name)


def _install_onedir_worker(worker_exe: Path, out: Path) -> Path:
    """将目录形态报名进程拷贝到版本目录的 _internal/w/ 下。"""
    target = out / "_internal" / "w"
    shutil.copytree(worker_exe.parent, target, dirs_exist_ok=True)
    return target


def _prune_worker_docs(worker_dir: Path) -> None:
    """删掉驱动里运行时不读取、报名链路用不到的调试资源目录（清单见 _WORKER_PRUNED_RELS）。"""
    for rel in _WORKER_PRUNED_RELS:
        target = worker_dir / rel
        if target.exists():
            shutil.rmtree(target)


def _verify_version_dir_paths(out: Path) -> None:
    """确保版本目录内任一文件相对路径不超过 100 字符，给旧版暂存工作目录留足余量。"""
    longest_rel = ""
    for item in out.rglob("*"):
        if item.is_file():
            rel = item.relative_to(out).as_posix()
            if len(rel) > len(longest_rel):
                longest_rel = rel
    if len(longest_rel) > MAX_VERSION_DIR_RELATIVE_PATH:
        raise SystemExit(
            "[exe] 版本目录相对路径超过 %d 字符上限（%d 字符）：%s"
            % (MAX_VERSION_DIR_RELATIVE_PATH, len(longest_rel), longest_rel))


def _pyinstaller_version() -> str:
    try:
        return importlib.metadata.version("pyinstaller")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _compute_launcher_fingerprint(
    launcher_src: "Path | None" = None,
    icon_path: "Path | None" = None,
    *,
    py_version: "str | None" = None,
    pyinstaller_version: "str | None" = None,
    revision: "int | None" = None,
    version_info: "Path | None" = None,
) -> str:
    """按固定顺序拼接启动器源码、图标、版本信息、Python 与 PyInstaller 版本及修订号算 SHA-256。"""
    src_bytes = Path(launcher_src or (LOCAL / "update_launcher.py")).read_bytes()
    ico_bytes = Path(icon_path or (LOCAL / "ui" / "brand" / "app.ico")).read_bytes()
    py_ver = sys.version if py_version is None else py_version
    pi_ver = _pyinstaller_version() if pyinstaller_version is None else pyinstaller_version
    rev = LAUNCHER_BUILD_REVISION if revision is None else revision
    info_bytes = b"" if version_info is None else Path(version_info).read_bytes()
    digest = hashlib.sha256()
    for part in (src_bytes, ico_bytes, info_bytes, py_ver.encode("utf-8"),
                 pi_ver.encode("utf-8"), str(rev).encode("utf-8")):
        digest.update(part)
        digest.update(b"\x00")
    return digest.hexdigest()


def _write_launcher_fingerprint(out: Path) -> Path:
    # 版本信息文件一起进指纹：改名或换修订号都说明启动器换了，漏掉它会让旧指纹
    # 命中、新启动器被静默跳过。
    version_info = write_version_info("update-launcher")
    path = out / LAUNCHER_FINGERPRINT_FILE
    path.write_text(_compute_launcher_fingerprint(version_info=version_info) + "\n", encoding="utf-8")
    return path


def _copy_release_docs(out: Path) -> None:
    shutil.copy2(LOCAL / "README.md", out / "README.md")
    shutil.copy2(PROJECT / "CHANGELOG.md", out / "CHANGELOG.md")
    if (LOCAL / "gui-preview.png").is_file():
        shutil.copy2(LOCAL / "gui-preview.png", out / "gui-preview.png")
    if (PROJECT / "LICENSE").is_file():
        shutil.copy2(PROJECT / "LICENSE", out / "LICENSE")


def assemble(mode: str) -> Path:
    # onefile 沿用既有目录；onedir 按版本隔离，避免覆盖其他候选产物。
    out = OUT if mode == "onefile" else OUT_ONEDIR / read_version()
    prune_output(out, preserve_data=(mode == "onefile"))
    out.mkdir(parents=True, exist_ok=True)
    # 先构建 worker（onefile 模式打成单文件并随 VERSION 进资源根，onedir 模式打成目录放 _internal/w/）；
    # 不用 --add-binary（会重分析依赖），onefile 与 onedir 都只从资源根解析 worker。
    worker = run_pyinstaller("grab-worker", LOCAL / "grab.py", mode, False)
    if mode == "onefile":
        # --add-data 对文件源按「dest/源文件名」归档：dest 必须是 "."，
        # 让 worker 以 basename（恰为 grab-worker.exe）落在资源根；
        # 写成 dest="grab-worker.exe" 会解包成同名目录，冻结态解析直接 worker_missing
        app = run_pyinstaller("campus-activity-watch", LOCAL / "app.py", mode, True,
                              extra_data=[(worker, "."), (VERSION_FILE, ".")])
    else:
        app = run_pyinstaller("campus-activity-watch", LOCAL / "app.py", mode, True,
                              extra_data=[(VERSION_FILE, ".")])
    # onedir 版本目录需要一个独立入口：主程序退出后它才有权限切换 staging，
    # 再按 current.json 启动固定版本 EXE。onefile 仍沿用旧的完整安装器路径，
    # 不额外生成旁路启动器，避免改变既有单文件资产形态。
    launcher = (run_pyinstaller("update-launcher", LOCAL / "update_launcher.py", "onefile", False)
                if mode == "onedir" else None)
    if mode == "onefile":
        shutil.copy2(app, out / app.name)
    else:
        shutil.copytree(app.parent, out, dirs_exist_ok=True)
        _prune_worker_docs(_install_onedir_worker(worker, out))
        shutil.copy2(launcher, out / "update-launcher.exe")
        _verify_onedir_exclusions(out)
        _write_launcher_fingerprint(out)
    # worker 已落进资源根（onefile 内置，onedir 放 _internal/w/）：OUT 不再放置外置 grab-worker.exe，
    # 构建失败会在这里之前直接退出，绝不退回「外置 worker 入口」假称独立
    # 发行说明 / 预览 / 协议：与 Release ZIP 的清单保持同一套来源
    _copy_release_docs(out)
    # data 只是占位目录：已有（旧版数据）原样保留，全新构建维持旧布局
    if mode == "onefile":
        (out / "data").mkdir(exist_ok=True)
    else:
        _verify_version_dir_paths(out)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 Admit 二课 EXE")
    parser.add_argument("--mode", choices=("onedir", "onefile"), default="onedir",
                        help="默认 onedir；onefile 仅在需要单文件入口时使用")
    args = parser.parse_args()
    version = read_version()
    print("[exe] 版本（VERSION 唯一来源）：%s" % version, flush=True)
    fail_if_missing()
    output = assemble(args.mode)
    print("[exe] 构建完成：%s" % output, flush=True)
    print("[exe] 主 EXE 已内置 grab-worker：单文件可独立运行（无需外置 worker）。",
          flush=True)
    print("[exe] 首次运行前确认 Windows WebView2、Chrome/Edge 可用。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
