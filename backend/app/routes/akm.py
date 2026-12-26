from fastapi import APIRouter, Depends, HTTPException

from app.schemas.models import AKMDefaultsRequest, AKMKeyRequest
from app.services.akm_service import akm_service
from app.services.auth_service import require_admin_user

router = APIRouter(prefix="/api/akm", tags=["API Keys & AKM Model Discovery"])


@router.get("/status")
def get_akm_status():
    return akm_service.get_status()


@router.post("/keys")
async def save_akm_key(req: AKMKeyRequest, _admin: dict = Depends(require_admin_user)):
    status = akm_service.set_key(req.provider, req.api_key)
    discovery = await akm_service.fetch_models(req.provider, force_refresh=True)
    # Auto-set default model if none set yet and models discovered
    _, current_default_model = akm_service.get_defaults()
    if discovery.get("connected") and discovery.get("models") and not current_default_model:
        akm_service.set_defaults(req.provider, discovery["models"][0]["id"])
        status = akm_service.get_status()
    return {"status": status, "discovery": discovery}


@router.delete("/keys/{provider}")
def delete_akm_key(provider: str, _admin: dict = Depends(require_admin_user)):
    if provider.lower() not in akm_service.SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=400, detail="Unsupported provider.")
    return {"status": akm_service.delete_key(provider)}


@router.get("/models/{provider}")
async def list_provider_models(provider: str, refresh: bool = False):
    try:
        return await akm_service.fetch_models(provider, force_refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/defaults")
def set_default_provider_model(req: AKMDefaultsRequest, _admin: dict = Depends(require_admin_user)):
    return {"status": akm_service.set_defaults(req.provider, req.model)}
