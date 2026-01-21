from .start import router as start_router
from .subscription import router as subscription_router
from .instructions import router as instructions_router
from .admin import router as admin_router

__all__ = ["start_router", "subscription_router", "instructions_router", "admin_router"]
