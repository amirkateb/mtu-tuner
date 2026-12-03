"""Durable journal and independent watchdog; only targeted, reversible edits."""
import base64, fcntl, signal, uuid, contextlib
from .core import *
from . import backends
from .discovery import ping_probe

TERMINAL={'committed','rolled_back'}
@contextlib.contextmanager
def lock():
    d=state_dir(); d.mkdir(mode=0o700,parents=True,exist_ok=True)
    if d.is_symlink() or d.stat().st_uid!=os.geteuid() or d.stat().st_mode&0o022: raise Error('Unsafe state directory')
    fd=os.open(d/'lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:
        fcntl.flock(f,fcntl.LOCK_EX); yield

def txdir(): return state_dir()/'transactions'
def journal(tid):
    if not re.fullmatch(r'[0-9a-f]{32}',tid): raise Error('Invalid transaction ID')
    return txdir()/(tid+'.json')
def load(tid):
    try: return json.loads(journal(tid).read_text())
    except (OSError,ValueError) as e: raise Error(f'Transaction not readable: {tid}') from e

def store(t): save_json(journal(t['id']),t)
def list_tx():
    return [json.loads(p.read_text()) for p in sorted(txdir().glob('*.json'))]

def file_matches(p,encoded):
    return (not p.exists() and not p.is_symlink()) if encoded is None else p.is_file() and not p.is_symlink() and p.read_bytes()==base64.b64decode(encoded)

def apply_step(s):
    typ=s['type']
    if typ=='link':
        l=iface(s['interface'])
        if l['ifindex']!=s['ifindex'] or l['mtu']!=s['old']: raise Error('Interface changed since planning')
        run(['ip','link','set','dev',s['interface'],'mtu',s['new']]);
        if iface(s['interface'])['mtu']!=s['new']: raise Error('MTU readback mismatch')
    elif typ=='file':
        p=Path(s['path'])
        if not file_matches(p,s['old']): raise Error('Configuration changed since planning')
        atomic(p,base64.b64decode(s['new']),s['new_mode'])
        if s.get('validate'): run(s['validate'],timeout=20)
    elif typ=='nm':
        if run(['nmcli','-g',s['prop'],'connection','show',s['uuid']]).out.strip()!=s['old']: raise Error('NetworkManager profile changed')
        run(['nmcli','connection','modify',s['uuid'],s['prop'],s['new']])
        if run(['nmcli','-g',s['prop'],'connection','show',s['uuid']]).out.strip()!=s['new']: raise Error('NetworkManager readback mismatch')
    elif typ=='enable': run(['systemctl','daemon-reload']); run(['systemctl','enable',s['unit']])
    elif typ=='route':
        if exact_routes(s): raise Error('Exact route already exists; refusing overwrite')
        run(s['add'])
        if not route_matches(s): raise Error('Route readback mismatch')
    elif typ=='sysctl':
        if run(['sysctl','-n',s['key']]).out.strip()!=s['old']: raise Error('Sysctl changed since planning')
        run(['sysctl','-w',s['key']+'='+s['new']])
        if run(['sysctl','-n',s['key']]).out.strip()!=s['new']: raise Error('Sysctl readback mismatch')
    elif typ=='nft':
        if nft_exists(s): raise Error('Firewall table collision')
        run(['nft','-c','-f','-'],input=s['rules']); run(['nft','-f','-'],input=s['rules'])
        if not nft_exists(s): raise Error('nft table not found after apply')
    else: raise Error('Unknown step')

def exact_routes(s): return ipjson(f'-{s["family"]}','route','show','table','main','exact',s['prefix'])
def route_matches(s):
    rows=exact_routes(s)
    if len(rows)!=1: return False
    r=rows[0]; metrics=r.get('metrics',{})
    if isinstance(metrics,list): metrics={k:v for m in metrics if isinstance(m,dict) for k,v in m.items()}
    return r.get('dev')==s['interface'] and r.get('gateway')==s.get('gateway') and int(metrics.get('mtu',r.get('mtu',0)))==s['mtu'] and (not s.get('mss') or int(metrics.get('advmss',r.get('advmss',0)))==s['mss'])
def nft_exists(s): return run(['nft','list','table','inet',s['table']],check=False).code==0

def undo(s):
    typ=s['type']
    if typ=='link':
        l=iface(s['interface'])
        if l['ifindex']!=s['ifindex']: raise Error('Interface identity changed')
        if l['mtu']==s['old']: return
        if l['mtu']!=s['new']: raise Error('MTU changed externally; refusing overwrite')
        run(['ip','link','set','dev',s['interface'],'mtu',s['old']]);
        if iface(s['interface'])['mtu']!=s['old']: raise Error('Rollback MTU mismatch')
    elif typ=='file':
        p=Path(s['path'])
        if file_matches(p,s['old']):
            if s.get('validate'): run(s['validate'],timeout=20)
            return
        if not file_matches(p,s['new']): raise Error(f'Configuration changed externally: {p}')
        if s['old'] is None: p.unlink()
        else: atomic(p,base64.b64decode(s['old']),s['old_mode'])
        if s.get('validate'): run(s['validate'],timeout=20)
    elif typ=='nm':
        val=run(['nmcli','-g',s['prop'],'connection','show',s['uuid']]).out.strip()
        if val==s['old']: return
        if val!=s['new']: raise Error('NM property changed externally')
        run(['nmcli','connection','modify',s['uuid'],s['prop'],s['old']]);
        if run(['nmcli','-g',s['prop'],'connection','show',s['uuid']]).out.strip()!=s['old']: raise Error('NM rollback mismatch')
    elif typ=='enable':
        run(['systemctl','disable',s['unit']]); run(['systemctl','daemon-reload'])
    elif typ=='route':
        if not exact_routes(s): return
        if not route_matches(s): raise Error('Route changed externally')
        run(s['delete'])
        if exact_routes(s): raise Error('Route rollback mismatch')
    elif typ=='sysctl':
        val=run(['sysctl','-n',s['key']]).out.strip()
        if val==s['old']: return
        if val!=s['new']: raise Error('Sysctl changed externally')
        run(['sysctl','-w',s['key']+'='+s['old']])
        if run(['sysctl','-n',s['key']]).out.strip()!=s['old']: raise Error('Sysctl rollback mismatch')
    elif typ=='nft':
        if nft_exists(s): run(['nft','delete','table','inet',s['table']])
        if nft_exists(s): raise Error('Firewall rollback mismatch')

def rollback_locked(t,force_committed=False):
    if t['status']=='rolled_back': return t
    if t['status']=='committed' and not force_committed: return t
    if t['netns']!=netns() and not (t['boot']!=boot_id() and t.get('initial_netns') and initial_netns()): raise Error('Transaction belongs to another network namespace')
    errors=[]; sameboot=t['boot']==boot_id()
    for i in reversed(t['started']):
        s=t['steps'][i]
        if not sameboot and s['type'] in ('link','route','sysctl','nft'): continue
        try: undo(s)
        except Exception as e: errors.append(str(e))
    t.update(status='rollback_failed' if errors else 'rolled_back',rollback_errors=errors,finished=now()); store(t)
    return t

def rollback(tid):
    root()
    with lock(): return rollback_locked(load(tid),True)

def watchdog(tid):
    with lock():
        t=load(tid)
        if t['netns']!=netns(): raise Error('Watchdog is not in the transaction network namespace')
        t['watchdog_ready']=True; store(t)
    while True:
        with lock():
            t=load(tid)
            if t['status'] in TERMINAL: return 0
            if time.monotonic()>=t['deadline'] or t['boot']!=boot_id():
                t=rollback_locked(t); return 0 if t['status']=='rolled_back' else 1
        time.sleep(.25)

def start_watchdog(tid):
    script=str(Path(__file__).resolve().parent.parent/'launch.py')
    # Detached subprocess is independent of SSH terminal; prefer systemd if operational.
    args=[sys.executable,'-I',script,'_watchdog',tid]
    if initial_netns() and Path('/run/systemd/system').is_dir() and have('systemd-run'):
        r=run(['systemd-run','--quiet','--unit=mtu-tuner-rollback-'+tid,*args],check=False,timeout=5)
        if r.code==0: return
    # May be killed by login/session cgroup policies; refuse this fallback on detected remote SSH.
    if ssh_detected(): raise Error('SSH safety requires a working systemd-run watchdog (use console otherwise)')
    with open(state_dir()/'watchdog.log','ab') as out:
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=out,start_new_session=True,close_fds=True)

def link_plan(name,mtu,allow_virtual=False):
    l=iface(name); k=kind(l)
    if k=='loopback': raise Error('Loopback changes are not supported')
    if (k in ('veth','bridge','macvlan','ipvlan','vrf','bond') or name.startswith(('docker','veth','cni','virbr','tailscale','flannel','cali','podman')) or l.get('master')) and not allow_virtual:
        raise Error('Managed/virtual/enslaved interface; explicit --allow-virtual required')
    if not 68<=mtu<=65535 or (l.get('min_mtu',0)>0 and mtu<l['min_mtu']) or (l.get('max_mtu',0)>0 and mtu>l['max_mtu']): raise Error('MTU outside supported local bounds')
    addresses=ipjson('-6','addr','show','dev',name)
    if mtu<1280 and any(x.get('addr_info') for x in addresses): raise Error('IPv6 active: MTU must be >=1280')
    return {'type':'link','interface':name,'ifindex':l['ifindex'],'old':l['mtu'],'new':mtu}

def make_route(target,prefix,mtu,interface=None,mss=None):
    a=ipaddress.ip_address(target); net=ipaddress.ip_network(prefix or f'{a}/{a.max_prefixlen}',strict=True)
    if a not in net or a.version!=net.version or net.prefixlen==0: raise Error('Invalid scoped route prefix')
    if not (68 if a.version==4 else 1280)<=mtu<=65535: raise Error('Invalid route MTU')
    r=route(target,interface); dev=r['dev']; l=iface(dev)
    if mtu>l['mtu']: raise Error('Route MTU exceeds interface MTU')
    fib=ipjson(f'-{a.version}','route','get','fibmatch',str(a))
    if len(fib)!=1 or fib[0].get('multipath') or fib[0].get('nhid') or fib[0].get('nexthops') or fib[0].get('encap'): raise Error('Complex FIB route not supported')
    if r.get('table','main') not in ('main',254) or r.get('type','unicast')!='unicast' or r.get('multipath') or r.get('nhid'): raise Error('Complex/policy/local route not supported')
    # Reject nonstandard policy rules and existing matching routes inside requested prefix.
    rules=ipjson(f'-{a.version}','rule','show')
    if any(str(x.get('table')) not in ('local','main','default','255','254','253') or set(x)-{'priority','src','table','protocol','family','dst'} or x.get('src','all')!='all' or x.get('dst','all')!='all' for x in rules): raise Error('Policy routing detected; manual route configuration required')
    for entry in ipjson(f'-{a.version}','route','show','table','main'):
        dest=entry.get('dst','default')
        if dest=='default': continue
        try: other=ipaddress.ip_network(dest,strict=False)
        except ValueError: continue
        if other.subnet_of(net): raise Error('Existing equal/more-specific route in requested prefix')
    base=['ip',f'-{a.version}','route']; tail=[str(net)]
    if r.get('gateway'): tail+=['via',r['gateway']]
    tail+=['dev',dev,'table','main','mtu',str(mtu)]
    if mss is not None:
        if not 1<=mss<=mtu-(40 if a.version==4 else 60): raise Error('MSS exceeds basic packet budget')
        tail+=['advmss',str(mss)]
    s={'type':'route','family':a.version,'prefix':str(net),'interface':dev,'gateway':r.get('gateway'),'mtu':mtu,'mss':mss,'add':base+['add']+tail,'delete':base+['del']+tail}
    if exact_routes(s): raise Error('Exact route already exists')
    return s

def transact(steps,timeout=90,yes=False,verify=None,dry=False,always_restore=False):
    if dry:
        # Do not expose configuration file contents (may contain VPN private keys).
        return {'status':'dry_run','steps':[{k:v for k,v in s.items() if not (s['type']=='file' and k in ('old','new'))} for s in steps]}
    root()
    if not 15<=timeout<=900: raise Error('Rollback timeout must be 15–900 seconds')
    if not yes and not always_restore and not sys.stdin.isatty(): raise Error('Noninteractive changes require --yes')
    tid=uuid.uuid4().hex; t={'id':tid,'created':now(),'boot':boot_id(),'netns':netns(),'initial_netns':initial_netns(),'status':'pending','deadline':time.monotonic()+timeout,'steps':steps,'started':[],'watchdog_ready':False}
    with lock():
        if any(x['status'] not in TERMINAL and (x['netns']==netns() or (x.get('initial_netns') and initial_netns())) for x in list_tx()): raise Error('Unresolved transaction; inspect history and rollback first')
        store(t)
    try:
        start_watchdog(tid)
        for _ in range(50):
            with lock():
                t=load(tid)
                if t['watchdog_ready']: break
            time.sleep(.1)
        else: raise Error('Watchdog failed to arm')
        for i,s in enumerate(steps):
            with lock():
                t=load(tid)
                if t['status']!='pending' or time.monotonic()>=t['deadline']: raise Error('Transaction expired')
                t['started'].append(i); store(t); apply_step(s)
        if verify: verify()
        if always_restore:
            with lock():
                t=rollback_locked(load(tid));
                if t['status']!='rolled_back': raise Error('Temporary probe restore failed; inspect history')
            return {'id':tid,'status':'rolled_back','steps':len(steps)}
        if not yes:
            print(f'Confirm changes before rollback deadline ({timeout}s total). Transaction: {tid}',file=sys.stderr)
            if input('Type YES to commit: ').strip()!='YES': raise Error('User declined')
        with lock():
            t=load(tid)
            if t['status']!='pending' or time.monotonic()>=t['deadline']: raise Error('Transaction expired before commit')
            t.update(status='committed',finished=now()); store(t)
        return {'id':tid,'status':'committed','steps':len(steps),'persistence':'next activation if persistent backend selected'}
    except BaseException:
        with lock(): rollback_locked(load(tid))
        raise

def safe_verify(target,interface,mtu,count=5):
    p=ping_probe(target,mtu,count,1,.2,interface,'do')
    if p.status!='PASS': raise Error(f'Post-change test failed: {p.status} ({p.received}/{count})')
