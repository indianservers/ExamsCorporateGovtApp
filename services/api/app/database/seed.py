import asyncio
from datetime import datetime, timezone
from sqlalchemy import select
from app.database.session import SessionLocal
from app.models import AdminProfile, RecordStatus, Role, StudentProfile, Subject, Topic, User, UserRole, UserStatus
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
    print("Seed data is ready.")

if __name__ == "__main__":
    asyncio.run(seed())
