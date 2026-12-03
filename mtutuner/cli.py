import argparse, csv, html, io, json, os, sys, time, socket, signal, urllib.request, ipaddress, uuid, datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import VERSION, backends, safety, transport
from .core import *
from .discovery import discover, ping_probe, PROFILES

COLOR=sys.stdout.isatty() and os.environ.get('TERM')!='dumb' and not os.environ.get('NO_COLOR')
def paint(s,c): return f'\033[{c}m{s}\033[0m' if COLOR else str(s)
def title(s): print(paint('╭─ '+s+' '+'─'*max(2,56-len(s)), '1;36'))
def progress(p):
    col='32' if p.status=='PASS' else '33' if p.status in ('TIMEOUT','PACKET_LOSS') else '31'
    print(f'  {p.mtu:5} B  {p.received:3}/{p.sent:<3}  {p.rtt.get("avg", "—"):>7} ms  {paint(p.status,col)}',file=sys.stderr)
def emit(obj,fmt='text'):
    if fmt=='json': print(json.dumps(obj,indent=2,ensure_ascii=False)); return
    if fmt=='html': print('<!doctype html><meta charset="utf-8"><title>MTU report</title><style>body{font:16px system-ui;max-width:1000px;margin:2rem auto;background:#101b29;color:#d8e6f4}pre{white-space:pre-wrap;background:#17283b;padding:1.5rem;border-radius:12px}</style><h1>Smart MTU Auto Tuner</h1><pre>'+html.escape(json.dumps(obj,indent=2,ensure_ascii=False))+'</pre>'); return
    if fmt=='csv':
        rows=obj if isinstance(obj,list) else obj.get('results',[obj]); keys=list(dict.fromkeys(k for r in rows for k in r)); w=csv.DictWriter(sys.stdout,fieldnames=keys); w.writeheader(); w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()} for r in rows); return
    if isinstance(obj,dict) and 'results' in obj:
        title('Discovery results')
        for r in obj['results']:
            print(f"  {r['target']:<39} {r.get('interface','—'):<10} {r.get('verified_mtu') or '—':>5} B  {r.get('confidence','NONE'):<7} {r['status']}")
        print('  '+obj.get('recommendation','')); return
    if isinstance(obj,list) and obj and 'ifname' in obj[0]:
        title('Network interfaces'); print('  NAME             MTU    STATE        KIND        MAC')
        for r in obj: print(f"  {r['ifname']:<16} {r['mtu']:>5}  {r.get('operstate','?'):<11} {kind(r):<11} {r.get('address','—')}")
        return
    print(json.dumps(obj,indent=2,ensure_ascii=False))

def report(obj,command):
    try:
        d=state_dir(); d.mkdir(parents=True,exist_ok=True,mode=0o700)
        if d.is_symlink() or d.stat().st_uid!=os.geteuid() or d.stat().st_mode&0o022: raise Error('Unsafe report directory')
        save_json(d/'reports'/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.json'),{'command':command,'time':now(),'environment':platform_info(),'data':obj})
    except (OSError,Error) as e: print(f'Warning: report not saved: {e}',file=sys.stderr)

def target_list(a):
    vals=(a.target or [])+([x for x in a.targets.split(',') if x] if a.targets else [])
    if a.gateway: vals+=gateways()
    if not vals: vals=['1.1.1.1','8.8.8.8','9.9.9.9'] if a.family!=6 else ['2606:4700:4700::1111','2001:4860:4860::8888']
    out=[]; errors=[]
    for t in vals:
        try: out+=resolve(t,a.family)
        except Error as e: errors.append({'target':t,'status':'RESOLUTION_ERROR','confidence':'NONE','error':str(e)})
    out=list(dict.fromkeys(out))
    if len(out)>32: raise Error('Maximum 32 addresses per discovery')
    return out,errors

def scans(a):
    targets,errors=target_list(a)
    def one(t):
        try:
            result=discover(t,a.interface,a.mode,a.count,a.timeout,a.interval,a.max_time,a.minimum,a.maximum,a.method,progress if a.format=='text' and not a.quiet else None)
            if a.tracepath and have('tracepath'):
                q=run(['tracepath','-n','-m','20',t],timeout=20,check=False); result['tracepath']={'code':q.code,'output':q.out+q.err,'note':'May use a different flow or route'}
            return result
        except (Error, OSError) as e: return {'target':t,'status':'ERROR','confidence':'NONE','error':str(e)}
    with ThreadPoolExecutor(max_workers=min(a.jobs,max(1,len(targets)))) as pool: rows=list(pool.map(one,targets))+errors
    good=[r for r in rows if r.get('recommended_mtu') is not None]; values=[r['recommended_mtu'] for r in good]
    rec='No reliable recommendation; no network settings changed.'
    if values: rec=f'Verified usable sizes: {min(values)}–{max(values)} B. Prefer destination-scoped changes; do not lower the entire interface solely from these results.'
    return {'results':rows,'recommendation':rec,'verified_range':[min(values),max(values)] if values else None,'all_targets_verified':len(good)==len(rows) and bool(rows)}

def diagnostic(a):
    target=resolve(a.target,a.family)[0]; r=route(target,a.interface); dev=r['dev']; l=iface(dev)
    result={'target':target,'route':r,'interface':l,'backend':backends.detect(dev),'environment':platform_info(),'addresses':ipjson('addr','show','dev',dev),'rules':ipjson(f'-{ipaddress.ip_address(target).version}','rule','show')}
    result['icmp']=ping_probe(target,84 if ':' not in target else 1280,5,1,.2,dev).__dict__
    if have('tracepath'):
        p=run(['tracepath','-n','-m','20',target],timeout=25,check=False); result['tracepath']={'code':p.code,'output':p.out+p.err}
    if a.port:
        start=time.monotonic()
        try:
            with socket.create_connection((target,a.port),timeout=4): result['tcp']={'connected':True,'connect_ms':round((time.monotonic()-start)*1000,2),'note':'TCP handshake only; not a PMTU proof'}
        except OSError as e: result['tcp']={'connected':False,'error':str(e)}
    for cmd in ('ss','nstat'):
        if have(cmd):
            p=run([cmd,'-s'] if cmd=='ss' else [cmd,'-az'],check=False); result[cmd]=p.out
    if have('sysctl'): result['tcp_mtu_probing']=run(['sysctl','-n','net.ipv4.tcp_mtu_probing'],check=False).out.strip()
    return result

def bench(a):
    target=resolve(a.target,a.family)[0]; r=route(target,a.interface); dev=r['dev']; l=iface(dev); size=min(a.mtu or l['mtu'],l['mtu'],65535)
    if size<(68 if ':' not in target else 1280): raise Error('Invalid benchmark MTU')
    p=ping_probe(target,size,a.count,1,.2,dev); result={'target':target,'interface':dev,'interface_mtu':l['mtu'],'icmp':p.__dict__,'link_stats_before':ipjson('-s','link','show','dev',dev),'cpu_load_before':os.getloadavg()}
    if have('nstat'): result['tcp_counters_before']=run(['nstat','-az'],check=False).out
    if a.iperf:
        if not have('iperf3'): raise Error('iperf3 not installed')
        if not a.authorized: raise Error('Confirm authorized iperf3 endpoint with --authorized')
        for reverse in (False,True):
            args=['iperf3','-c',target,'-p',str(a.port),'-t',str(a.seconds),'-J']+(['-R'] if reverse else [])
            if a.interface: args+=['-B',r.get('prefsrc') or r.get('src') or '']
            q=run(args,timeout=a.seconds+15,check=False)
            try: data=json.loads(q.out)
            except ValueError: data={'error':q.err or q.out}
            result['download' if reverse else 'upload']={'exit_code':q.code,'data':data}
    if a.url:
        if not a.authorized or not have('curl'): raise Error('HTTP benchmark requires curl and --authorized')
        if not a.url.startswith(('http://','https://')): raise Error('HTTP(S) URL required')
        args=['curl','--proto','=http,https','--max-time',str(a.seconds+10),'--max-filesize','10485760','--silent','--show-error','--output','/dev/null','--write-out','%{http_code} %{size_download} %{speed_download} %{time_total}']
        if a.interface: args+=['--interface',dev]
        q=run(args+['--',a.url],timeout=a.seconds+15,check=False); result['http']={'code':q.code,'metrics':q.out,'error':q.err,'note':'HTTP application test; may use a different address than the ICMP target'}
    if have('nstat'): result['tcp_counters_after']=run(['nstat','-az'],check=False).out
    result['link_stats_after']=ipjson('-s','link','show','dev',dev); result['cpu_load_after']=os.getloadavg(); return result

def make_apply(a):
    target=resolve(a.target,a.family)[0]; r=route(target,a.interface); name=a.interface or r['dev']; link=iface(name)
    if a.mtu is None:
        res=discover(target,name,a.mode,progress=progress if a.format=='text' else None)
        mtu=res.get('recommended_mtu')
        if mtu is None: raise Error('No reliable discovery result; refusing automatic change')
    else: mtu=a.mtu
    if ipaddress.ip_address(target).version==6 and mtu<1280: raise Error('IPv6 MTU below 1280')
    steps=[safety.link_plan(name,mtu,a.allow_virtual)]
    if a.persistent:
        b,extra=backends.plan(name,mtu,a.backend,a.netplan_id,a.netplan_kind,a.config); steps+=extra
    else: b='temporary'
    # Verify a pre-existing control path before changing anything. SSH echo is only used if it works beforehand.
    peer=ssh_peer(); controls=[]
    if not a.dry_run:
        baseline=ping_probe(target,84 if ':' not in target else 1280,3,1,.2,name)
        if baseline.status!='PASS': raise Error('Target baseline did not pass; no changes made')
        if peer:
            pr=route(peer); peer_size=84 if ':' not in peer else 1280
            if ping_probe(peer,peer_size,2,1,.2,pr['dev']).status=='PASS': controls.append((peer,pr['dev'],peer_size))
            if a.yes and not controls: raise Error('SSH peer cannot be verified; use interactive confirmation')
        elif ssh_detected() and a.yes: raise Error('SSH peer unknown; use interactive confirmation')
    def verify():
        safety.safe_verify(target,name,mtu)
        for p,d,s in controls: safety.safe_verify(p,d,s,2)
        if iface(name)['mtu']!=mtu: raise Error('Interface MTU changed during validation')
    result=safety.transact(steps,a.rollback_timeout,a.yes,verify,a.dry_run); result.update(backend=b,interface=name,old_mtu=link['mtu'],new_mtu=mtu,target=target); return result

def higher_probe(a):
    target=resolve(a.target,a.family)[0]; r=route(target,a.interface); dev=r['dev']; l=iface(dev)
    if a.mtu<=l['mtu']: raise Error('Requested ceiling must exceed current interface MTU')
    step=safety.link_plan(dev,a.mtu,a.allow_virtual); result={}
    def verify():
        result.update(discover(target,dev,a.mode,maximum=a.mtu,max_time=max(5,a.rollback_timeout-12),progress=progress if a.format=='text' else None))
    tx=safety.transact([step],a.rollback_timeout,True,verify,a.dry_run,always_restore=True)
    return {'transaction':tx,'discovery':result,'original_mtu':l['mtu'],'temporary_ceiling':a.mtu,'note':'Never commits the raised interface MTU.'}

def benchmark_compare(a):
    def read(path):
        data=json.loads(Path(path).read_text()); return data.get('data',data)
    before,after=read(a.before),read(a.after)
    if before.get('target')!=after.get('target') or before.get('interface')!=after.get('interface'): raise Error('Benchmark target/interface mismatch')
    def metrics(x):
        p=x.get('icmp',{}); sent=p.get('sent',0); d={'rtt_ms':p.get('rtt',{}).get('avg'),'loss_pct':100*(sent-p.get('received',0))/sent if sent else None}
        for k in ('download','upload'):
            d[k+'_mbps']=x.get(k,{}).get('data',{}).get('end',{}).get('sum_received',{}).get('bits_per_second')
            if d[k+'_mbps'] is not None: d[k+'_mbps']/=1e6
        return d
    b,c=metrics(before),metrics(after)
    return {'target':before.get('target'),'interface':before.get('interface'),'before_mtu':before.get('interface_mtu'),'after_mtu':after.get('interface_mtu'),'before':b,'after':c,'delta':{k:round(c[k]-v,3) if v is not None and c[k] is not None else None for k,v in b.items()},'note':'Single-run observations; repeat under comparable load.'}

def route_apply(a):
    target=resolve(a.target,a.family)[0]; step=safety.make_route(target,a.prefix,a.mtu,a.interface,a.mss)
    if ssh_detected() and a.yes: raise Error('Route changes over SSH require interactive confirmation')
    return safety.transact([step],a.rollback_timeout,a.yes,lambda:safety.safe_verify(target,step['interface'],a.mtu),a.dry_run)

def sysctl_apply(a):
    key='net.ipv4.tcp_mtu_probing'; old=run(['sysctl','-n',key]).out.strip()
    steps=[{'type':'sysctl','key':key,'old':old,'new':str(a.value)}]
    if a.persistent: steps.append(backends.file_step('/etc/sysctl.d/90-mtu-tuner.conf',f'# Managed by mtu-tuner\n{key} = {a.value}\n',managed=True))
    if ssh_detected() and a.yes: raise Error('Global TCP changes over SSH require interactive confirmation')
    return safety.transact(steps,a.rollback_timeout,a.yes,None,a.dry_run)

def mss_apply(a):
    if not have('nft'): raise Error('nftables not installed')
    iface(a.interface)
    if not 536<=a.mss<=65475: raise Error('MSS outside supported range')
    if ssh_detected() and a.yes: raise Error('Firewall changes over SSH require interactive confirmation')
    name='mtutuner_'+uuid.uuid4().hex[:12]; dev=json.dumps(a.interface)
    # Both SYN and SYN-ACK; never increase an already smaller advertised MSS.
    rules=f'table inet {name} {{\n chain forward {{ type filter hook forward priority mangle; policy accept;\n iifname {dev} tcp flags & syn == syn tcp option maxseg size > {a.mss} tcp option maxseg size set {a.mss}\n oifname {dev} tcp flags & syn == syn tcp option maxseg size > {a.mss} tcp option maxseg size set {a.mss}\n }}\n}}\n'
    return safety.transact([{'type':'nft','table':name,'rules':rules}],a.rollback_timeout,a.yes,None,a.dry_run)

def monitor(a):
    target=resolve(a.target,a.family)[0]; last=None; results=[]
    for i in range(a.samples or 10**9):
        r=route(target,a.interface); dev=r['dev']; l=iface(dev); p=ping_probe(target,min(a.mtu or l['mtu'],l['mtu'],65535),3,1,.2,dev)
        event={'time':now(),'target':target,'route':{k:r.get(k) for k in ('dev','gateway','prefsrc','table')},'interface_mtu':l['mtu'],'probe':p.__dict__}
        key=(event['route'],l['mtu'],p.status,p.hint)
        if last is not None and key!=last:
            event['change']=True
            if a.telegram:
                try:
                    token=os.environ.get('MTU_TELEGRAM_BOT_TOKEN',''); chat=os.environ.get('MTU_TELEGRAM_CHAT_ID','')
                    if not re.fullmatch(r'\d+:[A-Za-z0-9_-]+',token) or not re.fullmatch(r'-?\d+',chat): raise Error('Telegram credentials missing/invalid')
                    message=f"MTU monitor change: {target} / {dev} / {l['mtu']} B / {p.status}"
                    req=urllib.request.Request('https://api.telegram.org/bot'+token+'/sendMessage',data=json.dumps({'chat_id':chat,'text':message}).encode(),headers={'Content-Type':'application/json'},method='POST')
                    with urllib.request.urlopen(req,timeout=5) as response: response.read(1024)
                except Exception as e: event['telegram_error']=type(e).__name__
            if a.webhook:
                try:
                    if not a.webhook.startswith('https://'): raise Error('Webhook must use HTTPS')
                    req=urllib.request.Request(a.webhook,data=json.dumps(event).encode(),headers={'Content-Type':'application/json'},method='POST')
                    with urllib.request.urlopen(req,timeout=5) as response: response.read(1024)
                except Exception as e: event['webhook_error']=type(e).__name__
        last=key
        if a.format=='json': print(json.dumps(event),flush=True)
        else: print(f"{event['time']}  {dev:<12} {l['mtu']:>5} B  {p.status:<24} RTT {p.rtt.get('avg','—')} ms",flush=True)
        if a.save: report(event,'monitor')
        if a.samples and i+1>=a.samples: break
        time.sleep(a.interval)
    return 0

def status():
    return {'version':VERSION,'environment':platform_info(),'interfaces':[{'name':l['ifname'],'mtu':l['mtu'],'kind':kind(l),'state':l.get('operstate'),'backend':backends.detect(l['ifname'])} for l in interfaces()],'gateways':gateways(),'optional_tools':{x:have(x) for x in ('netplan','nmcli','networkctl','ifquery','tracepath','iperf3','nft','ss','nstat','systemd-run')}}

def history():
    return {'transactions':[{k:v for k,v in t.items() if k not in ('steps','deadline')} for t in safety.list_tx()],'reports':[str(p) for p in sorted((state_dir()/'reports').glob('*.json'),reverse=True)[:100]]}

def parser():
    p=argparse.ArgumentParser(prog='mtu-tuner',description='Smart MTU Auto Tuner | discovery-first, reversible Linux network tuning'); p.add_argument('--version',action='version',version=VERSION); p.add_argument('--settings',help='Optional JSON defaults for discovery / monitor')
    sub=p.add_subparsers(dest='command')
    def common(name,help,formats=True):
        q=sub.add_parser(name,help=help)
        if formats: q.add_argument('--format',choices=['text','json','csv','html'],default='text'); q.add_argument('--save',action='store_true',help='Save JSON report to state directory')
        return q
    def target(q,multi=False):
        q.add_argument('--target',action='append' if multi else 'store',required=not multi); q.add_argument('--family',type=int,choices=[0,4,6],default=0); q.add_argument('--interface')
    def tx(q):
        q.add_argument('--dry-run',action='store_true'); q.add_argument('--yes',action='store_true',help='Commit after validation without prompt'); q.add_argument('--rollback-timeout',type=int,default=90)
    for n in ('discover','blackhole'):
        q=common(n,'Multi-target path MTU discovery'); target(q,True); q.add_argument('--targets'); q.add_argument('--gateway',action='store_true'); q.add_argument('--mode',choices=PROFILES,default='deep' if n=='blackhole' else 'balanced'); q.add_argument('--count',type=int); q.add_argument('--timeout',type=float,default=1); q.add_argument('--interval',type=float); q.add_argument('--max-time',type=float); q.add_argument('--minimum',type=int); q.add_argument('--maximum',type=int); q.add_argument('--method',choices=['auto','do','probe'],default='auto'); q.add_argument('--jobs',type=int,default=1); q.add_argument('--quiet',action='store_true'); q.add_argument('--tracepath',action='store_true')
    q=common('apply','Safe temporary or persistent interface change'); target(q); tx(q); q.add_argument('--mtu',type=int); q.add_argument('--mode',choices=PROFILES,default='balanced'); group=q.add_mutually_exclusive_group(); group.add_argument('--persistent',action='store_true'); group.add_argument('--temporary',action='store_true'); q.add_argument('--backend',choices=['auto','netplan','networkmanager','networkd','ifupdown','wireguard','openvpn','systemd'],default='auto'); q.add_argument('--netplan-id'); q.add_argument('--netplan-kind',default='ethernets'); q.add_argument('--config'); q.add_argument('--allow-virtual',action='store_true')
    q=common('probe-higher','Temporarily raise link ceiling, discover, and always restore'); target(q); tx(q); q.add_argument('--mtu',type=int,required=True); q.add_argument('--mode',choices=PROFILES,default='balanced'); q.add_argument('--allow-virtual',action='store_true')
    q=common('udp-probe','Probe a cooperating UDP echo endpoint'); target(q); q.add_argument('--port',type=int,default=45454); q.add_argument('--mtu',type=int,required=True); q.add_argument('--count',type=int,default=3); q.add_argument('--timeout',type=float,default=1)
    q=common('udp-echo','Restricted, time-limited UDP echo responder',False); q.add_argument('--bind',required=True); q.add_argument('--allow',required=True); q.add_argument('--port',type=int,default=45454); q.add_argument('--max-mtu',type=int,default=9000); q.add_argument('--duration',type=int,default=120)
    q=common('compare','Compare two saved benchmark JSON reports'); q.add_argument('--before',required=True); q.add_argument('--after',required=True)
    q=common('route','Add scoped temporary route MTU/MSS (never replaces existing routes)'); target(q); tx(q); q.add_argument('--prefix'); q.add_argument('--mtu',type=int,required=True); q.add_argument('--mss',type=int)
    q=common('tcp-probing','Explicit kernel TCP MTU probing configuration'); tx(q); q.add_argument('--value',type=int,choices=[0,1,2],required=True); q.add_argument('--persistent',action='store_true')
    q=common('mss-clamp','Temporary scoped nftables forward MSS ceiling'); tx(q); q.add_argument('--interface',required=True); q.add_argument('--mss',type=int,required=True)
    q=common('calc','Tunnel overhead calculator'); q.add_argument('--outer',type=int,default=1500); q.add_argument('--protocol',default='wireguard4'); q.add_argument('--custom',type=int,default=0)
    q=common('diagnose','Network diagnostics and optional TCP handshake'); target(q); q.add_argument('--port',type=int)
    q=common('benchmark','ICMP and optional authorized iperf3 benchmark'); target(q); q.add_argument('--mtu',type=int); q.add_argument('--count',type=int,default=20); q.add_argument('--iperf',action='store_true'); q.add_argument('--authorized',action='store_true'); q.add_argument('--port',type=int,default=5201); q.add_argument('--seconds',type=int,default=10); q.add_argument('--url')
    q=common('monitor','Read-only periodic probe; JSON output is JSONL'); target(q); q.add_argument('--mtu',type=int); q.add_argument('--samples',type=int,default=0); q.add_argument('--interval',type=float,default=10); q.add_argument('--webhook'); q.add_argument('--telegram',action='store_true')
    for n,h in [('status','System and backend status'),('interfaces','Detailed link and address inventory'),('routes','IPv4/IPv6 routes'),('doctor','Dependency and privilege check'),('history','Transaction and report history'),('backup','Read-only current network snapshot')]: common(n,h)
    for n in ('rollback','restore'):
        q=common(n,'Restore a recorded transaction'); q.add_argument('id')
    q=common('_watchdog','Internal transaction recovery',False); q.add_argument('id')
    return p

def validate(a):
    for key,lo,hi in [('count',1,100),('timeout',.1,10),('interval',.2,3600),('max_time',5,1800),('jobs',1,8),('seconds',1,120),('samples',0,100000),('port',1,65535),('mtu',68,65535),('minimum',68,65535),('maximum',68,65535)]:
        v=getattr(a,key,None)
        if v is not None and not lo<=v<=hi: raise Error(f'{key} must be {lo}–{hi}')
    if a.command=='monitor' and a.interval<2: raise Error('Monitor interval must be >=2 seconds')
    if a.command=='monitor' and a.format not in ('text','json'): raise Error('Monitor supports text and JSONL only')

def menu(p):
    if not sys.stdin.isatty(): p.print_help(); return 2
    choices=[('Quick discovery','discover --mode quick'),('Balanced discovery','discover --mode balanced'),('Deep / black-hole scan','blackhole'),('Multi-target discovery','discover --gateway --mode balanced'),('Automatic safe MTU change','apply'),('Manual temporary MTU','apply --temporary'),('Persistent MTU configuration','apply --persistent'),('Scoped route MTU / MSS','route'),('Network diagnostics','diagnose'),('Tunnel overhead calculator','calc'),('Performance benchmark','benchmark'),('Live monitor','monitor'),('Interfaces','interfaces'),('Routes','routes'),('System / backend status','status'),('TCP MTU probing','tcp-probing'),('MSS clamping','mss-clamp'),('Backup network snapshot','backup'),('History / reports','history'),('Rollback / restore','rollback'),('Dependency doctor','doctor'),('Probe higher MTU (always restore)','probe-higher'),('Cooperating UDP test','udp-probe'),('Compare benchmark reports','compare')]
    import shlex
    while True:
        if COLOR: print('\033[2J\033[H',end='')
        title('SMART MTU AUTO TUNER'); print(paint(f'  v{VERSION}  •  by amirkateb  •  Linux network diagnostics','2;36')); print('  '+('ROOT' if os.geteuid()==0 else 'READ-ONLY USER')+'  |  Netplan optional\n')
        for i,(label,_) in enumerate(choices,1):
            if i in (1,9,16,22): print(paint({1:'  DISCOVERY & OPTIMIZATION',9:'\n  DIAGNOSTICS & MONITORING',16:'\n  ADVANCED & MANAGEMENT',22:'\n  SPECIALIZED TOOLS'}[i],'1;35'))
            print(f'  {paint(f"{i:02}","36")}  {label}')
        print('  00  Exit');
        try: ch=input('\nSelect > ').strip()
        except (EOFError,KeyboardInterrupt): return 0
        if ch in ('0','00'): return 0
        try:
            if not 1<=int(ch)<=len(choices): continue
            n=int(ch); args=shlex.split(choices[n-1][1])
            if n in (1,2,3,5,6,7,8,9,11,12,22,23): args+=['--target',input('Target IP / DNS > ').strip()]
            if n in (6,7,8,22,23): args+=['--mtu',input('MTU > ').strip()]
            if n in (5,6,7,8,16,17):
                dev=input('Interface (blank = auto, if supported) > ').strip() if n!=16 else ''
                if dev: args+=['--interface',dev]
                if n==7:
                    b=input('Backend [auto/netplan/networkmanager/networkd/ifupdown/wireguard/openvpn/systemd] > ').strip()
                    if b: args+=['--backend',b]
            if n==4:
                vals=input('Targets (comma separated, blank = gateways/public DNS) > ').strip()
                if vals: args+=['--targets',vals]
            if n==10: args+=['--outer',input('Outer MTU > ').strip(),'--protocol',input('Protocol (wireguard4/gre4/pppoe/custom/...) > ').strip()]
            if n==16: args+=['--value',input('0 disabled / 1 black-hole / 2 always > ').strip()]
            if n==17: args+=['--mss',input('MSS ceiling > ').strip()]
            if n==24: args+=['--before',input('Before JSON report > ').strip(),'--after',input('After JSON report > ').strip()]
            if n==20: args+=[input('Transaction ID > ').strip()]
            if n==12: args+=['--samples','10']
            if n in (1,2,3,4,9,11,18): args+=['--save']
            extra=input('Extra CLI options (optional) > ').strip()
            if extra: args+=shlex.split(extra)
            main(args)
        except (ValueError, EOFError, KeyboardInterrupt, SystemExit) as e: print(f'Cancelled: {e}')
        try: input('\nPress Enter to return …')
        except (EOFError,KeyboardInterrupt): return 0

def main(argv=None):
    p=parser()
    try:
        a=p.parse_args(argv); c=a.command
        if a.settings and c in ('discover','blackhole','monitor'):
            cfg=json.loads(Path(a.settings).read_text()); section=cfg.get(c,{})
            if not isinstance(section,dict): raise Error('Settings section must be an object')
            allowed={'mode','count','timeout','interval','max_time','minimum','maximum','jobs','method','family'} if c!='monitor' else {'interval','samples','mtu'}
            raw=list(sys.argv[1:] if argv is None else argv)
            for k,v in section.items():
                if k not in allowed: raise Error(f'Unknown settings key: {k}')
                flag='--'+k.replace('_','-')
                if not any(x==flag or x.startswith(flag+'=') for x in raw):
                    if k in ('mode','method') and v not in (PROFILES if k=='mode' else ('auto','do','probe')): raise Error(f'Invalid {k} setting')
                    if k not in ('mode','method') and not isinstance(v,(int,float)): raise Error(f'Invalid numeric setting: {k}')
                    if k in ('count','minimum','maximum','jobs','family','samples','mtu') and not isinstance(v,int): raise Error(f'Integer required for {k}')
                    if k=='family' and v not in (0,4,6): raise Error('Invalid address family')
                    setattr(a,k,v)
        if not c: return menu(p)
        validate(a)
        if c=='_watchdog': return safety.watchdog(a.id)
        if c=='monitor': return monitor(a)
        if c=='udp-echo':
            if not 1<=a.duration<=3600 or not 1280<=a.max_mtu<=65535: raise Error('Invalid echo duration or max MTU')
            return transport.udp_echo(str(ipaddress.ip_address(a.bind)),str(ipaddress.ip_address(a.allow)),a.port,a.max_mtu,a.duration)
        if c in ('discover','blackhole'): data=scans(a)
        elif c=='apply': data=make_apply(a)
        elif c=='probe-higher': data=higher_probe(a)
        elif c=='udp-probe':
            t=resolve(a.target,a.family)[0]; r=route(t,a.interface); data=transport.udp_probe(t,a.port,a.mtu,a.count,a.timeout,r.get('prefsrc') or r.get('src'))
        elif c=='compare': data=benchmark_compare(a)
        elif c=='route': data=route_apply(a)
        elif c=='tcp-probing': data=sysctl_apply(a)
        elif c=='mss-clamp': data=mss_apply(a)
        elif c=='calc': data=overhead(a.protocol,a.outer,a.custom)
        elif c=='diagnose': data=diagnostic(a)
        elif c=='benchmark': data=bench(a)
        elif c=='status': data=status()
        elif c=='interfaces': data=interfaces()
        elif c=='routes': data={str(f):ipjson(f'-{f}','route','show','table','all') for f in (4,6)}
        elif c=='doctor': data={'version':VERSION,'required':{x:have(x) for x in ('ip','ping','python3')},'optional':{x:have(x) for x in ('netplan','nmcli','networkctl','ifquery','tracepath','iperf3','nft','sysctl','systemd-run')},'root':os.geteuid()==0,'ping_test':ping_probe('127.0.0.1',84,1).__dict__ if have('ping') else None,'note':'No manager is required for discovery; iputils ping and iproute2 are required.'}
        elif c=='history': data=history()
        elif c=='backup': data={'time':now(),'interfaces':interfaces(),'addresses':ipjson('addr','show'),'routes':{str(f):ipjson(f'-{f}','route','show','table','all') for f in (4,6)}}; report(data,'backup')
        elif c in ('rollback','restore'):
            t=safety.rollback(a.id); data={k:v for k,v in t.items() if k not in ('steps','deadline')}
        else: raise Error('Unknown command')
        if a.save and c!='backup': report(data,c)
        emit(data,a.format)
        if c in ('discover','blackhole') and not data['all_targets_verified']: return 3
        if c=='udp-probe' and data['status']!='PASS': return 3
        if c in ('rollback','restore') and data['status']!='rolled_back': return 4
        return 0
    except KeyboardInterrupt: print('\nInterrupted; pending changes roll back.',file=sys.stderr); return 130
    except (Error, OSError, ValueError, KeyError, TypeError) as e: print(f'Error: {e}',file=sys.stderr); return 1
