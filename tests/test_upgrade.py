"""Regression tests for non-destructive updates and host-side configuration."""
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from neon_school import db, publication, cli

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('oauth_bootstrap', ROOT/'core/scripts/configure-oauth.py')
oauth = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oauth)


class UpgradeTests(unittest.TestCase):
    def test_renamed_product_preserves_deployment_identity(self):
        from neon_school import product
        self.assertEqual(product.TITLE, 'NEON // School')
        self.assertEqual(product.SLUG, 'neon-school')
        self.assertEqual(product.DB_FILENAME, 'neon-operations.sqlite3')
        self.assertEqual(product.COOKIE_PREFIX, 'neon_operations')
        self.assertEqual(product.SCHEMA_VERSION, 5)
        config=(ROOT/'compose.yaml').read_text()
        self.assertIn('name: neon-operations\n',config)
        self.assertIn('neon_operations_data:/data',config)
        self.assertIn('neon_operations_tailscale:/var/lib/tailscale',config)
        self.assertIn('NEON_PRODUCT: neon_school.product',config)

    def test_schema4_upgrade_preserves_records_and_restore(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(db,'DATA',Path(folder)), patch.object(db,'DB',Path(folder)/'db.sqlite3'):
            with closing(sqlite3.connect(db.DB)) as c:
                c.executescript(db.SCHEMA_V4)
                c.execute('PRAGMA user_version=4')
                c.execute("INSERT INTO users(id,email,role,google_sub) VALUES('u','test@example.test','admin','stable-sub')")
                c.execute("INSERT INTO sessions VALUES('token','u','csrf',9999999999,'oauth')")
                c.execute("INSERT INTO students(id,name) VALUES('s','Synthetic Student')")
                c.execute("INSERT INTO audit(at,actor,entity,entity_id,action) VALUES('now','u','students','s','create')")
                c.execute("INSERT INTO imports VALUES('i','now','u','{}')")
                c.execute("INSERT INTO diagnostic_reports VALUES('r','u','admin','session','now','now',1,0,0,0,0,'0.2.5',0,'{}')")
                c.execute("INSERT INTO diagnostic_receipts VALUES('r','u')")
                c.execute("INSERT INTO write_requests VALUES('u','request','fingerprint','{}')")
                c.commit()
                tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
                before={t:c.execute('SELECT * FROM '+t).fetchall() for t in tables}
                old=Path(folder)/'old.sqlite3'
                with closing(sqlite3.connect(old)) as target:c.backup(target)
            db.init(); db.init()
            with db.transaction() as c:
                db.check_snapshot(c)
                self.assertEqual(before,{t:[tuple(r) for r in c.execute('SELECT * FROM '+t)] for t in tables})
                self.assertEqual(c.execute('SELECT display_name FROM user_directory').fetchone()[0],'test@example.test')
            with patch('sys.argv',['cli','restore',str(old)]):cli.main()
            with db.transaction() as c:
                db.check_snapshot(c)
                self.assertEqual(c.execute('SELECT google_sub FROM users').fetchone()[0],'stable-sub')
                self.assertEqual(c.execute('SELECT count(*) FROM sessions').fetchone()[0],0)
                self.assertEqual(c.execute('SELECT count(*) FROM diagnostic_reports').fetchone()[0],1)

    def test_bootstrap_preserves_existing_private_config(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'scripts').mkdir();shutil.copy(ROOT/'core/scripts/bootstrap.sh',root/'scripts');shutil.copy(ROOT/'core/scripts/common.sh',root/'scripts');shutil.copy(ROOT/'product.env',root)
            command=['bash',str(root/'scripts/bootstrap.sh')]
            subprocess.run(command,check=True,cwd=root,env={**os.environ,'NEON_PORT':'8090'})
            path=root/'private/tailscale.env';self.assertIn('TS_HOSTNAME=neon-school',path.read_text());self.assertEqual(path.stat().st_mode&0o777,0o600)
            self.assertIn('localhost:8090',(root/'private/settings.env').read_text())
            path.write_text('TS_HOSTNAME=custom\n');subprocess.run(command,check=True,cwd=root)
            self.assertEqual(path.read_text(),'TS_HOSTNAME=custom\n')

    def test_hardening_rejects_active_features_and_extra_routes(self):
        safe={'WantRunning':True,'RunSSH':False,'RunWebClient':False,'AutoUpdate':{'Apply':False}}
        publication.verify_preferences(safe)
        for key in ('RunSSH','RunWebClient','RouteAll','AdvertiseRoutes','ExitNodeID','ExitNodeIP','CorpDNS'):
            with self.subTest(key=key),self.assertRaises(ValueError):publication.verify_preferences({**safe,key:True})
        with self.assertRaises(ValueError):publication.verify_preferences({**safe,'AutoUpdate':{'Apply':True}})
        origin='https://node.example.ts.net';conf=publication.funnel_config(origin)
        self.assertTrue(publication.verify_config(conf,origin))
        self.assertFalse(publication.verify_config({**conf,'Services':{'unexpected':{}}},origin))

    def test_oauth_credentials_and_atomic_private_file(self):
        origin='https://node.example.ts.net';project='example-project'
        doc={'web':{'project_id':project,'client_id':'example.apps.googleusercontent.com','client_secret':'fictional-secret','redirect_uris':[origin+'/auth/callback']}}
        values=oauth.credentials(doc,project,origin)
        for p,o in [('other-project',origin),(project,'https://other.example.ts.net')]:
            with self.assertRaises(ValueError):oauth.credentials(doc,p,o)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.env';path.write_text('ORG_NAME=Example\n# PUBLIC_URL=\nGOOGLE_CLIENT_SECRET=old\n')
            oauth.write_settings(path,values)
            self.assertIn('ORG_NAME=Example\n',path.read_text());self.assertEqual(path.read_text().count('GOOGLE_CLIENT_SECRET='),1);self.assertEqual(path.stat().st_mode&0o777,0o600)

    def test_wizard_declined_publish_does_not_restart(self):
        public='https://node.example.ts.net'
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'client.json';path.write_text(json.dumps({'web':{'project_id':'example-project','client_id':'example.apps.googleusercontent.com','client_secret':'fictional-secret','redirect_uris':[public+'/auth/callback']}}))
            settings=Path(folder)/'settings.env';settings.write_text('ORG_NAME=Example\n')
            with patch.object(oauth,'SETTINGS',settings),patch.object(oauth,'origin',return_value=public),patch.object(oauth.shutil,'which',return_value=None),patch.object(oauth,'run',return_value='127.0.0.1:8080') as run,patch('builtins.input',side_effect=['example-project',str(path),'y','n']),patch.dict(os.environ,{}):oauth.main()
            self.assertIn('GOOGLE_CLIENT_ID=',settings.read_text());self.assertEqual(run.call_count,1)

    def test_update_preserves_mode_and_stops_on_backup_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);scripts=root/'scripts';scripts.mkdir();private=root/'private';private.mkdir();(private/'settings.env').write_text('ORG_NAME=Example\nLOCAL_URL=http://localhost:8090\n');log=root/'calls'
            for name in ('update.sh','bootstrap.sh','common.sh','validate-compose.py'):shutil.copy(ROOT/'core/scripts'/name,scripts)
            (scripts/'bootstrap.sh').chmod(0o755)
            shutil.copy(ROOT/'product.env',root)
            for name in ('publish','backup'):
                helper=scripts/(name+'.sh');helper.write_text('#!/bin/bash\n' + f'echo {name} "$@" >> "$CALL_LOG"\n' + 'printf \"runtime=%s\\n\" \"${NEON_RUNTIME_OVERRIDE:-new}\" >> \"$CALL_LOG\"\n' + ('[[ "$1" != origin ]] || echo https://node.example.ts.net\n' if name=='publish' else '[[ "${FAIL_BACKUP:-}" != yes ]]\n'));helper.chmod(0o755)
            docker=root/'docker';docker.write_text('''#!/bin/bash
printf '%s\\n' "$*" >> "$CALL_LOG"
case "$*" in
  'compose --profile publication config --format json') python3 -c 'import json,os; env={"LOCAL_URL":"http://localhost:8090","PORT":"8080","PUBLIC_PROXY_PORT":"8081","PUBLIC_URL":"https://node.example.ts.net","GOOGLE_CLIENT_ID":"fake-client","GOOGLE_CLIENT_SECRET":"fake-secret"}; env.pop("GOOGLE_CLIENT_SECRET",None) if os.environ.get("BAD_CONFIG") else None; print(json.dumps({"services":{"app":{"environment":env,"ports":[{"host_ip":"127.0.0.1","published":"8090","target":8080}]},"tailscale":{"volumes":[{"type":"bind","source":os.environ["NEON_ROOT"]+"/private/tailscale-config","target":"/config","read_only":True}]}}}))';;
  'compose ps --status running -q app') echo app-id;;
  'compose port app 8080') echo 127.0.0.1:8090;;
  'compose --profile publication ps --status running -q tailscale') echo sidecar-id;;
  'compose --profile publication exec -T tailscale tailscale serve status --json') echo '{}';;
  'compose exec -T app python -c import importlib.util,'*) echo "${OLD_RUNTIME:-neon_school}";;
  'compose exec -T app python -c '*) cat >/dev/null; echo "${MODE:-public}";;
  'compose up -d --no-deps --force-recreate --wait app') [[ "$NEON_PORT" == 8090 ]];;
  *) true;;
esac
''');docker.chmod(0o755)
            env={**os.environ,'PATH':str(root)+':'+os.environ['PATH'],'CALL_LOG':str(log),'OLD_RUNTIME':'neon_operations'};env.pop('NEON_PORT',None)
            subprocess.run(['bash',str(scripts/'update.sh')],env=env,cwd=root,check=True,capture_output=True)
            calls=log.read_text();self.assertLess(calls.index('compose build app'),calls.index('publish off'));self.assertLess(calls.index('publish off'),calls.index('backup'));self.assertLess(calls.index('backup'),calls.index('compose up -d'));self.assertLess(calls.index('cli check'),calls.index('publish on'));self.assertNotIn('down -v',calls);self.assertIn('runtime=neon_operations',calls);self.assertIn('python -m neon_school.cli check',calls);self.assertIn('https://node.example.ts.net neon_operations',calls);self.assertEqual((private/'settings.env').read_text(),'ORG_NAME=Example\nLOCAL_URL=http://localhost:8090\n')
            log.write_text('');failed=subprocess.run(['bash',str(scripts/'update.sh')],env={**env,'FAIL_BACKUP':'yes'},cwd=root,capture_output=True);self.assertNotEqual(failed.returncode,0);self.assertNotIn('compose up -d',log.read_text());self.assertNotIn('publish on',log.read_text())

            log.write_text('');failed=subprocess.run(['bash',str(scripts/'update.sh')],env={**env,'BAD_CONFIG':'yes'},cwd=root,capture_output=True);self.assertNotEqual(failed.returncode,0);self.assertIn(b'GOOGLE_CLIENT_SECRET missing',failed.stderr);self.assertNotIn('compose build',log.read_text());self.assertNotIn('publish off',log.read_text())
