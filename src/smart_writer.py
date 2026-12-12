"""Conservative R02.04 operand writer. No PLC access. Requires matching decode JSON.
Only same-type constants with exactly one matching instruction-prefix operand are editable.
"""
import argparse, copy, hashlib, json, pathlib, struct, zlib

def encode_operand(op):
    raw=bytearray.fromhex(op['raw'])
    if op['index']==65535:return bytes(raw)
    if op['tag']=='0003':struct.pack_into('<i',raw,18,op['value'])
    elif op['tag']=='0203':
        text=op['value'].encode('cp936')
        if len(text)>23:raise ValueError('symbol exceeds 23 bytes')
        raw[18:]=bytes([len(text)])+text
    elif op['tag']=='0103':struct.pack_into('<I',raw,21,op['address'])
    else:raise ValueError('unsupported operand')
    return bytes(raw)

def encode_cell(cell,blob):
    out=bytearray(blob[cell['offset']:cell['offset']+13])
    for i in range(out[12]):
        out.append(0)
        for label in cell['labels'][2*i:2*i+2]:
            text=label['text'].encode('cp936')
            if len(text)>23:raise ValueError('label too long')
            out.extend(text.ljust(24,b'\0'));out.extend(struct.pack('<H',label['status']))
    out.extend(b'\x01\x01'+struct.pack('<H',len(cell['operands'])))
    for op in cell['operands']:out.extend(encode_operand(op))
    return bytes(out)

def load(source,index):
    raw=pathlib.Path(source).read_bytes();dec=zlib.decompressobj();blob=dec.decompress(raw[112:])+dec.flush()
    if not dec.eof or dec.unused_data:raise ValueError('unexpected zlib container')
    model=json.loads(pathlib.Path(index).read_text(encoding='utf8'))
    if model['errors']:raise ValueError('decoder errors')
    for p in model['pous']:
        for n in p['networks']:
            for c in n['cells']:
                if encode_cell(c,blob)!=blob[c['offset']:c['end']]:raise ValueError('index mismatch or unsupported cell encoding')
    return raw,blob,model

def rebuild(raw,blob,model):
    out=bytearray(blob)
    for p in model['pous']:
        for n in p['networks']:
            for c in n['cells']:out[c['offset']:c['end']]=encode_cell(c,blob)
    return raw[:112]+zlib.compress(bytes(out),6)

def modify(raw,blob,model,pou,network,row,col,parameter,expected,value):
    p=next(p for p in model['pous'] if p['name']==pou)
    n=next(n for n in p['networks'] if n['index']==network-1)
    c=next(c for c in n['cells'] if (c['row'],c['col'])==(row,col))
    op=next(op for op in c['operands'] if op['index']==parameter)
    if op.get('tag')!='0003' or op['value']!=expected:raise ValueError('expected constant mismatch')
    # Do not change encoded numeric category; only signed decimal integer categories verified here.
    sub=op['sub']
    bounds={'020201':(2,127),'020401':(128,32767)}
    if sub not in bounds or not bounds[sub][0]<=value<=bounds[sub][1]:raise ValueError('new value changes or exceeds supported constant category')
    old=bytes.fromhex(op['raw']);newop=copy.deepcopy(op);newop['value']=value;new=encode_operand(newop)
    # Prefix instruction operand indexes differ from LAD parameter indexes.
    needle=old[2:];start=n['offset'];end=n['cells'][0]['offset']-3
    prefix=blob[start:end];hits=[];pos=0
    while True:
        pos=prefix.find(needle,pos)
        if pos<0:break
        hits.append(start+pos);pos+=len(needle)
    if len(hits)!=1:raise ValueError(f'cannot uniquely synchronize prefix: {len(hits)} matches')
    result=bytearray(blob);a=op['offset'];result[a:a+len(old)]=new
    a=hits[0];result[a:a+len(needle)]=new[2:]
    changes=[i for i,(x,y) in enumerate(zip(blob,result)) if x!=y]
    if not changes:raise ValueError('no change')
    return raw[:112]+zlib.compress(bytes(result),6),dict(pou=pou,network=network,row=row,col=col,parameter=parameter,old=expected,new=value,lad_offset=op['offset'],prefix_operand_offset=hits[0],changed_inflated_offsets=changes,official_validation=False)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('source');ap.add_argument('index');ap.add_argument('output');ap.add_argument('--edit-json',help='JSON with pou,network (1-based),row,col,parameter,expected,value')
    args=ap.parse_args();src=pathlib.Path(args.source);out=pathlib.Path(args.output)
    if src.resolve()==out.resolve() or out.exists():raise ValueError('output must be a new file, distinct from source')
    raw,blob,model=load(src,args.index)
    rebuilt=rebuild(raw,blob,model)
    if rebuilt!=raw:raise ValueError('byte-identical roundtrip failed')
    audit=dict(source_sha256=hashlib.sha256(raw).hexdigest(),roundtrip_identical=True)
    if args.edit_json:
        result,edit=modify(raw,blob,model,**json.loads(pathlib.Path(args.edit_json).read_text(encoding='utf8')));audit['edit']=edit
    else:result=rebuilt
    out.write_bytes(result)
    if out.read_bytes()!=result:raise OSError('write verification failed')
    if src.read_bytes()!=raw:raise OSError('source changed during operation')
    audit['output_sha256']=hashlib.sha256(result).hexdigest();audit['output']=str(out)
    out.with_suffix('.audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(audit,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
