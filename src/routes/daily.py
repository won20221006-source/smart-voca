#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-12-09 - smart-voca - 일차별 학습 목록과 일차 시작 라우트 (VOCA-FR-011, 013)
# 파일 위치: src/routes/daily.py

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from src.core import config
from src.routes.common import TEMPLATES, flash_messages, get_db_session
from src.routes.study import build_session_url
from src.services.daily_service import build_day_session, list_day_summaries
from src.services.wordbook_service import get_wordbook

router = APIRouter()


@router.get("/wordbooks/{wordbook_id}/days")
def day_list(wordbook_id: int, request: Request, session: Session = Depends(get_db_session)):
    """일차 목록 화면. (VOCA-FR-011)"""
    wordbook = get_wordbook(session, wordbook_id)
    return TEMPLATES.TemplateResponse(
        request,
        "days.html",
        {
            "wordbook": wordbook,
            "days": list_day_summaries(session, wordbook_id),
            "per_day": config.DAILY_WORD_COUNT,
            **flash_messages(request),
        },
    )


@router.get("/wordbooks/{wordbook_id}/days/{day}")
def day_start(wordbook_id: int, day: int, session: Session = Depends(get_db_session)):
    """선택한 일차의 학습 세션을 시작한다. 일차 번호는 세션 주소에 실어 답 기록에 남긴다. (VOCA-FR-011, 013, 014)"""
    queue = build_day_session(session, wordbook_id, day)
    return RedirectResponse(build_session_url(queue, 0, 0, day=day), status_code=303)
