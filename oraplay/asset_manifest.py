"""Content fingerprints for explicitly public portal assets, cached per process."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from django.conf import settings

@lru_cache(maxsize=1)
def portal_asset_manifest():
    from workbench.portal_views import PORTAL_ASSETS
    root = Path(settings.BASE_DIR) / 'online-oracle-compiler'
    return {name: (sha256((root / name).read_bytes()).hexdigest()[:16], root / name)
            for name in sorted(PORTAL_ASSETS) if (root / name).is_file()}

def asset_url(name):
    asset = portal_asset_manifest().get(name)
    if asset is None:
        raise ValueError(f'Unknown public portal asset: {name}')
    return f'/portal/assets/fingerprinted/{asset[0]}/{name}'


def fingerprinted_asset(request, digest, asset):
    from django.http import Http404
    from workbench.portal_views import portal_asset
    entry = portal_asset_manifest().get(asset)
    if not entry or entry[0] != digest:
        raise Http404
    response = portal_asset(request, asset)
    response['Cache-Control'] = 'public, max-age=31536000, immutable'
    return response
