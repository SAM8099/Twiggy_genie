import json
import logging
from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse

from database import models as m
from agent import loop
from authentication.dependencies import current_user, get_db
from schemas.chat import ChatIn

router = APIRouter(prefix="/api/chat")



@router.post("")
async def chat(body: ChatIn, authorization: str = Header(""), user=Depends(current_user)):
    token = authorization.partition(" ")[2]

    async def stream():
        try:
            async for event in loop.run(user.id, token, body.message):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception:
            logging.exception("chat failed")
            yield f"data: {json.dumps({'type': 'error', 'text': 'Something went wrong'})}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.delete("")
def reset(user=Depends(current_user), db=Depends(get_db)):
    if row := db.get(m.ChatSession, user.id):
        db.delete(row)
        db.commit()
    return {"ok": True}
