import csv, io
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_permission
from app.core.config import settings
from app.database.session import get_db
from app.models import ImportStatus, StudentGroup, StudentImportError, StudentImportJob, StudentProfile, User
from app.schemas.management import StudentCreate
from app.services.audit import add_audit
from app.services.students import DuplicateStudentError, StudentService

router=APIRouter(prefix="/student-imports",tags=["bulk student import"])
REQUIRED={"first_name","last_name","email","username","student_code"};HEADERS=["first_name","last_name","email","phone_number","username","student_code","registration_number","institution_name","department","group_code"]
def env(r,m,d=None):return{"success":True,"message":m,"data":d,"error":None,"request_id":r.state.request_id}
def meta(r):return(r.client.host if r.client else "unknown",r.headers.get("user-agent","unknown"),r.state.request_id)

@router.get("/template")
async def template(actor:User=Depends(require_permission("students:write"))):
    out=io.StringIO();csv.writer(out).writerow(HEADERS);return Response(out.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=student-import-template.csv"})

@router.post("/validate")
async def validate_import(request:Request,file:UploadFile=File(...),actor:User=Depends(require_permission("students:write")),db:AsyncSession=Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith(".csv") or file.content_type not in {"text/csv","application/csv","application/vnd.ms-excel","text/plain"}:raise HTTPException(400,"Only CSV files are accepted")
    content=await file.read(settings.bulk_import_max_bytes+1)
    if len(content)>settings.bulk_import_max_bytes:raise HTTPException(413,"CSV file exceeds the configured size limit")
    try:text=content.decode("utf-8-sig")
    except UnicodeDecodeError:raise HTTPException(400,"CSV must be UTF-8 encoded")
    reader=csv.DictReader(io.StringIO(text));headers=set(reader.fieldnames or [])
    if not REQUIRED.issubset(headers):raise HTTPException(400,f"Missing required columns: {', '.join(sorted(REQUIRED-headers))}")
    groups={g.code:g.public_id for g in (await db.scalars(select(StudentGroup))).all()};seen={"email":set(),"username":set(),"student_code":set()};payload=[];errors_to_add=[]
    for number,row in enumerate(reader,start=2):
        clean={k:(v.strip() if isinstance(v,str) else v) for k,v in row.items()};errors=[]
        for key in ("email","username","student_code"):
            val=clean.get(key,"").lower() if key=="email" else clean.get(key,"")
            if val in seen[key]:errors.append(f"Duplicate {key} within file")
            seen[key].add(val)
        if clean.get("group_code") and clean["group_code"] not in groups:errors.append("Unknown group_code")
        try:
            parsed=StudentCreate(first_name=clean.get("first_name",""),last_name=clean.get("last_name",""),email=clean.get("email",""),phone_number=clean.get("phone_number") or None,username=clean.get("username",""),student_code=clean.get("student_code",""),registration_number=clean.get("registration_number") or None,institution_name=clean.get("institution_name") or None,department=clean.get("department") or None,group_public_id=groups.get(clean.get("group_code","")),generate_password=True)
            exists=await db.scalar(select(User).outerjoin(StudentProfile,StudentProfile.user_id==User.id).where(or_(User.email==str(parsed.email).lower(),User.username==parsed.username,StudentProfile.student_code==parsed.student_code)))
            if exists:errors.append("Email, username or student_code already exists")
            data=parsed.model_dump(mode="json")
        except ValidationError as exc:
            errors.extend([f"{'.'.join(map(str,e['loc']))}: {e['msg']}" for e in exc.errors()]);data=clean
        entry={"row_number":number,"valid":not errors,"errors":errors,"data":data};payload.append(entry)
    job=StudentImportJob(original_filename=file.filename,status=ImportStatus.VALIDATED,total_rows=len(payload),valid_rows=sum(x["valid"] for x in payload),invalid_rows=sum(not x["valid"] for x in payload),row_payload=payload,created_by=actor.id);db.add(job);await db.flush()
    for entry in payload:
        if entry["errors"]:db.add(StudentImportError(import_job_id=job.id,row_number=entry["row_number"],row_data=entry["data"],errors=entry["errors"]))
    add_audit(db,"bulk_import_validated","student_import",job.public_id,actor,new_values={"filename":file.filename,"total":job.total_rows,"valid":job.valid_rows,"invalid":job.invalid_rows},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit()
    return env(request,"Import validated",{"job_public_id":job.public_id,"total_rows":job.total_rows,"valid_rows":job.valid_rows,"invalid_rows":job.invalid_rows,"preview":payload[:100]})

@router.post("/{public_id}/confirm")
async def confirm(public_id:str,request:Request,actor:User=Depends(require_permission("students:write")),db:AsyncSession=Depends(get_db)):
    job=await db.scalar(select(StudentImportJob).where(StudentImportJob.public_id==public_id))
    if not job:raise HTTPException(404,"Import job not found")
    if job.status!=ImportStatus.VALIDATED:raise HTTPException(409,"Import job has already been processed")
    imported=0;service=StudentService(db)
    try:
        for entry in job.row_payload:
            if entry["valid"]:
                await service.create(StudentCreate.model_validate(entry["data"]),actor,meta(request),commit=False);imported+=1
        job.status=ImportStatus.IMPORTED;job.completed_at=datetime.now(timezone.utc).replace(tzinfo=None);add_audit(db,"bulk_import_completed","student_import",job.public_id,actor,new_values={"imported":imported,"skipped":job.invalid_rows},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit()
    except Exception:
        await db.rollback();raise HTTPException(409,"Import could not be completed because the data changed after validation")
    return env(request,"Valid students imported",{"imported":imported,"invalid_skipped":job.invalid_rows,"total_rows":job.total_rows})
