import unittest,tempfile,json
from mtutuner.core import *
from mtutuner.discovery import *
from mtutuner import backends,safety
class Tests(unittest.TestCase):
    def test_parser(self):
        cases=[(0,'3 packets transmitted, 3 received','PASS'),(1,'Frag needed and DF set (mtu = 1420)','FRAGMENTATION_NEEDED'),(1,'Packet too big: mtu=1400','FRAGMENTATION_NEEDED'),(1,'local error: message too long','LOCAL_MTU_LIMIT'),(1,'3 packets transmitted, 2 received','PACKET_LOSS'),(2,'Operation not permitted','ERROR'),(1,'Destination Host Unreachable','UNREACHABLE'),(124,'','TIMEOUT')]
        for code,text,status in cases:
            with self.subTest(status=status): self.assertEqual(parse_ping(1500,3,Result(code,text)).status,status)
    def scan(self,f,**kw): return discover('192.0.2.1',probe_fn=f,route_fn=lambda *x:{'dev':'test0'},iface_fn=lambda x:{'mtu':1500},**kw)
    def test_exact(self):
        r=self.scan(lambda s,n:Probe(s,n,n if s<=1420 else 0,'PASS' if s<=1420 else 'FRAGMENTATION_NEEDED',{})); self.assertEqual(r['recommended_mtu'],1420); self.assertTrue(r['exact_boundary'])
    def test_ceiling(self): self.assertEqual(self.scan(lambda s,n:Probe(s,n,n,'PASS',{}))['status'],'VERIFIED_AT_CEILING')
    def test_blackhole(self):
        r=self.scan(lambda s,n:Probe(s,n,n if s<=1400 else 0,'PASS' if s<=1400 else 'TIMEOUT',{})); self.assertEqual(r['status'],'BLACK_HOLE_SUSPECTED'); self.assertIsNone(r['recommended_mtu'])
    def test_baseline_fail(self): self.assertIsNone(self.scan(lambda s,n:Probe(s,n,0,'TIMEOUT',{}))['verified_mtu'])
    def test_final_fail(self): self.assertEqual(self.scan(lambda s,n:Probe(s,n,n if n<10 else 0,'PASS' if n<10 else 'TIMEOUT',{}))['status'],'FINAL_VERIFICATION_FAILED')
    def test_local_limit(self): self.assertEqual(self.scan(lambda s,n:Probe(s,n,0 if s==1500 else n,'LOCAL_MTU_LIMIT' if s==1500 else 'PASS',{}))['status'],'LOCAL_LIMIT_OR_CACHED_PMTU')
    def test_user_ceiling(self): self.assertEqual(self.scan(lambda s,n:Probe(s,n,n,'PASS',{}),maximum=1300)['verified_mtu'],1300)
    def test_ipv6(self):
        r=discover('2001:db8::1',probe_fn=lambda s,n:Probe(s,n,n if s<=1400 else 0,'PASS' if s<=1400 else 'FRAGMENTATION_NEEDED',{}),route_fn=lambda *x:{'dev':'x'},iface_fn=lambda x:{'mtu':1500}); self.assertEqual(r['recommended_mtu'],1400)
    def test_calc(self): self.assertEqual(overhead('wireguard4+gre4',1500)['inner_mtu'],1416); self.assertIsNone(overhead('custom',1500,300)['ipv6_mss'])
    def test_calc_invalid(self):
        with self.assertRaises(Error): overhead('custom',1500,1600)
    def test_dns_invalid(self):
        with self.assertRaises(Error): resolve('-n')
    def test_wg_replace(self): self.assertEqual(backends.replace_directive('[Interface]\nMTU = 1500\n[Peer]\nPublicKey = xxx\n','Interface','MTU',1420),'[Interface]\nMTU = 1420\n[Peer]\nPublicKey = xxx\n')
    def test_wg_insert(self): self.assertIn('MTU = 1420\n[Peer]',backends.replace_directive('[Interface]\n[Peer]\n','Interface','MTU',1420))
    def test_duplicate(self):
        with self.assertRaises(Error): backends.replace_directive('[Interface]\nMTU=1\nMTU=2\n','Interface','MTU',3)
    def test_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test'; p.write_text('old'); p.chmod(0o640); s=backends.file_step(p,'new'); safety.apply_step(s); self.assertEqual(p.read_text(),'new'); safety.undo(s); self.assertEqual(p.read_text(),'old'); self.assertEqual(p.stat().st_mode&0o777,0o640)
    def test_new_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test'; s=backends.file_step(p,'new'); safety.apply_step(s); safety.undo(s); self.assertFalse(p.exists())
    def test_external_change(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test'; p.write_text('old'); s=backends.file_step(p,'new'); safety.apply_step(s); p.write_text('external')
            with self.assertRaises(Error): safety.undo(s)
    def test_dry_run_redacts(self):
        with tempfile.TemporaryDirectory() as d:
            s=backends.file_step(Path(d)/'test','secret'); self.assertNotIn('new',safety.transact([s],dry=True)['steps'][0])
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'target'; p.write_text('x'); q=Path(d)/'link'; q.symlink_to(p)
            with self.assertRaises(Error): backends.file_step(q,'y')
if __name__=='__main__': unittest.main()
