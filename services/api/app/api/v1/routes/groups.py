from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_permission
from app.database.session import get_db
from app.models import GroupStatus, StudentGroup, StudentGroupMember, StudentProfile, User
from app.schemas.management import GroupCreate, GroupUpdate, MembershipChange
from app.services.audit import add_audit

router=APIRouter(prefix="/student-groups",tags=["student groups"])
def env(r,m,d=None): return {"success":True,"message":m,"data":d,"error":None,"request_id":r.state.request_id}
def meta(r): return (r.client.host if r.client else "unknown",r.headers.get("user-agent","unknown"),r.state.request_id)
def item(g,count=0): return {"public_id":g.public_id,"name":g.name,"code":g.code,"description":g.description,"status":g.status.value,"member_count":count,"created_at":g.created_at,"updated_at":g.updated_at}

@router.get("")
async def groups(request:Request,search:str|None=None,page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100),actor:User=Depends(require_permission("groups:read")),db:AsyncSession=Depends(get_db)):
    q=select(StudentGroup,func.count(StudentGroupMember.student_user_id)).outerjoin(StudentGroupMember).group_by(StudentGroup.id)
    if search: q=q.where(or_(StudentGroup.name.ilike(f"%{search}%"),StudentGroup.code.ilike(f"%{search}%")))
    total=await db.scalar(select(func.count()).select_from(q.subquery())) or 0; rows=(await db.execute(q.order_by(StudentGroup.created_at.desc()).offset((page-1)*page_size).limit(page_size))).all()
    return env(request,"Groups retrieved",{"items":[item(g,c) for g,c in rows],"pagination":{"page":page,"page_size":page_size,"total":total}})

@router.post("",status_code=201)
async def create(payload:GroupCreate,request:Request,actor:User=Depends(require_permission("groups:write")),db:AsyncSession=Depends(get_db)):
    if await db.scalar(select(StudentGroup).where(StudentGroup.code==payload.code)): raise HTTPException(409,"Group code already exists")
    group=StudentGroup(**payload.model_dump(),created_by=actor.id); db.add(group); await db.flush(); add_audit(db,"group_created","student_group",group.public_id,actor,new_values=payload.model_dump(),ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]); await db.commit(); return env(request,"Group created",item(group))

@router.get("/{public_id}")
async def detail(public_id:str,request:Request,actor:User=Depends(require_permission("groups:read")),db:AsyncSession=Depends(get_db)):
    group=await db.scalar(select(StudentGroup).where(StudentGroup.public_id==public_id))
    if not group: raise HTTPException(404,"Group not found")
    members=(await db.execute(select(User.public_id,User.first_name,User.last_name,User.email,StudentProfile.student_code).join(StudentGroupMember,StudentGroupMember.student_user_id==User.id).join(StudentProfile).where(StudentGroupMember.group_id==group.id))).mappings().all()
    data=item(group,len(members));data["members"]=[dict(x) for x in members];return env(request,"Group retrieved",data)

@router.patch("/{public_id}")
async def edit(public_id:str,payload:GroupUpdate,request:Request,actor:User=Depends(require_permission("groups:write")),db:AsyncSession=Depends(get_db)):
    group=await db.scalar(select(StudentGroup).where(StudentGroup.public_id==public_id))
    if not group: raise HTTPException(404,"Group not found")
    old={"name":group.name,"description":group.description};[setattr(group,k,v) for k,v in payload.model_dump(exclude_unset=True).items()];add_audit(db,"group_updated","student_group",group.public_id,actor,old_values=old,new_values=payload.model_dump(exclude_unset=True),ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Group updated",item(group))

@router.post("/{public_id}/archive")
async def archive(public_id:str,request:Request,actor:User=Depends(require_permission("groups:write")),db:AsyncSession=Depends(get_db)):
    group=await db.scalar(select(StudentGroup).where(StudentGroup.public_id==public_id));
    if not group: raise HTTPException(404,"Group not found")
    group.status=GroupStatus.ARCHIVED;add_audit(db,"group_archived","student_group",group.public_id,actor,new_values={"status":"archived"},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Group archived",{"status":"archived"})

@router.post("/{public_id}/members")
async def add_members(public_id:str,payload:MembershipChange,request:Request,actor:User=Depends(require_permission("groups:write")),db:AsyncSession=Depends(get_db)):
    group=await db.scalar(select(StudentGroup).where(StudentGroup.public_id==public_id));
    if not group: raise HTTPException(404,"Group not found")
    users=(await db.scalars(select(User).join(StudentProfile).where(User.public_id.in_(payload.student_public_ids)))).all(); added=0
    for user in users:
        if not await db.get(StudentGroupMember,{"group_id":group.id,"student_user_id":user.id}): db.add(StudentGroupMember(group_id=group.id,student_user_id=user.id,assigned_by=actor.id));added+=1
    add_audit(db,"group_members_added","student_group",group.public_id,actor,new_values={"student_public_ids":payload.student_public_ids,"added":added},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Group members added",{"added":added})

@router.delete("/{public_id}/members")
async def remove_members(public_id:str,payload:MembershipChange,request:Request,actor:User=Depends(require_permission("groups:write")),db:AsyncSession=Depends(get_db)):
    group=await db.scalar(select(StudentGroup).where(StudentGroup.public_id==public_id));
    if not group: raise HTTPException(404,"Group not found")
    users=(await db.scalars(select(User).where(User.public_id.in_(payload.student_public_ids)))).all(); removed=0
    for user in users:
        member=await db.get(StudentGroupMember,{"group_id":group.id,"student_user_id":user.id})
        if member: await db.delete(member);removed+=1
    add_audit(db,"group_members_removed","student_group",group.public_id,actor,new_values={"student_public_ids":payload.student_public_ids,"removed":removed},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Group members removed",{"removed":removed})
