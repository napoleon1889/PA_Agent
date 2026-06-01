"""Settings API endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from pa_agent.config.settings import Settings, load_settings, save_settings

router = APIRouter(prefix="/api/settings")


@router.get("")
async def get_settings() -> dict:
    """Return current settings (sensitive fields like api_key are masked)."""
    settings = load_settings()
    return {
        "provider": {
            "model": settings.provider.model,
            "base_url": settings.provider.base_url,
            "thinking": settings.provider.thinking,
            "reasoning_effort": settings.provider.reasoning_effort,
            "context_window": settings.provider.context_window,
        },
        "general": {
            "analysis_bar_count": settings.general.analysis_bar_count,
            "refresh_interval_ms": settings.general.refresh_interval_ms,
            "last_data_source": settings.general.last_data_source,
            "last_symbol": settings.general.last_symbol,
            "last_timeframe": settings.general.last_timeframe,
            "decision_stance": settings.general.decision_stance,
            "context_warning_threshold_pct": settings.general.context_warning_threshold_pct,
        },
    }


@router.post("")
async def update_settings(payload: dict) -> dict:
    """Update general settings."""
    settings = load_settings()
    if "general" in payload:
        for key, value in payload["general"].items():
            if hasattr(settings.general, key):
                setattr(settings.general, key, value)
    if "provider" in payload:
        for key, value in payload["provider"].items():
            if hasattr(settings.provider, key):
                setattr(settings.provider, key, value)
    save_settings(settings)
    return {"status": "ok"}
