#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-12-09 - smart-voca - 일차별 학습 목록, 일차 세션 구성(전날·오답 섞기) (VOCA-FR-011, 013, 014)
# 파일 위치: src/services/daily_service.py

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core.daily_plan import build_mixed_queue, count_days, words_for_day
from src.core.errors import NotFoundError
from src.models.entities import StudyRecord, Word
from src.services.study_service import build_study_queue
from src.services.wordbook_service import get_wordbook


@dataclass(frozen=True)
class DaySummary:
    """일차 목록 한 줄. done은 그날 단어를 모두 일차 학습으로 풀었는지 뜻한다."""

    day: int
    word_count: int
    done: bool


def list_day_summaries(session: Session, wordbook_id: int) -> List[DaySummary]:
    """단어장의 일차 목록을 만든다. 단어가 없으면 빈 목록. (VOCA-FR-011)"""
    get_wordbook(session, wordbook_id)
    ordered_ids = build_study_queue(session, wordbook_id)
    studied_pairs = set(
        session.execute(
            select(StudyRecord.word_id, StudyRecord.study_day)
            .join(Word, Word.id == StudyRecord.word_id)
            .where(Word.wordbook_id == wordbook_id, StudyRecord.study_day.is_not(None))
            .distinct()
        ).all()
    )

    summaries: List[DaySummary] = []
    for day in range(1, count_days(len(ordered_ids)) + 1):
        day_ids = words_for_day(ordered_ids, day)
        done = all((word_id, day) in studied_pairs for word_id in day_ids)
        summaries.append(DaySummary(day=day, word_count=len(day_ids), done=done))
    return summaries


def wrong_word_ids(session: Session, wordbook_id: int) -> List[int]:
    """틀린 적 있는 단어 id를 틀린 횟수 많은 순으로 돌려준다. (VOCA-FR-013)

    후보를 자르지 않는다. 자르면 그날 단어와 겹칠 때 섞을 단어가 모자랄 수 있다.
    """
    wrong_count = func.count(StudyRecord.id).label("wrong_count")
    statement = (
        select(Word.id)
        .join(StudyRecord, StudyRecord.word_id == Word.id)
        .where(Word.wordbook_id == wordbook_id, StudyRecord.is_correct.is_(False))
        .group_by(Word.id)
        .order_by(wrong_count.desc(), Word.id)
    )
    return list(session.scalars(statement).all())


def build_day_session(
    session: Session,
    wordbook_id: int,
    day: int,
    rng: Optional[random.Random] = None,
) -> List[int]:
    """일차 학습 대상 id 순서를 만든다. 그날 단어 + 전날 일부 + 자주 틀린 단어를 섞는다. (VOCA-FR-011, 013)

    일차가 범위 밖이면 NotFoundError.
    """
    ordered_ids = build_study_queue(session, wordbook_id)
    if day < 1 or day > count_days(len(ordered_ids)):
        raise NotFoundError("해당 일차가 없습니다.")

    day_ids = words_for_day(ordered_ids, day)
    previous_day_ids = words_for_day(ordered_ids, day - 1) if day > 1 else []
    wrongs = wrong_word_ids(session, wordbook_id)
    return build_mixed_queue(
        day_ids,
        previous_day_ids,
        wrongs,
        rng or random.Random(),
    )
