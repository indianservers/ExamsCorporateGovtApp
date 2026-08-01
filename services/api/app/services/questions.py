import re
from datetime import datetime, timezone
from decimal import Decimal
import bleach
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Question, QuestionOption, QuestionStatus, QuestionTag, QuestionTagMapping, QuestionType, QuestionVersion, StudentProfile, Subject, Topic, User
from app.schemas.questions import QuestionCreate, QuestionUpdate
from app.services.audit import add_audit

def utcnow(): return datetime.now(timezone.utc).replace(tzinfo=None)
def role_codes(user: User) -> set[str]: return {role.code for role in user.roles}
def slugify(value: str) -> str: return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:100]

class QuestionPermissionError(Exception): pass
class QuestionStateError(Exception): pass
class QuestionReferenceError(Exception): pass

class QuestionService:
    def __init__(self, db: AsyncSession): self.db=db

    async def references(self,payload:QuestionCreate):
        subject=await self.db.scalar(select(Subject).where(Subject.public_id==payload.subject_public_id))
        topic=await self.db.scalar(select(Topic).where(Topic.public_id==payload.topic_public_id)) if payload.topic_public_id else None
        subtopic=await self.db.scalar(select(Topic).where(Topic.public_id==payload.subtopic_public_id)) if payload.subtopic_public_id else None
        if not subject: raise QuestionReferenceError("Subject not found")
        if topic and topic.subject_id!=subject.id: raise QuestionReferenceError("Topic does not belong to the selected subject")
        if subtopic and (subtopic.subject_id!=subject.id or (subtopic.parent_topic_id and (not topic or subtopic.parent_topic_id!=topic.id))): raise QuestionReferenceError("Subtopic does not belong to the selected topic")
        return subject,topic,subtopic

    def clean(self,value:str|None)->str|None:
        if value is None:return None
        return bleach.clean(value,tags=["p","br","strong","em","u","ol","ul","li","code","sub","sup"],attributes={},strip=True)

    async def set_options(self,question:Question,payload:QuestionCreate):
        await self.db.execute(delete(QuestionOption).where(QuestionOption.question_id==question.id))
        options=payload.options
        if payload.question_type==QuestionType.TRUE_FALSE:
            options=[{"option_text":"True","internal_sequence":1,"is_correct":payload.true_false_answer is True,"option_image_url":None},{"option_text":"False","internal_sequence":2,"is_correct":payload.true_false_answer is False,"option_image_url":None}]
        for raw in options:
            item=raw if isinstance(raw,dict) else raw.model_dump()
            self.db.add(QuestionOption(question_id=question.id,option_text=self.clean(item["option_text"]) or "",option_image_url=item.get("option_image_url"),internal_sequence=item["internal_sequence"],display_order=item["internal_sequence"],is_correct=item["is_correct"]))
        await self.db.flush()

    async def set_tags(self,question:Question,names:list[str]):
        await self.db.execute(delete(QuestionTagMapping).where(QuestionTagMapping.question_id==question.id))
        for raw in sorted({name.strip().lower() for name in names if name.strip()}):
            code=slugify(raw)
            if not code:continue
            tag=await self.db.scalar(select(QuestionTag).where(QuestionTag.code==code))
            if not tag:tag=QuestionTag(name=raw,code=code);self.db.add(tag);await self.db.flush()
            self.db.add(QuestionTagMapping(question_id=question.id,tag_id=tag.id))

    async def snapshot(self,question:Question,actor:User,reason:str):
        options=(await self.db.scalars(select(QuestionOption).where(QuestionOption.question_id==question.id).order_by(QuestionOption.internal_sequence))).all()
        snap={"public_id":question.public_id,"question_type":question.question_type.value,"question_text":question.question_text,"formatted_content":question.formatted_content,"image_url":question.image_url,"subject_id":question.subject_id,"topic_id":question.topic_id,"subtopic_id":question.subtopic_id,"difficulty_level":question.difficulty_level.value,"explanation":question.explanation,"source_reference":question.source_reference,"internal_notes":question.internal_notes,"language":question.language,"allow_partial_marks":question.allow_partial_marks}
        opts=[{"public_id":o.public_id,"option_text":o.option_text,"option_image_url":o.option_image_url,"internal_sequence":o.internal_sequence} for o in options]
        correct=[o.public_id for o in options if o.is_correct]
        version=QuestionVersion(question_id=question.id,version_number=question.version_number,question_snapshot=snap,options_snapshot=opts,correct_answer_snapshot=correct,marks_snapshot={"marks":str(question.default_marks),"negative_marks":str(question.default_negative_marks),"allow_partial_marks":question.allow_partial_marks},change_reason=reason,changed_by=actor.id)
        self.db.add(version);await self.db.flush();return version

    async def create(self,payload:QuestionCreate,actor:User,request_meta:tuple[str,str,str],commit=True):
        roles=role_codes(actor)
        if not roles.intersection({"question_setter","super_admin"}):raise QuestionPermissionError("Question creation is not permitted")
        subject,topic,subtopic=await self.references(payload)
        q=Question(question_type=payload.question_type,question_text=self.clean(payload.question_text) or "",formatted_content=self.clean(payload.formatted_content),image_url=payload.image_url,subject_id=subject.id,topic_id=topic.id if topic else None,subtopic_id=subtopic.id if subtopic else None,difficulty_level=payload.difficulty_level,default_marks=payload.marks,default_negative_marks=payload.negative_marks,allow_partial_marks=payload.allow_partial_marks if payload.question_type==QuestionType.MULTIPLE_CORRECT else False,explanation=self.clean(payload.explanation),source_reference=payload.source_reference,internal_notes=payload.internal_notes,language=payload.language,status=QuestionStatus.DRAFT,version_number=1,created_by=actor.id)
        self.db.add(q);await self.db.flush();await self.set_options(q,payload);await self.set_tags(q,payload.tags);await self.snapshot(q,actor,"Initial draft")
        add_audit(self.db,"question_created","question",q.public_id,actor,new_values={"type":q.question_type.value,"status":"draft","version":1},ip_address=request_meta[0],user_agent=request_meta[1],request_id=request_meta[2])
        if commit:await self.db.commit()
        return q

    async def update(self,q:Question,payload:QuestionUpdate,actor:User,request_meta:tuple[str,str,str]):
        roles=role_codes(actor)
        if "super_admin" not in roles and not ("question_setter" in roles and q.created_by==actor.id and q.status in {QuestionStatus.DRAFT,QuestionStatus.CHANGES_REQUESTED,QuestionStatus.APPROVED}):raise QuestionPermissionError("Only the owner may edit a draft or revise an approved question")
        if q.status==QuestionStatus.ARCHIVED:raise QuestionStateError("Archived questions cannot be edited")
        previous_options=(await self.db.scalars(select(QuestionOption).where(QuestionOption.question_id==q.id).order_by(QuestionOption.internal_sequence))).all()
        old_option_snapshot=[{"option_text":o.option_text,"option_image_url":o.option_image_url,"internal_sequence":o.internal_sequence,"is_correct":o.is_correct} for o in previous_options]
        subject,topic,subtopic=await self.references(payload);old_status=q.status
        q.version_number+=1;q.question_type=payload.question_type;q.question_text=self.clean(payload.question_text) or "";q.formatted_content=self.clean(payload.formatted_content);q.image_url=payload.image_url;q.subject_id=subject.id;q.topic_id=topic.id if topic else None;q.subtopic_id=subtopic.id if subtopic else None;q.difficulty_level=payload.difficulty_level;q.default_marks=payload.marks;q.default_negative_marks=payload.negative_marks;q.allow_partial_marks=payload.allow_partial_marks if payload.question_type==QuestionType.MULTIPLE_CORRECT else False;q.explanation=self.clean(payload.explanation);q.source_reference=payload.source_reference;q.internal_notes=payload.internal_notes;q.language=payload.language;q.status=QuestionStatus.DRAFT;q.reviewed_by=None;q.approved_by=None
        await self.set_options(q,payload);new_options=(await self.db.scalars(select(QuestionOption).where(QuestionOption.question_id==q.id).order_by(QuestionOption.internal_sequence))).all();new_option_snapshot=[{"option_text":o.option_text,"option_image_url":o.option_image_url,"internal_sequence":o.internal_sequence,"is_correct":o.is_correct} for o in new_options];await self.set_tags(q,payload.tags);await self.snapshot(q,actor,payload.change_reason)
        if old_option_snapshot!=new_option_snapshot:add_audit(self.db,"question_options_changed","question",q.public_id,actor,old_values={"options":old_option_snapshot},new_values={"options":new_option_snapshot,"version":q.version_number},ip_address=request_meta[0],user_agent=request_meta[1],request_id=request_meta[2])
        add_audit(self.db,"question_updated","question",q.public_id,actor,old_values={"status":old_status.value,"version":q.version_number-1},new_values={"status":"draft","version":q.version_number,"reason":payload.change_reason},ip_address=request_meta[0],user_agent=request_meta[1],request_id=request_meta[2]);await self.db.commit();await self.db.refresh(q);return q
