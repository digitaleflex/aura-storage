"""Public profile/stats routes extracted from api.main (#346, #349)."""
from __future__ import annotations

import time
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from .audit import audit_event
from .authz import authenticate_public, require_public
from .config import settings
from .normalizers import clean_display_name
from .public_titles import display_title
from .schemas.portal import GOAL_CHOICES, ListenGoalIn, PublicProfilePatch
from .store import repo
from .usecases.listen_dashboard import listen_dashboard
from .usecases.public_profile import (
    delete_public_profile,
    logout_public_profile,
    patch_public_profile,
    public_listening_stats,
    public_me_payload,
)

router = APIRouter()


def _set_public_session_cookie(response: Response, sid: str, max_age: int) -> None:
    response.set_cookie(
        settings.public_session_cookie, sid, httponly=True,
        secure=settings.cookie_secure, samesite="lax",
        max_age=max_age, path="/",
    )


def _clear_public_session_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.public_session_cookie, path="/", httponly=True,
        secure=settings.cookie_secure, samesite="lax",
    )


def _stats_for(principal: dict) -> dict:
    from .public_catalog import _public_collections

    return public_listening_stats(
        repo,
        principal,
        collections=_public_collections(principal),
        now=int(time.time()),
        retention_seconds=settings.listen_event_retention_days * 86400,
    )


@router.get("/api/public/me")
def public_me(request: Request, response: Response, principal: dict = Depends(require_public)):
    result = public_me_payload(
        principal,
        now=int(time.time()),
        session_ttl=settings.public_session_ttl,
        session_cookie=request.cookies.get(settings.public_session_cookie),
    )
    extend = result["extend_session"]
    if extend is not None:
        repo.extend_session(extend["session_id"], extend["expires_at"])
        _set_public_session_cookie(response, cast(str, request.cookies.get(settings.public_session_cookie)), extend["max_age"])
    return result["profile"]


@router.patch("/api/public/me")
def public_me_patch(body: PublicProfilePatch, principal: dict = Depends(require_public)):
    result = patch_public_profile(
        repo, user_id=principal["id"], display_name=body.display_name,
        clean_display_name=clean_display_name,
    )
    audit_event("public-profile", principal["id"], "success", {"action": "update"})
    return {"ok": True, "display_name": result["display_name"]}


@router.delete("/api/public/me")
def public_me_delete(principal: dict = Depends(require_public)):
    result = delete_public_profile(repo, user_id=principal["id"])
    audit_event("public-account-delete", result["user_id"], "success")
    out = JSONResponse({"ok": True})
    _clear_public_session_cookie(out)
    return out


@router.post("/api/public/logout")
def public_logout(principal: dict = Depends(require_public)):
    logout_public_profile(repo, session_id=principal["session_id"])
    audit_event("public-logout", principal["id"], "success")
    out = RedirectResponse("/", status_code=303)
    _clear_public_session_cookie(out)
    return out


def _dashboard_for(principal: dict) -> dict:
    return listen_dashboard(repo, user_id=principal["id"], now=int(time.time()), tz="Europe/Paris")


def _player_tracks(dashboard: dict, limit: int = 6) -> list:
    """Books in progress, shaped for the shared player (``_track_html``).

    Only published, available objects with a public slug get a stream URL:
    the player must never receive a dead source. Chapters are loaded in one
    query for the whole list.
    """
    entries: list = []
    resume = dashboard.get("resume")
    if isinstance(resume, dict):
        entries.append(resume)
    entries.extend(e for e in dashboard.get("in_progress") or [] if isinstance(e, dict))
    tracks: list = []
    seen: set = set()
    for entry in entries:
        oid = str(entry.get("object_id") or "")
        if not oid or oid in seen or len(tracks) >= limit:
            continue
        seen.add(oid)
        row = repo.get_object_unscoped(oid)
        obj = dict(row) if row else None
        if not obj or str(obj.get("status") or "") != "available" or not obj.get("published_at"):
            continue
        slug = str(obj.get("public_slug") or entry.get("slug") or "")
        if not slug:
            continue
        tracks.append({
            "id": oid,
            "title": entry.get("title") or display_title(str(obj.get("display_name") or "")) or "Livre audio",
            "author": entry.get("author") or "",
            "duration_seconds": float(entry.get("duration_seconds") or 0),
            "url": f"/m/{slug}",
            "progress_seconds": float(entry.get("position_seconds") or 0),
            "progress_device": str(entry.get("device") or ""),
            "progress_updated_at": int(entry.get("updated_at") or 0),
        })
    if tracks:
        chapters = repo.get_audio_chapters_map([t["id"] for t in tracks])
        for track in tracks:
            track["chapters"] = chapters.get(track["id"]) or []
    return tracks


@router.get("/api/public/stats")
def public_stats(principal: dict = Depends(require_public)):
    return _stats_for(principal)


@router.get("/api/public/me/dashboard")
def public_dashboard(principal: dict = Depends(require_public)):
    return JSONResponse(_dashboard_for(principal), headers={"Cache-Control": "no-store"})


def _current_week_start() -> str:
    from datetime import UTC, datetime, timedelta
    from zoneinfo import ZoneInfo
    now = datetime.fromtimestamp(int(time.time()), tz=UTC).astimezone(ZoneInfo("Europe/Paris"))
    return (now.date() - timedelta(days=now.weekday())).isoformat()


def _save_goal(principal: dict, minutes: int | None) -> dict:
    repo.set_listen_goal(principal["id"], _current_week_start(), minutes, int(time.time()))
    return _dashboard_for(principal).get("goal") or {}


@router.put("/api/public/me/goal")
def public_goal_update(body: ListenGoalIn, principal: dict = Depends(require_public)):
    return {"goal": _save_goal(principal, body.minutes)}


@router.post("/profil/objectif")
async def public_goal_form(request: Request, principal: dict = Depends(require_public)):
    """No-JavaScript goal form (#442)."""
    from .public_portal import _public_host_ok

    if not _public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    form = await request.form()
    raw = str(form.get("minutes") or "").strip()
    if raw not in {"", "0", "none"} | {str(value) for value in GOAL_CHOICES}:
        raise HTTPException(status_code=422, detail="invalid goal")
    minutes = int(raw) if raw.isdigit() and int(raw) in GOAL_CHOICES else None
    _save_goal(principal, minutes)
    return RedirectResponse("/profil#progres", status_code=303)


@router.get("/profil", response_class=HTMLResponse)
def public_profile(request: Request):
    from . import public_ui
    from .public_portal import _public_host_ok, _public_profile_headers

    if not _public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    try:
        principal = authenticate_public(request)
    except HTTPException:
        return RedirectResponse("/", status_code=302)
    headers = _public_profile_headers()
    dashboard = _dashboard_for(principal)
    return HTMLResponse(
        public_ui.profile_page(
            principal,
            stats=_stats_for(principal),
            dashboard=dashboard,
            tracks=_player_tracks(dashboard),
            premium=str(principal.get("plan") or "free").lower() == "premium",
            subscription_url=settings.public_subscription_url,
        ),
        headers=headers,
    )


@router.post("/profil", response_class=HTMLResponse)
async def public_profile_update(request: Request, principal: dict = Depends(require_public)):
    from . import public_ui
    from .public_portal import _public_host_ok, _public_profile_headers

    if not _public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    from .usecases import listener_preferences

    form = await request.form()
    if str(form.get("section") or "") == "preferences":
        languages, categories, duration = listener_preferences.serialize(
            form.getlist("pref_languages"), form.getlist("pref_categories"),
            form.get("pref_duration"),
        )
        tastes = listener_preferences.serialize_tastes(
            form.get("pref_country"), form.getlist("pref_book_styles"),
            form.get("pref_occupation"), form.get("pref_gender"),
        )
        repo.update_user_preferences(
            principal["id"], languages, categories, duration,
            country=tastes["pref_country"], book_styles=tastes["pref_book_styles"],
            occupation=tastes["pref_occupation"], gender=tastes["pref_gender"],
        )
        principal = {**principal, "preferences": listener_preferences.from_row({
            "pref_languages": languages,
            "pref_categories": categories,
            "pref_duration": duration,
            **tastes,
        })}
        message = "Préférences enregistrées."
        action = "preferences"
    elif str(form.get("section") or "") == "reco_hidden":
        stored = repo.get_user_preferences(principal["id"])
        current = listener_preferences.hidden_from_row(stored)
        updated = listener_preferences.update_hidden(
            current,
            kind=str(form.get("kind") or ""),
            value=str(form.get("value") or ""),
            remove=str(form.get("action") or "") == "remove",
        )
        repo.update_user_preferences(
            principal["id"],
            stored.get("pref_languages") or "",
            stored.get("pref_categories") or "",
            stored.get("pref_duration") or "",
            country=stored.get("pref_country") or "",
            book_styles=stored.get("pref_book_styles") or "",
            occupation=stored.get("pref_occupation") or "",
            gender=stored.get("pref_gender") or "",
            reco_hidden=listener_preferences.hidden_to_row(updated),
        )
        audit_event("public-profile", principal["id"], "success", {"action": "reco_hidden"})
        target = str(form.get("next") or "/profil")
        if not target.startswith("/") or target.startswith("//"):
            target = "/profil"
        return RedirectResponse(target, status_code=303)
    else:
        result = patch_public_profile(
            repo,
            user_id=principal["id"],
            display_name=str(form.get("display_name") or ""),
            clean_display_name=clean_display_name,
        )
        principal = {**principal, "display_name": result["display_name"]}
        message = "Profil mis à jour."
        action = "update"
    audit_event("public-profile", principal["id"], "success", {"action": action})
    headers = _public_profile_headers()
    dashboard = _dashboard_for(principal)
    return HTMLResponse(
        public_ui.profile_page(
            principal,
            message=message,
            stats=_stats_for(principal),
            dashboard=dashboard,
        ),
        headers=headers,
    )


@router.post("/profil/supprimer")
async def public_profile_delete(request: Request, principal: dict = Depends(require_public)):
    from .public_portal import _public_host_ok

    if not _public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    result = delete_public_profile(repo, user_id=principal["id"])
    audit_event("public-account-delete", result["user_id"], "success")
    out = RedirectResponse("/", status_code=303)
    _clear_public_session_cookie(out)
    return out
