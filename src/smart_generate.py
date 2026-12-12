"""Config-driven cloning of verified SMART parameter POU templates."""
import pathlib,sys,struct,zlib,json,copy,hashlib,argparse,tempfile
R=pathlib.Path(__file__).parent
sys.path.insert(0,str(R))
from smart_decode import decode
from smart_writer import encode_cell
def parse_word(value):
 import re
 assert re.fullmatch(r'VW[0-9]+',value), '地址必须为VW十进制字节地址'
 address=int(value[2:]);assert 0<=address<=65534
 return address
def clone(source,destination,job):
 src=source;raw=src.read_bytes();d=decode(src);b=d['b'];ps=d['pous'];main=ps[0]
 p=next(p for p in ps if p['name']==job['source_pou']);end=ps[ps.index(p)+1]['offset']
 number=max(struct.unpack_from('<H',b,q['offset']+5)[0] for q in ps if b[q['offset']+1]==233)+1
 name=job['name'];oldname=job['source_pou'].encode('cp936');newname=name.encode('cp936');assert len(newname)==len(oldname), '本版名称须与源名称具有相同CP936字节长度';assert name not in [q['name'] for q in ps];assert number<256
 block=bytearray(b[p['offset']:end]);struct.pack_into('<H',block,5,number)
 assert block[35:35+len(oldname)]==oldname;block[35:35+len(oldname)]=newname
 # Copy successful NO-conditioned parameter call, retaining its continuation.
 n=main['networks'][job['template_network']-1];assert any(c['type']==1001 and c['labels'][0]['text']==job['source_pou'] for c in n['cells']);bindings={int(k):parse_word(v) for k,v in job['bindings'].items()};expected={op['index'] for c in n['cells'] if c['type']==1001 for op in c['operands'] if op['index']!=65535};assert set(bindings)==expected, '必须提供全部实参索引'
 # Official compilation may add a cached instruction stream; rebuild LAD-only.
 empty=next(x for x in main['networks'] if len(x['cells'])==1 and x['cells'][0]['type']==0 and not x['prefix_raw'] and not x['comment'] and not x['title'])
 head=bytearray(b[empty['offset']:empty['cells'][0]['offset']])
 struct.pack_into('<H',head,0,len(main['networks']));struct.pack_into('<H',head,len(head)-2,len(n['cells']))
 net=bytearray(head)
 positions={}
 for cell in n['cells']:
  positions[cell['offset']]=len(net)
  ec=bytearray(encode_cell(cell,b))
  if cell['row']==0 and cell['col']==0 and job.get('condition_symbol'):
   cc=copy.deepcopy(cell);assert cc['type']==20 and cc['operands'][0]['tag']=='0203';cc['operands'][0]['value']=job['condition_symbol'];ec=bytearray(encode_cell(cc,b))
  net.extend(ec)
 for c in n['cells']:
  pos=positions[c['offset']]
  if c['type']==1001:
   net[pos+7]=number
   if c['subtype']==1:
    assert net[pos+14:pos+14+len(oldname)]==oldname;net[pos+14:pos+38]=newname.ljust(24,b'\0')
    for op in c['operands']:
     if op['index'] in bindings:
      assert op['tag']=='0103' and op['sub']=='000410';struct.pack_into('<I',net,pos+op['offset']-c['offset']+21,bindings[op['index']])
 assert n['cells'][0]['type']==20
 body=bytearray(b);body[end:end]=block;insert=main['networks'][-1]['end'];body[insert:insert]=net
 struct.pack_into('<H',body,main['offset']-2,struct.unpack_from('<H',b,main['offset']-2)[0]+1)
 struct.pack_into('<H',body,main['networks'][0]['offset']-2,len(main['networks'])+1)
 cp=body.index(b'POU Symbols')+33;count=struct.unpack_from('<H',body,cp)[0];o=cp+2;entry=None
 def text(o):
  size=struct.unpack_from('<H',body,o)[0];return body[o+2:o+2+size].decode('cp936'),o+2+size
 for _ in range(count):
  start=o;o+=4;sn,o=text(o);flags=body[o:o+4];o+=6;ap=None
  if flags[1]==1:o+=3;ap=o;o+=4
  elif flags[1]==0:o+=4
  o+=4
  if flags[1] in (0,1):o+=4
  assert body[o]==0;o+=1
  _,o=text(o);assert struct.unpack_from('<H',body,o)[0]==2;o+=2;_,o=text(o);o+=2
  if sn==job['source_pou']:entry=(start,o,ap)
 assert entry
 s,e,ap=entry;rec=bytearray(body[s:e]);struct.pack_into('<H',rec,0,count)
 assert rec[6:6+len(oldname)]==oldname;rec[6:6+len(oldname)]=newname;struct.pack_into('<I',rec,ap-s,number)
 body[o:o]=rec;struct.pack_into('<H',body,cp,count+1)
 h=bytearray(raw[:112]);struct.pack_into('<I',h,108,len(body))
 out=destination;assert not out.exists();out.write_bytes(h+zlib.compress(body,6))
 v=decode(out);vp=next(q for q in v['pous'] if q['name']==name);vm=v['pous'][0]
 assert len(v['pous'])==len(ps)+1 and len(vm['networks'])==len(main['networks'])+1
 assert struct.unpack_from('<H',v['b'],vm['offset']-2)[0]==struct.unpack_from('<H',b,main['offset']-2)[0]+1, 'POU声明计数必须严格增加一'
 for old in ps:
  new=next(q for q in v['pous'] if q['name']==old['name'])
  for a,c in zip(old['networks'],new['networks']):assert b[a['offset']:a['end']]==v['b'][c['offset']:c['end']]
 for a,c in zip(p['networks'],vp['networks']):assert b[a['offset']:a['end']]==v['b'][c['offset']:c['end']]
 nc=vm['networks'][-1];assert nc['cells'][0]['type']==20
 calls=[c for c in nc['cells'] if c['type']==1001];assert len(calls)==len([c for c in n['cells'] if c['type']==1001])
 assert all(v['b'][c['offset']+7]==number for c in calls)
 assert calls[0]['labels'][0]['text']==name
 assert [(o['index'],o['address']) for o in calls[0]['operands'] if o['index']!=65535]==sorted(bindings.items())
 assert src.read_bytes()==raw
 result=dict(output=str(out),new_pou=name,sbr_number=number,main_network=len(vm['networks']),bindings=job['bindings'],parameter_definition_unchanged=True,existing_networks_unchanged=True,official_compile_verified=False,sha256=hashlib.sha256(out.read_bytes()).hexdigest())
 return result

def append_networks(source,destination,items):
 src=source;raw=src.read_bytes();d=decode(src);b=d['b'];main=d['pous'][0]
 assert struct.unpack_from('<I',raw,108)[0]==len(b)
 empty=next(x for x in main['networks'] if len(x['cells'])==1 and x['cells'][0]['type']==0 and not x['prefix_raw'] and not x['comment'] and not x['title'])
 chunks=[]
 for i,item in enumerate(items):
  assert isinstance(item['template_network'],int) and 1<=item['template_network']<=len(main['networks']), '模板网络不存在'
  n=main['networks'][item['template_network']-1]
  keys=set()
  for rule in item.get('operands',[]):
   key=(rule['cell_type'],rule['index']);assert key not in keys, '重复操作数规则';keys.add(key)
   matches=[o for c in n['cells'] if c['type']==key[0] for o in c['operands'] if o['index']==key[1]]
   assert len(matches)==1, '规则必须唯一匹配一个操作数'
   if rule['cell_type']==345 and rule['kind'] in ('int','replace_int'):
    assert rule['index']==1 and rule['type_code']=='020401', 'ADD_I仅支持IN1的020401整数常量'
   if rule['kind']=='address':
    assert type(rule['value'])==int and 0<=rule['value']<=65535, '地址超出工具支持范围'
    if rule['area']=='000180':assert rule['value']<=255, '计数器编号超限'
  encoded=[]
  for c in n['cells']:
   ec=bytearray(encode_cell(c,b));delta=0
   for op in c['operands']:
    pos=op['offset']-c['offset']+delta
    rule=next((r for r in item.get('operands',[]) if r['cell_type']==c['type'] and r['index']==op['index']),None)
    if not rule:continue
    if rule['kind']=='address':
     assert op.get('tag')=='0103' and op.get('sub')==rule['area'], f"地址区域不一致：模板={op.get('sub')}，配置={rule['area']}"
     struct.pack_into('<I',ec,pos+21,rule['value'])
    elif rule['kind']=='real':
     import math
     assert op.get('tag')=='0003' and op.get('sub')=='070801' and math.isfinite(rule['value']), '需要有限REAL常量模板'
     struct.pack_into('<f',ec,pos+18,rule['value'])
    elif rule['kind']=='int':
     assert op.get('tag')=='0003' and op.get('sub')==rule['type_code'], '整数常量类型码必须与官方模板一致'
     struct.pack_into('<i',ec,pos+18,rule['value'])
    elif rule['kind']=='replace_int':
     assert op.get('tag')=='0103'
     donor=next(o for p in d['pous'] for nn in p['networks'] for cc in nn['cells'] for o in cc['operands'] if o.get('tag')=='0003' and o.get('sub')==rule['type_code'])
     rep=bytearray.fromhex(donor['raw']);struct.pack_into('<H',rep,0,op['index']);struct.pack_into('<i',rep,18,rule['value'])
     old=bytes.fromhex(op['raw']);ec[pos:pos+len(old)]=rep;delta+=len(rep)-len(old)
    else:raise AssertionError('未知操作数规则')
   encoded.append(bytes(ec))
  head=bytearray(b[empty['offset']:empty['cells'][0]['offset']]);struct.pack_into('<H',head,0,len(main['networks'])+i);struct.pack_into('<H',head,len(head)-2,len(encoded))
  chunks.append(bytes(head)+b''.join(encoded))
 insert=main['networks'][-1]['end'];body=bytearray(b[:insert]+b''.join(chunks)+b[insert:]);struct.pack_into('<H',body,main['networks'][0]['offset']-2,len(main['networks'])+len(items))
 h=bytearray(raw[:112]);struct.pack_into('<I',h,108,len(body));assert not destination.exists();destination.write_bytes(h+zlib.compress(body,6))
 v=decode(destination);vm=v['pous'][0];vb=v['b'];assert len(vm['networks'])==len(main['networks'])+len(items)
 assert vb[vm['networks'][-1]['end']:]==b[insert:]
 for a,c in zip(main['networks'],vm['networks']):assert b[a['offset']:a['end']]==vb[c['offset']:c['end']]
 for n,chunk in zip(vm['networks'][-len(items):],chunks):
  assert vb[n['offset']:n['end']]==chunk, '新增网络回读不一致'
  for c in n['cells']:assert encode_cell(c,vb)==vb[c['offset']:c['end']]
 assert src.read_bytes()==raw
 return dict(added_networks=list(range(len(main['networks'])+1,len(vm['networks'])+1)),existing_networks_unchanged=True,library_bytes_unchanged=True,official_compile_verified=False)

def explain_error(exc):
 frames=[];tb=exc.__traceback__
 while tb:
  frames.append(tb.tb_frame);tb=tb.tb_next
 ctx={}
 for frame in frames:ctx.update(frame.f_locals)
 item=ctx.get('item') or ctx.get('job') or {}
 rule=ctx.get('rule') or {}
 network=item.get('template_network','未指定')
 instruction=rule.get('cell_type',item.get('source_pou','工程'))
 parameter=rule.get('index','配置/结构')
 reason=str(exc) or '操作数区域、类型或工程结构不符合模板；请核对配置与源工程'
 if isinstance(exc,StopIteration):reason='源工程中未找到所需程序块、空网络或常量模板'
 return f'生成失败：网络 {network}，指令 {instruction}，参数 {parameter}：{reason}'

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('config',type=pathlib.Path);args=parser.parse_args()
 config=args.config.resolve();cfg=json.loads(config.read_text(encoding='utf8'));source=(config.parent/cfg['source']).resolve();output=(config.parent/cfg['output']).resolve()
 assert not output.exists(), '输出已存在，拒绝覆盖'
 assert cfg.get('jobs') or cfg.get('networks'), 'jobs或networks至少一项'
 output.parent.mkdir(parents=True,exist_ok=True)
 original=source.read_bytes();reports=[]
 with tempfile.TemporaryDirectory(prefix='smart-build-',dir=str(output.parent)) as td:
  if cfg.get('jobs'):
   for i,job in enumerate(cfg['jobs']):
    target=pathlib.Path(td)/f'job{i}.smart';reports.append(clone(source,target,job));source=target
  network_report=None
  if cfg.get('networks'):
   target=pathlib.Path(td)/'networks.smart';network_report=append_networks(source,target,cfg['networks']);source=target
  payload=source.read_bytes()
 assert (config.parent/cfg['source']).read_bytes()==original
 with output.open('xb') as f:f.write(payload)
 for report in reports:report.pop('output',None)
 result=dict(output=str(output),jobs=reports,networks=network_report,offline_verified=True,official_compile_verified=False,sha256=hashlib.sha256(payload).hexdigest())
 output.with_suffix('.audit.json').write_text(json.dumps({**result,'output':output.name},ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
 try:main()
 except (AssertionError,ValueError,KeyError,IndexError,StopIteration,OSError,struct.error,OverflowError,TypeError) as exc:
  print(explain_error(exc),file=sys.stderr);sys.exit(2)
