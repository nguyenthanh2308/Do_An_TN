from fastapi import APIRouter
from app.api.v1.endpoints import auth, admin, health, documents, jobs, exams

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(documents.router, prefix="/documents", tags=["documents"])
api_router.include_router(jobs.router, prefix="/generation-jobs", tags=["generation-jobs"])
api_router.include_router(exams.router, prefix="/exams", tags=["exams"])
api_router.include_router(health.router, tags=["health"])
