"""Host-side Google web-client setup; credentials stay in private/settings.env."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlencode

SETTINGS = Path('private/settings.env')
ORIGIN_PATTERN = r'https://[a-z0-9-]+(?:\.[a-z0-9-]+)+\.ts\.net'


def run(*args, capture=False):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE if capture else None).stdout


def origin():
    value = run('./scripts/publish.sh', 'origin', capture=True).strip()
    if not re.fullmatch(ORIGIN_PATTERN, value):
        raise ValueError('Invalid sidecar origin.')
    return value


def credentials(data, project, public):
    """Validate the downloaded Web application client against the selected deployment."""
    if not isinstance(data, dict) or not isinstance(data.get('web'), dict):
        raise ValueError('Expected Google Web application client JSON.')
    web = data['web']
    redirects = web.get('redirect_uris')
    if web.get('project_id') != project or not isinstance(redirects, list) or public + '/auth/callback' not in redirects:
        raise ValueError('Project or callback URI mismatch.')
    client, secret = web.get('client_id'), web.get('client_secret')
    if not isinstance(client, str) or not re.fullmatch(r'[A-Za-z0-9._-]+\.apps\.googleusercontent\.com', client) or not isinstance(secret, str) or not re.fullmatch(r'[A-Za-z0-9._-]+', secret):
        raise ValueError('Invalid client credentials.')
    return {'PUBLIC_URL':public, 'GOOGLE_CLIENT_ID':client, 'GOOGLE_CLIENT_SECRET':secret}


def write_settings(path, values):
    """Replace only OAuth keys; atomically install a mode-0600 file."""
    lines = path.read_text().splitlines()
    pattern = re.compile(r'^\s*#?\s*(?:export\s+)?('+'|'.join(values)+r')\s*=')
    text = '\n'.join([line for line in lines if not pattern.match(line)] + [f'{k}={v}' for k,v in values.items()])+'\n'
    fd, name = tempfile.mkstemp(prefix='.settings-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text); stream.flush(); os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def main():
    public = origin()
    binding = run('docker','compose','port','app','8080',capture=True).strip()
    match = re.fullmatch(r'127\.0\.0\.1:([0-9]+)',binding)
    if not match: raise ValueError('Unexpected application port binding.')
    os.environ['NEON_PORT'] = match[1]
    print('Public origin:', public)
    if shutil.which('gcloud'):
        if input('Use gcloud to select/create a project? [y/N] ').lower() == 'y':
            run('gcloud','auth','login')
            run('gcloud','projects','list','--format=table(projectId,name)')
            project = input('Project ID: ').strip()
            if input('Create this project? [y/N] ').lower() == 'y':
                run('gcloud','projects','create',project,'--name='+os.environ.get('NEON_TITLE','NEON Core'))
            run('gcloud','projects','describe',project,'--format=value(projectId)')
        else: project = input('Google Cloud project ID: ').strip()
    else: project = input('Google Cloud project ID: ').strip()
    if not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]',project):
        raise ValueError('Invalid project ID.')
    suffix='?'+urlencode({'project':project})
    for page, task in [('branding','App name and support contacts'),('audience','Internal or External; configure test accounts as applicable'),('scopes','openid, email, profile'),('clients','Create Web application; download client JSON')]:
        print(f'{task}: https://console.cloud.google.com/auth/{page}{suffix}')
    print('Authorized redirect URI:',public+'/auth/callback')
    path=Path(input('Downloaded client JSON path: ').strip()).expanduser()
    if path.stat().st_size>65536: raise ValueError('Unexpected credential file size.')
    values=credentials(json.loads(path.read_text()),project,public)
    if origin()!=public: raise ValueError('Sidecar origin changed; restart configuration.')
    if input('Save OAuth settings? [y/N] ').lower()!='y': return
    if not SETTINGS.is_file(): raise ValueError('Run start.sh first.')
    write_settings(SETTINGS,values)
    print('OAuth settings saved. Keep the credential JSON outside Git.')
    if input('Recreate application and publish now? [y/N] ').lower()=='y':
        run('./scripts/start.sh'); run('./scripts/publish.sh','on')
    else: print('Apply later with ./scripts/start.sh and ./scripts/publish.sh on.')


if __name__=='__main__':
    try: main()
    except (OSError, ValueError, TypeError, subprocess.CalledProcessError, EOFError, KeyboardInterrupt) as exc:
        # Avoid printing subprocess arguments or JSON/credential contents.
        raise SystemExit('OAuth setup failed: '+(str(exc) if type(exc) is ValueError else type(exc).__name__)) from None
