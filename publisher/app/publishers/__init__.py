from app.config import Settings
from app.models import ProviderType
from app.publishers.base import BasePublisher
from app.publishers.meta_pages import MetaPagesPublisher
from app.publishers.onepost_rapidapi import OnePostRapidAPIPublisher


def get_publisher(provider: ProviderType, settings: Settings) -> BasePublisher:
    if provider == ProviderType.META_PAGES:
        return MetaPagesPublisher(settings)
    return OnePostRapidAPIPublisher(settings)
