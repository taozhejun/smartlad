"""Decode a Micro/WIN SMART .smart project: 112-byte header + zlib body -> POUs, networks, cells and operands."""
import pathlib,zlib,re,struct


def decode(path):
 """Return dict(b=inflated body, pous=[{name, kind, offset, networks:[{index, title, comment, cells, ...}]}], errors=[...])."""
 path=pathlib.Path(path)
 b=zlib.decompress(path.read_bytes()[112:])
 def u16(o): return struct.unpack_from('<H',b,o)[0]
 def u32(o): return struct.unpack_from('<I',b,o)[0]
 def text(o):
  n=u16(o); return b[o+2:o+2+n].decode('cp936'),o+2+n
 pstarts=[(m.start(),{232:'MAIN',233:'SBR',234:'INT'}[m[1][0]]) for m in re.finditer(rb'\x08([\xe8-\xea])\x03\x00\x00',b)]
 anchors=[m.start() for m in re.finditer(rb'[\x00-\xff]\x00\x02\x01\x04\x00',b)]

 def operand(o):
  start=o; idx=u16(o)
  if idx==65535:return dict(index=idx,value='wire',offset=o,raw=b[o:o+2].hex()),o+2
  tag=b[o+2:o+4].hex(); kind=b[o+14]; sub=b[o+15:o+18].hex(); o+=18
  d=dict(index=idx,tag=tag,kind=kind,sub=sub,offset=start)
  if tag=='0203':
   n=b[o]; o+=1; d['value']=b[o:o+n].decode('cp936'); o+=n
  elif tag=='0003':
   d['value']=struct.unpack_from('<i',b,o)[0]; o+=5
  elif tag=='0103':
   d['area']=sub; d['extra']=b[o:o+3].hex(); d['address']=u32(o+3);o+=7
  else: raise ValueError('operand tag '+tag+' @'+hex(start))
  d['raw']=b[start:o].hex();return d,o

 def cell(o):
  start=o
  assert b[o]==0 and b[o+3:o+5]==b'\x03\x01',('cell',hex(o),b[o:o+32].hex())
  d=dict(offset=o,row=b[o+1],col=b[o+2],type=u16(o+5),subtype=b[o+8],vertical=b[o+9],labels=[],operands=[])
  n=b[o+12];o+=13
  for i in range(n):
   assert b[o]==0,('record',hex(o),b[o:o+64].hex());o+=1
   for side in ['left','right']:
    t=b[o:o+24].split(b'\x00')[0].decode('cp936');status=u16(o+24);o+=26
    d['labels'].append(dict(row=i,side=side,text=t,status=status))
  assert b[o:o+2]==b'\x01\x01',('ophead',hex(o),b[o:o+64].hex())
  n=u16(o+2);o+=4
  for i in range(n):
   op,o=operand(o);d['operands'].append(op)
  d['end']=o;return d,o

 pous=[];errors=[]
 for pi,(ps,kind) in enumerate(pstarts):
  pe=pstarts[pi+1][0] if pi+1<len(pstarts) else len(b)
  name,after=text(ps+33);ns=[a for a in anchors if after+130<=a<pe]
  p=dict(name=name,kind=kind,offset=ps,networks=[])
  for ni,a in enumerate(ns):
   n=dict(index=u16(a),offset=a,cells=[])
   try:
    n['title'],o=text(a+6);assert b[o]==0;o+=1;n['comment'],o=text(o)
    assert b[o:o+7]==bytes.fromhex('01000000000002'),('nethead',hex(o));o+=15
    limit=ns[ni+1] if ni+1<len(ns) else pe
    attempts=[]; found=False
    for candidate in range(o,min(limit,o+10000)):
     if b[candidate]!=1:continue
     count=u16(candidate+1);cs=candidate+3
     if not 0<count<2048 or b[cs:cs+1]!=b'\x00' or b[cs+3:cs+5]!=b'\x03\x01':continue
     try:
      cells=[];end=cs
      for _ in range(count):
       c,end=cell(end);cells.append(c)
      if ni+1<len(ns) and end!=limit:raise ValueError(('boundary',hex(end),hex(limit)))
      n['declared_cells']=count;n['cells']=cells;n['prefix_raw']=b[o:candidate].hex();o=end;found=True;break
     except Exception as exc:attempts.append([hex(candidate),str(exc)])
    if not found:raise ValueError(('no valid cell stream',attempts[-3:]))
    n['end']=o
   except Exception as e:n['error']=str(e);errors.append([name,n['index'],str(e)])
   p['networks'].append(n)
  pous.append(p)
 return dict(source=str(path),inflated_bytes=len(b),b=b,pous=pous,errors=errors)
