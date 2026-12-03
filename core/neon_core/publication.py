"""Host-operator helper for validating a dedicated Tailscale Funnel configuration.

Invoked inside the application container, never exposed as a web API. Only
public node metadata is accepted from the sidecar; credentials are not printed.
"""
import json
import os
import re
import sys
import urllib.request

PROXY_TARGET = 'http://127.0.0.1:8081'


def node_origin(status):
    """Return the authenticated node's exact HTTPS origin or fail closed."""
    if status.get('BackendState') != 'Running':
        raise ValueError('Tailscale node is not authenticated and running.')
    name = (status.get('Self') or {}).get('DNSName', '').rstrip('.')
    if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+\.ts\.net', name):
        raise ValueError('Tailscale node does not yet have a valid ts.net DNS name.')
    return 'https://' + name


def preflight(origin):
    """Check configured origin, an enabled administrator and the live OAuth listener."""
    from . import db, web
    if not web.OAUTH or web.BASE != origin or os.getenv('PUBLIC_PROXY_PORT') != '8081':
        raise ValueError('Configure PUBLIC_URL to the exact node origin and Google OAuth credentials, then recreate the app.')
    with db.transaction() as c:
        if not c.execute("SELECT 1 FROM users WHERE role='admin' AND enabled=1 LIMIT 1").fetchone():
            raise ValueError('Provision an enabled administrator before publication.')
    request = urllib.request.Request(PROXY_TARGET + '/api/session', headers={'Host': web.HOST})
    with urllib.request.urlopen(request, timeout=3) as response:
        session = json.load(response)
    if session.get('oauth') is not True or session.get('local') is not False or session.get('user') is not None:
        raise ValueError('Live listener is not in anonymous OAuth-only mode.')


def funnel_config(origin):
    """Generate exactly one HTTPS handler and public Funnel permission."""
    endpoint = origin.removeprefix('https://') + ':443'
    return {'TCP': {'443': {'HTTPS': True}},
            'Web': {endpoint: {'Handlers': {'/': {'Proxy': PROXY_TARGET}}}},
            'AllowFunnel': {endpoint: True}}


def verify_config(actual, origin):
    """Check that the daemon applied the expected public route, not merely Serve."""
    expected = funnel_config(origin)
    return isinstance(actual, dict) and all(actual.get(key) == value for key, value in expected.items()) and all(not value for key,value in actual.items() if key not in expected)


def verify_preferences(prefs):
    """Reject active optional network functions; the daemon may omit empty fields."""
    if prefs.get('WantRunning') is not True or any(prefs.get(k) for k in ('RunSSH','RunWebClient','RouteAll','AdvertiseRoutes','ExitNodeID','ExitNodeIP','CorpDNS')) or (prefs.get('AutoUpdate') or {}).get('Apply') is not False:
        raise ValueError('Sidecar preferences do not match the publication profile.')


def main():
    action = sys.argv[1]
    if action == 'origin':
        print(node_origin(json.load(sys.stdin)))
    elif action == 'config':
        preflight(sys.argv[2])
        print(json.dumps(funnel_config(sys.argv[2]), indent=2))
    elif action == 'empty':
        actual = json.load(sys.stdin) or {}
        if any(actual.get(key) for key in ('TCP', 'Web', 'AllowFunnel', 'Services', 'Foreground')):
            raise ValueError('Node still has a publication route.')
    elif action == 'prefs':
        verify_preferences(json.load(sys.stdin))
    elif action == 'verify':
        if not verify_config(json.load(sys.stdin), sys.argv[2]):
            raise ValueError('Funnel configuration is not applied.')
    else:
        raise ValueError('Unknown publication action.')


def entrypoint():
    try:
        main()
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
        print('Publication check failed: ' + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__), file=sys.stderr)
        sys.exit(1)

if __name__=="__main__":entrypoint()
