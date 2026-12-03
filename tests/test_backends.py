import unittest
from unittest.mock import patch
from mtutuner import backends, safety
from mtutuner.core import Result,Error

class BackendPlanning(unittest.TestCase):
    @patch('mtutuner.backends.iface',return_value={'mtu':1500})
    @patch('mtutuner.backends.detect',return_value={'backend':'unknown','candidates':[]})
    def test_unknown_refuses_persistent(self,*_):
        with self.assertRaises(Error): backends.plan('eth0',1420)
    @patch('mtutuner.backends.iface',return_value={'mtu':1500})
    @patch('mtutuner.backends.detect',return_value={'backend':'netplan','candidates':['netplan']})
    @patch('mtutuner.backends.have',return_value=False)
    def test_missing_netplan(self,*_):
        with self.assertRaisesRegex(Error,'Netplan not installed'): backends.plan('eth0',1420)
    @patch('mtutuner.backends.iface',return_value={'mtu':1500})
    @patch('mtutuner.backends.detect',return_value={'backend':'netplan','candidates':['netplan']})
    @patch('mtutuner.backends.have',return_value=True)
    @patch('mtutuner.backends.run',return_value=Result(0,'dhcp4: true\n'))
    @patch('mtutuner.backends.file_step',side_effect=lambda path,text,**kw:{'type':'file','path':path,'text':text})
    def test_netplan_override(self,*_):
        b,s=backends.plan('eth0',1420); self.assertEqual(b,'netplan'); self.assertIn('mtu: 1420',s[0]['text']); self.assertEqual(s[0]['validate'],['netplan','generate'])
    @patch('mtutuner.backends.iface',return_value={'mtu':1500})
    @patch('mtutuner.backends.detect',return_value={'backend':'netplan','candidates':['netplan']})
    @patch('mtutuner.backends.have',return_value=True)
    @patch('mtutuner.backends.run',return_value=Result(0,'set-name: eth1\n'))
    def test_netplan_wrong_interface(self,*_):
        with self.assertRaisesRegex(Error,'safely associate'): backends.plan('eth0',1420)
    @patch('mtutuner.backends.iface',return_value={'mtu':1500})
    @patch('mtutuner.backends.detect',return_value={'backend':'networkmanager','candidates':['networkmanager'],'uuid':'11111111-2222-3333-4444-555555555555'})
    @patch('mtutuner.backends.run',side_effect=[Result(0,'802-3-ethernet\n'),Result(0,'0\n')])
    def test_nm_plan(self,*_):
        b,s=backends.plan('eth0',1420); self.assertEqual(b,'networkmanager'); self.assertEqual(s[0]['old'],'0'); self.assertEqual(s[0]['new'],'1420')
    @patch('mtutuner.backends.iface',return_value={'mtu':1500})
    @patch('mtutuner.backends.detect',return_value={'backend':'ifupdown','candidates':['ifupdown']})
    @patch('mtutuner.backends.file_step',side_effect=lambda path,text,**kw:{'type':'file','path':path,'text':text})
    def test_ifupdown_hook(self,*_):
        b,s=backends.plan('eth0',1420); self.assertEqual(b,'ifupdown'); self.assertIn('"$IFACE" = eth0',s[0]['text']); self.assertEqual(s[0]['new_mode'],0o755)
    @patch('mtutuner.safety.exact_routes',return_value=[{'dev':'eth0','metrics':[{'mtu':1420,'advmss':1380}]}])
    def test_route_metrics_list(self,*_): self.assertTrue(safety.route_matches({'interface':'eth0','mtu':1420,'mss':1380}))
    @patch('mtutuner.safety.exact_routes',return_value=[{'dev':'eth0','metrics':{'mtu':1420,'advmss':1380}}])
    def test_route_metrics_dict(self,*_): self.assertTrue(safety.route_matches({'interface':'eth0','mtu':1420,'mss':1380}))
    @patch('mtutuner.safety.iface',return_value={'ifindex':1,'mtu':1500,'link_type':'loopback'})
    def test_loopback_refusal(self,*_):
        with self.assertRaises(Error): safety.link_plan('lo',1420)
    @patch('mtutuner.safety.iface',return_value={'ifindex':2,'mtu':1500,'link_type':'ether','min_mtu':68,'max_mtu':1500})
    @patch('mtutuner.safety.ipjson',return_value=[{'addr_info':[{'family':'inet6'}]}])
    def test_ipv6_floor(self,*_):
        with self.assertRaises(Error): safety.link_plan('eth0',1200)
