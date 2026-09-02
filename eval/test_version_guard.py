#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claude-code-version-guard の機械判定 eval（9項目）。

VG_FAKE_* 環境変数で値を注入するため、ネットワーク・実コマンド・実環境に触れない。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import version_guard as vg  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(("PASS" if ok else "FAIL"), "-", name, ("| " + str(detail)[:140] if detail and not ok else ""))


def run_hook(env_extra):
    env = dict(os.environ)
    env.update(env_extra)
    env["PYTHONIOENCODING"] = "utf-8"
    # 実運用のキャッシュと完全に隔離する（読みも書きもさせない）
    import tempfile
    env.setdefault("VG_STATE_FILE", os.path.join(tempfile.gettempdir(), "vg_eval_state.json"))
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "version_guard.py"), "--hook"],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
    return p.returncode, p.stdout


def main():
    VERSIONS = json.dumps(["2.1.220", "2.1.226", "2.1.230", "2.1.240", "2.1.250", "2.1.251"])

    # 1. バージョン比較
    check("1 バージョン比較", vg.parse_ver("2.1.226") < vg.parse_ver("2.1.251")
          and vg.parse_ver("2.1.251 (Claude Code)") == (2, 1, 251))

    # 2. 遅れの数え方（使用中2.1.226 → 2.1.230/240/250/251 の4個）
    check("2 遅れパッチ数", vg.lag_count("2.1.226", "2.1.251", json.loads(VERSIONS)) == 4,
          vg.lag_count("2.1.226", "2.1.251", json.loads(VERSIONS)))

    # 3. 最新なら遅れ0・警告文なし
    check("3 最新なら警告なし", vg.lag_count("2.1.251", "2.1.251", json.loads(VERSIONS)) == 0
          and vg.hook_message("2.1.251", "2.1.251", 0) == "")

    # 4. 使用中が最新より新しい（先行版）でも警告なし
    check("4 先行版でも警告なし", vg.hook_message("2.1.260", "2.1.251", 0) == "")

    # 5. 遅れているときの警告文（両バージョンと遅れ数を含む）
    msg = vg.hook_message("2.1.226", "2.1.251", 4)
    check("5 警告文の中身", "4 パッチ遅れ" in msg and "2.1.226" in msg and "2.1.251" in msg and "npm install -g" in msg, msg)

    # 6. CHANGELOG の節の切り出し
    fake_cl = "# Changelog\n\n## 2.1.251\n\n- 新機能A\n- 修正B\n\n## 2.1.250\n\n- 古い変更\n"
    sec = vg.changelog_section(fake_cl, "2.1.251")
    check("6 変更点の切り出し", "新機能A" in sec and "古い変更" not in sec, sec)

    # 7. --hook: 最新なら無出力（トークン消費ゼロ）
    rc, out = run_hook({"VG_FAKE_INSTALLED": "2.1.251", "VG_FAKE_LATEST": "2.1.251",
                        "VG_FAKE_VERSIONS": VERSIONS})
    check("7 hook: 最新なら無出力", rc == 0 and out.strip() == "", out)

    # 8. --hook: 遅れていれば1行だけ警告
    rc, out = run_hook({"VG_FAKE_INSTALLED": "2.1.226", "VG_FAKE_LATEST": "2.1.251",
                        "VG_FAKE_VERSIONS": VERSIONS})
    check("8 hook: 遅れなら1行警告", rc == 0 and out.count("\n") <= 1 and "パッチ遅れ" in out, out)

    # 9. フェイルオープン: 取得できない環境でも exit 0 で沈黙
    rc, out = run_hook({"VG_FAKE_INSTALLED": "", "VG_FAKE_LATEST": "", "VG_FAKE_VERSIONS": "[]",
                        "PATH": ""})
    check("9 フェイルオープン", rc == 0 and out.strip() == "", out)

    print(f"\n{sum(RESULTS)} / {len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
