"""
The configuration file (`--config`): a YAML file that can hold everything that
can be specified on the command line, and the settings of the alerts.

Anything that's wrong with it is an error, so that a typo doesn't go unnoticed.
"""
import os

import yaml

from ansiblecmdb import alert_rules

# These have the same names as the command line options
_FLAGS = ('fact_cache', 'debug', 'quiet', 'use_ansible_api', 'keep_ansible_vars', 'keep_services_var',
          'keep_vault_vars', 'mask')
# Comma-separated on the command line. Maps to the name of the attribute.
_LISTS = {'inventory': 'inventory', 'columns': 'columns', 'exclude_cols': 'exclude_columns', 'mask_names': 'mask_names'}
_TEXTS = ('template', 'limit')
# Parameters of html_fancy
_SWITCHES = ('collapsed', 'host_details', 'skip_empty', 'compact', 'lazy', 'compress', 'skip_pseudo_mounts')
_SUMMARY_KEYS = ('old_days', 'full_percent', 'max_items')
_ALERT_NUMBERS = ('old_days', 'full_percent')
_ALERT_RULES = ('local_facts', 'facts')
_KEYS = (('facts',) + tuple(_LISTS) + _TEXTS + ('cust_cols',) + _FLAGS + _SWITCHES
         + ('summary', 'alerts', 'params'))


class InvalidConfig(ValueError):
    """
    Raised if the configuration file can't be used.
    """


class Config:
    """
    * `options`: values for command line options, by attribute name.
    * `facts`: the directories with facts.
    * `params`: template parameters, as strings like those from `--params`.
    * `rules`: the parsed alert rules.
    """
    def __init__(self):
        self.options = {}
        self.facts = []
        self.params = {}
        self.rules = []


def _bool(key, value):
    # 0 and 1 are what --params uses
    if value not in (True, False):
        raise InvalidConfig("'{}' must be true or false".format(key))
    return bool(value)


def _text(key, value):
    if not isinstance(value, str) or not value:
        raise InvalidConfig("'{}' must be text".format(key))
    return value


def _list(key, value):
    values = [_text(key, v) for v in (value if isinstance(value, list) else [value])]
    if not values:
        raise InvalidConfig("'{}' is empty".format(key))
    return values


def _comma_separated(key, values):
    if any(',' in value for value in values):
        raise InvalidConfig("'{}' can't contain commas. Use a list for more than one value".format(key))
    return ','.join(values)


def _section(key, value, known):
    for name in value:
        if name not in known:
            raise InvalidConfig("unknown key '{}' in '{}'. Known keys: {}".format(name, key, ', '.join(known)))
    return value


def _number(section, name, value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InvalidConfig("'{}' in '{}' must be a whole number above 0".format(name, section))
    return str(value)


def _param(value):
    return str(int(value)) if isinstance(value, bool) else str(value)


def parse(contents, base_dir=''):
    """
    Parse the contents of a configuration file. Relative paths in it are
    relative to `base_dir`.

    >>> config = parse('{facts: out, columns: [name, os], lazy: true}', '/cmdb')
    >>> config.facts, config.options, config.params
    (['/cmdb/out'], {'columns': 'name,os'}, {'lazy': '1'})
    """
    try:
        data = yaml.safe_load(contents)
    except yaml.YAMLError as err:
        raise InvalidConfig(str(err)) from None
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise InvalidConfig("expected a dictionary")
    for key in data:
        if key not in _KEYS:
            raise InvalidConfig("unknown key '{}'. Known keys: {}".format(key, ', '.join(_KEYS)))

    def path(value):
        return os.path.join(base_dir, os.path.expanduser(value))

    config = Config()
    for key, value in data.items():
        if key == 'facts':
            config.facts = [path(v) for v in _list(key, value)]
        elif key in _LISTS:
            values = _list(key, value)
            if key == 'inventory':
                values = [path(v) for v in values]
            config.options[_LISTS[key]] = _comma_separated(key, values)
        elif key in _TEXTS:
            # A template is either a name or a path
            is_path = key == 'template' and (os.sep in _text(key, value) or value.endswith(('.tpl', '.py')))
            config.options[key] = path(value) if is_path else _text(key, value)
        elif key == 'cust_cols':
            # Either the path of a file, or the definitions themselves
            config.options[key] = value if isinstance(value, list) else path(_text(key, value))
        elif key in _FLAGS:
            config.options[key] = _bool(key, value)
        elif key in _SWITCHES:
            config.params[key] = _param(_bool(key, value))
        elif key == 'summary':
            if isinstance(value, dict):
                for name, number in _section(key, value, _SUMMARY_KEYS).items():
                    config.params['summary_' + name] = _number(key, name, number)
                value = True
            config.params[key] = _param(_bool(key, value))
        elif key == 'alerts':
            if isinstance(value, dict):
                for name, setting in _section(key, value, _ALERT_NUMBERS + _ALERT_RULES).items():
                    if name in _ALERT_NUMBERS:
                        config.params['alerts_' + name] = _number(key, name, setting)
                        continue
                    try:
                        config.rules += alert_rules.parse_rules(setting, name)
                    except alert_rules.InvalidRules as err:
                        raise InvalidConfig("'{}' in 'alerts': {}".format(name, err)) from None
                value = True
            config.params[key] = _param(_bool(key, value))

    params = data.get('params', {})
    if not isinstance(params, dict):
        raise InvalidConfig("'params' must be a dictionary")
    for name, value in params.items():
        if not isinstance(name, str) or not isinstance(value, (str, int, float)):
            raise InvalidConfig("'{}' in 'params' must be text, a number, true or false".format(name))
        if name in _KEYS:
            raise InvalidConfig("'{0}' doesn't belong in 'params'. Use '{0}' by itself".format(name))
        config.params[name] = _param(value)
    return config


def load(filename):
    """
    Read a configuration file.
    """
    with open(filename, 'r', encoding='utf-8') as f:
        return parse(f.read(), os.path.dirname(filename))
