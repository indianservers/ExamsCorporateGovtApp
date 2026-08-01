import asyncio
import json
import logging
from datetime import datetime, timezone
from app.core.config import settings
from app.database.session import SessionLocal
from app.services.attempts import process_overdue
from app.api.v1.routes.results import activate_scheduled

logging.basicConfig(level=getattr(logging,settings.log_level.upper(),"INFO"),format="%(message)s")
logger=logging.getLogger("mcq.worker")
async def run():
    from redis.asyncio import from_url
    redis=from_url(settings.redis_url,decode_responses=True)
    while True:
        try:
            async with SessionLocal() as db:
                expired=await process_overdue(db);await activate_scheduled(db)
            now=datetime.now(timezone.utc).isoformat();await redis.set("mcq:worker:heartbeat",now,ex=90)
            logger.info(json.dumps({"event":"worker_cycle","service":"mcq-worker","environment":settings.environment,"expired_attempts":expired,"time":now}))
        except Exception as exc:logger.error(json.dumps({"event":"worker_error","service":"mcq-worker","environment":settings.environment,"category":type(exc).__name__}))
        await asyncio.sleep(max(5,settings.attempt_expiry_scan_seconds))
if __name__=="__main__":asyncio.run(run())
