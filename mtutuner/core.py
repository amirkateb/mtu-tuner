import os, re, json, shutil, subprocess, tempfile, time, ipaddress, socket, platform, pathlib, sys
from dataclasses import dataclass
from pathlib import Path

class Error(Exception): pass

@dataclass
class Result:
    code: int
    out: str
    err: str = ''

def run(args, timeout=15, check=True, input=None):
    try:
        p = subprocess.run([str(x) for x in args], text=True, capture_output=True, timeout=timeout,
                           input=input, env={**os.environ, 'LC_ALL':'C', 'LANG':'C'})
        r = Result(p.returncode, p.stdout, p.stderr)
    except (OSError, subprocess.TimeoutExpired) as e:
        r = Result(124 if isinstance(e, subprocess.TimeoutExpired) else 127, '', str(e))
    if check and r.code:
        raise Error(f'{args[0]} failed ({r.code}): {(r.err or r.out).strip()[:800]}')
    return r

def have(cmd): return shutil.which(cmd) is not None

def ipjson(*args):
    try: return json.loads(run(['ip','-j',*args]).out)
    except ValueError as e: raise Error('Invalid iproute2 JSON output') from e

def interfaces(): return ipjson('-d','-s','link','show')

def iface(name):
    if not name or not re.fullmatch(r'[A-Za-z0-9_.:@-]{1,15}',name) or name.startswith('-'):
        raise Error('Unsupported or invalid interface name')
    rows=ipjson('-d','link','show','dev',name)
    if len(rows)!=1: raise Error('Interface not found')
    return rows[0]

def kind(link): return link.get('linkinfo',{}).get('info_kind') or link.get('link_type','unknown')

def resolve(target, family=0):
    if not target or target.startswith('-') or any(c.isspace() for c in target): raise Error('Invalid target')
    try:
        a=ipaddress.ip_address(target)
        if family and family!=a.version: raise Error('Address family mismatch')
        return [str(a)]
    except ValueError: pass
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,253}',target): raise Error('Invalid DNS name')
    try:
        rows=socket.getaddrinfo(target,None,{0:socket.AF_UNSPEC,4:socket.AF_INET,6:socket.AF_INET6}[family],socket.SOCK_DGRAM)
        return list(dict.fromkeys(r[4][0] for r in rows))[:8]
    except OSError as e: raise Error(f'DNS resolution failed: {e}') from e

def route(target, interface=None):
    a=ipaddress.ip_address(target)
    args=[f'-{a.version}','route','get',str(a)]
    if interface: iface(interface); args+=['oif',interface]
    rows=ipjson(*args)
    if not rows or not rows[0].get('dev'): raise Error('No usable route')
    return rows[0]

def gateways():
    out=[]
    for f in (4,6):
        for r in ipjson(f'-{f}','route','show','default'):
            if r.get('gateway') and '%' not in r['gateway'] and not ipaddress.ip_address(r['gateway']).is_link_local: out.append(r['gateway'])
    return list(dict.fromkeys(out))

def ssh_context():
    seen=False; peer=None; pid=os.getpid()
    for _ in range(32):
        try:
            comm=Path(f'/proc/{pid}/comm').read_text().strip()
            if comm.startswith(('sshd','dropbear')): seen=True
            env=Path(f'/proc/{pid}/environ').read_bytes().split(b'\0')
            for x in env:
                if x.startswith(b'SSH_CONNECTION='):
                    parts=x.split(b'=',1)[1].decode(errors='ignore').split()
                    if len(parts)==4:
                        try: peer=str(ipaddress.ip_address(parts[0])); seen=True
                        except ValueError: pass
            parent=re.search(r'^PPid:\s*(\d+)',Path(f'/proc/{pid}/status').read_text(),re.M)
            if not parent or int(parent[1])<=1: break
            pid=int(parent[1])
        except OSError: break
    return seen,peer

def ssh_peer(): return ssh_context()[1]
def ssh_detected(): return ssh_context()[0]
def initial_netns():
    try: return netns()==os.readlink('/proc/1/ns/net')
    except OSError: return False

def now(): return time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())

def atomic(path, data, mode=0o600):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.mtu-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            os.fchmod(f.fileno(),mode); f.write(data if isinstance(data,bytes) else data.encode()); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
        d=os.open(path.parent,os.O_DIRECTORY); os.fsync(d); os.close(d)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def save_json(path, obj): atomic(path,json.dumps(obj,indent=2,ensure_ascii=False)+'\n')

def state_dir():
    return Path('/var/lib/mtu-tuner') if os.geteuid()==0 else Path(os.environ.get('XDG_STATE_HOME',str(Path.home()/'.local/state')))/'mtu-tuner'

def root():
    if os.geteuid()!=0: raise Error('This operation requires root (sudo).')

def boot_id(): return Path('/proc/sys/kernel/random/boot_id').read_text().strip()

def netns(): return os.readlink('/proc/self/ns/net')

def platform_info(): return {'kernel':platform.release(),'system':platform.platform(),'python':platform.python_version(),'ssh_peer':ssh_peer()}

def overhead(protocol,outer,custom=0):
    sizes={'wireguard4':60,'wireguard6':80,'gre4':24,'gre6':44,'ipip':20,'ip6ip6':40,'sit':20,'pppoe':8,'vxlan4':50,'vxlan6':70,'geneve4':50,'geneve6':70,'custom':custom}
    vals=[sizes[p] for p in protocol.split('+')]
    if outer<1 or custom<0 or sum(vals)>=outer: raise Error('Invalid overhead/outer MTU')
    inner=outer-sum(vals)
    return {'outer_mtu':outer,'protocols':protocol.split('+'),'overhead':sum(vals),'inner_mtu':inner,'ipv4_mss':max(0,inner-40),'ipv6_mss':inner-60 if inner>=1280 else None,'ipv4_icmp_payload':max(0,inner-28),'ipv6_icmp_payload':inner-48 if inner>=1280 else None,'note':'Base headers only; padding, options, VLAN, encryption and nested layer semantics may alter result. PPPoE uses Ethernet payload budget.'}
