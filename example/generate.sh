#!/bin/sh
#
# Render the example facts with every template, to check the output by hand.
#

set -x
set -e

SCRIPT_DIR=$(dirname "$(readlink -f "$0")")
cd "$SCRIPT_DIR"

ansible-cmdb -q -i hosts out > gen_html_fancy.html
ansible-cmdb -q -t txt_table -i hosts out > gen_txt_table.txt
ansible-cmdb -q -t csv -i hosts out > gen_csv.csv
ansible-cmdb -q -t json -i hosts out > gen_json.json
ansible-cmdb -q -t markdown -i hosts out > gen_markdown.md
ansible-cmdb -q -t sql -i hosts out > gen_sql.sql
ansible-cmdb -q -t html_fancy_split -i hosts out
ansible-cmdb -q -t markdown_split -i hosts out
ansible-cmdb -q -i hosts -f out_factcache > gen_fact_cache.html
ansible-cmdb -q -i hosts -C cust_cols.conf out > gen_cust_cols.html
