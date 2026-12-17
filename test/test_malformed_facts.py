"""
A host with malformed facts must not prevent the other hosts from being
rendered.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

EXAMPLE_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'example')
TEMPLATES = ('html_fancy', 'html_fancy_split', 'markdown', 'markdown_split', 'sql', 'csv', 'txt_table', 'json')


def nested(depth):
    return '{"a": ' * depth + '1' + '}' * depth


class MalformedFactsTestCase(unittest.TestCase):
    def setUp(self):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.dir = tmp_dir.name
        self.facts_dir = os.path.join(self.dir, 'facts')
        os.mkdir(self.facts_dir)
        self.inventory = os.path.join(self.dir, 'hosts')
        with open(self.inventory, 'w') as f:
            f.write('[grp]\ngood.local dtap=dev\nbad.local dtap=dev\n')
        with open(os.path.join(EXAMPLE_DIR, 'out', 'debian.dev.local'), encoding='utf-8') as f:
            self.facts = json.load(f)
        self.write('good.local', json.dumps(self.facts))

    def write(self, name, contents):
        if isinstance(contents, str):
            contents = contents.encode('utf-8')
        with open(os.path.join(self.facts_dir, name), 'wb') as f:
            f.write(contents)

    def render(self, template, *args):
        """
        Returns the output (of all files combined) and the warnings.
        """
        result = subprocess.run(
            [sys.executable, '-m', 'ansiblecmdb.cli', '-t', template, '-i', self.inventory]
            + list(args) + [self.facts_dir],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        output = result.stdout
        if template.endswith('_split'):
            cmdb_dir = os.path.join(self.dir, 'cmdb')
            for name in sorted(os.listdir(cmdb_dir)):
                if name.endswith(('.html', '.md')):
                    with open(os.path.join(cmdb_dir, name), 'rb') as f:
                        output += f.read()
        return output.decode('utf-8'), result.stderr.decode()

    def assertRenders(self, contents):
        self.write('bad.local', contents)
        for template in TEMPLATES:
            with self.subTest(template=template):
                output, _ = self.render(template)
                self.assertIn('good.local', output)
                self.assertIn('192.168.56.2', output)

    def testUnusableFiles(self):
        for contents in ('[]', '5', 'null', '"x"', '{"a', b'{"a": "\xff"}', nested(51), nested(100000)):
            with self.subTest(contents=contents[:20]):
                self.write('bad.local', contents)
                output, warnings = self.render('html_fancy')
                self.assertIn('good.local', output)
                self.assertIn('bad.local', warnings)

    def testWrongTypes(self):
        for value in (None, 'x', 5, [], {}, [None, 1, 'x', {'a': 1}], float('nan'), 10 ** 400):
            with self.subTest(value=str(value)[:20]):
                self.assertRenders(json.dumps({
                    'ansible_facts': {name: value for name in self.facts['ansible_facts']},
                    'custom_facts': value, 'hostvars': value, 'groups': value,
                }))
                self.assertRenders(json.dumps({'ansible_facts': value}))

    def testDeepestFacts(self):
        self.assertRenders('{"ansible_facts": {"ansible_local": ' + nested(47) + '}}')

    def testLoneSurrogate(self):
        self.assertRenders('{"ansible_facts": {"ansible_kernel": "\\ud800", "ansible_distribution": "\\udfff"}}')

    def testInterfaceNames(self):
        """
        Interface names can refer to other facts, or look like jsonxs syntax.
        """
        self.facts['ansible_facts']['ansible_interfaces'] = ['os_family', 'all_ipv4_addresses', 'a[b]', 'local']
        self.assertRenders(json.dumps(self.facts))

    def testOnlyInvalidFactsAreIgnored(self):
        self.facts['ansible_facts'].update(ansible_memtotal_mb='lots', ansible_distribution='MyDistro')
        self.write('bad.local', json.dumps(self.facts))
        output, warnings = self.render('csv')
        self.assertIn('"bad.local","MyDistro 6.0.10"', output)
        self.assertIn('bad.local.ansible_facts.ansible_memtotal_mb: expected a number, got str', warnings)
        # The JSON template contains all facts, whatever their type
        output, warnings = self.render('json')
        self.assertEqual(json.loads(output)['bad.local']['ansible_facts']['ansible_memtotal_mb'], 'lots')

    def testExampleFacts(self):
        """
        All templates can render the example facts, without any warnings about
        types. These include Windows hosts, whose interfaces are dictionaries.
        """
        for template in TEMPLATES:
            with self.subTest(template=template):
                result = subprocess.run(
                    [sys.executable, '-m', 'ansiblecmdb.cli', '-t', template, os.path.join(EXAMPLE_DIR, 'out')],
                    cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual(result.returncode, 0, result.stderr.decode())
                self.assertNotIn(b'invalid fact', result.stderr)
        with open(os.path.join(self.dir, 'cmdb', 'win.dev.local.md'), encoding='utf-8') as f:
            self.assertIn('**macaddress**', f.read())


if __name__ == '__main__':
    unittest.main()
