import base64
import copy
import gzip
import json
import math
import mimetypes
import os
import re
import shutil
import stat

from markupsafe import Markup, escape


def is_executable(path):
    """
    Determine whether `path` points to an executable file.
    """
    return stat.S_IXUSR & os.stat(path)[stat.ST_MODE]


def deepupdate(target, src, overwrite=True):
    """Deep update target list, dict or set or other iterable with src
    For each k,v in src: if k doesn't exist in target, it is deep copied from
    src to target. Otherwise, if v is a list, target[k] is extended with
    src[k]. If v is a set, target[k] is updated with v, If v is a dict,
    recursively deep-update it. If `overwrite` is False, existing values in
    target will not be overwritten.

    Examples:
    >>> t = {'name': 'Ferry', 'hobbies': ['programming', 'sci-fi']}
    >>> deepupdate(t, {'hobbies': ['gaming']})
    >>> print(t)
    {'name': 'Ferry', 'hobbies': ['programming', 'sci-fi', 'gaming']}
    """
    for k, v in src.items():
        if isinstance(v, list):
            if k not in target:
                target[k] = copy.deepcopy(v)
            elif overwrite is True:
                if isinstance(target[k], list):
                    target[k].extend(v)
                elif isinstance(target[k], set):
                    target[k].update(v)
                else:
                    target[k] = copy.deepcopy(v)
        elif isinstance(v, dict):
            if k not in target:
                target[k] = copy.deepcopy(v)
            elif isinstance(target[k], dict):
                deepupdate(target[k], v, overwrite=overwrite)
            elif overwrite is True:
                target[k] = copy.deepcopy(v)
        elif isinstance(v, set):
            if k not in target:
                target[k] = v.copy()
            elif overwrite is True:
                if isinstance(target[k], list):
                    target[k].extend(v)
                elif isinstance(target[k], set):
                    target[k].update(v)
                else:
                    raise TypeError("Cannot update {} with {}".format(type(target[k]), type(v)))
        else:
            if k not in target or overwrite is True:
                target[k] = copy.copy(v)


def find_path(dirs, path_to_find):
    """
    Go through a bunch of dirs and see if dir+path_to_find exists there.
    Returns the first dir that matches. Otherwise, return None.
    """
    for dir in dirs:
        if os.path.exists(os.path.join(dir, path_to_find)):
            return dir
    return None


def to_bool(s):
    """
    Convert string `s` into a boolean. `s` can be 'true', 'True', 1, 'false',
    'False', 0.

    Examples:

    >>> to_bool("true")
    True
    >>> to_bool("0")
    False
    >>> to_bool(True)
    True
    """
    if isinstance(s, bool):
        return s
    elif s.lower() in ['true', '1']:
        return True
    elif s.lower() in ['false', '0']:
        return False
    else:
        raise ValueError("Can't cast '%s' to bool" % (s))


def static_text(data_dir, path):
    """
    Return the contents of text file `path` from the static assets.
    """
    with open(os.path.join(data_dir, 'static', path), encoding='utf-8') as f:
        return f.read()


def static_data_uri(data_dir, path):
    """
    Return static asset `path` as a `data:` URI, for embedding in a page.
    """
    with open(os.path.join(data_dir, 'static', path), 'rb') as f:
        contents = base64.b64encode(f.read()).decode('ascii')
    return 'data:{};base64,{}'.format(mimetypes.guess_type(path)[0], contents)


def copy_static(data_dir, dest_dir):
    """
    Copy the static assets to `dest_dir`. Only contents are copied, so that a
    read-only installation doesn't result in read-only output.
    """
    src_dir = os.path.join(data_dir, 'static')
    for root, _, files in os.walk(src_dir):
        dest_root = os.path.join(dest_dir, os.path.relpath(root, src_dir))
        os.makedirs(dest_root, exist_ok=True)
        for name in files:
            shutil.copyfile(os.path.join(root, name), os.path.join(dest_root, name))


def to_js(value):
    """
    Return `value` as a Javascript literal that's safe to use in a <script>.

    >>> to_js('</script>')
    '"\\\\u003c/script>"'
    """
    return json.dumps(value).replace('<', '\\u003c')


def html_tree(value, sort=False):
    """
    Return `value` as nested HTML tables, with every key and value escaped.

    The result is the same as the `r_dict` and `r_list` defs in
    html_fancy_defs.html, without their indentation. That indentation is most
    of the output for large inventories, and rendering in Python is a lot
    faster than through Mako defs.

    >>> print(html_tree({'b': [1, '<x>'], 'a': {'c': None}}, sort=True))
    <table><tr><th>a</th><td><table><tr><th>c</th><td>None</td></tr></table></td></tr><tr><th>b</th><td>1 &lt;x&gt;</td></tr></table>
    """
    out = []

    def r_list(items):
        if sort is True:
            try:
                items = sorted(items)
            except TypeError:
                pass
        # Items are separated by whitespace, like the r_list def does
        for i, item in enumerate(items):
            if i:
                out.append(' ')
            r_value(item)

    def r_dict(d):
        keys = sorted(d.keys()) if sort is True else d.keys()
        out.append('<table>')
        for k in keys:
            out.append('<tr><th>')
            out.append(escape(str(k)))
            out.append('</th><td>')
            r_value(d[k])
            out.append('</td></tr>')
        out.append('</table>')

    def r_value(v):
        # Exact type checks, like the r_dict and r_list defs
        if type(v) is list:
            r_list(v)
        elif type(v) is dict:
            r_dict(v)
        else:
            out.append(escape(str(v)))

    if type(value) is list:
        r_list(value)
    else:
        r_dict(value)
    return Markup(''.join(out))


def lazy_payload(html, compress=False):
    """
    Return the HTML fragment `html` as text that can go in a <script> element,
    so the browser stores it without parsing it. The page turns it back into
    HTML with the `cmdbDecode` Javascript function in html_fancy_defs.html.

    The text of a <script> ends at `</script` and changes meaning after `<!--`,
    so a backslash is added after each `<` that starts one of those. Facts are
    escaped, so the fragment has no other `<\\` that could be confused with
    them. With `compress`, the fragment is gzipped and base64 encoded instead.

    >>> lazy_payload('<p><!-- x --></script></p>')
    '<p><\\\\!-- x --><\\\\/script><\\\\/p>'
    """
    if compress:
        data = gzip.compress(str(html).encode('utf-8'), compresslevel=9, mtime=0)
        return base64.b64encode(data).decode('ascii')
    return str(html).replace('</', '<\\/').replace('<!', '<\\!')


def sql_str(value):
    """
    Return `value` as an SQL string that means the same in MySQL and SQLite.

    A backslash is an escape character in MySQL, but not in SQLite. Strings
    containing one are therefore written as hexadecimal, just like strings with
    control characters.

    >>> sql_str("it's")
    "'it''s'"
    """
    data = str(value).encode('utf-8', 'replace')
    text = data.decode('utf-8')
    if re.search(r'[\\\x00-\x1f\x7f]', text):
        return "CAST(X'{}' AS CHAR)".format(data.hex())
    return "'{}'".format(text.replace("'", "''"))


def sql_num(value):
    """
    Return `value` as an SQL number, or NULL if it isn't a number.

    >>> sql_num("4")
    '4'
    >>> sql_num("4); DROP TABLE hosts")
    'NULL'
    """
    for convert in (int, float):
        try:
            number = convert(str(value))
            if math.isfinite(number):
                return str(number)
        except (ValueError, OverflowError):
            continue
    return 'NULL'


_MD_ESCAPES = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', '\n': ' ', '\r': ' '}


def md_escape(value):
    """
    Escape `value` for use as text in Markdown, so it can't add HTML, links,
    formatting or new lines.

    >>> md_escape('x86_64 _x_')
    'x86_64 \\\\_x\\\\_'
    >>> md_escape('[x](javascript:alert(1)) <b>')
    '\\\\[x\\\\](javascript:alert(1)) &lt;b&gt;'
    """
    value = ''.join(
        _MD_ESCAPES.get(c, '\\' + c if c in '\\`*[]|~' else c) for c in str(value)
    )
    # Underscores within words don't start emphasis, so leave those alone
    return re.sub(r'(?<![^\W_])_|_(?![^\W_])', r'\\_', value)
