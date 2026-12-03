"""Conservative persistence: stage next-activation configuration; never restart networking."""
import base64, shlex, hashlib
from .core import *

def file_step(path,text,managed=False):
    p=Path(path)
    if p.is_symlink() or (p.exists() and not p.is_file()): raise Error(f'Refusing nonregular configuration: {p}')
    if managed and p.exists() and b'Managed by mtu-tuner' not in p.read_bytes(): raise Error(f'Refusing to overwrite unmanaged file: {p}')
    if p.exists() and p.stat().st_uid!=0 and os.geteuid()==0: raise Error(f'Refusing non-root-owned configuration: {p}')
    return {'type':'file','path':str(p),'old':base64.b64encode(p.read_bytes()).decode() if p.exists() else None,'old_mode':p.stat().st_mode&0o777 if p.exists() else 0o600,'new':base64.b64encode(text.encode()).decode(),'new_mode':p.stat().st_mode&0o777 if p.exists() else 0o600}

def detect(name):
    result={'interface':name,'backend':'unknown','candidates':[]}
    if have('nmcli'):
        q=run(['nmcli','-g','GENERAL.CON-UUID','device','show',name],check=False)
        uuid=q.out.strip()
        if q.code==0 and re.fullmatch(r'[0-9a-fA-F-]{36}',uuid): result.update(backend='networkmanager',uuid=uuid); result['candidates'].append('networkmanager')
    if have('networkctl'):
        q=run(['networkctl','--no-pager','status',name],check=False)
        m=re.search(r'Network File:\s*(/[^\n]+)',q.out)
        if m:
            p=m[1].strip(); result['network_file']=p; result['candidates'].append('networkd')
            if result['backend']=='unknown': result['backend']='networkd'
    if have('netplan'):
        q=run(['netplan','get'],check=False)
        if q.code==0 and re.search(r'\b(?:ethernets|wifis|bridges|bonds|vlans|tunnels):',q.out):
            result['candidates'].append('netplan')
            if '/netplan-' in result.get('network_file','') or (result['backend']=='networkmanager' and 'netplan-' in run(['nmcli','-g','GENERAL.CONNECTION','device','show',name],check=False).out): result['backend']='netplan'
    if Path('/etc/network/interfaces').is_file():
        q=run(['ifquery',name],check=False) if have('ifquery') else Result(1,'')
        if q.code==0: result['candidates'].append('ifupdown'); result['backend']='ifupdown' if result['backend']=='unknown' else result['backend']
    if re.fullmatch(r'[A-Za-z0-9_.-]+',name) and Path(f'/etc/wireguard/{name}.conf').is_file():
        result['candidates'].append('wireguard'); result['backend']='wireguard' if result['backend']=='unknown' else result['backend']
    return result

def replace_directive(text,section,key,value):
    lines=text.splitlines(); starts=[i for i,l in enumerate(lines) if l.strip().lower()==f'[{section.lower()}]']
    if len(starts)!=1: raise Error(f'Expected exactly one [{section}] section')
    start=starts[0]; end=next((i for i in range(start+1,len(lines)) if re.match(r'^\s*\[.*\]\s*$',lines[i])),len(lines))
    hits=[i for i in range(start+1,end) if re.match(r'^\s*'+re.escape(key)+r'\s*=',lines[i],re.I)]
    if len(hits)>1: raise Error(f'Multiple {key} directives')
    if hits: lines[hits[0]]=f'{key} = {value}'
    else: lines.insert(end,f'{key} = {value}')
    return '\n'.join(lines)+'\n'

def plan(name,mtu,backend='auto',netplan_id=None,netplan_kind='ethernets',config=None):
    d=detect(name); b=d['backend'] if backend=='auto' else backend; link=iface(name)
    if b=='netplan':
        if not have('netplan'): raise Error('Netplan not installed')
        if netplan_kind not in ('ethernets','wifis','bridges','bonds','vlans','tunnels','dummy-devices','virtual-ethernets'): raise Error('Unsupported Netplan device category')
        ident=netplan_id or name
        if not re.fullmatch(r'[A-Za-z0-9_-]+',ident): raise Error('Provide a simple explicit --netplan-id')
        q=run(['netplan','get',f'network.{netplan_kind}.{ident}'],check=False)
        if q.code or not q.out.strip() or q.out.strip() in ('null','{}'): raise Error('Netplan ID not found; supply --netplan-id and --netplan-kind')
        rename=re.search(r'^set-name:\s*[\'\"]?([^\s\'\"]+)',q.out,re.M)
        if (rename and rename[1]!=name) or (not rename and ident!=name): raise Error('Cannot safely associate Netplan ID with interface')
        if re.search(r'^match:',q.out,re.M) and not rename: raise Error('Matched Netplan device without set-name requires manual configuration')
        path=f'/etc/netplan/99-mtu-tuner-{name}.yaml'
        text=f'# Managed by mtu-tuner\nnetwork:\n  version: 2\n  {netplan_kind}:\n    "{ident}":\n      mtu: {mtu}\n'
        step=file_step(path,text,managed=True); step['validate']=['netplan','generate']; return b,[step]
    if b=='networkmanager':
        if not d.get('uuid'): raise Error('No active NetworkManager connection UUID')
        uuid=d['uuid']; typ=run(['nmcli','-g','connection.type','connection','show',uuid]).out.strip()
        prop={'802-3-ethernet':'802-3-ethernet.mtu','802-11-wireless':'802-11-wireless.mtu','wireguard':'wireguard.mtu','vlan':'802-3-ethernet.mtu','bridge':'802-3-ethernet.mtu','bond':'802-3-ethernet.mtu'}.get(typ)
        if not prop: raise Error(f'Unsupported NetworkManager connection type {typ}')
        old=run(['nmcli','-g',prop,'connection','show',uuid]).out.strip()
        if not old.isdigit(): raise Error('Cannot snapshot NetworkManager MTU')
        return b,[{'type':'nm','uuid':uuid,'prop':prop,'old':old,'new':str(mtu)}]
    if b=='networkd':
        p=d.get('network_file','')
        if not p or '/netplan-' in p or not p.endswith('.network'): raise Error('No unambiguous native networkd configuration')
        # A .network can match several devices. Avoid applying to others silently.
        text=Path(p).read_text(); section=re.search(r'^\[Match\]\s*\n(.*?)(?=^\[|\Z)',text,re.M|re.S); match=re.search(r'^Name\s*=\s*(\S+)\s*$',section[1],re.M) if section else None
        if not match or match[1]!=name: raise Error('networkd file not dedicated to this interface; use manual or systemd fallback')
        return b,[file_step(f'/etc/systemd/network/{Path(p).name}.d/90-mtu-tuner.conf',f'# Managed by mtu-tuner\n[Link]\nMTUBytes={mtu}\n',managed=True)]
    if b=='ifupdown':
        if 'ifupdown' not in d['candidates']: raise Error('ifquery cannot confirm this interface')
        p=f'/etc/network/if-up.d/mtu-tuner-{hashlib.sha256(name.encode()).hexdigest()[:12]}'
        s=file_step(p,f'#!/bin/sh\n# Managed by mtu-tuner\n[ "$IFACE" = {shlex.quote(name)} ] || exit 0\nexec ip link set dev {shlex.quote(name)} mtu {mtu}\n',managed=True); s['new_mode']=0o755; return b,[s]
    if b=='wireguard':
        p=Path(config or f'/etc/wireguard/{name}.conf')
        if p.parent!=Path('/etc/wireguard') or p.name!=f'{name}.conf': raise Error('Expected canonical wg-quick configuration')
        text=p.read_text()
        if re.search(r'^\s*SaveConfig\s*=\s*true',text,re.I|re.M): raise Error('WireGuard SaveConfig=true may overwrite settings; disable manually first')
        return b,[file_step(p,replace_directive(text,'Interface','MTU',mtu))]
    if b=='openvpn':
        if not config: raise Error('Specify --config /etc/openvpn/...conf explicitly')
        p=Path(config)
        if not p.is_absolute() or not p.resolve().is_relative_to(Path('/etc/openvpn')) or p.suffix not in ('.conf','.ovpn'): raise Error('Invalid OpenVPN config path')
        text=p.read_text(); dev=re.findall(r'^\s*dev\s+(\S+)',text,re.M)
        if dev!=[name]: raise Error('OpenVPN config must explicitly name this interface')
        if re.search(r'^\s*(config|<connection>|fragment)\b',text,re.M): raise Error('Complex OpenVPN config requires manual edit')
        if len(re.findall(r'^\s*tun-mtu\b',text,re.M))>1: raise Error('Multiple tun-mtu directives')
        text=re.sub(r'^\s*tun-mtu\s+[^\n]+',f'tun-mtu {mtu}',text,flags=re.M) if re.search(r'^\s*tun-mtu\b',text,re.M) else text.rstrip()+f'\ntun-mtu {mtu}\n'
        return b,[file_step(p,text)]
    if b=='systemd':
        if not have('systemctl') or not Path('/run/systemd/system').is_dir(): raise Error('systemd is not running')
        if kind(link) not in ('ether','wireless') or link.get('linkinfo'): raise Error('Systemd fallback restricted to ordinary physical interfaces')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',name): raise Error('Unsupported interface name for unit')
        unit='mtu-tuner-'+name+'.service'; path='/etc/systemd/system/'+unit
        if Path(path).exists(): raise Error('Existing fallback unit; restore previous transaction first')
        ip=shutil.which('ip'); text=f'[Unit]\nDescription=MTU Tuner for {name}\nAfter=network-online.target\nWants=network-online.target\n[Service]\nType=oneshot\nExecStart={ip} link set dev {name} mtu {mtu}\nRemainAfterExit=yes\n[Install]\nWantedBy=multi-user.target\n'
        return b,[file_step(path,text),{'type':'enable','unit':unit}]
    raise Error('No supported persistent backend detected. Temporary mode works without Netplan; choose a verified backend explicitly.')
