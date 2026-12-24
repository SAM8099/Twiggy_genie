import json
from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse

from database import models as m
from agent import loop
from authentication.dependencies import current_user, get_db
from schemas.chat import ChatIn
from utils.logging import setup_logger

log = setup_logger()
router = APIRouter(prefix="/api/chat")



@router.post("")
async def chat(body: ChatIn, authorization: str = Header(""), user=Depends(current_user)):
    token = authorization.partition(" ")[2]

    async def stream():
        try:
            async for event in loop.run(user.id, token, body.message):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception:
            log.error("Error in chat stream", exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'text': 'Something went wrong'})}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.delete("")
def reset(user=Depends(current_user), db=Depends(get_db)):
    if row := db.get(m.ChatSession, user.id):
        db.delete(row)
        db.commit()
    return {"ok": True}
