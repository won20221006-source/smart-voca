#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-12-09 - smart-voca - 일차별 학습 분할과 전날·오답 단어 섞기 순수 로직 (VOCA-FR-011, VOCA-FR-013)
# 파일 위치: src/core/daily_plan.py

from __future__ import annotations

import math
import random
from typing import List, Sequence

from src.core import config


def count_days(total_words: int, words_per_day: int = config.DAILY_WORD_COUNT) -> int:
    """단어 수를 하루 학습량으로 나눈 일차 수. 단어가 없으면 0. (VOCA-FR-011)"""
    if total_words <= 0:
        return 0
    return math.ceil(total_words / words_per_day)


def words_for_day(
    ordered_ids: Sequence[int],
    day: int,
    words_per_day: int = config.DAILY_WORD_COUNT,
) -> List[int]:
    """day(1부터) 일차에 배정된 단어 id 목록. 범위를 벗어나면 빈 목록. (VOCA-FR-011)"""
    if day < 1:
        return []
    start = (day - 1) * words_per_day
    return list(ordered_ids[start:start + words_per_day])


def build_mixed_queue(
    day_ids: Sequence[int],
    previous_day_ids: Sequence[int],
    wrong_ids: Sequence[int],
    rng: random.Random,
    previous_mix_count: int = config.PREVIOUS_DAY_MIX_COUNT,
    wrong_mix_count: int = config.WRONG_MIX_COUNT,
) -> List[int]:
    """그날 단어에 전날 단어 일부와 자주 틀린 단어를 섞은 학습 순서를 만든다. (VOCA-FR-013)

    - 그날 단어는 모두 포함한다.
    - 전날 단어는 앞에서부터 previous_mix_count개까지 더한다.
    - 자주 틀린 단어는 wrong_ids 순서(틀린 횟수 많은 순)에서 wrong_mix_count개까지 더한다.
    - 같은 단어는 한 번만 넣는다. 최종 순서는 rng로 섞는다(테스트에서는 seed 고정).
    """
    queue: List[int] = list(day_ids)
    seen = set(queue)

    for word_id in list(previous_day_ids)[:previous_mix_count]:
        if word_id not in seen:
            queue.append(word_id)
            seen.add(word_id)

    added_wrong = 0
    for word_id in wrong_ids:
        if added_wrong >= wrong_mix_count:
            break
        if word_id not in seen:
            queue.append(word_id)
            seen.add(word_id)
            added_wrong += 1

    rng.shuffle(queue)
    return queue
