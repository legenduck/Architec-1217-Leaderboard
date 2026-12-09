"""리더보드의 점수와 순서.

점수 = 통과율(100점 만점) - 환산 비용 $1당 COST_WEIGHT점

  - 테스트를 다 통과하고 비용이 0이면 100점이다.
  - COST_WEIGHT가 10이면 비용 $0.10이 1점이고, 이는 테스트 약 3.4개(336개 기준)를 통과한 것과 같은 무게다.
  - 비용을 더 무겁게 보려면 COST_WEIGHT를 키운다. 이미 올라온 기록의 점수도 서버를 다시 켜면 새로 계산된다.

실습 전에 돌려 본 구성으로 계산하면(통과 / 비용 → 점수):
  Terra 하나       325 / $0.086 → 95.87
  Sol 하나         332 / $0.406 → 94.75
  Luna → 리뷰 → Luna 316 / $0.105 → 93.00
  Luna 하나        244 / $0.015 → 72.47
"""

from __future__ import annotations

COST_WEIGHT = 10.0
SCORING_TEXT = f"점수 = 통과율(100점 만점) − 비용 $1당 {COST_WEIGHT:g}점"


def score(passed: int, total: int, cost_usd: float) -> float:
    return round(passed / total * 100 - cost_usd * COST_WEIGHT, 2)


def better(entry: dict) -> tuple:
    """작을수록 앞선다. 점수가 높은 순, 같으면 통과 수가 많은 순, 비용이 낮은 순, 시간이 짧은 순, 먼저 올린 순."""
    return (
        -score(entry["passed"], entry["total"], entry["cost_usd"]),
        -entry["passed"],
        entry["cost_usd"],
        entry["elapsed_seconds"],
        entry["uploaded_at"],
    )
