"""Domain advisor routing for MARK (registry, router, honest data handlers)."""

from .registry import (  # noqa: F401
    ADVISORS,
    PERSONAS,
    Advisor,
    AdvisorDecision,
    advisor_catalog,
    route_advisor,
)
