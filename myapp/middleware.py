"""CORS for the browser extension API.

Only requests to /api/v1/ coming from a browser extension origin get CORS
headers. Normal web pages can never read the API from another site.
"""
from django.http import HttpResponse

API_PREFIX = '/api/v1/'
EXTENSION_ORIGIN_PREFIXES = ('chrome-extension://', 'moz-extension://')


def is_extension_origin(origin):
    return bool(origin) and origin.startswith(EXTENSION_ORIGIN_PREFIXES)


class ExtensionApiCorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.META.get('HTTP_ORIGIN', '')
        applies = request.path.startswith(API_PREFIX) and is_extension_origin(origin)

        if applies and request.method == 'OPTIONS':
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)

        if applies:
            response['Access-Control-Allow-Origin'] = origin
            response['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
            response['Access-Control-Allow-Headers'] = 'Authorization, Content-Type'
            response['Access-Control-Max-Age'] = '600'
            vary = response.get('Vary')
            response['Vary'] = f'{vary}, Origin' if vary else 'Origin'
        return response
