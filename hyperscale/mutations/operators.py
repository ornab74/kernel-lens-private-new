# SPDX-License-Identifier: GPL-2.0-only
"""Bounded source mutations; oracle statements are never mutation targets."""
import hashlib,re
FAMILIES=['devlink','segment','fou','tipc','rpl','mpt']
SPECS=[
 ('devlink','bus_copy_cap',1,256,'nla_strscpy(pos, attrs[DEVLINK_ATTR_BUS_NAME], data_offset);','data_offset','cap'),
 ('devlink','device_copy_cap',1,256,'nla_strscpy(pos, attrs[DEVLINK_ATTR_DEV_NAME],\n\t\t\t    data_size - data_offset);','data_size - data_offset','cap'),
 ('segment','headroom_cap',1,256,'err = skb_cow_head(nskb, offset + tnl_hlen -\n\t\t\t\t\t   skb_network_offset(nskb));','offset + tnl_hlen -\n\t\t\t\t\t   skb_network_offset(nskb)','cap'),
 ('segment','headroom_extra',0,255,'err = skb_cow_head(nskb, offset + tnl_hlen -\n\t\t\t\t\t   skb_network_offset(nskb));','offset + tnl_hlen -\n\t\t\t\t\t   skb_network_offset(nskb)','add'),
 ('fou','gue_length_extra',0,255,'GUE_LENGTH_ANCHORS','len','add'),
 ('fou','gue_unclone_option_gate',1,256,'GUE_UNCLONE_ANCHOR','skb_unclone(skb, GFP_ATOMIC)','gate'),
 ('tipc','minimum_domain_bytes',0,255,'if (dlen < dom_rec_len(arrv_dom, 0))','dom_rec_len(arrv_dom, 0)','literal'),
 ('tipc','maximum_members',0,255,'if (new_member_cnt > MAX_MON_DOMAIN)','MAX_MON_DOMAIN','literal'),
 ('rpl','headroom_extra',0,255,'if (unlikely(skb_cow(skb, chdr_len + skb->mac_len)))','chdr_len + skb->mac_len','add'),
 ('rpl','payload_extra',0,255,'ipv6_hdr(skb)->payload_len = htons(skb->len - sizeof(struct ipv6hdr));','skb->len - sizeof(struct ipv6hdr)','subtract'),
 ('mpt','minimum_external_bytes',0,255,'data_out_sz >= SMP_PHY_CONTROL_OP_OFFSET + 1','SMP_PHY_CONTROL_OP_OFFSET + 1','literal'),
 ('mpt','control_opcode',0,255,'data[1] == SMP_PHY_CONTROL','SMP_PHY_CONTROL','literal'),
]
def specifications():
 return [dict(id=i,family=f,name=n,minimum=lo,maximum=hi,kind=kind) for i,(f,n,lo,hi,anchor,base,kind) in enumerate(SPECS,1)]
def sha_text(value):return hashlib.sha256(value.encode()).hexdigest()
def locations(source,index):
 f,n,lo,hi,anchor,base,kind=SPECS[index-1];start,end=0,len(source)
 if f=='fou':start=source.index('static int gue_probe(');end=source.index('\nstatic unsigned long long fou_test(',start)
 part=source[start:end]
 if anchor=='GUE_LENGTH_ANCHORS':
  spans=[]
  for match in re.finditer(r'htons\(ntohs\((?:ip_hdr\(skb\)->tot_len|ipv6_hdr\(skb\)->payload_len)\) - len\)',part):
   point=match.start()+match.group().rindex('len');spans.append((start+point,start+point+3,base))
  assert len(spans)==2
  return spans
 if anchor=='GUE_UNCLONE_ANCHOR':anchor='if (skb_unclone(skb, GFP_ATOMIC))'
 assert part.count(anchor)==1,(index,n,part.count(anchor))
 pos=start+part.index(anchor)+anchor.index(base)
 return [(pos,pos+len(base),base)]
def expression(index,argument):
 f,n,lo,hi,anchor,base,kind=SPECS[index-1];arg=str(argument)
 if kind=='cap':return f'(({base}) > {arg} ? {arg} : ({base}))'
 if kind=='add':return f'(({base}) + {arg})'
 if kind=='subtract':return f'(({base}) - {arg})'
 if kind=='gate':return f'(optlen < {arg} && ({base}))'
 return arg
def materialize(source,index,argument):
 spec=specifications()[index-1];assert spec['minimum']<=argument<=spec['maximum']
 replacement=expression(index,argument)
 for begin,end,base in reversed(locations(source,index)):
  assert source[begin:end]==base;source=source[:begin]+replacement+source[end:]
 return source
def meta_source(source):
 grouped={}
 for index in range(1,len(SPECS)+1):
  for begin,end,base in locations(source,index):grouped.setdefault((begin,end,base),[]).append(index)
 for (begin,end,base),indices in sorted(grouped.items(),reverse=True):
  value=base
  for index in reversed(indices):value=f'(mutation_operator == {index} ? ({expression(index,"mutation_argument")}) : ({value}))'
  source=source[:begin]+value+source[end:]
 assert source.count('static long params[10];')==1
 return source.replace('static long params[10];','static long params[10];\nstatic unsigned mutation_operator;\nstatic unsigned long mutation_argument;')
def equivalent(index,argument):
 reasons={3:{256:'Required headroom is at most256 under unchanged valid_input.'},4:{0:'Adding zero preserves headroom.'},5:{0:'Adding zero preserves removal length.'},7:{16:'Domain-header offsetof is statically asserted16.'},8:{64:'MAX_MON_DOMAIN is64.'},9:{0:'Adding zero preserves headroom.'},10:{0:'Subtracting zero preserves payload length.'},11:{11:'SMP_PHY_CONTROL_OP_OFFSET+1 is11.'},12:{145:'SMP_PHY_CONTROL is0x91.'}}
 if index==6 and argument>60:return 'Option length is at most60 under unchanged valid_input; this gate is always true.'
 return reasons.get(index,{}).get(argument)
def features(before,after):
 # Only static source text. No IDs/family/operator/truth/outcomes are features.
 values={f'token_delta_{i}':after.count(t)-before.count(t) for i,t in enumerate(['<','>','==','&&','+','-','?'])}
 literals=[int(s) for s in re.findall(r'\b[0-9]+\b',after)]
 values.update(byte_delta=(len(after)-len(before))/4096,numeric_literal_count=len(literals)/1024,numeric_literal_mean=(sum(literals)/len(literals) if literals else 0)/65535)
 return values
