"""Generate authored fixtures and explicit reference labels without detector imports."""
import csv
import json
from pathlib import Path
from bootstrap import ROOT

DATA = ROOT / 'study' / 'data'

def rule(protocol='tcp', lo=22, hi=22, cidr='0.0.0.0/0'):
    return {'protocol':protocol, 'from_port':lo, 'to_port':hi, 'cidr_blocks':[cidr]}

def config(spec):
    sg = rule(**spec.get('rule', {}))
    public = spec.get('public', True)
    resources = {
        'aws_vpc': {'v': {'cidr_block':'10.0.0.0/16'}},
        'aws_subnet': {'s': {'vpc_id':'${aws_vpc.v.id}','cidr_block':'10.0.1.0/24',
                            'map_public_ip_on_launch':spec.get('subnet_public', False)}},
        'aws_internet_gateway': {'igw': {'vpc_id':'${aws_vpc.v.id}'}},
        'aws_security_group': {
            'main': {'name':'main-ssh','description':'Study main group','vpc_id':'${aws_vpc.v.id}', 'ingress':[sg]},
            'other': {'name':'other-ssh','description':'Study comparison group','vpc_id':'${aws_vpc.v.id}',
                      'ingress':[rule(cidr=spec.get('other_cidr','192.0.2.10/32'))]}},
        'aws_route_table': {'rt': {'vpc_id':'${aws_vpc.v.id}'}},
        'aws_route_table_association': {'a': {'subnet_id':'${aws_subnet.s.id}', 'route_table_id':'${aws_route_table.rt.id}'}},
        'aws_instance': {'target': {'ami':'ami-0123456789abcdef0', 'instance_type':'t3.micro',
                'subnet_id':'${aws_subnet.s.id}', 'vpc_security_group_ids':spec.get('groups',['${aws_security_group.main.id}'])}}
    }
    if public != 'omit': resources['aws_instance']['target']['associate_public_ip_address'] = public
    if spec.get('route',True):
        resources['aws_route_table']['rt']['route']=[{'cidr_block':'0.0.0.0/0','gateway_id':'${aws_internet_gateway.igw.id}'}]
    if spec.get('decoy_route'):
        resources['aws_route_table']['decoy']={'vpc_id':'${aws_vpc.v.id}','route':[{'cidr_block':'0.0.0.0/0','gateway_id':'${aws_internet_gateway.igw.id}'}]}
    if spec.get('extra_rules'):
        resources['aws_security_group']['main']['ingress'].extend(spec['extra_rules'])
    if spec.get('unresolved_route'):
        resources['aws_route_table']['rt']['route'][0]['gateway_id']='${var.gateway_id}'
    top = {'terraform': {'required_providers':{'aws':{'source':'hashicorp/aws','version':'= 6.18.0'}}},
           'provider':{'aws':{'region':'eu-central-1'}},'resource':resources}
    if 'variable_public' in spec:
        top['variable']={'public_ipv4':{'type':'bool','default':spec['variable_public']}}
        resources['aws_instance']['target']['associate_public_ip_address']='${var.public_ipv4}'
    if 'local_group' in spec:
        top['locals']={'attached_group':spec['local_group']}
        resources['aws_instance']['target']['vpc_security_group_ids']=['${local.attached_group}']
    if spec.get('probe')=='public':
        top['variable']={'public_ipv4':{'type':'bool'}}
        resources['aws_instance']['target']['associate_public_ip_address']='${var.public_ipv4}'
    if spec.get('probe')=='group':
        top['variable']={'group_id':{'type':'string'}}
        resources['aws_instance']['target']['vpc_security_group_ids']=['${var.group_id}']
    if spec.get('probe')=='gateway': top['variable']={'gateway_id':{'type':'string'}}
    if spec.get('probe')=='subnet':
        top['variable']={'subnet_id':{'type':'string'}}
        resources['aws_instance']['target']['subnet_id']='${var.subnet_id}'
    return top

def val(v):
    if isinstance(v,str) and v.startswith('${') and v.endswith('}'): return v[2:-1]
    return json.dumps(v)

def attrs(obj, indent=2):
    out=[]
    for k,v in obj.items():
        pad=' '*indent
        if isinstance(v,list) and v and isinstance(v[0],dict):
            for b in v: out += [pad+k+' {',*attrs(b,indent+2),pad+'}']
        elif k=='required_providers':
            out += [pad+'required_providers {',pad+'  aws = {']
            out += [' '*(indent+4)+kk+' = '+val(vv) for kk,vv in v['aws'].items()]
            out += [pad+'  }',pad+'}']
        elif isinstance(v,list): out.append(pad+k+' = ['+', '.join(val(x) for x in v)+']')
        elif k=='type': out.append(pad+k+' = '+v)
        else: out.append(pad+k+' = '+val(v))
    return out

def hcl(top):
    lines=['# Constructed static-analysis fixture. Never deployed.']
    for kind,blocks in top.items():
        if kind in ('terraform','locals'):
            lines += [kind+' {',*attrs(blocks),'}','']
        elif kind=='resource':
            for typ,names in blocks.items():
                for name,body in names.items(): lines += [f'resource "{typ}" "{name}" {{',*attrs(body),'}','']
        else:
            for name,body in blocks.items(): lines += [f'{kind} "{name}" {{',*attrs(body),'}','']
    return '\n'.join(lines)

def main():
    DATA.mkdir(parents=True,exist_ok=True)
    # Each pair lists labels explicitly as (main SG P1, other SG P1, instance P2).
    pairs=[
      ('D01','development','Restrict SSH CIDR',{},(1,0,1),{'rule':{'cidr':'192.0.2.10/32'}},(0,0,0)),
      ('D02','development','Disable public IPv4',{},(1,0,1),{'public':False},(1,0,0)),
      ('D03','development','Remove default internet route',{},(1,0,1),{'route':False},(1,0,0)),
      ('D04','development','Attach restricted group',{},(1,0,1),{'groups':['${aws_security_group.other.id}']},(1,0,0)),
      ('E01','evaluation','Port range includes SSH',{'rule':{'lo':20,'hi':24}},(1,0,1),{'rule':{'lo':80,'hi':80}},(0,0,0)),
      ('E02','evaluation','All protocols versus UDP only',{'rule':{'protocol':'-1','lo':0,'hi':0}},(1,0,1),{'rule':{'protocol':'udp'}},(0,0,0)),
      ('E03','evaluation','Numeric TCP protocol and restricted CIDR',{'rule':{'protocol':'6'}},(1,0,1),{'rule':{'protocol':'6','cidr':'198.51.100.0/24'}},(0,0,0)),
      ('E04','evaluation','Public assignment overrides public subnet',{'subnet_public':True},(1,0,1),{'subnet_public':True,'public':False},(1,0,0)),
      ('E05','evaluation','Unassociated decoy public route table',{'decoy_route':True},(1,0,1),{'route':False,'decoy_route':True},(1,0,0)),
      ('E06','evaluation','An unrelated open group remains',{'other_cidr':'0.0.0.0/0'},(1,1,1),{'other_cidr':'0.0.0.0/0','rule':{'cidr':'192.0.2.10/32'}},(0,1,0)),
      ('E07','evaluation','Multiple attached groups use union semantics',{'groups':['${aws_security_group.other.id}','${aws_security_group.main.id}']},(1,0,1),{'groups':['${aws_security_group.other.id}']},(1,0,0)),
      ('E08','evaluation','Subnet public-address default',{'public':'omit','subnet_public':True},(1,0,1),{'public':'omit','subnet_public':False},(1,0,0)),
      ('E09','evaluation','Open SSH in second ingress rule',{'rule':{'lo':443,'hi':443},'extra_rules':[rule()]},(1,0,1),{'rule':{'lo':443,'hi':443},'extra_rules':[rule(cidr='192.0.2.10/32')]},(0,0,0)),
      ('E10','evaluation','Open SG with restricted attachment and private subnet',{'rule':{'lo':0,'hi':65535}},(1,0,1),{'rule':{'lo':0,'hi':65535},'groups':['${aws_security_group.other.id}'],'route':False},(1,0,0)),
      ('E11','evaluation','Known variable defaults exceed resolver',{'variable_public':True},(1,0,1),{'variable_public':False},(1,0,0)),
      ('E12','evaluation','Known local references exceed resolver',{'local_group':'${aws_security_group.main.id}'},(1,0,1),{'local_group':'${aws_security_group.other.id}'},(1,0,0)),
    ]
    scenarios=[]; labels=[]
    def add(cid,family,split,description,spec,truth):
        folder=DATA/split/cid; folder.mkdir(parents=True,exist_ok=True)
        (folder/'main.tf').write_text(hcl(config(spec)),encoding='utf-8')
        scenarios.append({'scenario':cid,'family':family,'split':split,'description':description,
                          'specification':json.dumps(spec,sort_keys=True),'path':str((folder/'main.tf').relative_to(ROOT)).replace('\\','/')})
        for resource,policy,label in zip(['aws_security_group.main','aws_security_group.other','aws_instance.target'],['P1','P1','P2'],truth):
            labels.append({'scenario':cid,'family':family,'split':split,'resource':resource,'policy':policy,
                           'label':'unknown' if label is None else label,'rationale':description+'; explicit authored label; see scenario specification and policy definition.'})
    for fam,split,desc,pos,tp,neg,tn in pairs:
        add(fam+'_a',fam,split,desc+' (exposure variant)',pos,tp)
        add(fam+'_b',fam,split,desc+' (correction variant)',neg,tn)
    for i,(desc,spec) in enumerate([
        ('Unknown public-address input',{'probe':'public'}),
        ('Unknown attached group',{'probe':'group'}),
        ('Unknown gateway input',{'probe':'gateway','unresolved_route':True}),
        ('Unknown subnet input',{'probe':'subnet'})],1):
        add(f'U{i:02}',f'U{i:02}','probe',desc,spec,(1,0,None))
    for name,rows in [('scenarios',scenarios),('labels',labels)]:
        with (DATA/(name+'.csv')).open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(json.dumps({'configurations':len(scenarios),'label_units':len(labels),'counts':{s:sum(x['split']==s for x in scenarios) for s in ['development','evaluation','probe']}},indent=2))

if __name__=='__main__': main()
