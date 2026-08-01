import csv, io, secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import asc, desc, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.api.dependencies import require_permission
from app.database.session import get_db
from app.models import AuditLog, LoginAttempt, RefreshToken, StudentGroup, StudentGroupMember, StudentProfile, User, UserStatus
from app.schemas.management import PasswordAdminReset, StatusAction, StudentCreate, StudentUpdate
from app.security.password import hash_password
from app.services.audit import add_audit
from app.services.auth import AuthService
from app.services.students import DuplicateStudentError, StudentService, get_student, student_summary

router = APIRouter(prefix="/students", tags=["student management"])
def envelope(r,m,d=None): return {"success":True,"message":m,"data":d,"error":None,"request_id":r.state.request_id}
def meta(r): return (r.client.host if r.client else "unknown", r.headers.get("user-agent","unknown"), r.state.request_id)

@router.get("")
async def list_students(request: Request, search: str | None=None, status_filter: str | None=Query(None, alias="status"), group: str | None=None, institution: str | None=None, sort: str="desc", page: int=Query(1,ge=1), page_size: int=Query(20,ge=1,le=100), actor: User=Depends(require_permission("students:read")), db: AsyncSession=Depends(get_db)):
    q=select(User).join(StudentProfile).options(selectinload(User.student_profile))
    if status_filter != "archived": q=q.where(User.deleted_at.is_(None))
    if search:
        term=f"%{search}%"; q=q.where(or_(User.first_name.ilike(term),User.last_name.ilike(term),User.email.ilike(term),User.phone_number.ilike(term),StudentProfile.student_code.ilike(term),StudentProfile.registration_number.ilike(term)))
    if status_filter: q=q.where(User.status==status_filter)
    if institution: q=q.where(StudentProfile.institution_name.ilike(f"%{institution}%"))
    if group: q=q.join(StudentGroupMember,StudentGroupMember.student_user_id==User.id).join(StudentGroup).where(StudentGroup.public_id==group)
    total=await db.scalar(select(func.count()).select_from(q.subquery())) or 0
    q=q.order_by(desc(User.created_at) if sort=="desc" else asc(User.created_at)).offset((page-1)*page_size).limit(page_size)
    users=(await db.scalars(q)).unique().all()
    return envelope(request,"Students retrieved",{"items":[student_summary(u) for u in users],"pagination":{"page":page,"page_size":page_size,"total":total,"pages":(total+page_size-1)//page_size}})

@router.post("",status_code=201)
async def create_student(payload: StudentCreate, request: Request, actor: User=Depends(require_permission("students:write")), db: AsyncSession=Depends(get_db)):
    try: user,temp=await StudentService(db).create(payload,actor,meta(request))
    except DuplicateStudentError as exc: raise HTTPException(409,str(exc))
    return envelope(request,"Student created",{"student":student_summary(await get_student(db,user.public_id)),"temporary_password":temp})

@router.get("/export")
async def export_students(request: Request, ids: str=Query(...,description="Comma-separated public IDs"), actor: User=Depends(require_permission("students:read")), db: AsyncSession=Depends(get_db)):
    public_ids=[x for x in ids.split(",") if x][:500]
    users=(await db.scalars(select(User).join(StudentProfile).options(selectinload(User.student_profile)).where(User.public_id.in_(public_ids)))).all()
    out=io.StringIO(); writer=csv.writer(out); writer.writerow(["student_code","first_name","last_name","email","phone_number","registration_number","institution_name","department","status"])
    for u in users: writer.writerow([u.student_profile.student_code,u.first_name,u.last_name,u.email,u.phone_number,u.student_profile.registration_number,u.student_profile.institution_name,u.student_profile.department,u.status.value])
    return Response(out.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=students.csv"})

@router.get("/{public_id}")
async def detail(public_id:str,request:Request,actor:User=Depends(require_permission("students:read")),db:AsyncSession=Depends(get_db)):
    user=await get_student(db,public_id)
    if not user: raise HTTPException(404,"Student not found")
    groups=(await db.execute(select(StudentGroup.public_id,StudentGroup.name,StudentGroup.code).join(StudentGroupMember).where(StudentGroupMember.student_user_id==user.id))).mappings().all()
    sessions=(await db.scalars(select(RefreshToken).where(RefreshToken.user_id==user.id,RefreshToken.revoked_at.is_(None)).order_by(RefreshToken.created_at.desc()))).all()
    logins=(await db.scalars(select(LoginAttempt).where(LoginAttempt.user_id==user.id).order_by(LoginAttempt.created_at.desc()).limit(20))).all()
    audits=(await db.scalars(select(AuditLog).where(AuditLog.entity_id==public_id).order_by(AuditLog.created_at.desc()).limit(30))).all()
    data=student_summary(user,[dict(g) for g in groups]); data.update({"active_sessions":[{"public_id":s.public_id,"device_id":s.device_id,"ip_address":s.ip_address,"user_agent":s.user_agent,"created_at":s.created_at} for s in sessions],"login_history":[{"successful":x.successful,"ip_address":x.ip_address,"created_at":x.created_at} for x in logins],"audit_history":[{"public_id":a.public_id,"action":a.action,"old_values":a.old_values,"new_values":a.new_values,"created_at":a.created_at} for a in audits],"assigned_exams":[],"attempt_history":[]})
    return envelope(request,"Student retrieved",data)

@router.patch("/{public_id}")
async def update_student(public_id:str,payload:StudentUpdate,request:Request,actor:User=Depends(require_permission("students:write")),db:AsyncSession=Depends(get_db)):
    user=await get_student(db,public_id)
    if not user: raise HTTPException(404,"Student not found")
    try: await StudentService(db).update(user,payload,actor,meta(request))
    except IntegrityError: await db.rollback(); raise HTTPException(409,"Updated identifiers conflict with another account")
    return envelope(request,"Student updated",student_summary(user))

@router.post("/{public_id}/status")
async def status_action(public_id:str,payload:StatusAction,request:Request,actor:User=Depends(require_permission("students:write")),db:AsyncSession=Depends(get_db)):
    user=await get_student(db,public_id)
    if not user: raise HTTPException(404,"Student not found")
    old={"status":user.status.value}; mapping={"activate":UserStatus.ACTIVE,"suspend":UserStatus.SUSPENDED,"lock":UserStatus.LOCKED,"unlock":UserStatus.ACTIVE,"archive":UserStatus.ARCHIVED,"restore":UserStatus.ACTIVE}; user.status=mapping[payload.action]
    if payload.action=="archive": user.deleted_at=datetime.now(timezone.utc).replace(tzinfo=None)
    if payload.action=="restore": user.deleted_at=None
    if payload.action=="unlock": user.locked_until=None; user.failed_login_attempts=0
    if payload.action in {"suspend","lock","archive"}: await db.execute(update(RefreshToken).where(RefreshToken.user_id==user.id,RefreshToken.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc).replace(tzinfo=None)))
    add_audit(db,"student_status_changed","student",user.public_id,actor,old_values=old,new_values={"status":user.status.value,"action":payload.action,"reason":payload.reason},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]); await db.commit()
    return envelope(request,"Student status updated",{"status":user.status.value})

@router.post("/{public_id}/reset-password")
async def admin_reset(public_id:str,payload:PasswordAdminReset,request:Request,actor:User=Depends(require_permission("students:write")),db:AsyncSession=Depends(get_db)):
    user=await get_student(db,public_id)
    if not user: raise HTTPException(404,"Student not found")
    if payload.send_reset_link: await AuthService(db).request_reset(user.email,*meta(request)); result={"reset_link_sent":True}
    else:
        temp=f"Temp!{secrets.token_urlsafe(9)}Aa1"; user.password_hash=hash_password(temp); user.force_password_change=True; await db.execute(update(RefreshToken).where(RefreshToken.user_id==user.id,RefreshToken.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc).replace(tzinfo=None))); add_audit(db,"student_password_reset","student",user.public_id,actor,new_values={"temporary_password_generated":True},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]); await db.commit(); result={"temporary_password":temp}
    return envelope(request,"Password reset initiated",result)
