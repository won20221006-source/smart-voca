#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-12-09 - smart-voca - 일차별 학습·전날/오답 섞기·일차 기록 테스트 (VOCA-FR-011, 013, 014)
# 파일 위치: tests/test_daily.py
# 실행: python -m unittest discover -s tests -v  (프로젝트 루트에서)

from __future__ import annotations

import os
import random
import sqlite3
import tempfile
import unittest
from datetime import date, datetime

from fastapi.testclient import TestClient
from sqlalchemy import text

from src.app import create_app
from src.core.daily_plan import build_mixed_queue, count_days, words_for_day
from src.core.errors import NotFoundError
from src.models.database import build_sqlite_url, create_app_engine, init_db
from src.models.entities import StudyRecord
from src.services.daily_service import build_day_session, list_day_summaries
from src.services.study_service import build_study_queue, record_answer
from src.services.word_service import add_word
from src.services.wordbook_service import create_wordbook

NOON = datetime(2026, 12, 9, 12, 0)
TODAY = date(2026, 12, 9)


class DailyPlanTest(unittest.TestCase):
    def test_단어_수를_하루_학습량으로_나눈다(self):
        # VOCA-FR-011: 45개, 20개씩 → 3일차(20, 20, 5)
        self.assertEqual(count_days(45, 20), 3)
        self.assertEqual(count_days(40, 20), 2)
        self.assertEqual(count_days(0, 20), 0)

    def test_일차별_단어를_자른다(self):
        ids = list(range(1, 46))
        self.assertEqual(words_for_day(ids, 1, 20), list(range(1, 21)))
        self.assertEqual(words_for_day(ids, 3, 20), list(range(41, 46)))
        self.assertEqual(words_for_day(ids, 4, 20), [])
        self.assertEqual(words_for_day(ids, 0, 20), [])

    def test_그날_단어는_모두_들어가고_중복은_없다(self):
        queue = build_mixed_queue([1, 2, 3], [2, 4, 5], [3, 6], random.Random(0))
        self.assertEqual(sorted(queue), [1, 2, 3, 4, 5, 6])
        self.assertEqual(len(queue), len(set(queue)))

    def test_전날_단어는_최대_5개만_섞는다(self):
        previous = list(range(100, 110))  # 10개
        queue = build_mixed_queue([1, 2], previous, [], random.Random(0))
        added_previous = [word_id for word_id in queue if word_id >= 100]
        self.assertEqual(sorted(added_previous), [100, 101, 102, 103, 104])

    def test_자주_틀린_단어는_최대_5개만_섞고_순서를_따른다(self):
        wrongs = [11, 12, 13, 14, 15, 16, 17]  # 틀린 횟수 많은 순
        queue = build_mixed_queue([1], [], wrongs, random.Random(0))
        added_wrong = sorted(word_id for word_id in queue if word_id >= 11)
        self.assertEqual(added_wrong, [11, 12, 13, 14, 15])

    def test_같은_seed면_같은_순서다(self):
        first = build_mixed_queue([1, 2, 3, 4], [5, 6], [7], random.Random(42))
        second = build_mixed_queue([1, 2, 3, 4], [5, 6], [7], random.Random(42))
        self.assertEqual(first, second)


class DailyServiceTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app("sqlite://")
        self.session = self.app.state.session_factory()
        self.wordbook = create_wordbook(self.session, "일차 테스트")
        self.word_ids = []
        for number in range(1, 46):  # 45개 → 3일차
            word = add_word(self.session, self.wordbook.id, f"word{number:02d}", f"뜻{number}", None, TODAY)
            self.word_ids.append(word.id)

    def tearDown(self):
        self.session.close()

    def test_일차_목록은_단어_수와_완료_여부를_보여준다(self):
        summaries = list_day_summaries(self.session, self.wordbook.id)
        self.assertEqual([(item.day, item.word_count) for item in summaries], [(1, 20), (2, 20), (3, 5)])
        self.assertFalse(any(item.done for item in summaries))

    def test_일차_학습_기록은_일차_번호를_남기고_완료로_표시된다(self):
        for word_id in self.word_ids[:20]:
            record_answer(self.session, word_id, True, NOON, study_day=1)

        summaries = list_day_summaries(self.session, self.wordbook.id)
        self.assertTrue(summaries[0].done)
        self.assertFalse(summaries[1].done)
        stored = self.session.query(StudyRecord).filter(StudyRecord.study_day == 1).count()
        self.assertEqual(stored, 20)

    def test_일차_세션은_그날_단어와_전날_일부를_포함한다(self):
        queue = build_day_session(self.session, self.wordbook.id, 2, random.Random(0))
        day_two = self.word_ids[20:40]
        previous_part = self.word_ids[0:5]
        for word_id in day_two:
            self.assertIn(word_id, queue)
        self.assertEqual(sum(1 for word_id in queue if word_id in previous_part), 5)

    def test_틀린_단어는_다른_일차_세션에도_섞인다(self):
        wrong_word_id = self.word_ids[44]  # 3일차 단어
        record_answer(self.session, wrong_word_id, False, NOON)
        queue = build_day_session(self.session, self.wordbook.id, 1, random.Random(0))
        self.assertIn(wrong_word_id, queue)

    def test_없는_일차는_오류(self):
        with self.assertRaises(NotFoundError):
            build_day_session(self.session, self.wordbook.id, 4)
        with self.assertRaises(NotFoundError):
            build_day_session(self.session, self.wordbook.id, 0)

    def test_단어장_전체_학습_큐는_그대로다(self):
        # 기존 학습 흐름(REQ-011) 회귀 확인
        self.assertEqual(build_study_queue(self.session, self.wordbook.id), self.word_ids)


class DailyRouteTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app("sqlite://")
        self.client = TestClient(self.app)
        session = self.app.state.session_factory()
        wordbook = create_wordbook(session, "라우트 테스트")
        for number in range(1, 26):  # 25개 → 2일차
            add_word(session, wordbook.id, f"route{number:02d}", f"뜻{number}", None, TODAY)
        session.close()

    def test_일차_목록_화면이_열린다(self):
        response = self.client.get("/wordbooks/1/days")
        self.assertEqual(response.status_code, 200)
        self.assertIn("1일차", response.text)
        self.assertIn("2일차", response.text)

    def test_일차_시작하면_일차_번호가_학습_화면에_실린다(self):
        response = self.client.get("/wordbooks/1/days/2")  # 리다이렉트를 따라간다
        self.assertEqual(response.status_code, 200)
        self.assertIn('name="day" value="2"', response.text)

    def test_없는_일차는_목록으로_돌아가며_오류를_보여준다(self):
        response = self.client.get("/wordbooks/1/days/9")
        self.assertEqual(response.status_code, 200)
        self.assertIn("해당 일차가 없습니다", response.text)

    def test_답_기록은_일차_번호를_저장한다(self):
        self.client.get("/wordbooks/1/days/1")
        self.client.post(
            "/study/answer",
            data={"word_id": "1", "result": "correct", "ids": "2", "correct": "0", "wrong": "0", "day": "1"},
        )
        session = self.app.state.session_factory()
        record = session.query(StudyRecord).filter(StudyRecord.word_id == 1).one()
        self.assertEqual(record.study_day, 1)
        session.close()


class MigrationTest(unittest.TestCase):
    def test_기존_DB에_study_day_컬럼을_추가한다(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "old.db")
            # 컬럼이 없던 시절의 study_records 테이블을 직접 만든다
            connection = sqlite3.connect(path)
            connection.execute(
                "CREATE TABLE study_records (id INTEGER PRIMARY KEY, word_id INTEGER, "
                "is_correct BOOLEAN, studied_at DATETIME, studied_on DATE)"
            )
            connection.commit()
            connection.close()

            engine = create_app_engine(build_sqlite_url(path))
            init_db(engine)
            with engine.connect() as conn:
                columns = {row[1] for row in conn.execute(text("PRAGMA table_info(study_records)"))}
            engine.dispose()
            self.assertIn("study_day", columns)


if __name__ == "__main__":
    unittest.main()
