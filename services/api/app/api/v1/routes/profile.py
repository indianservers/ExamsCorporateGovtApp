from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.api.dependencies import require_permission
from app.database.session import get_db
from app.models import StudentGroup, StudentGroupMember, StudentProfile, User
from app.schemas.management import StudentSelfUpdate
from app.services.audit import add_audit
from app.services.students import student_summary

router=APIRouter(prefix="/student/profile",tags=["student profile"])
def env(r,m,d=None):return{"success":True,"message":m,"data":d,"error":None,"request_id":r.state.request_id}
def meta(r):return(r.client.host if r.client else "unknown",r.headers.get("user-agent","unknown"),r.state.request_id)
@router.get("")
async def profile(request:Request,user:User=Depends(require_permission("profile:read")),db:AsyncSession=Depends(get_db)):
    user=await db.scalar(select(User).options(selectinload(User.student_profile)).where(User.id==user.id));groups=(await db.execute(select(StudentGroup.public_id,StudentGroup.name,StudentGroup.code).join(StudentGroupMember).where(StudentGroupMember.student_user_id==user.id))).mappings().all();return env(request,"Profile retrieved",student_summary(user,[dict(g) for g in groups]))
@router.patch("")
async def update_profile(payload:StudentSelfUpdate,request:Request,user:User=Depends(require_permission("profile:update")),db:AsyncSession=Depends(get_db)):
    user=await db.scalar(select(User).options(selectinload(User.student_profile)).where(User.id==user.id));old={"first_name":user.first_name,"last_name":user.last_name,"phone_number":user.phone_number,"profile_photo_url":user.student_profile.profile_photo_url,"institution_name":user.student_profile.institution_name,"department":user.student_profile.department};uf={"first_name","last_name","phone_number"}
    for k,v in payload.model_dump(exclude_unset=True).items():setattr(user if k in uf else user.student_profile,k,v)
    add_audit(db,"student_profile_updated","student",user.public_id,user,old_values=old,new_values=payload.model_dump(exclude_unset=True),ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Profile updated",student_summary(user))
