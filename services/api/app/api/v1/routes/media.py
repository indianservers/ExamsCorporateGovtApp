import hashlib, io, re
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_roles
from app.core.config import settings
from app.database.session import get_db
from app.models import MediaFile, User
from app.services.audit import add_audit

router=APIRouter(prefix="/media",tags=["question media"]);EXTENSIONS={"image/jpeg":{ ".jpg",".jpeg"},"image/png":{".png"},"image/webp":{".webp"}}
def env(r,m,d=None):return{"success":True,"message":m,"data":d,"error":None,"request_id":r.state.request_id}
def meta(r):return(r.client.host if r.client else "unknown",r.headers.get("user-agent","unknown"),r.state.request_id)

@router.post("/images",status_code=201)
async def upload_image(request:Request,file:UploadFile=File(...),user:User=Depends(require_roles("question_setter","question_reviewer","super_admin")),db:AsyncSession=Depends(get_db)):
    name=file.filename or ""
    if not name or Path(name).name!=name or "\x00" in name or not re.fullmatch(r"[A-Za-z0-9._ -]{1,255}",name):raise HTTPException(400,"Unsafe filename")
    extension=Path(name).suffix.lower();claimed=file.content_type or ""
    if claimed not in settings.media_allowed_types or extension not in EXTENSIONS.get(claimed,set()):raise HTTPException(400,"Unsupported image type or extension")
    content=await file.read(settings.media_max_bytes+1)
    if len(content)>settings.media_max_bytes:raise HTTPException(413,"Image exceeds the configured size limit")
    try:
        image=Image.open(io.BytesIO(content));image.verify();image=Image.open(io.BytesIO(content));width,height=image.size;detected=Image.MIME.get(image.format,"")
    except (UnidentifiedImageError,OSError):raise HTTPException(400,"File is not a valid image")
    if detected!=claimed:raise HTTPException(400,"Image content does not match its MIME type")
    if width<1 or height<1 or width>settings.media_max_dimension or height>settings.media_max_dimension:raise HTTPException(400,"Image dimensions are outside the allowed range")
    checksum=hashlib.sha256(content).hexdigest();existing=await db.scalar(select(MediaFile).where(MediaFile.checksum==checksum))
    if existing:return env(request,"Existing media reused",{"public_id":existing.public_id,"url":f"/media-files/{Path(existing.storage_path).name}","mime_type":existing.mime_type,"file_size":existing.file_size,"width":width,"height":height,"duplicate":True})
    storage=Path(settings.media_storage_path);storage.mkdir(parents=True,exist_ok=True);stored_name=f"{uuid4().hex}{extension}";(storage/stored_name).write_bytes(content);record=MediaFile(original_name=name,storage_path=str(storage/stored_name),mime_type=claimed,file_size=len(content),checksum=checksum,uploaded_by=user.id);db.add(record);await db.flush();add_audit(db,"media_uploaded","media_file",record.public_id,user,new_values={"mime_type":claimed,"file_size":len(content),"width":width,"height":height},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Image uploaded",{"public_id":record.public_id,"url":f"/media-files/{stored_name}","mime_type":claimed,"file_size":len(content),"width":width,"height":height,"duplicate":False})
