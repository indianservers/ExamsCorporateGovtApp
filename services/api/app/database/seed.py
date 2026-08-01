import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select
from app.database.session import SessionLocal
from app.models import AdminProfile, DifficultyLevel, Exam, ExamAssignment, ExamSection, ExamVersion, ExamVersionQuestion, ExamVersionStatus, Question, QuestionOption, QuestionStatus, QuestionType, QuestionVersion, RecordStatus, Role, StudentProfile, Subject, Topic, User, UserRole, UserStatus
from app.security.password import hash_password

ROLES = [
    ("super_admin", "Super Admin", "Full platform administration"),
    ("exam_admin", "Exam Admin", "Exam operations administration"),
    ("question_setter", "Question Setter", "Creates assessment questions"),
    ("question_reviewer", "Question Reviewer", "Reviews and approves questions"),
    ("invigilator", "Invigilator", "Monitors live examinations"),
    ("report_viewer", "Report Viewer", "Views reports and results"),
    ("student", "Student", "Takes assigned examinations"),
]

USERS = [
    {"email": "superadmin@example.com", "username": "superadmin", "password": "Admin@12345", "first_name": "System", "last_name": "Administrator", "role": "super_admin", "employee_code": "EMP-001"},
    {"email": "examadmin@example.com", "username": "examadmin", "password": "ExamAdmin@123", "first_name": "Exam", "last_name": "Administrator", "role": "exam_admin", "employee_code": "EMP-002"},
    {"email": "setter@example.com", "username": "questionsetter", "password": "Setter@12345", "first_name": "Question", "last_name": "Setter", "role": "question_setter", "employee_code": "EMP-003"},
    {"email": "reviewer@example.com", "username": "questionreviewer", "password": "Reviewer@123", "first_name": "Question", "last_name": "Reviewer", "role": "question_reviewer", "employee_code": "EMP-004"},
    {"email": "student@example.com", "username": "student001", "password": "Student@123", "first_name": "Sample", "last_name": "Student", "role": "student", "student_code": "STU-001"},
    {"email": "student2@example.com", "username": "student002", "password": "Student2@123", "first_name": "Second", "last_name": "Candidate", "role": "student", "student_code": "STU-002"},
]

async def seed() -> None:
    async with SessionLocal() as db:
        async with db.begin():
            role_map: dict[str, Role] = {}
            for code, name, description in ROLES:
                role = await db.scalar(select(Role).where(Role.code == code))
                if not role:
                    role = Role(code=code, name=name, description=description)
                    db.add(role)
                    await db.flush()
                role_map[code] = role

            for item in USERS:
                user = await db.scalar(select(User).where(User.email == item["email"]))
                if not user:
                    user = User(email=item["email"], username=item["username"], password_hash=hash_password(item["password"]), first_name=item["first_name"], last_name=item["last_name"], status=UserStatus.ACTIVE, email_verified_at=datetime.now(timezone.utc))
                    db.add(user)
                    await db.flush()
                association = await db.scalar(select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role_map[item["role"]].id))
                if not association:
                    db.add(UserRole(user_id=user.id, role_id=role_map[item["role"]].id))
                if "employee_code" in item and not await db.scalar(select(AdminProfile).where(AdminProfile.user_id == user.id)):
                    db.add(AdminProfile(user_id=user.id, employee_code=item["employee_code"], designation="Administrator", department="Examinations"))
                if "student_code" in item and not await db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id)):
                    db.add(StudentProfile(user_id=user.id, student_code=item["student_code"], institution_name="Sample Institute", department="General"))

            subjects = []
            for name, code, description in [("Quantitative Aptitude", "QUANT", "Numerical reasoning and aptitude"), ("Logical Reasoning", "LOGIC", "Analytical and logical reasoning")]:
                subject = await db.scalar(select(Subject).where(Subject.code == code))
                if not subject:
                    subject = Subject(name=name, code=code, description=description, status=RecordStatus.ACTIVE)
                    db.add(subject)
                    await db.flush()
                subjects.append(subject)
            for subject, names in [(subjects[0], ["Number Systems", "Percentages"]), (subjects[1], ["Series", "Syllogisms"])]:
                for name in names:
                    if not await db.scalar(select(Topic).where(Topic.subject_id == subject.id, Topic.name == name)):
                        db.add(Topic(subject_id=subject.id, name=name, status=RecordStatus.ACTIVE))

            super_admin=await db.scalar(select(User).where(User.email=="superadmin@example.com"));reviewer=await db.scalar(select(User).where(User.email=="reviewer@example.com"));students=(await db.scalars(select(User).where(User.email.in_(["student@example.com","student2@example.com"])))).all()
            seed_questions=[
                ("What is 25% of 200?",["25","40","50","75"],2),
                ("Which number completes the sequence 2, 4, 8, 16, …?",["18","24","32","36"],2),
                ("All squares are rectangles.",["True","False"],0),
            ];versions=[]
            for index,(text,answers,correct_index) in enumerate(seed_questions,1):
                question=await db.scalar(select(Question).where(Question.internal_notes==f"seed:phase5:{index}"))
                if not question:
                    qtype=QuestionType.TRUE_FALSE if len(answers)==2 and answers==["True","False"] else QuestionType.SINGLE_CORRECT
                    question=Question(question_type=qtype,question_text=text,subject_id=subjects[0].id if index!=2 else subjects[1].id,difficulty_level=DifficultyLevel.EASY,default_marks=Decimal("1"),default_negative_marks=Decimal("0"),allow_partial_marks=False,explanation="Development seed explanation",internal_notes=f"seed:phase5:{index}",language="en",status=QuestionStatus.APPROVED,version_number=1,created_by=super_admin.id,reviewed_by=reviewer.id,approved_by=reviewer.id)
                    db.add(question);await db.flush();options=[]
                    for sequence,answer in enumerate(answers,1):
                        option=QuestionOption(question_id=question.id,option_text=answer,display_order=sequence,internal_sequence=sequence,is_correct=sequence-1==correct_index);db.add(option);options.append(option)
                    await db.flush();version=QuestionVersion(question_id=question.id,version_number=1,question_snapshot={"public_id":question.public_id,"question_type":question.question_type.value,"question_text":question.question_text,"formatted_content":None,"image_url":None,"subject_id":question.subject_id,"topic_id":None,"subtopic_id":None,"difficulty_level":"easy","explanation":question.explanation,"source_reference":None,"internal_notes":question.internal_notes,"language":"en","allow_partial_marks":False},options_snapshot=[{"public_id":o.public_id,"option_text":o.option_text,"option_image_url":None,"internal_sequence":o.internal_sequence} for o in options],correct_answer_snapshot=[o.public_id for o in options if o.is_correct],marks_snapshot={"marks":"1","negative_marks":"0","allow_partial_marks":False},change_reason="Development seed approved version",changed_by=super_admin.id);db.add(version);await db.flush()
                else:version=await db.scalar(select(QuestionVersion).where(QuestionVersion.question_id==question.id,QuestionVersion.version_number==1))
                versions.append(version)
            exam=await db.scalar(select(Exam).where(Exam.code=="DEMO-P5"))
            if not exam:exam=Exam(title="Secure Attempt Engine Demonstration",code="DEMO-P5",description="A seeded assessment for validating the Phase 5 attempt lifecycle.",instructions="Answer each question carefully. Your timer is controlled by the server.",status=RecordStatus.ACTIVE,created_by=super_admin.id);db.add(exam);await db.flush()
            exam_version=await db.scalar(select(ExamVersion).where(ExamVersion.exam_id==exam.id,ExamVersion.version_number==1))
            if not exam_version:
                now=datetime.now(timezone.utc);exam_version=ExamVersion(exam_id=exam.id,version_number=1,status=ExamVersionStatus.PUBLISHED,duration_minutes=30,available_from=now-timedelta(days=1),available_until=now+timedelta(days=365),max_attempts=3,randomize_questions=True,randomize_options=True,previous_navigation_allowed=True,section_navigation_locked=False,clear_answer_allowed=True,review_marking_allowed=True,full_screen_required=False,single_device_only=True,identity_confirmation_required=True,one_question_per_page=True,provisional_ranking=True,instructions=exam.instructions,published_at=now,created_by=super_admin.id);db.add(exam_version);await db.flush();section=ExamSection(exam_version_id=exam_version.id,title="General Aptitude",instructions="Complete all questions.",sequence_number=1);db.add(section);await db.flush()
                for sequence,version in enumerate(versions,1):db.add(ExamVersionQuestion(exam_version_id=exam_version.id,section_id=section.id,question_version_id=version.id,sequence_number=sequence,marks=Decimal("1"),negative_marks=Decimal("0")))
            for student in students:
                if not await db.scalar(select(ExamAssignment).where(ExamAssignment.exam_version_id==exam_version.id,ExamAssignment.student_user_id==student.id)):db.add(ExamAssignment(exam_version_id=exam_version.id,student_user_id=student.id,extra_time_minutes=0,assigned_by=super_admin.id))
    print("Seed data is ready.")

if __name__ == "__main__":
    asyncio.run(seed())
