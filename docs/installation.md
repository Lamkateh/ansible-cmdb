## Requirements

Ansible-cmdb requires **Python 3.10 or newer**. Ansible itself is only needed
for the `--use-ansible-api` option.

It should work on any system that can run Python, including BSD, Linux,
Windows, Solaris and MacOS. It's tested on Linux.

## Installation

Install this fork with `pip`, the [Python package
manager](https://pypi.org/project/pip/):

    pip install git+https://github.com/Lamkateh/ansible-cmdb.git

To upgrade it, add `--upgrade`. To also install Ansible, for the
`--use-ansible-api` option, use `ansible-cmdb[ansible]` instead.

Note that `pip install ansible-cmdb`, as well as the distribution packages and
the Homebrew formula, install the original ansible-cmdb project instead of
this fork.

### Without internet access (air-gapped)

[Releases](https://github.com/Lamkateh/ansible-cmdb/releases) newer than 1.33.0
have an `ansible-cmdb-<version>-offline-linux.tar.gz` archive. It contains
ansible-cmdb and its dependencies for Linux (glibc) on x86_64 and aarch64, with
Python 3.10 to 3.14. Copy it to the target machine and install from it:

    tar xzf ansible-cmdb-<version>-offline-linux.tar.gz
    cd ansible-cmdb-<version>-offline-linux
    pip install --no-index --find-links packages ansible-cmdb

It doesn't include Ansible, which is only needed for `--use-ansible-api`.

For other systems, you can collect the packages yourself. On a machine with
internet access, the same operating system and architecture,
and the same Python version as the target, build a wheel from a Git checkout
and download its dependencies:

    pip wheel --wheel-dir wheels .

Copy the `wheels` directory to the target machine and install from it:

    pip install --no-index --find-links wheels ansible-cmdb

The generated HTML pages don't need network access either.

### From a Git checkout

    git clone https://github.com/Lamkateh/ansible-cmdb.git
    cd ansible-cmdb
    pip install .
