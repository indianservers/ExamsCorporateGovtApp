import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models import AdminProfile, RefreshToken, Role, User, UserRole, UserStatus
from app.schemas.management import AdminCreate, AdminUpdate, PasswordAdminReset, RoleAssignment, StatusAction
from app.security.password import hash_password, validate_password_strength
from app.services.audit import add_audit

router=APIRouter(prefix="/admins",tags=["administrator management"]); ADMIN_CODES={"super_admin","exam_admin","question_setter","question_reviewer","invigilator","report_viewer"}
def env(r,m,d=None):return{"success":True,"message":m,"data":d,"error":None,"request_id":r.state.request_id}
def meta(r):return(r.client.host if r.client else "unknown",r.headers.get("user-agent","unknown"),r.state.request_id)
def data(u):return{"public_id":u.public_id,"first_name":u.first_name,"last_name":u.last_name,"email":u.email,"username":u.username,"phone_number":u.phone_number,"status":u.status.value,"roles":[{"code":x.code,"name":x.name} for x in u.roles],"profile":{"employee_code":u.admin_profile.employee_code,"designation":u.admin_profile.designation,"department":u.admin_profile.department},"created_at":u.created_at}
async def get_admin(db,pid):return await db.scalar(select(User).join(AdminProfile).options(selectinload(User.roles),selectinload(User.admin_profile)).where(User.public_id==pid))
async def active_super_count(db):return await db.scalar(select(func.count(User.id)).join(UserRole,UserRole.user_id==User.id).join(Role,Role.id==UserRole.role_id).where(Role.code=="super_admin",User.status==UserStatus.ACTIVE,User.deleted_at.is_(None))) or 0

@router.get("")
async def listing(request:Request,page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100),actor:User=Depends(require_roles("super_admin")),db:AsyncSession=Depends(get_db)):
    q=select(User).join(AdminProfile).options(selectinload(User.roles),selectinload(User.admin_profile)).order_by(User.created_at.desc());total=await db.scalar(select(func.count()).select_from(q.subquery())) or 0;users=(await db.scalars(q.offset((page-1)*page_size).limit(page_size))).all();return env(request,"Administrators retrieved",{"items":[data(x) for x in users],"pagination":{"page":page,"page_size":page_size,"total":total}})

@router.post("",status_code=201)
async def create(payload:AdminCreate,request:Request,actor:User=Depends(require_roles("super_admin")),db:AsyncSession=Depends(get_db)):
    if not set(payload.role_codes).issubset(ADMIN_CODES):raise HTTPException(400,"Invalid administrative role")
    if await db.scalar(select(User).where((User.email==payload.email.lower())|(User.username==payload.username))):raise HTTPException(409,"Email or username already exists")
    validate_password_strength(payload.initial_password);u=User(email=payload.email.lower(),username=payload.username,phone_number=payload.phone_number,password_hash=hash_password(payload.initial_password),first_name=payload.first_name,last_name=payload.last_name,status=UserStatus.ACTIVE,force_password_change=True);db.add(u);await db.flush();db.add(AdminProfile(user_id=u.id,employee_code=payload.employee_code,designation=payload.designation,department=payload.department));roles=(await db.scalars(select(Role).where(Role.code.in_(payload.role_codes)))).all();[db.add(UserRole(user_id=u.id,role_id=r.id,assigned_by=actor.id)) for r in roles];add_audit(db,"admin_created","admin",u.public_id,actor,new_values={"email":u.email,"roles":payload.role_codes},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Administrator created",{"public_id":u.public_id})

@router.patch("/{public_id}")
async def edit(public_id:str,payload:AdminUpdate,request:Request,actor:User=Depends(require_roles("super_admin")),db:AsyncSession=Depends(get_db)):
    u=await get_admin(db,public_id)
    if not u:raise HTTPException(404,"Administrator not found")
    old={"first_name":u.first_name,"last_name":u.last_name,"phone_number":u.phone_number,"designation":u.admin_profile.designation,"department":u.admin_profile.department};uf={"first_name","last_name","phone_number"}
    for k,v in payload.model_dump(exclude_unset=True).items():setattr(u if k in uf else u.admin_profile,k,v)
    add_audit(db,"admin_updated","admin",u.public_id,actor,old_values=old,new_values=payload.model_dump(exclude_unset=True),ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Administrator updated",data(u))

@router.put("/{public_id}/roles")
async def roles(public_id:str,payload:RoleAssignment,request:Request,actor:User=Depends(require_roles("super_admin")),db:AsyncSession=Depends(get_db)):
    if not set(payload.role_codes).issubset(ADMIN_CODES):raise HTTPException(400,"Invalid administrative role")
    u=await get_admin(db,public_id)
    if not u:raise HTTPException(404,"Administrator not found")
    old=[r.code for r in u.roles]
    if u.id==actor.id and "super_admin" in old and "super_admin" not in payload.role_codes and await active_super_count(db)<=1:raise HTTPException(409,"The final active Super Admin cannot remove their own role")
    await db.execute(delete(UserRole).where(UserRole.user_id==u.id));rs=(await db.scalars(select(Role).where(Role.code.in_(payload.role_codes)))).all();[db.add(UserRole(user_id=u.id,role_id=r.id,assigned_by=actor.id)) for r in rs];add_audit(db,"admin_roles_changed","admin",u.public_id,actor,old_values={"roles":old},new_values={"roles":payload.role_codes},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Roles updated",{"roles":payload.role_codes})

@router.post("/{public_id}/status")
async def status_action(public_id:str,payload:StatusAction,request:Request,actor:User=Depends(require_roles("super_admin")),db:AsyncSession=Depends(get_db)):
    u=await get_admin(db,public_id)
    if not u:raise HTTPException(404,"Administrator not found")
    if u.id==actor.id and payload.action in {"suspend","lock","archive"} and "super_admin" in {r.code for r in u.roles} and await active_super_count(db)<=1:raise HTTPException(409,"The final active Super Admin cannot suspend or archive their own account")
    mapping={"activate":UserStatus.ACTIVE,"suspend":UserStatus.SUSPENDED,"lock":UserStatus.LOCKED,"unlock":UserStatus.ACTIVE,"archive":UserStatus.ARCHIVED,"restore":UserStatus.ACTIVE};old=u.status.value;u.status=mapping[payload.action]
    if payload.action in {"suspend","lock","archive"}:await db.execute(update(RefreshToken).where(RefreshToken.user_id==u.id,RefreshToken.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc).replace(tzinfo=None)))
    add_audit(db,"admin_status_changed","admin",u.public_id,actor,old_values={"status":old},new_values={"status":u.status.value,"reason":payload.reason},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Administrator status updated",{"status":u.status.value})

@router.post("/{public_id}/reset-password")
async def reset(public_id:str,request:Request,actor:User=Depends(require_roles("super_admin")),db:AsyncSession=Depends(get_db)):
    u=await get_admin(db,public_id)
    if not u:raise HTTPException(404,"Administrator not found")
    temp=f"Temp!{secrets.token_urlsafe(9)}Aa1";u.password_hash=hash_password(temp);u.force_password_change=True;await db.execute(update(RefreshToken).where(RefreshToken.user_id==u.id,RefreshToken.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc).replace(tzinfo=None)));add_audit(db,"admin_password_reset","admin",u.public_id,actor,new_values={"temporary_password_generated":True},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Temporary password generated",{"temporary_password":temp})
