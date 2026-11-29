"""Shared post-turn pipeline for channels that do not go through ``api/v1/chat.py``.

Web chat persists sentiment, wellbeing signals and mental-health checks after each
turn. WhatsApp used to skip all of it, which made WhatsApp users invisible to the
HR dashboards. Channels call :func:`run_post_turn_pipeline` after storing the
user message so they get the same treatment.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def run_post_turn_pipeline(
    db: Session,
    *,
    user_id: UUID,
    conversation_id: UUID,
    user_message_id: Optional[UUID],
    text: str,
    result: Optional[Dict[str, Any]] = None,
    channel: str = "chat",
) -> Dict[str, Any]:
    """Score the turn, feed the HR sentiment pipeline, capture wellbeing signals."""
    from ...config import settings
    from ...core.feature_flags import get_feature_flags
    from ..chat_optimizations import sync_chat_sentiment_label_score
    from ..mark_proactive import get_mark_proactive_service
    from ..mental_health import check_and_alert_mental_health
    from ..sentiment import SentimentService
    from ..sentiment_pipeline import SentimentPipelineService

    result = result or {}
    try:
        label, score = sync_chat_sentiment_label_score(SentimentService(db), text)
    except Exception:
        logger.warning("%s sentiment analysis failed", channel, exc_info=True)
        label, score = str(result.get("sentiment") or "neutral"), 0.0
    if result.get("crisis"):
        label, score = "negative", -1.0

    if user_message_id is not None:
        try:
            SentimentPipelineService(db).process_message(
                employee_id=user_id,
                message_id=user_message_id,
                message_text=text,
                sentiment_label=label,
                sentiment_score=float(score or 0.0),
                conversation_id=conversation_id,
            )
        except Exception:
            logger.warning("%s sentiment pipeline failed", channel, exc_info=True)
            try:
                db.rollback()
            except Exception:
                pass

    if get_feature_flags().enable_proactive:
        try:
            get_mark_proactive_service(db=db).capture_chat_signal(
                user_id=user_id,
                conversation_id=conversation_id,
                text=text,
                source=channel,
                sentiment_score_override=score,
            )
        except Exception:
            logger.warning("%s wellbeing capture skipped", channel, exc_info=True)
    try:
        check_and_alert_mental_health(db, user_id)
    except Exception:
        logger.warning("%s mental health check skipped", channel, exc_info=True)
    _ = settings
    return {"sentiment": label, "score": score}
