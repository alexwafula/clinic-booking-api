import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def isolate_throttle_cache(settings):
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "clinic-test-throttle",
        }
    }
    cache.clear()
