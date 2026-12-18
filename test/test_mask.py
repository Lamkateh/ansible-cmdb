"""
With --mask, secrets must not end up in the output of any template.
"""
import copy
import doctest
import json
import os
import subprocess
import sys
import tempfile
import unittest

import ansiblecmdb.mask
from ansiblecmdb.mask import MASK, mask_hosts

SECRET = 'S3CRET'


class MaskTestCase(unittest.TestCase):
    def mask_vars(self, hostvars, *extra_names):
        return mask_hosts({'a': {'hostvars': hostvars}}, extra_names)['a']['hostvars']

    def testDocs(self):
        self.assertEqual(doctest.testmod(ansiblecmdb.mask).failed, 0)

    def testSecretNames(self):
        for name in ('password', 'DB_PASSWORD', 'dbPassword', 'mysql_root_passwd', 'ansible_ssh_pass',
                     'ansible_become_pass', 'pass', 'db_pwd', 'client_secret', 'github_token', 'apiKey',
                     'api-key', 'AWS_SECRET_ACCESS_KEY', 'ssl_private_key', 'vault_db', 'key_passphrase'):
            with self.subTest(name=name):
                self.assertEqual(self.mask_vars({name: SECRET}), {name: MASK})

    def testOtherNames(self):
        for name in ('PWD', 'OLDPWD', 'bypass', 'compass_url', 'passenger_version', 'key', 'default_vault',
                     'ansible_ssh_host_key_rsa_public', 'ansible_machine_id', 'keyboard'):
            with self.subTest(name=name):
                self.assertEqual(self.mask_vars({name: 'x'}), {name: 'x'})

    def testValues(self):
        self.assertEqual(self.mask_vars({'password': 1234}), {'password': MASK})
        self.assertEqual(self.mask_vars({'passwords': {'a': 'x'}}), {'passwords': MASK})
        for value in (None, True, False, '', [], {}):
            self.assertEqual(self.mask_vars({'password': value}), {'password': value})

    def testNested(self):
        self.assertEqual(
            self.mask_vars({'env': [{'name': 'DB_PASSWORD', 'value': SECRET}, {'name': 'PORT', 'value': 1}],
                            'db': {'user': 'me', 'password': SECRET}, 1: 'x'}),
            {'env': [{'name': 'DB_PASSWORD', 'value': MASK}, {'name': 'PORT', 'value': 1}],
             'db': {'user': 'me', 'password': MASK}, 1: 'x'})

    def testSecretValues(self):
        self.assertEqual(
            self.mask_vars({'a': 'pg://me:x@db/ redis://:y@db', 'b': 'http://host:80/a@b', 'c': 'ssh://me@host',
                            'd': '-----BEGIN RSA PRIVATE KEY-----\nabc'}),
            {'a': 'pg://me:%s@db/ redis://:%s@db' % (MASK, MASK), 'b': 'http://host:80/a@b',
             'c': 'ssh://me@host', 'd': MASK})

    def testExtraNames(self):
        self.assertEqual(self.mask_vars({'SNMP_community': 'x', 'a.b': 'x', 'acb': 'x'}, 'community', 'a.b'),
                         {'SNMP_community': MASK, 'a.b': MASK, 'acb': 'x'})

    def testHosts(self):
        """Host names aren't masked, and the original is left alone."""
        hosts = {'token-server': {'name': 'token-server', 'groups': {'secrets'}, 'hostvars': {'password': 'x'}}}
        original = copy.deepcopy(hosts)
        masked = mask_hosts(hosts)
        self.assertEqual(hosts, original)
        self.assertEqual(masked['token-server'],
                         {'name': 'token-server', 'groups': {'secrets'}, 'hostvars': {'password': MASK}})


class MaskCliTestCase(unittest.TestCase):
    def setUp(self):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.dir = tmp_dir.name
        for name in ('out', 'host_vars'):
            os.mkdir(os.path.join(self.dir, name))
        self.write('hosts', 'web1 ansible_ssh_pass=%s comment=visible\n' % SECRET)
        self.write('host_vars/web1', 'db:\n  password: %s\n  community: PUBL1C\n' % SECRET)
        self.write('out/web1', json.dumps({
            'ansible_facts': {'ansible_local': {'app': {'api_token': SECRET}}, 'ansible_env': {'DB_PASSWORD': SECRET}},
            'custom_facts': {'url': 'http://me:%s@host/' % SECRET}}))

    def write(self, name, contents):
        with open(os.path.join(self.dir, name), 'w') as f:
            f.write(contents)

    def run_cli(self, *args):
        """Return everything that's generated, both on stdout and in cmdb/"""
        result = subprocess.run(
            [sys.executable, '-m', 'ansiblecmdb.cli', '-q', '-i', 'hosts'] + list(args) + ['out'],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        output = result.stdout.decode()
        for root, _, files in os.walk(os.path.join(self.dir, 'cmdb')):
            for name in files:
                if name.endswith(('.html', '.md')):
                    with open(os.path.join(root, name), encoding='utf-8') as f:
                        output += f.read()
        self.assertIn('web1', output)
        return output

    def testTemplates(self):
        for tpl in ('html_fancy', 'html_fancy_split', 'json', 'markdown', 'markdown_split', 'sql', 'csv', 'txt_table'):
            with self.subTest(template=tpl):
                self.assertNotIn(SECRET, self.run_cli('--mask', '-t', tpl))

    def testOffByDefault(self):
        output = self.run_cli()
        self.assertIn(SECRET, output)
        self.assertNotIn(MASK, output)

    def testMaskNames(self):
        self.assertIn('PUBL1C', self.run_cli('--mask'))
        output = self.run_cli('--mask-names', 'community, ')
        self.assertNotIn('PUBL1C', output)
        self.assertNotIn(SECRET, output)
        self.assertIn('visible', output)


if __name__ == '__main__':
    unittest.main()
