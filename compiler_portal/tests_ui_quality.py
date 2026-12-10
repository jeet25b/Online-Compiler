from hashlib import sha256
from io import BytesIO
from unittest.mock import Mock
from wsgiref.util import setup_testing_defaults
from django.template import Context
from django.test import SimpleTestCase
from oraplay.asset_manifest import asset_url, portal_asset_manifest
from oraplay.static_delivery import with_static_files
from workbench.models import PortalUser
from workbench.portal_views import TEMPLATE_ENGINE

class SharedQualityTests(SimpleTestCase):
    def test_login_renders_english_and_fingerprinted_assets(self):
        response = self.client.get('/accounts/login/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'lang="en-us"')
        self.assertContains(response, 'dir="ltr"')
        self.assertContains(response, asset_url('theme.css'))
        self.assertContains(response, asset_url('compiler-professional.css'))

    def test_dashboard_template_supports_both_tag_libraries(self):
        html = TEMPLATE_ENGINE.get_template('base-dashboard.html').render(Context({'user': PortalUser(username='qa')}))
        self.assertIn('lang="en-us"', html)
        self.assertIn(asset_url('notifications.js'), html)
        self.assertNotIn('{% asset_url', html)

    def test_fingerprint_is_content_based_and_reusable(self):
        digest, path = portal_asset_manifest()['theme.css']
        self.assertEqual(digest, sha256(path.read_bytes()).hexdigest()[:16])
        response = self.client.get(asset_url('theme.css'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), path.read_bytes())
        self.assertIn('immutable', response['Cache-Control'])
        tag = response['ETag']
        response.close()
        response = self.client.get(asset_url('theme.css'), HTTP_IF_NONE_MATCH=tag)
        self.assertEqual(response.status_code, 304)
        self.assertIn('immutable', response['Cache-Control'])

    def test_private_files_and_wrong_hash_are_not_public(self):
        for name in ['../.env', '.env', 'templates/base-dashboard.html']:
            with self.assertRaises(ValueError): asset_url(name)
        self.assertEqual(self.client.get('/portal/assets/fingerprinted/0000000000000000/theme.css').status_code, 404)
        self.assertEqual(self.client.get('/portal/assets/fingerprinted/0000000000000000/.env').status_code, 404)

    def test_wsgi_wrapper_serves_public_assets_before_dynamic_routes(self):
        fallback = Mock(return_value=[b'dynamic'])
        app = with_static_files(fallback)
        env = {}; setup_testing_defaults(env)
        env.update(PATH_INFO=asset_url('theme.css'), REQUEST_METHOD='GET')
        result = {}
        def start(status, headers): result.update(status=status, headers=dict(headers))
        response = app(env, start)
        try: body = b''.join(response)
        finally:
            if hasattr(response, 'close'): response.close()
        self.assertTrue(result['status'].startswith('200'))
        self.assertIn('immutable', result['headers']['Cache-Control'])
        self.assertEqual(body, portal_asset_manifest()['theme.css'][1].read_bytes())
        fallback.assert_not_called()
