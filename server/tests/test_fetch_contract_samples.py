"""服务器版契约样例对拍：contracts/school-api/ 的列表原始条目过 fetch.normalize。

兑现 local/tests/school/test_school_contract.py 头注「本机版与服务器版的测试
读同一份」承诺的服务器侧部分：学校改列表字段形状时，这里先红。
只测归一化纯函数，不联网、不发消息、不读真实 server/config.json——
单跑本文件时在导入 fetch（→common→site_target）之前先给占位 SCHOOL_ORIGIN，
site_target 就不会按序去读 config；全量跑时更早的测试已导入 fetch，
与既有 server 测试同口径，不新增读取。

@author Env0i
"""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

try:  # Windows 控制台默认 GBK，打中文断言信息会直接抛 UnicodeEncodeError
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

os.environ.setdefault("SCHOOL_ORIGIN", "https://portal.school.example.edu")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "lib"))

import fetch as fetch_mod  # noqa: E402

CONTRACTS = ROOT.parent / "contracts" / "school-api"

# normalize 的输出键集：PUBLIC_FIELDS 十列里 signed 之外的九列 + signed。
NORMALIZED_FIELDS = {"id", "name", "type", "place", "sign_start", "sign_end",
                     "act_start", "act_end", "checkin", "signed"}


def _load(name):
    with open(CONTRACTS / name, "r", encoding="utf-8") as handle:
        return json.load(handle)


class RawItemNormalizeContractTests(unittest.TestCase):
    """冻结样例钉住字段映射与 bmzt 口径；其余分支用合成 dict 补齐，不需要新样例。"""

    def setUp(self):
        self.raw = _load("list-activity.raw-item.json")

    def test_sample_maps_to_the_public_field_set(self):
        got = fetch_mod.normalize(self.raw)
        self.assertEqual(set(got), NORMALIZED_FIELDS)
        self.assertEqual(got["id"], self.raw["id"])
        self.assertEqual(got["name"], self.raw["hdmc"], "hdmc → name")
        self.assertEqual(got["type"], self.raw["hdlx"], "hdlx → type")
        self.assertEqual(got["place"], self.raw["hddd"], "hddd → place")
        for ours, theirs in (("sign_start", "bmkssj"), ("sign_end", "bmjssj"),
                             ("act_start", "hdkssj"), ("act_end", "hdjssj")):
            self.assertEqual(got[ours], self.raw[theirs], ours)
        self.assertIs(got["signed"], True, "样例 bmzt=1 必须读成已报名")
        self.assertEqual(got["checkin"], "", "样例没有签到字段，不能猜一个")

    def test_signed_is_true_only_for_numeric_bmzt_one(self):
        # 学校字段里 bmzt 偶发字符串形态（4001 语义同理），normalize 只认数字 1；
        # 认不出的一律按「我没报」处理，绝不能把未知当成已报名。
        for bmzt, want in ((0, False), (2, False), ("1", False), (None, False)):
            with self.subTest(bmzt=bmzt):
                got = fetch_mod.normalize(dict(self.raw, bmzt=bmzt))
                self.assertIs(got["signed"], want)

    def test_missing_fields_fall_back_without_raising(self):
        got = fetch_mod.normalize({})
        self.assertEqual(set(got), NORMALIZED_FIELDS)
        self.assertEqual(got["type"], "其他", "缺 hdlx 归「其他」")
        self.assertIs(got["signed"], False)
        for key in ("id", "name", "place", "sign_start", "sign_end",
                    "act_start", "act_end", "checkin"):
            self.assertEqual(got[key], "", key)

    def test_checkin_text_appears_only_when_school_reports_it(self):
        base = {k: v for k, v in self.raw.items() if k not in ("qdkssj", "qdjssj")}
        self.assertEqual(fetch_mod.normalize(base)["checkin"], "")
        both = fetch_mod.normalize(dict(
            base, qdkssj="2026-11-04 18:00:00", qdjssj="2026-11-04 19:00:00"))
        self.assertIn("18:00", both["checkin"])
        self.assertIn("19:00", both["checkin"])
        start_only = fetch_mod.normalize(dict(base, qdkssj="2026-11-04 18:00:00"))
        self.assertIn("18:00", start_only["checkin"])


if __name__ == "__main__":
    unittest.main()
