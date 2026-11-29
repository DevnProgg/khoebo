from fastapi import APIRouter

from app.api.routes import (
    accounting,
    analytics,
    auth,
    businesses,
    exports,
    inventory,
    reminders,
    reports,
    sales,
    services,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(businesses.router)
api_router.include_router(inventory.router)
api_router.include_router(sales.router)
api_router.include_router(services.router)
api_router.include_router(accounting.router)
api_router.include_router(reports.router)
api_router.include_router(exports.router)
api_router.include_router(analytics.router)
api_router.include_router(reminders.router)
