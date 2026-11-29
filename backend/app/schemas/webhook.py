from pydantic import BaseModel, Field, field_validator
from typing import Optional, Dict, List
from uuid import UUID
from datetime import datetime

_ALLOWED_METHODS = {"POST", "PUT", "PATCH"}
_FORBIDDEN_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "x-webhook-signature",
                      "x-webhook-event", "x-webhook-id", "content-type"}


def _check_url(v):
    from ..services.url_safety import UnsafeURLError, validate_outbound_url
    if v is None:
        return v
    try:
        return validate_outbound_url(v)
    except UnsafeURLError as exc:
        raise ValueError(str(exc))


def _check_method(v):
    if v is None:
        return v
    v = v.strip().upper()
    if v not in _ALLOWED_METHODS:
        raise ValueError("method must be one of POST, PUT, PATCH")
    return v


def _check_headers(v):
    if v is None:
        return v
    if len(v) > 20:
        raise ValueError("at most 20 custom headers")
    out = {}
    for k, val in v.items():
        if not isinstance(k, str) or not isinstance(val, str) or len(k) > 100 or len(val) > 1000:
            raise ValueError("headers must be short string pairs")
        if k.strip().lower() in _FORBIDDEN_HEADERS or "\n" in k or "\r" in k or "\n" in val or "\r" in val:
            raise ValueError("header %r is not allowed" % k)
        out[k] = val
    return out


class _WebhookValidators:
    @field_validator("url", check_fields=False)
    @classmethod
    def _v_url(cls, v):
        return _check_url(v)

    @field_validator("method", check_fields=False)
    @classmethod
    def _v_method(cls, v):
        return _check_method(v)

    @field_validator("headers", check_fields=False)
    @classmethod
    def _v_headers(cls, v):
        return _check_headers(v)


class WebhookCreate(_WebhookValidators, BaseModel):
    name: str = Field(..., min_length=1, max_length=128, description="Webhook name")
    url: str = Field(..., max_length=2048, description="Webhook URL (https, public host)")
    event_type: str = Field(..., max_length=64, description="Event type to trigger on")
    method: str = Field(default="POST", description="HTTP method")
    max_retries: int = Field(default=3, ge=0, le=5, description="Max retry attempts")
    retry_delay_seconds: int = Field(default=60, ge=1, le=3600, description="Delay between retries")
    headers: Optional[Dict] = Field(default=None, description="Custom headers")


class WebhookUpdate(_WebhookValidators, BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=128, description="Webhook name")
    url: Optional[str] = Field(None, max_length=2048, description="Webhook URL")
    is_active: Optional[bool] = Field(None, description="Whether webhook is active")
    event_type: Optional[str] = Field(None, description="Event type to trigger on")
    max_retries: Optional[int] = Field(None, ge=0, le=5, description="Max retry attempts")
    retry_delay_seconds: Optional[int] = Field(None, ge=1, le=3600, description="Delay between retries")
    method: Optional[str] = Field(None, description="HTTP method")
    headers: Optional[Dict] = Field(None, description="Custom headers")


class WebhookResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    url: str
    event_type: str
    is_active: bool
    status: str
    max_retries: int
    retry_delay_seconds: int
    method: str
    headers: Optional[Dict] = None
    total_requests: int
    successful_requests: int
    failed_requests: int
    last_triggered_at: Optional[datetime] = None
    last_successful_at: Optional[datetime] = None
    last_failed_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    # Signing secret: returned exactly once, on creation (HMAC-SHA256 of the body,
    # sent as X-Webhook-Signature: sha256=<hex>).
    secret: Optional[str] = None

    model_config = {"from_attributes": True}


class WebhookEventTypeResponse(BaseModel):
    event_type: str
    description: str
    available: bool


class WebhookDeliveryResponse(BaseModel):
    id: UUID
    webhook_id: UUID
    event_type: str
    payload: Dict
    method: str
    status_code: Optional[int] = None
    response_body: Optional[str] = None
    attempt: int
    is_successful: bool
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class SlackConfigCreate(BaseModel):
    notify_on_mood: bool = Field(default=True, description="Notify on mood logs")
    notify_on_appreciation: bool = Field(default=True, description="Notify on appreciation notes")
    notify_on_tickets: bool = Field(default=True, description="Notify on ticket updates")
    notify_on_calendar: bool = Field(default=False, description="Notify on calendar events")
    notify_on_leave: bool = Field(default=True, description="Notify on leave requests")
    dm_enabled: bool = Field(default=True, description="Send direct messages")
    channel_notifications: bool = Field(default=False, description="Send to channel")
    notification_channel: Optional[str] = Field(None, description="Channel ID for notifications")


class SlackConfigUpdate(BaseModel):
    notify_on_mood: Optional[bool] = None
    notify_on_appreciation: Optional[bool] = None
    notify_on_tickets: Optional[bool] = None
    notify_on_calendar: Optional[bool] = None
    notify_on_leave: Optional[bool] = None
    dm_enabled: Optional[bool] = None
    channel_notifications: Optional[bool] = None
    notification_channel: Optional[str] = None
    is_active: Optional[bool] = None


class SlackConfigResponse(BaseModel):
    id: UUID
    user_id: UUID
    slack_user_id: Optional[str] = None
    slack_team_id: Optional[str] = None
    is_active: bool
    notify_on_mood: bool
    notify_on_appreciation: bool
    notify_on_tickets: bool
    notify_on_calendar: bool
    notify_on_leave: bool
    dm_enabled: bool
    channel_notifications: bool
    notification_channel: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}