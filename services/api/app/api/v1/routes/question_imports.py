import csv, io
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_roles
from app.core.config import settings
from app.database.session import get_db
from app.models import DifficultyLevel, QuestionImportError, QuestionImportJob, QuestionImportStatus, QuestionType, Subject, Topic, User
from app.schemas.questions import QuestionCreate
from app.services.audit import add_audit
from app.services.questions import QuestionService, role_codes

router=APIRouter(prefix="/question-imports",tags=["question imports"])
HEADERS=["question_type","question_text","option_a","option_b","option_c","option_d","option_e","correct_answers","subject_code","topic_code","difficulty","marks","negative_marks","explanation","tags"]
def env(r,m,d=None):return{"success":True,"message":m,"data":d,"error":None,"request_id":r.state.request_id}
def meta(r):return(r.client.host if r.client else "unknown",r.headers.get("user-agent","unknown"),r.state.request_id)

@router.get("/template/{format}")
async def template(format:str,user:User=Depends(require_roles("question_setter","super_admin"))):
    if format=="csv":return Response(",".join(HEADERS)+"\n",media_type="text/csv",headers={"Content-Disposition":"attachment; filename=question-import-template.csv"})
    if format=="xlsx":
        wb=Workbook();ws=wb.active;ws.title="Questions";ws.append(HEADERS);buf=io.BytesIO();wb.save(buf);return Response(buf.getvalue(),media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":"attachment; filename=question-import-template.xlsx"})
    raise HTTPException(404,"Template format not found")

def rows_from_file(filename:str,content:bytes):
    if filename.lower().endswith(".csv"):
        try:return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
        except UnicodeDecodeError:raise HTTPException(400,"CSV must be UTF-8 encoded")
    if filename.lower().endswith(".xlsx"):
        try:
            ws=load_workbook(io.BytesIO(content),read_only=True,data_only=True).active;rows=ws.iter_rows(values_only=True);headers=[str(x or "").strip() for x in next(rows)];return [{headers[i]:value for i,value in enumerate(row) if i<len(headers)} for row in rows]
        except Exception as exc:raise HTTPException(400,"XLSX file could not be read") from exc
    raise HTTPException(400,"Only CSV and XLSX files are accepted")

def normalize_type(value:str):
    value=value.strip().lower().replace("-","_").replace(" ","_")
    aliases={"single":"single_correct","single_choice":"single_correct","mcq":"single_correct","multiple":"multiple_correct","multiple_choice":"multiple_correct","true_or_false":"true_false","boolean":"true_false"}
    return aliases.get(value,value)

@router.post("/validate")
async def validate_import(request:Request,file:UploadFile=File(...),user:User=Depends(require_roles("question_setter","super_admin")),db:AsyncSession=Depends(get_db)):
    if not file.filename:raise HTTPException(400,"Filename is required")
    content=await file.read(settings.bulk_import_max_bytes+1)
    if len(content)>settings.bulk_import_max_bytes:raise HTTPException(413,"Import file exceeds the configured size limit")
    rows=rows_from_file(file.filename,content);subjects={s.code:s for s in (await db.scalars(select(Subject))).all()};topics={t.public_id:t for t in (await db.scalars(select(Topic))).all()};topic_by_code={}
    for t in topics.values():topic_by_code[(t.subject_id,t.name.lower().replace(" ","_"))]=t
    payload=[]
    for number,row in enumerate(rows,start=2):
        clean={str(k).strip():str(v).strip() if v is not None else "" for k,v in row.items()};errors=[];data={}
        try:
            qtype=QuestionType(normalize_type(clean.get("question_type","")));subject=subjects.get(clean.get("subject_code",""));
            if not subject:raise ValueError("Unknown subject_code")
            topic=topic_by_code.get((subject.id,clean.get("topic_code","").lower())) if clean.get("topic_code") else None
            if clean.get("topic_code") and not topic:errors.append("Unknown topic_code")
            letters=[] if qtype==QuestionType.TRUE_FALSE else [(letter,clean.get(f"option_{letter.lower()}","")) for letter in "ABCDE" if clean.get(f"option_{letter.lower()}","")]
            correct={x.strip().upper() for x in clean.get("correct_answers","").split(",") if x.strip()};options=[{"option_text":text,"internal_sequence":index+1,"is_correct":letter in correct} for index,(letter,text) in enumerate(letters)]
            if qtype==QuestionType.TRUE_FALSE and clean.get("correct_answers","").upper() not in {"TRUE","FALSE"}:errors.append("True/False correct_answers must be TRUE or FALSE")
            true_answer=clean.get("correct_answers","").upper()=="TRUE" if qtype==QuestionType.TRUE_FALSE else None
            model=QuestionCreate(question_type=qtype,question_text=clean.get("question_text",""),subject_public_id=subject.public_id,topic_public_id=topic.public_id if topic else None,difficulty_level=DifficultyLevel(clean.get("difficulty","medium").lower()),marks=clean.get("marks") or "1",negative_marks=clean.get("negative_marks") or "0",options=options,true_false_answer=true_answer,explanation=clean.get("explanation") or None,tags=[x.strip() for x in clean.get("tags","").split(",") if x.strip()]);data=model.model_dump(mode="json")
        except (ValueError,ValidationError) as exc:
            if isinstance(exc,ValidationError):errors.extend([f"{'.'.join(map(str,e['loc']))}: {e['msg']}" for e in exc.errors()])
            else:errors.append(str(exc))
        payload.append({"row_number":number,"valid":not errors,"errors":errors,"data":data or clean})
    job=QuestionImportJob(original_filename=file.filename,status=QuestionImportStatus.VALIDATED,total_rows=len(payload),valid_rows=sum(x["valid"] for x in payload),invalid_rows=sum(not x["valid"] for x in payload),row_payload=payload,created_by=user.id);db.add(job);await db.flush()
    for item in payload:
        if item["errors"]:db.add(QuestionImportError(import_job_id=job.id,row_number=item["row_number"],row_data=item["data"],errors=item["errors"]))
    add_audit(db,"question_import_validated","question_import",job.public_id,user,new_values={"filename":file.filename,"total":job.total_rows,"valid":job.valid_rows,"invalid":job.invalid_rows},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Question import validated",{"job_public_id":job.public_id,"total_rows":job.total_rows,"valid_rows":job.valid_rows,"invalid_rows":job.invalid_rows,"preview":payload[:100]})

@router.post("/{public_id}/confirm")
async def confirm_import(public_id:str,request:Request,user:User=Depends(require_roles("question_setter","super_admin")),db:AsyncSession=Depends(get_db)):
    job=await db.scalar(select(QuestionImportJob).where(QuestionImportJob.public_id==public_id))
    if not job:raise HTTPException(404,"Import job not found")
    if "super_admin" not in role_codes(user) and job.created_by!=user.id:raise HTTPException(403,"Import job access is not permitted")
    if job.status!=QuestionImportStatus.VALIDATED:raise HTTPException(409,"Import job has already been processed")
    imported=0
    try:
        for item in job.row_payload:
            if item["valid"]:await QuestionService(db).create(QuestionCreate.model_validate(item["data"]),user,meta(request),commit=False);imported+=1
        job.status=QuestionImportStatus.IMPORTED;job.completed_at=datetime.now(timezone.utc).replace(tzinfo=None);add_audit(db,"questions_imported","question_import",job.public_id,user,new_values={"imported":imported,"invalid_skipped":job.invalid_rows},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit()
    except Exception:
        await db.rollback();raise HTTPException(409,"Import could not be completed")
    return env(request,"Questions imported as drafts",{"imported":imported,"invalid_skipped":job.invalid_rows,"status":"draft"})
