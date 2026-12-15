"""テスト用：人の最終確認をすべて ok にする（本番の human_review.txt は使わない）。テストの中だけで効く。"""
from agency import quality

ORIG = getattr(quality, "_orig_human_decisions", quality.human_decisions)  # 本物（人の確認を本当に見るテスト用）
quality._orig_human_decisions = ORIG


class _AllOk(dict):
    def get(self, k, d=None):
        return ("ok", "test")


def approve_all():
    quality.human_decisions = lambda path=None: _AllOk()
