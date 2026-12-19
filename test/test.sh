#!/bin/sh

set -e

cd "$(dirname "$0")"
python3 -m pytest test.py test_ansible_api.py test_airgap.py test_escaping.py test_malformed_facts.py test_large_inventories.py test_mask.py test_summary.py test_alerts.py test_config.py
