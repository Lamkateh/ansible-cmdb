FORK INFORMATIONS
=================

This is a modernized fork of the original
[ansible-cmdb](https://github.com/fboender/ansible-cmdb) project by Ferry
Boender. It includes:

* Python 3.12+ compatibility
* Modernized packaging (pyproject.toml, setuptools)
* Works air-gapped: generated pages never load anything from the network
* Security updates (jQuery 3.7.1 and DataTables 1.13.11)
* Removed Python 2 compatibility code
* Cleaned up bundled libraries

Ansible Configuration Management Database
=========================================

![Status: Stable](https://img.shields.io/badge/status-stable-green.svg)
![License: GPLv3](https://img.shields.io/badge/license-GPLv3-blue.svg)

About
-----

Ansible-cmdb takes the output of Ansible's fact gathering and converts it into
a static HTML overview page (and other things) containing system configuration
information.

It supports multiple types of output (html, csv, sql, etc) and extending
information gathered by Ansible with custom data. For each host it also shows
the groups, host variables, custom variables and machine-local facts.


Features
--------

(Not all features are supported by all templates)

* Multiple formats / templates:
    * Fancy HTML (`--template html_fancy`), as seen in the screenshots above.
    * Fancy HTML Split (`--template html_fancy_split`), with each host's details
      in a separate file (for large number of hosts).
    * CSV (`--template csv`), the trustworthy and flexible comma-separated format.
    * JSON (`--template json`), a dump of all facts in JSON format.
    * Markdown (`--template markdown`), useful for copy-pasting into Wiki's and
      such.
    * Markdown Split (`--template markdown_split`), with each host's details
      in a seperate file (for large number of hosts).
    * SQL (`--template sql`), for importing host facts into a (My)SQL database.
    * Plain Text table (`--template txt_table`), for the console gurus.
    * and of course, any custom template you're willing to make.
* Host overview and detailed host information.
* Host and group variables.
* Gathered host facts and manual custom facts.
* Adding and extending facts of existing hosts and manually adding entirely
  new hosts.
* Custom columns
* An optional [configuration file](example/ansible-cmdb.yml) for all settings


Getting started
---------------

Links to the full documentation can be found below, but here's a rough
indication of how Ansible-cmdb works to give you an idea:

1. Install this fork of Ansible-cmdb through pip (`pip install ansible-cmdb`
   installs the original project instead):

        $ pip install git+https://github.com/Lamkateh/ansible-cmdb.git

   See [docs/installation.md](docs/installation.md) for other ways, including
   air-gapped installs.

1. Fetch your host's facts through ansible:

        $ mkdir out
        $ ansible -m setup --tree out/ all

1. Generate the CMDB HTML with Ansible-cmdb:

        $ ansible-cmdb out/ > overview.html

1. Open `overview.html` in your browser.

That's it! Please do read the full documentation on usage, as there are some
caveats to how you can use the generated HTML.

Documentation
-------------

Documentation is available in the repository (`docs/` directory) and can be built locally:

* See [mkdocs.yml](mkdocs.yml) for building HTML documentation locally with mkdocs
* Installation, usage, and development information is available in the `docs/` directory


License
-------

Ansible-cmdb is licensed under the GPLv3:

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program.  If not, see <http://www.gnu.org/licenses/>.

    For the full license, see the LICENSE file.
