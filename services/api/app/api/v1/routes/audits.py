from datetime import datetime
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_permission
from app.database.session import get_db
from app.models import AuditLog, User

router=APIRouter(prefix="/audit-logs",tags=["audit logs"])
@router.get("")
async def logs(request:Request,user_public_id:str|None=None,action:str|None=None,entity_type:str|None=None,ip_address:str|None=None,date_from:datetime|None=None,date_to:datetime|None=None,page:int=Query(1,ge=1),page_size:int=Query(25,ge=1,le=100),actor:User=Depends(require_permission("audits:read")),db:AsyncSession=Depends(get_db)):
    q=select(AuditLog,User.public_id.label("actor_public_id"),User.first_name,User.last_name).outerjoin(User,User.id==AuditLog.user_id)
    if user_public_id:q=q.where(User.public_id==user_public_id)
    if action:q=q.where(AuditLog.action.ilike(f"%{action}%"))
    if entity_type:q=q.where(AuditLog.entity_type==entity_type)
    if ip_address:q=q.where(AuditLog.ip_address==ip_address)
    if date_from:q=q.where(AuditLog.created_at>=date_from)
    if date_to:q=q.where(AuditLog.created_at<=date_to)
    total=await db.scalar(select(func.count()).select_from(q.subquery())) or 0;rows=(await db.execute(q.order_by(AuditLog.created_at.desc()).offset((page-1)*page_size).limit(page_size))).all()
    items=[{"public_id":a.public_id,"actor":{"public_id":pid,"name":f"{first or ''} {last or ''}".strip()} if pid else None,"action":a.action,"entity_type":a.entity_type,"entity_id":a.entity_id,"old_values":a.old_values,"new_values":a.new_values,"ip_address":a.ip_address,"user_agent":a.user_agent,"request_id":a.request_id,"created_at":a.created_at} for a,pid,first,last in rows]
    return{"success":True,"message":"Audit logs retrieved","data":{"items":items,"pagination":{"page":page,"page_size":page_size,"total":total,"pages":(total+page_size-1)//page_size}},"error":None,"request_id":request.state.request_id}
