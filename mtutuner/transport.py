"""Opt-in cooperating UDP probes; no reliance on public UDP echo services."""
import socket, secrets, struct, errno, time, ipaddress
from .core import Error, resolve
MAGIC=b'MTUTUNER2\x00'

def socket_for(addr):
    family=ipaddress.ip_address(addr).version
    s=socket.socket(socket.AF_INET if family==4 else socket.AF_INET6,socket.SOCK_DGRAM)
    # Linux UAPI constants; Python does not expose all of them on every build.
    s.setsockopt(socket.IPPROTO_IP if family==4 else socket.IPPROTO_IPV6,10 if family==4 else 23,2)
    return s,family

def udp_probe(target,port,mtu,count=3,timeout=1,source=None):
    s,f=socket_for(target); header=28 if f==4 else 48; size=mtu-header
    if not len(MAGIC)+16<=size<=65507: raise Error('UDP payload outside supported range')
    rows=[]; received=0
    with s:
        s.settimeout(timeout)
        if source: s.bind((source,0))
        s.connect((target,port))
        for i in range(count):
            token=MAGIC+secrets.token_bytes(16); payload=token+b'\x00'*(size-len(token)); start=time.monotonic()
            try:
                s.send(payload); response=s.recv(65535)
                if response!=payload: rows.append({'status':'UNEXPECTED_RESPONSE'}); continue
                received+=1; rows.append({'status':'PASS','rtt_ms':round((time.monotonic()-start)*1000,3)})
            except socket.timeout: rows.append({'status':'TIMEOUT'})
            except OSError as e: rows.append({'status':'MESSAGE_TOO_LONG' if e.errno==errno.EMSGSIZE else 'SOCKET_ERROR','errno':e.errno,'detail':str(e)})
            time.sleep(.2)
        try: hint=s.getsockopt(socket.IPPROTO_IP if f==4 else socket.IPPROTO_IPV6,14 if f==4 else 24)
        except OSError: hint=None
    return {'target':target,'port':port,'mtu':mtu,'sent':count,'received':received,'status':'PASS' if received==count else 'INCONCLUSIVE' if received==0 else 'PACKET_LOSS','kernel_pmtu':hint,'probes':rows,'note':'Cooperating echo endpoint; round-trip UDP evidence, not a directional guarantee.'}

def udp_echo(bind,allowed,port,max_mtu=9000,duration=120):
    addr=ipaddress.ip_address(bind); peer=ipaddress.ip_address(allowed)
    if addr.is_unspecified or addr.version!=peer.version: raise Error('Explicit non-wildcard bind and same-family allowed peer required')
    s,f=socket_for(bind); max_payload=max_mtu-(28 if f==4 else 48)
    end=time.monotonic()+duration; tokens=20.; last=time.monotonic()
    with s:
        s.bind((bind,port)); s.settimeout(.5)
        print(f'UDP echo: {bind}:{port}; only {allowed}; maximum {max_mtu} B; {duration}s',flush=True)
        while time.monotonic()<end:
            try: data,source=s.recvfrom(65535)
            except socket.timeout: continue
            if source[0]!=allowed or len(data)>max_payload or len(data)<len(MAGIC)+16 or not data.startswith(MAGIC): continue
            now=time.monotonic(); tokens=min(20.,tokens+(now-last)*10); last=now
            if tokens<1: continue
            tokens-=1
            try: s.sendto(data,source)
            except OSError: pass
    return 0
