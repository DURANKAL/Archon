from fastapi import APIRouter

from app.health import check_all
from app.usage import tracker

router = APIRouter(prefix="/api", tags=["usage"])


@router.get("/usage")
def usage():
    """Per-provider usage, limits, availability and reset times. Reads local counters only; spends no quota."""
    return tracker.snapshot()


@router.post("/usage/check")
async def check_models():
    """Ask each provider whether its configured model is still offered. Lists models only; no chat quota used."""
    await check_all()
    return tracker.snapshot()