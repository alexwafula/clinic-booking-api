import json
import logging
from time import perf_counter
from uuid import uuid4

from django.conf import settings

logger = logging.getLogger("clinic.requests")


class RequestLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = str(uuid4())
        started = perf_counter()
        response = self.get_response(request)
        response["X-Request-ID"] = request_id
        if not request.path_info.startswith(settings.STATIC_URL):
            match = request.resolver_match
            logger.info(
                "%s",
                json.dumps(
                    {
                        "request_id": request_id,
                        "method": request.method,
                        "route": match.route if match else "<unmatched>",
                        "status": response.status_code,
                        "duration_ms": round((perf_counter() - started) * 1000, 2),
                    }
                ),
            )
        return response
