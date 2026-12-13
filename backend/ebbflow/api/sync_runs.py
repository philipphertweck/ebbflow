from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ebbflow.api.deps import get_runtime
from ebbflow.api.schemas import AnswerIn, SyncRunOut
from ebbflow.db import get_session
from ebbflow.models.banking import SyncRun
from ebbflow.sync.runtime import NoPendingQuestion, SyncRuntime

router = APIRouter()


@router.get("/sync-runs/{run_id}")
def get_sync_run(run_id: int, session: Annotated[Session, Depends(get_session)]) -> SyncRunOut:
    run = session.get(SyncRun, run_id)
    if run is None:
        raise HTTPException(404, "Unknown sync run")
    return SyncRunOut.model_validate(run, from_attributes=True)


@router.post("/sync-runs/{run_id}/answer", status_code=204)
def answer(
    run_id: int, body: AnswerIn, runtime: Annotated[SyncRuntime, Depends(get_runtime)]
) -> Response:
    try:
        runtime.answer(run_id, body.text)
    except NoPendingQuestion:
        raise HTTPException(409, "No question is pending") from None
    return Response(status_code=204)
