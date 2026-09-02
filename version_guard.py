#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude-code-version-guard — Claude Code のバージョン番人。

使い方:
    python version_guard.py            # 使用中CLI・VS Code拡張・最新・遅れ・変更点を1つの表で
    python version_guard.py --hook     # SessionStart フック用。遅れているときだけ1行、最新なら無出力
    python version_guard.py --update   # npm でCLIを更新し、前後のバージョンを突き合わせて確認

設計:
- 遅れの数は「バージョン一覧の中で、使用中より新しく最新以下のものの個数」（パッチ数）
- --hook は最新確認の結果をキャッシュ（既定6時間）し、セッション開始を遅くしない。
  ネットワーク断・取得失敗時は黙って終了（フェイルオープン。作業を止めない）
- テスト用の注入: 環境変数 VG_FAKE_INSTALLED / VG_FAKE_LATEST / VG_FAKE_VERSIONS(JSON配列) /
  VG_FAKE_EXT があればネットワーク・実コマンドに触れない
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PKG = "@anthropic-ai/claude-code"
CHANGELOG_URL = "https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md"
STATE = Path(os.environ.get("VG_STATE_FILE") or Path(__file__).with_name("version-guard.state.json"))
VER_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


# ---------------- 純関数（eval対象） ----------------

def parse_ver(s):
    m = VER_RE.search(s or "")
    return tuple(int(x) for x in m.groups()) if m else None


def lag_count(installed, latest, versions):
    """使用中より新しく、最新以下のバージョンの個数＝遅れているパッチ数。"""
    a, b = parse_ver(installed), parse_ver(latest)
    if not a or not b or a >= b:
        return 0
    n = 0
    for v in versions:
        t = parse_ver(v)
        if t and a < t <= b:
            n += 1
    return n


def hook_message(installed, latest, lag):
    """遅れているときだけ1行。最新（または判定不能）なら空文字＝無出力。"""
    a, b = parse_ver(installed), parse_ver(latest)
    if not a or not b or a >= b:
        return ""
    return ("【バージョン】Claude Code が {} パッチ遅れています（使用中 {} / 最新 {}）。"
            "更新するときは: npm install -g {}".format(lag if lag else "1以上", installed, latest, PKG))


def changelog_section(text, version):
    """CHANGELOG.md から指定バージョンの節を取り出す。無ければ空文字。"""
    lines = (text or "").split("\n")
    out, hit = [], False
    for line in lines:
        if line.startswith("## "):
            if hit:
                break
            hit = line.strip() == "## " + version
            continue
        if hit and line.strip():
            out.append(line.rstrip())
    return "\n".join(out)


# ---------------- 実環境の取得（フェイルオープン） ----------------

def _run(cmd, timeout=10):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, shell=False)
        return p.stdout.decode("utf-8", "replace").strip()
    except Exception:
        return ""


def npm_cmd():
    return shutil.which("npm") or shutil.which("npm.cmd") or "npm"


def get_installed():
    if os.environ.get("VG_FAKE_INSTALLED"):
        return os.environ["VG_FAKE_INSTALLED"]
    out = _run([shutil.which("claude") or "claude", "--version"])
    m = VER_RE.search(out)
    return m.group(0) if m else ""


def get_vscode_ext():
    if os.environ.get("VG_FAKE_EXT"):
        return os.environ["VG_FAKE_EXT"]
    best = None
    try:
        for d in (Path.home() / ".vscode" / "extensions").iterdir():
            m = re.match(r"anthropic\.claude-code-(\d+\.\d+\.\d+)", d.name)
            if m and (best is None or parse_ver(m.group(1)) > parse_ver(best)):
                best = m.group(1)
    except Exception:
        pass
    return best or ""


def get_latest():
    if os.environ.get("VG_FAKE_LATEST"):
        return os.environ["VG_FAKE_LATEST"]
    out = _run([npm_cmd(), "view", PKG, "version"], timeout=20)
    m = VER_RE.search(out)
    return m.group(0) if m else ""


def get_versions():
    if os.environ.get("VG_FAKE_VERSIONS"):
        try:
            return json.loads(os.environ["VG_FAKE_VERSIONS"])
        except Exception:
            return []
    out = _run([npm_cmd(), "view", PKG, "versions", "--json"], timeout=20)
    try:
        v = json.loads(out)
        return v if isinstance(v, list) else []
    except Exception:
        return []


def get_changelog():
    if os.environ.get("VG_FAKE_CHANGELOG"):
        return os.environ["VG_FAKE_CHANGELOG"]
    try:
        req = urllib.request.Request(CHANGELOG_URL, headers={"User-Agent": "version-guard"})
        return urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
    except Exception:
        return ""


def cached_latest(max_age_hours=6.0):
    """--hook 用。最新バージョンをキャッシュ付きで返す（起動を遅くしない）。

    テスト注入（VG_FAKE_LATEST）のときはキャッシュを読みも書きもしない。
    実運用のキャッシュと eval が互いを汚染した実測バグ（2026-08-31）の再発防止。"""
    if os.environ.get("VG_FAKE_LATEST"):
        return os.environ["VG_FAKE_LATEST"]
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
        if time.time() - st.get("checked_at", 0) < max_age_hours * 3600 and st.get("latest"):
            return st["latest"]
    except Exception:
        pass
    latest = get_latest()
    if latest:
        try:
            STATE.write_text(json.dumps({"checked_at": time.time(), "latest": latest}), encoding="utf-8")
        except Exception:
            pass
    return latest


# ---------------- モード ----------------

def mode_table():
    installed, ext, latest = get_installed(), get_vscode_ext(), get_latest()
    versions = get_versions()
    lag = lag_count(installed, latest, versions)
    print("| 項目 | バージョン |")
    print("|---|---|")
    print(f"| 使用中CLI | {installed or '取得できず'} |")
    print(f"| VS Code拡張 | {ext or '取得できず'} |")
    print(f"| npm最新 | {latest or '取得できず'} |")
    print(f"| 遅れ | {'最新です' if lag == 0 and installed and latest else str(lag) + ' パッチ'} |")
    if latest:
        sec = changelog_section(get_changelog(), latest)
        if sec:
            print(f"\n最新版 {latest} の変更点:")
            print(sec)
    if lag:
        print(f"\n更新するときは: npm install -g {PKG}（VS Code拡張はVS Codeが自動更新）")
    return 0


def mode_hook():
    try:
        installed = get_installed()
        if not installed:
            return 0
        latest = cached_latest()
        if not latest:
            return 0
        lag = lag_count(installed, latest, get_versions()) if parse_ver(installed) < parse_ver(latest) else 0
        msg = hook_message(installed, latest, lag)
        if msg:
            print(msg)
    except Exception:
        pass
    return 0


def mode_update():
    before = get_installed()
    latest = get_latest()
    print(f"更新前: {before or '取得できず'} → 目標: {latest or '取得できず'}")
    p = subprocess.run([npm_cmd(), "install", "-g", PKG], capture_output=True, timeout=600)
    print(p.stdout.decode("utf-8", "replace").strip()[-300:])
    after = get_installed()
    ok = bool(after and latest and parse_ver(after) >= parse_ver(latest))
    print(f"更新後: {after or '取得できず'} → {'OK（最新になりました）' if ok else 'NG（バージョンが上がっていません）'}")
    print("VS Code拡張はVS Code側の自動更新に任せます（拡張ビューで確認できます）")
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if "--hook" in args:
        return mode_hook()
    if "--update" in args:
        return mode_update()
    return mode_table()


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
