import json
import logging
import time
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, RedirectResponse
from app.core.config import settings

logger=logging.getLogger("mcq.http")
class ProductionSecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self,request,call_next):
        started=time.perf_counter();size=int(request.headers.get("content-length","0") or 0)
        if size>settings.max_request_bytes:return JSONResponse({"success":False,"message":"Request is too large","data":None,"error":{"code":"request_too_large"},"request_id":getattr(request.state,"request_id","unknown")},status_code=413)
        forwarded=request.headers.get("x-forwarded-proto")
        if settings.environment=="production" and settings.force_https and forwarded not in {"https",None}:return RedirectResponse(str(request.url).replace("http://","https://",1),status_code=308)
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff";response.headers["Referrer-Policy"]="strict-origin-when-cross-origin";response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=(), payment=()";response.headers["X-Frame-Options"]="DENY";response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        response.headers["Cache-Control"]="no-store" if request.url.path.startswith(settings.api_v1_prefix) else response.headers.get("Cache-Control","no-cache")
        if settings.environment=="production" and (forwarded=="https" or request.url.scheme=="https"):response.headers["Strict-Transport-Security"]="max-age=31536000; includeSubDomains"
        error_category=None
        if response.status_code>=500:error_category="server_error"
        elif response.status_code==429:error_category="rate_limit"
        elif response.status_code==401:error_category="authentication"
        elif response.status_code==403:error_category="authorization"
        elif response.status_code>=400:error_category="client_error"
        logger.info(json.dumps({"event":"http_request","request_id":getattr(request.state,"request_id","unknown"),"user_id":getattr(request.state,"user_id",None),"endpoint":request.url.path,"method":request.method,"status":response.status_code,"duration_ms":round((time.perf_counter()-started)*1000,2),"error_category":error_category,"environment":settings.environment,"service":settings.service_name}))
        return response
