"""Middleware helpers for public site request defaults."""

from django.conf import settings


class DefaultLanguageMiddleware:
    """Choose the configured default language before browser language negotiation."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        language_cookie = settings.LANGUAGE_COOKIE_NAME
        if language_cookie not in request.COOKIES:
            request.COOKIES[language_cookie] = settings.LANGUAGE_CODE
        return self.get_response(request)
