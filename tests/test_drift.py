import unittest

from drift.detector import diff_states


class DriftTests(unittest.TestCase):
    def test_description_only_change_is_benign_by_default(self):
        intent = {"interfaces": [{"name": "Eth0", "description": "uplink"}]}
        observed = {"interfaces": [{"name": "Eth0", "description": "uplink to lab"}]}

        self.assertEqual(diff_states(intent, observed), [])
        self.assertTrue(
            diff_states(intent, observed, ignore_descriptions=False)[0]["path"].endswith(
                "description"
            )
        )

    def test_configuration_change_reports_structured_path(self):
        intent = {"interfaces": [{"name": "Eth0", "ip_address": "192.0.2.1/24"}]}
        observed = {"interfaces": [{"name": "Eth0", "ip_address": "198.51.100.1/24"}]}

        differences = diff_states(intent, observed)

        self.assertEqual(
            differences,
            [
                {
                    "path": "interfaces[0].ip_address",
                    "expected": "192.0.2.1/24",
                    "actual": "198.51.100.1/24",
                }
            ],
        )
