from django.test import SimpleTestCase, RequestFactory, override_settings
from django.middleware.security import SecurityMiddleware
from django.http import HttpResponse
from waitress.adjustments import Adjustments
from compiler_portal.server import server_options

class TransportTests(SimpleTestCase):
    @override_settings(SECURE_SSL_REDIRECT=True,SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO','https'),ALLOWED_HOSTS=['compiler.example'])
    def test_render_transport_does_not_redirect_https_to_itself(self):
        options=server_options({'RENDER':'true'})
        adjustments=Adjustments(**options)
        request=RequestFactory().get('/accounts/login/',HTTP_HOST='compiler.example',**{'wsgi.url_scheme':adjustments.url_scheme})
        response=SecurityMiddleware(lambda request:HttpResponse('ok'))(request)
        self.assertEqual(response.status_code,200)
        self.assertTrue(request.is_secure())
        self.assertIsNone(adjustments.trusted_proxy)
        self.assertTrue(adjustments.clear_untrusted_proxy_headers)
    def test_local_http_still_requires_https_when_enforced(self):
        options=server_options({})
        self.assertEqual(Adjustments(**options).url_scheme,'http')
        self.assertNotIn('trusted_proxy',options)
        with override_settings(SECURE_SSL_REDIRECT=True,ALLOWED_HOSTS=['testserver']):
            request=RequestFactory().get('/accounts/login/')
            self.assertEqual(SecurityMiddleware(lambda request:HttpResponse('ok'))(request).status_code,301)
