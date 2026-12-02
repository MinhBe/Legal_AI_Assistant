"""Simple, explicit user feedback to the developer. No legal-case or model side effects."""
from uuid import uuid4
from fastapi import Request, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.gateway.pii import mask
from app.legal_b import local_audit

TABLE="local_v55_feedback"

class FeedbackIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    message:str=Field(min_length=1,max_length=2000)
    request_id:str=Field(min_length=8,max_length=100)
    @field_validator("message")
    @classmethod
    def nonblank(cls,v):
        if not v.strip():raise ValueError("Nhập nội dung phản hồi")
        return v.strip()

def ensure_schema(db):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE} (
        id text PRIMARY KEY, sender text NOT NULL, message text NOT NULL,
        request_id text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE(sender,request_id))""")
    db.execute(f"CREATE INDEX IF NOT EXISTS local_v55_feedback_created ON {TABLE}(created_at DESC,id DESC)")

def register_feedback(app,connect,actor,accounts):
    @app.post("/api/feedback",status_code=201)
    def submit_feedback(d:FeedbackIn,req:Request):
        who=actor(req,{"customer","lawyer","admin"})
        # Report text only; redact recognized PII before storage. No chat context.
        message=local_audit.safe(mask(d.message).text)
        if not isinstance(message,str) or not message.strip():
            raise HTTPException(422,"Nhập nội dung phản hồi")
        with connect() as db:
            row=db.execute(f"""INSERT INTO {TABLE}(id,sender,message,request_id)
                VALUES (%s,%s,%s,%s) ON CONFLICT(sender,request_id) DO NOTHING
                RETURNING id,created_at""",(uuid4().hex,who,message,d.request_id)).fetchone()
            if row:
                local_audit.record(db,"state","FEEDBACK_SUBMITTED",{"sender":who,"length":len(message)},
                                   actor=who,subject_type="feedback_report",subject_id=row[0])
            else:
                previous=db.execute(f"SELECT id,created_at,message FROM {TABLE} WHERE sender=%s AND request_id=%s",
                                    (who,d.request_id)).fetchone()
                if previous is None or previous[2]!=message:
                    raise HTTPException(409,"Mã gửi phản hồi đã được sử dụng")
                row=previous[:2]
        return {"id":row[0],"created_at":row[1].isoformat()}

    @app.get("/api/feedback")
    def feedback_list(req:Request,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0)):
        actor(req,{"dev"})
        with connect() as db:
            rows=db.execute(f"""SELECT id,sender,message,created_at FROM {TABLE}
                ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s""",(limit+1,offset)).fetchall()
        return {"items":[{"id":r[0],"sender":accounts[r[1]][1] if r[1] in accounts else r[1],
                          "role":accounts[r[1]][0] if r[1] in accounts else "unknown",
                          "message":r[2],"created_at":r[3].isoformat()} for r in rows[:limit]],
                "has_more":len(rows)>limit}
