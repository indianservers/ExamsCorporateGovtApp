from fastapi import APIRouter
from app.api.v1.routes import admins, audits, auth, groups, health, imports, media, profile, protected, question_imports, questions, students

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(protected.router)
api_router.include_router(students.router)
api_router.include_router(groups.router)
api_router.include_router(imports.router)
api_router.include_router(admins.router)
api_router.include_router(audits.router)
api_router.include_router(profile.router)
api_router.include_router(questions.router)
api_router.include_router(question_imports.router)
api_router.include_router(media.router)
