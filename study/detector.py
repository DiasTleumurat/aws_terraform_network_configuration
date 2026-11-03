"""Scoped static checks. This program never connects to AWS or deploys resources."""
import argparse
import json
import re
from pathlib import Path
from bootstrap import ROOT
import hcl2
from hcl2.utils import SerializationOptions
import networkx as nx

REF = re.compile(r'^\$\{(aws_[A-Za-z0-9_]+\.[A-Za-z0-9_]+)\.id\}$')

def reference(value):
    match = REF.fullmatch(value) if isinstance(value,str) else None
    return match.group(1) if match else None

def any3(values):
    values=list(values)
    return True if True in values else (None if None in values else False)

def all3(values):
    values=list(values)
    return False if False in values else (None if None in values else True)

def boolean(value):
    return value if isinstance(value,bool) else None

def rule_open(rule):
    protocol=rule.get('protocol')
    if protocol in ('-1',-1): ports=True
    elif protocol in ('tcp','6',6):
        low,high=rule.get('from_port'),rule.get('to_port')
        ports=low <= 22 <= high if isinstance(low,int) and isinstance(high,int) else None
    elif isinstance(protocol,str) and '${' in protocol: ports=None
    elif protocol is None: ports=None
    else: ports=False
    cidrs=rule.get('cidr_blocks',[])
    if not isinstance(cidrs,list): source=None
    else: source=any3(True if c=='0.0.0.0/0' else (None if '${' in str(c) else False) for c in cidrs)
    return all3([ports,source])

def parse(path):
    with Path(path).open(encoding='utf-8') as f: tree=hcl2.load(f, serialization_options=SerializationOptions(strip_string_quotes=True))
    resources={}
    for block in tree.get('resource',[]):
        for typ,names in block.items():
            for name,body in names.items(): resources[f'{typ}.{name}']=body
    return resources

def build_graph(resources):
    graph=nx.MultiDiGraph()
    graph.add_nodes_from(resources)
    def visit(source,value,path):
        if isinstance(value,dict):
            for k,v in value.items(): visit(source,v,path+[str(k)])
        elif isinstance(value,list):
            for i,v in enumerate(value): visit(source,v,path+[str(i)])
        else:
            target=reference(value)
            if target in resources: graph.add_edge(source,target,attribute='.'.join(path))
    for source,body in resources.items(): visit(source,body,[])
    return graph

def linked(graph,source,value):
    target=reference(value)
    return target if target and graph.has_edge(source,target) else None

def result(resource,policy,status,reason,evidence):
    return {'resource':resource,'policy':policy,
            'decision':'undetermined' if status is None else ('positive' if status else 'negative'),
            'reason':reason,'evidence':evidence}

def instance_exposure(resource,resources,graph,sg_status):
    inst=resources[resource]
    evidence={}
    groups=inst.get('vpc_security_group_ids')
    if isinstance(groups,list) and groups:
        group_states=[]; names=[]
        for value in groups:
            name=linked(graph,resource,value); names.append(name or str(value))
            group_states.append(sg_status.get(name))
        sg=any3(group_states)
        evidence['attached_groups']=names
    else: sg=None
    subnet=linked(graph,resource,inst.get('subnet_id'))
    evidence['subnet']=subnet or inst.get('subnet_id')
    if 'associate_public_ip_address' in inst:
        public=boolean(inst['associate_public_ip_address'])
        evidence['public_address_source']='instance.associate_public_ip_address'
    elif subnet:
        public=boolean(resources[subnet].get('map_public_ip_on_launch'))
        evidence['public_address_source']='subnet.map_public_ip_on_launch'
    else: public=None
    route=None
    if subnet:
        associations=[n for n in graph.predecessors(subnet) if n.startswith('aws_route_table_association.')
                      and reference(resources[n].get('subnet_id'))==subnet]
        if len(associations)==1:
            assoc=associations[0]; table=linked(graph,assoc,resources[assoc].get('route_table_id'))
            evidence['route_association']=assoc; evidence['route_table']=table
            if table:
                candidates=[]
                subnet_vpc=reference(resources[subnet].get('vpc_id'))
                table_vpc=reference(resources[table].get('vpc_id'))
                for entry in resources[table].get('route',[]):
                    destination=entry.get('cidr_block')
                    if destination=='0.0.0.0/0':
                        gateway=linked(graph,table,entry.get('gateway_id'))
                        if gateway and gateway.startswith('aws_internet_gateway.'):
                            gateway_vpc=reference(resources[gateway].get('vpc_id'))
                            candidates.append(bool(subnet_vpc and subnet_vpc==table_vpc==gateway_vpc))
                            evidence['internet_gateway']=gateway
                        else: candidates.append(None)
                    elif destination is None or '${' in str(destination): candidates.append(None)
                route=any3(candidates)
    evidence['predicates']={'attached_world_ssh':sg,'public_ipv4':public,'default_igw_route':route}
    status=all3([sg,public,route])
    reason=('All three scoped exposure conditions hold' if status is True else
            'At least one scoped exposure condition is false' if status is False else
            'Required relationship or expression cannot be resolved')
    return result(resource,'P2',status,reason,evidence)

def analyze(path,mode='B'):
    resources=parse(path)
    rows=[]; sg_status={}
    for resource,body in resources.items():
        if resource.startswith('aws_security_group.'):
            rules=body.get('ingress',[])
            status=any3(rule_open(r) for r in rules)
            sg_status[resource]=status
            rows.append(result(resource,'P1',status,'Inline unrestricted IPv4 SSH ingress predicate',{'ingress':rules}))
    graph=build_graph(resources) if mode=='B' else None
    for resource in resources:
        if resource.startswith('aws_instance.'):
            if mode=='A': rows.append({'resource':resource,'policy':'P2','decision':'unsupported','reason':'Relationship policy is disabled in mode A','evidence':{}})
            else: rows.append(instance_exposure(resource,resources,graph,sg_status))
    payload={'mode':mode,'results':rows}
    if graph is not None:
        payload['graph']={'nodes':list(graph.nodes),'edges':[{'source':a,'target':b,'attribute':d['attribute']} for a,b,d in graph.edges(data=True)]}
    return payload

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('path'); p.add_argument('--mode',choices=['A','B'],default='B')
    a=p.parse_args(); print(json.dumps(analyze(a.path,a.mode),indent=2))
