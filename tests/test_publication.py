"""Offline checks of password bootstrap and the Funnel trust boundary."""
import contextlib
import io
import json
import os
import pathlib
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from neon_operations import cli, db, publication, web


class PasswordTests(unittest.TestCase):
    def test_confirmation_retries_without_echo(self):
        good = 'fictional-password-long'
        with patch('getpass.getpass', side_effect=['short', good, 'other-password-long', good, good]) as prompt, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.confirmed_password(), good)
        self.assertEqual(prompt.call_count, 5)
        self.assertIn('do not match', err.getvalue())
        self.assertNotIn(good, err.getvalue())

    def test_cancellation_does_not_update_account(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(db, 'DATA', pathlib.Path(folder)), patch.object(db, 'DB', pathlib.Path(folder)/'test.sqlite3'):
            db.init()
            with db.transaction(True) as c:
                c.execute('INSERT INTO users(id,email,role,password) VALUES(?,?,?,?)', ('test', 'admin@example.test', 'admin', 'unchanged'))
            with patch('sys.argv', ['cli', 'user', 'admin@example.test', 'admin', '--local']), patch('getpass.getpass', side_effect=['fictional-long-password', EOFError]):
                with self.assertRaises(ValueError):
                    cli.main()
            with db.transaction() as c:
                self.assertEqual(c.execute('SELECT password FROM users').fetchone()[0], 'unchanged')

    def test_unhidden_input_rejected(self):
        import getpass
        import warnings
        def unsafe_prompt(*args):
            warnings.warn('no tty', getpass.GetPassWarning)
            return 'should-not-be-used'
        with patch('getpass.getpass', side_effect=unsafe_prompt):
            with self.assertRaises(ValueError):
                cli.confirmed_password()


class PublicationTests(unittest.TestCase):
    origin = 'https://neon-operations.example.ts.net'

    def test_node_origin_and_funnel_config(self):
        self.assertEqual(publication.node_origin({'BackendState':'Running','Self':{'DNSName':'neon-operations.example.ts.net.'}}), self.origin)
        for status in ({}, {'BackendState':'NeedsLogin'}, {'BackendState':'Running','Self':{'DNSName':'example.com'}}):
            with self.assertRaises(ValueError):
                publication.node_origin(status)
        config = publication.funnel_config(self.origin)
        self.assertEqual(config['Web']['neon-operations.example.ts.net:443']['Handlers']['/']['Proxy'], 'http://127.0.0.1:8081')
        self.assertTrue(publication.verify_config(config, self.origin))
        config['AllowFunnel']['neon-operations.example.ts.net:443'] = False
        self.assertFalse(publication.verify_config(config, self.origin))

    def test_proxy_listener_exists_only_in_oauth_mode(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
        with patch.dict(os.environ, {'PUBLIC_PROXY_PORT':str(port)}), patch.object(web, 'OAUTH', False):
            self.assertIsNone(web.public_proxy_listener())
        with patch.dict(os.environ, {'PUBLIC_PROXY_PORT':str(port)}), patch.object(web, 'OAUTH', True):
            with web.public_proxy_listener() as server:
                self.assertEqual(server.server_address, ('127.0.0.1', port))

    def test_preflight_checks_live_listener_and_enabled_admin(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(db, 'DATA', pathlib.Path(folder)), patch.object(db, 'DB', pathlib.Path(folder)/'test.sqlite3'), patch.dict(os.environ, {'PUBLIC_PROXY_PORT':'8081'}), patch.object(web, 'OAUTH', True), patch.object(web, 'BASE', self.origin), patch.object(web, 'HOST', 'neon-operations.example.ts.net'):
            db.init()
            with self.assertRaises(ValueError):
                publication.preflight(self.origin)
            with db.transaction(True) as c:
                c.execute('INSERT INTO users(id,email,role) VALUES(?,?,?)', ('test','admin@example.test','admin'))
            with self.assertRaises(ValueError):
                publication.preflight('https://wrong.example.ts.net')
            with patch('urllib.request.urlopen', return_value=io.BytesIO(json.dumps({'user':None,'oauth':True,'local':False}).encode())) as get:
                publication.preflight(self.origin)
                self.assertEqual(get.call_args.args[0].full_url, publication.PROXY_TARGET+'/api/session')
            with patch('urllib.request.urlopen', return_value=io.BytesIO(b'{"user":null,"oauth":false,"local":true}')):
                with self.assertRaises(ValueError):
                    publication.preflight(self.origin)
