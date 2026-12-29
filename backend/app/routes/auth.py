from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app import auth, config
from app.schemas import PairRequest

router = APIRouter(prefix="/api", tags=["auth"])


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        config.COOKIE_NAME, token,
        max_age=config.COOKIE_MAX_AGE_DAYS * 86400,
        httponly=True, secure=config.COOKIE_SECURE, samesite="strict", path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(config.COOKIE_NAME, path="/", httponly=True, secure=config.COOKIE_SECURE, samesite="strict")


@router.post("/auth/pair")
def pair(req: PairRequest, request: Request, response: Response):
    """Public. Trade a pairing code for a session cookie. Wrong codes are rate limited in total."""
    try:
        device, token = auth.pair_device(req.code, req.name, request.headers.get("user-agent"))
    except auth.RateLimited as exc:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed attempts. Try again in {exc.retry_after} seconds.",
            headers={"Retry-After": str(exc.retry_after)},
        )
    except auth.PairingError:
        raise HTTPException(status_code=401, detail="That pairing code is invalid or has expired.")
    _set_session_cookie(response, token)
    return device


@router.get("/auth/me")
def me(device: dict | None = Depends(auth.require_device)):
    """Who am I? The client calls this on launch: a 401 means show the pairing screen."""
    return {"auth_required": config.AUTH_REQUIRED, "device": device}


@router.post("/auth/logout", status_code=204)
def logout(response: Response, device: dict | None = Depends(auth.require_device)):
    if device is not None:
        auth.revoke_device(device["id"])
    _clear_session_cookie(response)


@router.post("/auth/pairing-codes", status_code=201)
def new_pairing_code(device: dict | None = Depends(auth.require_device)):
    """From an already paired device: make a code to add another device without using the server console."""
    return auth.create_pairing_code()


@router.get("/devices")
def list_devices(device: dict | None = Depends(auth.require_device)):
    return auth.list_devices(device["id"] if device else None)


@router.delete("/devices/{device_id}", status_code=204)
def revoke_device(device_id: str, response: Response, device: dict | None = Depends(auth.require_device)):
    auth.revoke_device(device_id)
    if device is not None and device["id"] == device_id:
        _clear_session_cookie(response)
