"""
A YAML loader for inventories, which can contain tags that only Ansible knows.
"""

import yaml


class TagTolerantLoader(yaml.SafeLoader):
    """
    PyYAML raises an error for unknown tags and has no option to ignore them.
    This loader reads their contents as text. Encrypted values (`!vault`) are
    replaced.

    It's based on SafeLoader, so it can't create arbitrary Python objects.
    """
    def handle_tag(self, node_name, node):
        # Only scalars are supported, such as `!unsafe text`
        if node_name == "vault":
            new_node = yaml.ScalarNode(node_name, 'ENCRYPTED CONTENTS REDACTED')
        else:
            new_node = yaml.ScalarNode(node_name, node.value)

        return self.construct_scalar(new_node)


# An empty prefix after the "!" matches all tags
TagTolerantLoader.add_multi_constructor(
    u'!',
    TagTolerantLoader.handle_tag)


def safe_load(contents):
    return yaml.load(contents, Loader=TagTolerantLoader)
