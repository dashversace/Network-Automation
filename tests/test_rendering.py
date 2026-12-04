import unittest

from automation.common import load_intent, render_config


class RenderingTests(unittest.TestCase):
    def test_intent_renders_ios_configuration_with_valid_interface_masks(self):
        configuration = render_config(load_intent())

        self.assertIn("interface Ethernet0/0", configuration)
        self.assertIn("ip address 192.0.2.1 255.255.255.0", configuration)
        self.assertIn("vlan 10", configuration)
        self.assertIn("router ospf 1", configuration)
        self.assertIn("ip access-list extended MGMT-IN", configuration)
        self.assertNotIn("router bgp", configuration)
