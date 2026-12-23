"""Versioned API router composition."""

from fastapi import APIRouter, Depends

from app.api.routes.attention import router as attention_router
from app.api.routes.health import router as health_router
from app.api.routes.readiness import router as readiness_router
from app.infrastructure.rate_limit import limit_anonymous_compute
from app.modules.account.router import router as account_router
from app.modules.admin.auth_router import router as admin_auth_router
from app.modules.admin.cms_router import router as admin_cms_router
from app.modules.admin.ops_router import router as admin_ops_router
from app.modules.admin.payment_router import router as admin_payment_router
from app.modules.atelier.router import router as atelier_router
from app.modules.catalog.router import router as catalog_router
from app.modules.concierge.router import router as concierge_router
from app.modules.demo_planning.journeys import router as reference_journeys_router
from app.modules.demo_planning.router import router as demo_planning_router
from app.modules.demo_planning.smart import router as smart_router
from app.modules.discovery_survey.router import router as discovery_survey_router
from app.modules.email.admin_router import router as admin_email_router
from app.modules.geospatial.router import router as geospatial_router
from app.modules.identity.router import router as identity_router
from app.modules.partner.router import router as partner_router
from app.modules.service_commerce.router import router as commerce_router
from app.modules.service_commerce.sepay_router import router as sepay_router
from app.modules.service_commerce.sepay_router import webhook_router
from app.modules.service_commerce.simulation import router as simulation_router
from app.modules.service_commerce.travel_pack import router as pack_router

api_router = APIRouter()

anonymous_compute = [Depends(limit_anonymous_compute)]
api_router.include_router(smart_router, dependencies=anonymous_compute)
api_router.include_router(discovery_survey_router, dependencies=anonymous_compute)
api_router.include_router(concierge_router)
api_router.include_router(pack_router)
api_router.include_router(simulation_router)
api_router.include_router(commerce_router)
api_router.include_router(sepay_router)
api_router.include_router(webhook_router)
api_router.include_router(demo_planning_router, dependencies=anonymous_compute)
api_router.include_router(reference_journeys_router)
api_router.include_router(atelier_router)
api_router.include_router(health_router)
api_router.include_router(readiness_router)
api_router.include_router(attention_router)
api_router.include_router(identity_router)
api_router.include_router(account_router)
api_router.include_router(admin_auth_router)
api_router.include_router(admin_cms_router)
api_router.include_router(admin_ops_router)
api_router.include_router(admin_payment_router)
api_router.include_router(admin_email_router)
# Register the static nearby route before the parameterized /places/{place_id} route.
api_router.include_router(geospatial_router)
api_router.include_router(catalog_router)
api_router.include_router(partner_router)
