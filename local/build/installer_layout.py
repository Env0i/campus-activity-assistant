#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安装器入口与布局行生成：区分版本目录模式与非版本目录模式。

版本目录模式（同时给出 payload_dir 与 updater）由独立启动器拉起 versions/<版本>/，
不再把根目录 onefile 主 EXE 打进安装器，并清理升级前旧版遗留的根目录主 EXE。

@author Env0i
"""
from __future__ import annotations

from pathlib import Path

# 改名前的对外名字（决策 022）：升级时要按这个名字删旧快捷方式。
LEGACY_PRODUCT_NAME = "校园活动预报名工具"
# 快捷方式上的应用标识：与 app_identity.APP_USER_MODEL_ID（程序运行时上报的值）
# 必须是同一个，任务栏与通知才会并成一条。
APP_USER_MODEL_ID = "Env0i.Admit"


def is_version_dir_mode(payload_dir: "Path | None", updater: "Path | None") -> bool:
    """判定是否走版本目录模式：完整 payload 与独立启动器两者缺一不可。"""
    return payload_dir is not None and updater is not None


def icon_lines(payload_dir: "Path | None", updater: "Path | None",
               aumid: str = APP_USER_MODEL_ID) -> tuple[str, str]:
    """有完整版本 payload 与启动器时让快捷方式走启动器，否则保留旧的 onefile 入口。

    给了 aumid 就写在快捷方式上：任务栏与通知按它分组，和程序里
    SetCurrentProcessExplicitAppUserModelID 报的是同一个值（决策 022）。
    """
    suffix = ('; AppUserModelID: "%s"' % aumid) if aumid else ""
    if is_version_dir_mode(payload_dir, updater):
        parameters = ('Parameters: "--start --version-root ""{app}\\versions"" '
                      '--current-file ""{app}\\current.json"""')
        main = ('Name: "{group}\\{#MyAppName}"; Filename: "{app}\\update-launcher.exe"; '
                + parameters + suffix)
        desktop = ('Name: "{autodesktop}\\{#MyAppName}"; '
                   'Filename: "{app}\\update-launcher.exe"; ' + parameters +
                   '; Tasks: desktopicon' + suffix)
        return main, desktop
    return ('Name: "{group}\\{#MyAppName}"; Filename: "{app}\\{#MyAppExeName}"' + suffix,
            'Name: "{autodesktop}\\{#MyAppName}"; Filename: "{app}\\{#MyAppExeName}"; '
            'Tasks: desktopicon' + suffix)


def root_exe_line(exe: Path, exe_name: str,
                  payload_dir: "Path | None", updater: "Path | None") -> str:
    """非版本目录模式保留根目录主 EXE；版本目录模式不再打入这份重复 EXE。"""
    if is_version_dir_mode(payload_dir, updater):
        return ""
    return ('Source: "%s"; DestDir: "{app}"; DestName: "%s"; Flags: ignoreversion\n'
            % (Path(exe), exe_name))


def uninstall_icon_value(payload_dir: "Path | None", updater: "Path | None") -> str:
    """控制面板卸载条目图标：版本目录模式改指启动器，其余指根目录主 EXE。"""
    if is_version_dir_mode(payload_dir, updater):
        return "{app}\\update-launcher.exe"
    return "{app}\\{#MyAppExeName}"


def install_delete_section(payload_dir: "Path | None", updater: "Path | None") -> str:
    """安装前清掉升级留下的旧入口与旧名字的快捷方式。

    版本目录模式要删旧版遗留的根目录主 EXE，防止旧入口一直启动旧版本；旧名字的
    开始菜单分组与桌面图标两种模式都删——改名（决策 022）后它们指向的入口已经
    换了名字，留着就是点不开的图标。光靠 UsePreviousGroup=no 只保证新装用新名字，
    不删旧的，两条会一起躺在开始菜单里。
    """
    lines = ["[InstallDelete]"]
    if is_version_dir_mode(payload_dir, updater):
        lines.append('Type: files; Name: "{app}\\{#MyAppExeName}"')
    lines.append('Type: filesandordirs; Name: "{autoprograms}\\%s"' % LEGACY_PRODUCT_NAME)
    lines.append('Type: files; Name: "{autodesktop}\\%s.lnk"' % LEGACY_PRODUCT_NAME)
    return "\n".join(lines) + "\n\n"
