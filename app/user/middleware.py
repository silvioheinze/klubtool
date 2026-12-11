import logging

from django.utils import translation
from django.utils.deprecation import MiddlewareMixin

from user.analytics import record_page_view

logger = logging.getLogger(__name__)


class PageViewMiddleware(MiddlewareMixin):
    """Record debounced page views for authenticated GET requests."""

    def process_response(self, request, response):
        try:
            record_page_view(request)
        except Exception:
            logger.exception('Failed to record page view')
        return response


class UserLanguageMiddleware(MiddlewareMixin):
    """
    Middleware to set the language based on the user's language preference.
    This runs after authentication middleware to ensure user is available.
    """
    
    def process_request(self, request):
        if hasattr(request, 'user') and request.user.is_authenticated:
            # Get the user's preferred language
            user_language = getattr(request.user, 'language', None)
            if user_language:
                # Set the language in the session
                request.session['django_language'] = user_language
                # Activate the language for this request
                translation.activate(user_language)
                # Set LANGUAGE_CODE on request for other middleware/templates
                request.LANGUAGE_CODE = user_language
        
        return None
