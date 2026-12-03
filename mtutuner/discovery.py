from __future__ import annotations
import re, time, ipaddress, math, socket
from dataclasses import dataclass, asdict
from .core import *

PROFILES={'quick':(2,5,.2,45),'balanced':(3,10,.2,90),'deep':(5,30,.25,180)}
@dataclass
class Probe:
    mtu:int; sent:int; received:int; status:str; rtt:dict; detail:str=''; hint:int|None=None

def parse_ping(mtu,count,r):
    text=r.out+'\n'+r.err
    m=re.search(r'(\d+) packets transmitted,\s*(\d+)(?: packets)? received',text)
    sent,recv=map(int,m.groups()) if m else (0,0)
    rt=re.search(r'=\s*([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)\s*ms',text)
    rtt=dict(zip(('min','avg','max','mdev'),map(float,rt.groups()))) if rt else {}
    hint=re.search(r'\bmtu\s*[=: ]\s*(\d+)',text,re.I)
    h=int(hint[1]) if hint else None
    if re.search(r'local error.*message too long|sendmsg: Message too long',text,re.I): status='LOCAL_MTU_LIMIT'
    elif re.search(r'frag needed|fragmentation needed|packet too big',text,re.I): status='FRAGMENTATION_NEEDED'
    elif re.search(r'operation not permitted|permission denied|invalid option|invalid argument|usage:|not supported',text,re.I) or r.code==127: status='ERROR'
    elif re.search(r'unreachable|no route to host|network is down',text,re.I): status='UNREACHABLE'
    elif recv==count and sent==count and r.code==0: status='PASS'
    elif recv: status='PACKET_LOSS'
    elif r.code==124 or (sent and not recv): status='TIMEOUT'
    else: status='ERROR'
    return Probe(mtu,sent,recv,status,rtt,text.strip()[-1200:],h)

def ping_probe(target,mtu,count=3,timeout=1,interval=.2,interface=None,method='do',deadline=None):
    f=ipaddress.ip_address(target).version; payload=mtu-(28 if f==4 else 48)
    if payload<0: raise Error('MTU smaller than headers')
    budget=max(3,count*interval+timeout+3)
    if deadline is not None:
        budget=min(budget,deadline-time.monotonic())
        if budget<=0: return Probe(mtu,0,0,'BUDGET_EXHAUSTED',{})
    args=['ping',f'-{f}','-n','-c',str(count),'-W',str(timeout),'-i',str(interval),'-M',method,'-s',str(payload)]
    if interface: args+=['-I',interface]
    return parse_ping(mtu,count,run(args+[target],timeout=budget,check=False))

def discover(target,interface=None,mode='balanced',count=None,timeout=1,interval=None,max_time=None,minimum=None,maximum=None,method='auto',progress=None,probe_fn=None,route_fn=route,iface_fn=iface):
    pc,final,pi,pt=PROFILES[mode]; count=count or pc; interval=interval or pi; max_time=max_time or pt
    r=route_fn(target,interface); dev=r['dev']; link=iface_fn(dev); f=ipaddress.ip_address(target).version
    floor=minimum or (576 if f==4 else 1280); ceiling=min(maximum or link['mtu'],link['mtu'],65535)
    if floor<(68 if f==4 else 1280) or floor>ceiling: raise Error('Invalid search interval or interface MTU below requested minimum')
    end=time.monotonic()+max_time; probes=[]; ambiguous=False; explicit_bound=None; method_used='probe' if method=='auto' else method
    def test(size,n=count):
        nonlocal method_used
        def invoke():
            if probe_fn: return probe_fn(size,n)
            return ping_probe(target,size,n,timeout,interval,dev,method_used,end)
        p=invoke()
        if p.status=='ERROR' and method=='auto' and method_used=='probe' and re.search(r'not permitted|permission denied|invalid|usage:|not supported',p.detail,re.I):
            method_used='do'; p=invoke()
        probes.append(asdict(p))
        if progress: progress(p)
        return p
    def finish(status,best=None,confidence='NONE',upper=None):
        return {'time':now(),'target':target,'family':f,'interface':dev,'interface_mtu':link['mtu'],'route':r,'method':method_used,'status':status,'verified_mtu':best,'exact_boundary':upper is not None and best is not None and upper==best+1,'upper_failure':upper,'confidence':confidence,'recommended_mtu':best if confidence in ('HIGH','MEDIUM') else None,'search_ceiling':ceiling,'ceiling_is_local':ceiling==link['mtu'],'above_ceiling_untested':True,'probes':probes,'note':'Round-trip ICMP evidence, not proof of directional PMTU or all TCP/UDP flows. A local ceiling is not a discovered network limit.'}
    base=test(min(floor,84 if f==4 else 104))
    if base.status!='PASS': return finish('INCONCLUSIVE_BASELINE_'+base.status)
    low=test(floor)
    if low.status!='PASS': return finish('INCONCLUSIVE_MINIMUM_'+low.status)
    best=floor; hi=ceiling; lo=floor+1; failed=None
    while lo<=hi and time.monotonic()<end:
        size=hi if best==floor and failed is None else (lo+hi)//2
        p=test(size)
        if p.status=='PASS': best=size; lo=size+1; continue
        if p.status=='FRAGMENTATION_NEEDED':
            failed=size; explicit_bound=size; hi=size-1; continue
        if p.status in ('TIMEOUT','PACKET_LOSS'):
            control=test(floor); retry=test(size)
            if retry.status=='PASS' and control.status=='PASS':
                ambiguous=True; best=size; lo=size+1; continue
            if control.status!='PASS' or retry.status not in ('TIMEOUT','PACKET_LOSS','FRAGMENTATION_NEEDED'):
                return finish('UNSTABLE_OR_INCONCLUSIVE')
            ambiguous=True; failed=size; hi=size-1; continue
        if p.status=='LOCAL_MTU_LIMIT': return finish('LOCAL_LIMIT_OR_CACHED_PMTU')
        return finish('INCONCLUSIVE_'+p.status)
    if lo<=hi: return finish('BUDGET_EXHAUSTED')
    verify=test(best,final)
    if verify.status!='PASS': return finish('FINAL_VERIFICATION_FAILED')
    if best==ceiling:
        return finish('VERIFIED_AT_CEILING',best,'MEDIUM' if not ambiguous else 'LOW')
    boundary=test(best+1)
    if boundary.status=='FRAGMENTATION_NEEDED' and not ambiguous:
        return finish('VERIFIED_BOUNDARY',best,'HIGH',best+1)
    if boundary.status in ('TIMEOUT','PACKET_LOSS') and test(floor).status=='PASS':
        return finish('BLACK_HOLE_SUSPECTED',best,'LOW',None)
    return finish('INCONCLUSIVE_BOUNDARY',best,'LOW')
