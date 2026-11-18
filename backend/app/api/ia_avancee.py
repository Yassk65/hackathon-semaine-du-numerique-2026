"""Routes hors ligne pour les coûts de tournée et le calage des comportements."""

from threading import Lock

from fastapi import APIRouter, HTTPException, Query, Request

from app.ai import bandit, calibration
from app.params.loader import ErreurParametres

router = APIRouter(prefix="/api/ia")
_entrainement = Lock()
_calage = Lock()


def _plan(request, plan_id):
    cx = request.app.state.cx
    plan = calibration.lire_plan(cx, plan_id)
    if plan is None:
        raise HTTPException(404, "Plan introuvable")
    try:
        return plan, calibration.parametres_plan(plan)
    except ErreurParametres as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/bandit/entrainer")
def entrainer(request: Request):
    if not _entrainement.acquire(blocking=False):
        raise HTTPException(409, "Un entraînement est déjà en cours")
    try:
        bilan = bandit.entrainer(*bandit.experiences(), cx=request.app.state.cx,
                                 reseau=getattr(request.app.state, "reseau", None))
        return {"validation": bilan, "origine": "estimee"}
    finally:
        _entrainement.release()


@router.get("/bandit/recommandation")
def recommander(request: Request, plan_id: int | None = Query(None, ge=1)):
    plan, params = _plan(request, plan_id)
    return bandit.recommander(params, plan, reseau=getattr(request.app.state, "reseau", None))


@router.post("/calibration")
def calibrer(request: Request, plan_id: int | None = Query(None, ge=1)):
    plan, params = _plan(request, plan_id)
    if not _calage.acquire(blocking=False):
        raise HTTPException(409, "Un calage est déjà en cours")
    try:
        return calibration.caler(params, plan, calibration.lire_observations())
    finally:
        _calage.release()
