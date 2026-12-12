"""Offline named SMART instruction/module generator; no COM or PLC access."""
import argparse, copy, hashlib, json, math, pathlib, re, shlex, struct, sys, tempfile, zlib
from smart_decode import decode
from smart_writer import encode_cell
ROOT = pathlib.Path(__file__).resolve().parent.parent  # project root (this file is in src/)
# Instruction template: a new Micro/WIN project (hw_B_SR60) with one network per instruction the tool builds
# (examples/named/instruction_template.json). Every example and test regenerates byte for byte the same with it as
# with the A1 project the cells were first taken from, so no compiled result changes.
BASE = ROOT / 'samples/instruction_template.smart'
EMPTY_SBR = ROOT / 'samples/sample36b_new_sbr.smart'  # 36a plus one subroutine (SBR_1) made in Micro/WIN: template for new_pous
# Official Micro/WIN sample with one network per instruction (I_DI, DI_R, ROUND, TRUNC, SHL_W, SHR_W, SR, RS);
# its cells are extra donors for types the base project does not contain.
EXTRA_DONORS = [ROOT / 'samples/sample30.smart']
MODBUS_DONOR = ROOT / 'samples/sample35b_modbus_library.smart'  # Micro/WIN: new project + MBUS_CTRL/MBUS_MSG dragged in, library memory VB4000
CALL_DONOR = ROOT / 'samples/sample33.smart'  # official call box binding every parameter type (MAIN network 9)
CALL_KIND = {'BOOL':'bit','BYTE':'byte','WORD':'word','INT':'word_int','DWORD':'dword','DINT':'dint','REAL':'real'}
CALL_ROLE = {0:'read',1:'inout',2:'write'}
# All IDs and parameter indexes below come from decoded official cells.
SPECS = {
 'ADD_I': (345, {'IN1':(1,'word_int'),'IN2':(2,'word'),'OUT':(4,'word')}),
 'MOV_B': (415, {'IN':(1,'byte_in'),'OUT':(3,'byte')}),
 'MOV_W': (416, {'IN':(1,'word_int'),'OUT':(3,'word')}),
 'MOV_DW': (417, {'IN':(1,'dword_in'),'OUT':(3,'dword')}),
 'MOV_R': (418, {'IN':(1,'real'),'OUT':(3,'dword')}),
 'TON': (500, {'T':(0,'timer'),'PT':(2,'preset')}),
 'TOF': (502, {'T':(0,'timer'),'PT':(2,'preset')}),
 'TONR': (501, {'T':(0,'timer'),'PT':(2,'preset')}),
 'CTU': (310, {'C':(0,'counter'),'PV':(3,'preset')}),
 'CTD': (311, {'C':(0,'counter'),'PV':(3,'preset')}),
 'CTUD': (312, {'C':(0,'counter'),'PV':(4,'preset')}),
 'SET': (29, {'OUT':(0,'vbit'),'N':(1,'one')}),
 'RESET': (32, {'OUT':(0,'vbit'),'N':(1,'one')}),
 'COIL': (27, {'OUT':(0,'vbit')}),
 'INC_W': (356, {'IN':(1,'word'),'OUT':(3,'word')}),
 # Added from the same decoded library; generated form still needs an official compile.
 'SUB_I': (347, {'IN1':(1,'word_int'),'IN2':(2,'word'),'OUT':(4,'word')}),
 'MUL_I': (350, {'IN1':(1,'word_int'),'IN2':(2,'word'),'OUT':(4,'word')}),
 'DIV_I': (353, {'IN1':(1,'word_int'),'IN2':(2,'word'),'OUT':(4,'word')}),
 'ADD_DI': (346, {'IN1':(1,'dint'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'SUB_DI': (348, {'IN1':(1,'dint'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'MUL_DI': (351, {'IN1':(1,'dint'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'DIV_DI': (354, {'IN1':(1,'dint'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'ADD_R': (330, {'IN1':(1,'real'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'SUB_R': (331, {'IN1':(1,'real'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'MUL_R': (332, {'IN1':(1,'real'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'DIV_R': (333, {'IN1':(1,'real'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'BLKMOV_W': (420, {'IN':(1,'word'),'N':(2,'count'),'OUT':(4,'word')}),
 'INV_DW': (382, {'IN':(1,'dword'),'OUT':(3,'dword')}),
 # Type codes from the Micro/WIN STL<->LAD map (_sigmap_all.json); no official cell exists, so the
 # cell is built from a same-layout donor (DERIVED) with the type and box name changed.
 'INC_DW': (357, {'IN':(1,'dword'),'OUT':(3,'dword')}),
 'DEC_W': (359, {'IN':(1,'word'),'OUT':(3,'word')}),
 'DEC_DW': (360, {'IN':(1,'dword'),'OUT':(3,'dword')}),
 'INV_W': (381, {'IN':(1,'word'),'OUT':(3,'word')}),
 'MUL': (349, {'IN1':(1,'word_int'),'IN2':(2,'word'),'OUT':(4,'dword')}),
 'DIV': (352, {'IN1':(1,'word_int'),'IN2':(2,'word'),'OUT':(4,'dword')}),
 'WAND_W': (384, {'IN1':(1,'word'),'IN2':(2,'word'),'OUT':(4,'word')}),
 'WOR_W': (387, {'IN1':(1,'word'),'IN2':(2,'word'),'OUT':(4,'word')}),
 'WXOR_W': (390, {'IN1':(1,'word'),'IN2':(2,'word'),'OUT':(4,'word')}),
 'WAND_DW': (385, {'IN1':(1,'dword'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'WOR_DW': (388, {'IN1':(1,'dword'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 'WXOR_DW': (391, {'IN1':(1,'dword'),'IN2':(2,'dword'),'OUT':(4,'dword')}),
 # Cells from the official sample sample30.smart (EXTRA_DONORS).
 'I_DI': (272, {'IN':(1,'word_int'),'OUT':(3,'dword')}),
 'DI_R': (274, {'IN':(1,'dint'),'OUT':(3,'dword')}),
 'ROUND': (277, {'IN':(1,'real'),'OUT':(3,'dword')}),
 'TRUNC': (278, {'IN':(1,'real'),'OUT':(3,'dword')}),
 'SHL_W': (471, {'IN':(1,'word'),'N':(2,'shift'),'OUT':(4,'word')}),
 'SHR_W': (474, {'IN':(1,'word'),'N':(2,'shift'),'OUT':(4,'word')}),
 'SR': (140, {'OUT':(0,'vbit')}),  # set dominant: row 0 S1, row 1 R
 'RS': (141, {'OUT':(0,'vbit')}),  # reset dominant: row 0 S, row 1 R1
}
LATCH_INPUTS = {'SR':('S1','R'),'RS':('S','R1')}
DERIVED = {'INC_DW':'INC_W','DEC_W':'INC_W','DEC_DW':'INC_W','INV_W':'INC_W','MUL':'MUL_I','DIV':'MUL_I',
           'WAND_W':'ADD_I','WOR_W':'ADD_I','WXOR_W':'ADD_I','WAND_DW':'ADD_DI','WOR_DW':'ADD_DI','WXOR_DW':'ADD_DI'}
# Comparison families (order == <> >= <= > <), from the same map: byte, INT, DINT, REAL.
CMP_BASE = {'B':170,'I':176,'D':182,'R':188}
CMP_OPS = ['==','<>','>=','<=','>','<']
EDGE = {'P':25,'N':26,'NOT':24}  # power-flow cells; P proven, N/NOT built from the P cell
# Instructions whose generated networks passed the official Micro/WIN compile.
COMPILED_BASE = {'ADD_I','MOV_B','MOV_W','MOV_DW','MOV_R','TON','TOF','TONR','CTU','CTD','CTUD','SET','RESET','COIL','INC_W'}  # A1_NAMED_COMPLETE_V2
COMPILED = COMPILED_BASE | {'SUB_I','MUL_I','DIV_I','ADD_DI','SUB_DI','MUL_DI','DIV_DI','ADD_R','SUB_R','MUL_R','DIV_R','BLKMOV_W','INV_DW'}  # A1_NAMED_EXT_V2
COMPILED_FEATURES = {'symbols','edit_networks','module_enable','comparison_contacts'}  # A1_NAMED_EXT_V2
COMPILED |= {'INC_DW','DEC_W','DEC_DW','INV_W','MUL','DIV','WAND_W','WOR_W','WXOR_W','WAND_DW','WOR_DW','WXOR_DW'}  # A1_NAMED_NEXT_V1
COMPILED_FEATURES |= {'parallel_branches','network_comments','network_titles','symbol_edits','sbr_network_edits'}  # A1_NAMED_NEXT_V1
COMPILED_FEATURES |= {'symbol_tables'}  # test2026.smart (new table, 6 symbols incl. one appended row)
COMPILED |= {'I_DI','DI_R','ROUND','TRUNC','SHL_W','SHR_W','SR','RS'}  # A1_NAMED_INSTR_PARAM_V1 (cells from sample30)
COMPILED |= {'CALL'}  # A1_NAMED_PARAM_CALL_V1, FLOW_CALL_V1, PAR_TEMP_V1, PARAM_TYPES2/3_V1 official compiles
COMPILED_FEATURES |= {'main_temps'}  # A1_NAMED_PARAM_CALL_V1, PAR_TEMP_V1, PARAM_TYPES2/3_V1 official compiles
COMPILED_FEATURES |= {'sbr_params'}  # A1_NAMED_INSTR_PARAM_V1 (IN/IN_OUT/OUT x BOOL/INT on SBR_0)
COMPILED_FEATURES |= {'call_update'}  # A1_NAMED_CALL_UPDATE_V1 (params added to a called SBR_0, both calls rewritten), 2026-10-31
COMPILED_FEATURES |= {'sbr_call_locals'}  # A1_NAMED_SBR_CALL_V1 (SBR_0 calls SBR_1, #test3 actual), 2026-10-31
COMPILED_FEATURES |= {'string_plain_dword'}  # A1_NAMED_STR_DWORD_V1 (plain DWORD MAIN temp on a STRING input), 2026-10-31
COMPILED_FEATURES |= {'box_parallel_input','counter_no_enable'}  # A1_NAMED_BOX_OR_V1 (parallel CTU/CTD/CTUD/SR/RS inputs, counters without enable), 2026-10-31
COMPILED_FEATURES |= {'hex_constants','mov_byte_dword_const'}  # A1_NAMED_HEX_V1 (compiled after the user restored the system symbol table), 2026-10-31
COMPILED_FEATURES |= {'sm00_address'}  # A1_NAMED_HEX_V2 (SM0.0 as an address in a project without system symbols), 2026-10-31
COMPILED_FEATURES |= {'modbus_library_after_sbr','modbus_library_base_moved'}  # NEW_MODBUS_LIB_V1 / NEW_MODBUS_LIB_SBR_V1 compiled, 2026-11-01
COMPILED_FEATURES |= {'modbus_library'}  # sample35a + library at VB4000 = Micro/WIN 35b outside MAIN (project name and save times aside)
COMPILED_FEATURES |= {'delete_pou_not_last','delete_pou_gap'}  # A1_NAMED_DEL_SBR_V1 / A1_NAMED_DEL_SBR_GAP_V1 compiled, 2026-10-31
COMPILED_FEATURES |= {'delete_pou'}  # sample33r -> 33s: deleting the last, highest-numbered subroutine equals Micro/WIN byte for byte
COMPILED_FEATURES |= {'hardware_cpu','hardware_modules','hardware_pn_project'}  # NEW_HW_CPU_V1 / NEW_HW_MOD_V1 compiled, 2026-11-01
COMPILED_FEATURES |= {'profinet_mask'}  # pn_mask (255.255.255.0 -> 255.255.0.0, regenerated) equals the tool's result byte for byte
COMPILED_FEATURES |= {'hardware_cpu_flag_inferred'}  # NEW_HW_PN_ST60_V1 compiled, 2026-11-01: ST60 system symbol flag 0x04 confirmed
COMPILED_FEATURES |= {'profinet_transfer_areas'}  # NEW_PN_AREAS_V1 compiled, 2026-11-01
COMPILED_FEATURES |= {'profinet_transfer'}  # NEW_PN_TRANSFER_V1 compiled, 2026-11-01
COMPILED_FEATURES |= {'profinet_address'}  # NEW_PN_IP_V1 compiled, 2026-11-01
COMPILED_FEATURES |= {'hardware_pn_cpu','profinet_name'}  # NEW_HW_PN_CPU_V1 / NEW_PN_NAME_V1 compiled, 2026-11-01
COMPILED_FEATURES |= {'param_move'}  # A1_NAMED_PARAM_MOVE_V1 (params inserted mid-table in an SBR with code), 2026-10-31
COMPILED_FEATURES |= {'new_pou','sbr_append'}  # examples/output/new_subroutine.smart compiled in Micro/WIN, 2026-11-02 (new_pou also equals sample36b byte for byte)
COMPILED_FEATURES |= {'symbol_rename_used'}  # renamed networks equal Micro/WIN sample37a byte for byte; examples/output/symbol_rename_used.smart compiled in Micro/WIN, 2026-11-02
COMPILED_FEATURES |= {'symbol_overlap'}  # overlapping rows are written like any other; test2026 (test1 VW7878 / test2 VW7879, made in Micro/WIN) compiled
COMPILED_FEATURES |= {'symbol_table_delete'}  # record removed, other numbers kept as in Micro/WIN-saved A1_NAMED_BOX_OR_V1; examples/output/symbol_cleanup.smart compiled in Micro/WIN, 2026-11-02
COMPILED_FEATURES |= {'modbus_library_after_int','modbus_library_no_profinet'}  # examples/output/add_modbus_library_hw_b.smart (hw_B_SR60: SBR_0, INT_0, no PROFINET table) compiled in Micro/WIN, 2026-11-02
COMPILED_FEATURES |= {'io_symbol_edit'}  # I/O rows share the global row layout; a Micro/WIN-renamed row differs only in its name (sample30); examples/output/io_symbols.smart compiled in Micro/WIN, 2026-11-02
# Derived cell types (no donor in the library) whose generated cells passed the official compile in A1_NAMED_NEXT_V1.
# Cell types present in the officially compiled projects the instruction library was taken from (A1 project and
# sample30); the instruction template carries the cells the tool uses, this set keeps the audit independent of it.
KNOWN_CELL_TYPES = frozenset({0,1,20,21,25,27,29,32,140,141,172,176,177,178,179,272,274,277,278,310,311,312,330,331,332,333,
                              345,346,347,348,350,351,353,354,356,382,415,416,417,418,420,471,474,500,501,502,1001})
COMPILED_TYPES = {24,26,170,171,173,180,183,184,192,193,349,352,357,359,360,381,384,385,387,388,390,391}
COMPARE = {'==':176,'<>':177,'>=':178,'<=':179}
TIMER_RANGES = {'TONR':((0,31),(64,95)),'TON':((32,63),(96,255)),'TOF':((32,63),(96,255))}
def time_base(name,number):
 """ms per tick: TONR T0/T64 and TON/TOF T32/T96 are 1 ms, the next four 10 ms, the rest 100 ms."""
 first=next(lo for lo,hi in TIMER_RANGES[name] if lo<=number<=hi)
 return 1 if number==first else 10 if number<=first+4 else 100
# Operand codes proven by official projects/compiles; others (e.g. ID 000801, QD 000802) follow the same layout but are unproven.
OBSERVED = {'000110','000120','000210','000220','000401','000410','000810','000140','000180','000100',
            '020101','020201','020401','010101','010201','010401','040201','070801',
            '000101','000102','000201','000202','000402','000420','000820','020801'}  # last row: A1_NAMED_EXT_V2 official compile
OBSERVED |= {'020200','000200'}  # MAIN TEMP as CALL actual: A1_NAMED_PARAM_CALL_V1 (STRING) and A1_NAMED_PARAM_TYPES2_V1 (other types) official compile
OBSERVED |= {'040401','040801'}  # hex WORD/DWORD constants: A1_NAMED_HEX_V1 official compile
OBSERVED |= {'010210'}  # &VB address as a DWORD pin (MBUS_MSG DataPtr &VB210 in the official A1 project)
OBSERVED |= {'010801'}  # unsigned constant above 65535 (DWORD 100000): A1_NAMED_CALL_CONST_V1 official compile
AREA_CODE = {'I':'01','Q':'02','V':'10','M':'20'}
SIZE_CODE = {1:'01',2:'02',4:'04',8:'08'}
WIDTH = {1:1,2:1,4:2,8:4}
LETTER = {'':1,'B':2,'W':4,'D':8}
BYTE_LIMIT = {'I':65535,'Q':65535,'V':65535,'M':31}
# Hex constants (sample32q): same value bytes as decimal, the operand code starts with 04 instead of 01/02 and its middle
# byte is the pin width (MOV_B 16#FF -> 040201, MOV_W 16#1234 -> 040401, MOV_DW 16#12345678 -> 040801).
HEX = re.compile(r'\s*16#([0-9A-Fa-f]{1,8})\s*')
HEX_KINDS = {'preset':('04',0,32767),'word_int':('04',0,0xFFFF),'uword':('04',0,0xFFFF),'ubyte':('02',0,255),'shift':('02',0,255),
             'count':('02',1,255),'udword':('08',0,2**32-1),'dint':('08',0,2**32-1)}
KIND_SIZE = {'bit':1,'vbit':1,'byte':2,'word':4,'word_int':4,'dword':8,'dint':8,'real':8}
ADDRESS = re.compile(r'(I|Q|V|M)(B|W|D)?([0-9]+)(?:\.([0-7]))?')
class ConfigError(ValueError): pass

def require(ok, message):
 if not ok: raise ConfigError(message)

def parse_address(text):
 """I/Q/V/M bit, byte, word and dword addresses -> area, size code and encoded number."""
 m = ADDRESS.fullmatch(text) if isinstance(text,str) else None
 if not m: return None
 area,letter,byte,bit = m[1],m[2] or '',int(m[3]),m[4]
 if (letter=='') != (bit is not None): return None
 size = LETTER[letter]
 require(byte+WIDTH[size]-1 <= BYTE_LIMIT[area], f'{text} 地址超出范围')
 return dict(text=text,area=area,size=size,byte=byte,bit=None if bit is None else int(bit),
             number=byte*8+int(bit) if size==1 else byte,sub='00'+SIZE_CODE[size]+AREA_CODE[area])

def span(info):
 """Memory span used for overlap tests: area, first byte, last byte, bit or None."""
 if info['area'] in ('T','C'): return (info['area'],info['number'],info['number'],None)
 return (info['area'],info['byte'],info['byte']+WIDTH[info['size']]-1,info.get('bit'))

def overlap(a,b):
 if a[0]!=b[0] or a[2]<b[1] or b[2]<a[1]: return False
 return a[3] is None or b[3] is None or a[3]==b[3]

def sub_span(sub,address):
 """Decode a direct 0103 operand back to a span (pointer forms count as their byte)."""
 area={'01':'I','02':'Q','10':'V','20':'M','40':'T','80':'C'}.get(sub[4:6]);size={'01':1,'02':2,'04':4,'08':8}.get(sub[2:4])
 if not area or not size: return None
 if area in ('T','C'): return (area,address,address,None)
 if size==1: return (area,address//8,address//8,address%8)
 return (area,address,address+WIDTH[size]-1,None)

def entries(body):
 """Walk the observed POU Symbols entry layout, preserving opaque fields."""
 cp=body.index(b'POU Symbols')+33
 count=struct.unpack_from('<H',body,cp)[0]; pos=cp+2; result=[]
 def text(at):
  size=struct.unpack_from('<H',body,at)[0]
  return bytes(body[at+2:at+2+size]).decode('cp936'),at+2+size
 for _ in range(count):
  start=pos;pos+=4;name,pos=text(pos);flags=body[pos:pos+4];pos+=6;address=None
  if flags[1]==1:pos+=3;address=pos;pos+=4
  elif flags[1]==0:pos+=4
  pos+=4
  if flags[1] in (0,1):pos+=4
  require(body[pos]==0,'POU Symbols字段布局未知');pos+=1
  _,pos=text(pos);require(struct.unpack_from('<H',body,pos)[0]==2,'POU Symbols尾部未知');pos+=2
  _,pos=text(pos);pos+=2
  result.append((name,start,pos,address))
 return cp,result

class Symbols:
 """Global symbol tables (same row layout as report_a1.py)."""
 PREFIX={1:'I',2:'Q',4:'AI',8:'AQ',16:'V',32:'M',64:'T',128:'C'}
 def __init__(self,body):
  self.tables=[];self.rows=[];b=body
  u16=lambda o:struct.unpack_from('<H',b,o)[0]
  def text(o):
   n=u16(o);return bytes(b[o+2:o+2+n]).decode('cp936'),o+2+n
  for m in re.finditer(rb'\x08[\xb8\xb9]\x0b\x00\x00',b):  # b8 global tables, b9 I/O / POU tables
   try:
    st=m.start();io=b[st+1]==0xb9;o=st+33;name,o=text(o);o+=22;cp=o;count=u16(o);o+=2;rows=[]
    for _ in range(count):
     s=o;idx=u16(o);assert u16(o+2)==2;o+=4;sn,o=text(o);flags=bytes(b[o:o+4]);o+=4;size,area=b[o],b[o+1];o+=2;ext=address=None;extra=None
     if flags[1]==1:ext=b[o];o+=3;address=struct.unpack_from('<I',b,o)[0];o+=4;extra=bytes(b[o:o+8])
     elif flags[1]==0:o+=4
     o+=4
     if flags[1] in (0,1):o+=4
     assert b[o]==0;o+=1;comment,o=text(o);assert u16(o)==2;o+=2;_,o=text(o);o+=2
     rows.append(dict(idx=idx,io=io,name=sn,flags=flags,size=size,area=area,ext=ext,number=address,extra=extra,start=s,end=o,comment=comment,table=name,
                      address=self.canonical(size,area,ext,address) if flags[1]==1 else None))
   except (AssertionError,IndexError,struct.error,UnicodeDecodeError):continue
   self.tables.append(dict(name=name,io=io,start=st,count_pos=cp,end=o,rows=rows));self.rows+=rows
  self.by_name={r['name']:r for r in self.rows if r['name']}
  self.by_address={}
  for r in self.rows:
   if r['name'] and r['address']:self.by_address.setdefault(r['address'],r['name'])
 @classmethod
 def canonical(cls,size,area,ext,a):
  if area==0 and ext==2:return f'SM{a//8}.{a%8}' if size==1 else 'SM'+{2:'B',4:'W',8:'D'}.get(size,'?')+str(a)
  p=cls.PREFIX.get(area)
  if p is None:return None
  if p in ('T','C'):return p+str(a)
  if p in ('AI','AQ'):return p+'W'+str(a)
  return f'{p}{a//8}.{a%8}' if size==1 else p+{2:'B',4:'W',8:'D'}.get(size,'?')+str(a)
 def info(self,name):
  """Parsed address of a symbol; SM keeps area SM (only usable through the symbol)."""
  row=self.by_name.get(name)
  if not row or not row['address']:return None
  a=row['address']
  if a.startswith('SM'):return dict(text=a,area='SM',size=row['size'],byte=row['number']//8 if row['size']==1 else row['number'],bit=row['number']%8 if row['size']==1 else None,number=row['number'])
  if a[0] in 'TC' and a[1:].isdigit():return dict(text=a,area=a[0],size=1,byte=None,bit=None,number=int(a[1:]))
  return parse_address(a)

def pack_project(raw,body):
 header=bytearray(raw[:112]);struct.pack_into('<I',header,108,len(body))
 return bytes(header)+zlib.compress(body,6)

def rename_clone(source,out,old,new):
 d=decode(source);b=d['b'];raw=source.read_bytes();nb=new.encode('cp936');ob=old.encode('cp936')
 require(1<=len(nb)<=23 and re.fullmatch(r'[\w一-鿿]+',new) and not new[0].isdigit(),'子程序名须为1至23个CP936字节的字母、汉字、数字、下划线，首位非数字')
 require(new not in [p['name'] for p in d['pous']],'子程序名重复')
 p=next(p for p in d['pous'] if p['name']==old);number=struct.unpack_from('<H',b,p['offset']+5)[0]
 require(struct.unpack_from('<H',b,p['offset']+33)[0]==len(ob),'块名称长度字段不匹配')
 edits=[(p['offset']+33,p['offset']+35+len(ob),struct.pack('<H',len(nb))+nb)]
 _,records=entries(b);rec=next(r for r in records if r[0]==old);_,s,e,ap=rec
 require(struct.unpack_from('<I',b,ap)[0]==number,'符号编号不匹配')
 edits.append((s+4,s+6+len(ob),struct.pack('<H',len(nb))+nb))
 for q in d['pous']:
  for n in q['networks']:
   for c in n['cells']:
    if c['type']==1001 and c['labels'] and c['labels'][0]['text']==old:
     require(b[c['offset']+7]==number,'调用编号不匹配')
     edits.append((c['offset']+14,c['offset']+38,nb.ljust(24,b'\0')))
 body=bytearray(b)
 for start,end,value in sorted(edits,reverse=True):body[start:end]=value
 out.write_bytes(pack_project(raw,body));v=decode(out)
 require(any(p['name']==new for p in v['pous']),'改名块回读失败')
 require(any(r[0]==new and struct.unpack_from('<I',v['b'],r[3])[0]==number for r in entries(v['b'])[1]),'改名登记回读失败')
 # Reverse only the intentional spans; exact equality proves opaque bytes preserved.
 delta=0;reverse=[]
 for start,end,value in sorted(edits):reverse.append((start+delta,start+delta+len(value),b[start:end]));delta+=len(value)-(end-start)
 restored=bytearray(v['b'])
 for start,end,value in reversed(reverse):restored[start:end]=value
 require(bytes(restored)==b,'改名影响非目标数据')
 return number

def lad_header(d):
 """Header of an empty LAD-only MAIN network; generated networks reuse it."""
 b=d['b'];main=d['pous'][0]
 empty=next((n for n in main['networks'] if len(n['cells'])==1 and n['cells'][0]['type']==0 and not n['prefix_raw'] and not n['comment'] and not n['title']),None)
 require(empty is not None,'源工程MAIN中没有可作模板的空网络')
 return bytes(b[empty['offset']:empty['cells'][0]['offset']])

def note_text(title,comment):
 """Network title/comment field: u16 length + CP936 text, a 0 byte, then the same for the comment."""
 require(isinstance(title,str) and isinstance(comment,str),'title/comment须为字符串')
 t=title.encode('cp936');c=comment.encode('cp936')
 require(len(t)<=127,'程序段标题不得超过127字节');require(len(c)<=4096,'程序段注释不得超过4096字节')
 return struct.pack('<H',len(t))+t+b'\0'+struct.pack('<H',len(c))+c

def network_bytes(header,index,cells,title='',comment=''):
 head=bytearray(header);require(head[6:11]==b'\0'*5,'模板网络头含注释')
 if title or comment:head[6:11]=note_text(title,comment)
 struct.pack_into('<H',head,0,index);struct.pack_into('<H',head,len(head)-2,len(cells))
 return bytes(head)+b''.join(cells)

def renote(b,n,title,comment):
 """Existing network bytes with only its title/comment replaced."""
 a=n['offset'];t=struct.unpack_from('<H',b,a+6)[0];c=struct.unpack_from('<H',b,a+9+t)[0];after=a+11+t+c
 require(b[a+8+t]==0 and b[after:after+7]==bytes.fromhex('01000000000002'),'网络头布局未知')
 return bytes(b[a:a+6])+note_text(title,comment)+bytes(b[after:n['end']])

def empty_network(n):
 c=n['cells'];return len(c)==1 and c[0]['type']==0 and not c[0]['labels'] and not c[0]['operands']

class Library:
 def __init__(self,path=BASE,symbols=None):
  # An empty network (one bare arrow cell, as in a new Micro/WIN project) is not a template cell.
  self.d=decode(path);self.b=self.d['b'];self.cells=[c for p in self.d['pous'] for n in p['networks'] if not empty_network(n) for c in n['cells']]
  self.ops=[o for c in self.cells for o in c['operands'] if o['index']!=65535]
  self.symbols=symbols or Symbols(self.b);self.uses=[];self.subs=set()
  self.nets=[n for p in self.d['pous'] for n in p['networks']];self.blobs={};self.project=None;self.project_pou=0;self.call_cells=None;self.sbr_locals=False;self.plain_string=False;self.hex_used=False;self.mov_const=False;self.sm_address=False;self.pointer_used=False
  for extra in EXTRA_DONORS:
   if not extra.exists():continue
   x=decode(extra)
   for n in (n for p in x['pous'] for n in p['networks']):
    self.nets.append(n)
    for c in n['cells']:self.cells.append(c);self.blobs[id(c)]=x['b'];self.ops+=[o for o in c['operands'] if o['index']!=65535]
 def donor(self,tag,sub):
  return next(o for o in self.ops if o.get('tag')==tag and o.get('sub')==sub)
 def note(self,value,info,role,symbol=None):
  self.uses.append(dict(value=str(value),role=role,span=span(info),symbol=symbol))
 def symbol_operand(self,name,index):
  op=copy.deepcopy(next(o for o in self.ops if o.get('tag')=='0203' and o.get('sub')=='000100'))
  r=bytearray.fromhex(op['raw']);struct.pack_into('<H',r,0,index);op.update(index=index,raw=r.hex(),value=name)
  require(len(name.encode('cp936'))<=23,f'符号名 {name} 超过23字节')
  return op
 def operand(self,value,kind,index,role='read'):
  const=type(value)==int or (isinstance(value,str) and HEX.fullmatch(value) is not None)
  if kind in ('byte_in','dword_in'):  # MOV_B / MOV_DW IN: an address, or a constant (decimal or hex) as in sample32q
   if const:self.mov_const=True
   kind={'byte_in':('ubyte','byte'),'dword_in':('udword','dword')}[kind][0 if const else 1]
  hx=HEX.fullmatch(value) if isinstance(value,str) else None
  if hx:
   require(kind in HEX_KINDS,f'这个参数不能写十六进制常数 {value}')
   width,lo,top=HEX_KINDS[kind];v=int(hx[1],16)
   require(lo<=v<=top,f'十六进制常数 {value} 超出范围（16#{lo:X} 至 16#{top:X}）')
   sub='04'+width+'01';tag='0003';number=v if v<2**31 else v-2**32;self.hex_used=True
   return self._make_op(tag,sub,number,index)
  if kind=='one':require(type(value)==int and value==1,'N当前仅支持1');sub='010101';tag='0003';number=value
  elif kind in ('preset','word_int') and type(value)==int:
   require((0 if kind=='preset' else -32768)<=value<=32767,'整数超出范围')
   sub=(('010201' if value<=255 else '010401') if kind=='preset' else '020401');tag='0003';number=value
  elif kind in ('ubyte','uword','udword') and type(value)==int:
   # unsigned constant of a CALL pin, sized by its value like the official MBUS_CTRL/MBUS_MSG calls
   # (Port 0 / Slave 1 -> 010101, Parity 2 -> 010201, Timeout 1000 / Baud 9600 / Addr 40100 -> 010401); above 65535 -> 010801 (A1_NAMED_CALL_CONST_V1 compiled)
   top={'ubyte':255,'uword':65535,'udword':2**32-1}[kind]
   require(0<=value<=top,f'常数须为 0 至 {top} 的整数')
   sub='010101' if value<=1 else '010201' if value<=255 else '010401' if value<=65535 else '010801'
   tag='0003';number=value if value<2**31 else value-2**32
  elif kind=='shift' and type(value)==int:
   require(0<=value<=255,'N须为0至255整数');sub='010101' if value<=1 else '010201';tag='0003';number=value  # 1 as in the official sample
  elif kind=='shift':return self.operand(value,'byte',index,role)
  elif kind=='count':
   require(type(value)==int and 1<=value<=255,'N须为1至255整数');sub='010201';tag='0003';number=value
  elif kind=='dint' and type(value)==int:
   require(-2**31<=value<2**31,'DINT超出范围');sub='020801';tag='0003';number=value
  elif kind=='real' and type(value) in (int,float):
   require(math.isfinite(value),'REAL必须为有限数值')
   sub='070801';tag='0003';number=struct.unpack('<i',struct.pack('<f',value))[0]
  elif kind in ('timer','counter'):
   prefix='T' if kind=='timer' else 'C';match=re.fullmatch(prefix+r'([0-9]+)',str(value))
   if match is None and isinstance(value,str) and self.symbols.info(value) and self.symbols.info(value)['area']==prefix:
    info=self.symbols.info(value);self.note(value,info,role,value);return self.symbol_operand(value,index)
   require(match is not None,f'需要{prefix}地址');number=int(match[1]);require(number<=255,'地址超出范围')
   sub='000140' if kind=='timer' else '000180';tag='0103';self.note(value,dict(area=prefix,number=number),role)
  else:
   require(kind in KIND_SIZE,'不支持参数类型');size=KIND_SIZE[kind]
   require(isinstance(value,str),f'{kind}参数需要地址或符号，收到 {value!r}')
   if value.startswith('&'):  # pointer to a V byte (MBUS_MSG DataPtr &VB210 in A1): 01 + byte size + area, address = byte
    info=parse_address(value[1:]);require(kind=='dword' and info is not None and info['area']=='V' and info['size']==2,f'{value}：取地址只支持 &VB 地址，且只能用于 DWORD 参数')
    self.pointer_used=True;return self._make_op('0103','01'+info['sub'][2:],info['byte'],index)
   info=parse_address(value)
   if info is None and value in self.symbols.by_name:
    info=self.symbols.info(value);require(info is not None,f'符号 {value} 无地址')
    require(info['size']==size,f'符号 {value}({info["text"]}) 宽度与参数不符')
    require(role!='write' or info['area'] not in ('I','SM'),f'符号 {value} 指向只读区 {info["text"]}')
    self.note(value,info,role,value);return self.symbol_operand(value,index)
   label={1:'位(如V0.0/Q0.0/M0.0)',2:'字节(VB/IB/QB/MB)',4:'字(VW/IW/QW/MW)',8:'双字(VD/ID/QD/MD)'}[size]
   require(info is not None and info['size']==size,f'需要{label}地址或已定义符号，收到 {value}')
   require(role!='write' or info['area']!='I',f'{value} 是输入区，不能作为输出')
   sub=info['sub'];tag='0103';number=info['number'];self.note(value,info,role)
  return self._make_op(tag,sub,number,index)
 def _make_op(self,tag,sub,number,index):
  self.subs.add(sub)
  try:op=copy.deepcopy(self.donor(tag,sub))
  except StopIteration:
   op=copy.deepcopy(self.donor(tag,'000410' if tag=='0103' else '020401'))
   r=bytearray.fromhex(op['raw']);r[15:18]=bytes.fromhex(sub);op.update(raw=r.hex(),sub=sub)
  r=bytearray.fromhex(op['raw']);struct.pack_into('<H',r,0,index)
  struct.pack_into('<i' if tag=='0003' else '<I',r,18 if tag=='0003' else 21,number)
  op.update(index=index,raw=r.hex())
  op['value' if tag=='0003' else 'address']=number
  return op
 def emit(self,c,row,col,ops=None,typ=None,blob=None,label=None,label_at=0):
  blob=blob if blob is not None else self.blobs.get(id(c));c=copy.deepcopy(c)
  if ops is not None:c['operands']=ops
  if label is not None:c['labels'][label_at]['text']=label
  raw=bytearray(encode_cell(c,self.b if blob is None else blob));raw[1]=row;raw[2]=col;raw[9]=0
  if typ is not None:
   old=struct.unpack_from('<H',raw,5)[0];struct.pack_into('<H',raw,5,typ)
   if raw[8]==1 and raw[7]==old&0xFF:raw[7]=typ&0xFF  # box head cells repeat the type's low byte
  return bytes(raw)
 def cell_of(self,typ):
  """Library cell of a type, or (donor, True) from the nearest same-layout cell when none exists."""
  c=next((c for c in self.cells if c['type']==typ and (c['operands'] or typ in EDGE.values())),None)
  if c is not None:return c,False
  donor=176 if 170<=typ<=193 else 25 if typ in EDGE.values() else None
  require(donor is not None,f'单元类型 {typ} 没有模板');return next(c for c in self.cells if c['type']==donor),True
 def compare(self,left,op,right,row,col,kind=None):
  """Comparison contact (byte B, INT I, DINT D, REAL R). INT > and < against an integer stay rewritten to
  >= / <= (the officially compiled form); other combinations use the native >/< cells."""
  li=parse_address(left) or (self.symbols.info(left) if left in self.symbols.by_name else None)
  require(li is not None,f'比较左侧 {left} 不是地址或符号')
  fam={2:'B',4:'I',8:None}.get(li['size']);require(li['size'] in (2,4,8),f'比较左侧 {left} 须为字节、字或双字')
  if kind:require({'B':2,'I':4,'D':8,'R':8}[kind]==li['size'],f'比较类型 {kind} 与 {left} 宽度不符')
  hx=HEX.fullmatch(right) if isinstance(right,str) else None
  if hx:right=int(hx[1],16)
  fam=kind or fam or ('R' if type(right)==float else 'D')
  require(not (hx and fam=='R'),'REAL 比较不能写十六进制常数')
  if fam in ('I','B') and op in ('>','<') and type(right)==int:right,op=(right+1,'>=') if op=='>' else (right-1,'<=')
  typ=CMP_BASE[fam]+CMP_OPS.index(op)
  if hx and fam!='B':right='16#%X'%right
  if fam=='B':
   a=self.operand(left,'byte',0)
   if type(right)==int:
    require(0<=right<=255,'字节常量须0至255');b=copy.deepcopy(self.donor('0003','040201'));r=bytearray.fromhex(b['raw']);struct.pack_into('<H',r,0,1);struct.pack_into('<i',r,18,right);b.update(index=1,raw=r.hex(),value=right);self.subs.add('040201')
   else:b=self.operand(right,'byte',1)
  elif fam=='I':a=self.operand(left,'word',0);b=self.operand(right,'word_int',1)
  elif fam=='D':
   require(type(right)!=float,'DINT比较右侧不能是小数（REAL比较请写 >=R 等）');a=self.operand(left,'dword',0);b=self.operand(right,'dint',1)
  else:a=self.operand(left,'dword',0);b=self.operand(right,'real',1)
  c,derived=self.cell_of(typ)
  return self.emit(c,row,col,[a,b],typ if derived else None,label=op+fam if derived else None,label_at=2)
 def contact(self,condition,row,col):
  require(isinstance(condition,str),'条件须为地址字符串')
  if condition in EDGE:
   c,derived=self.cell_of(EDGE[condition])
   return self.emit(c,row,col,typ=EDGE[condition] if derived else None,label=condition if derived else None,label_at=2)
  m=re.fullmatch(r'\s*(\S+?)\s*(==|<>|>=|<=|>|<)(?:([BIDR])(?=\s))?\s*(\S+)\s*',condition)
  if m:
   right=int(m[4]) if re.fullmatch(r'-?[0-9]+',m[4]) else float(m[4]) if re.fullmatch(r'-?[0-9]+\.[0-9]*',m[4]) else m[4]
   return self.compare(m[1],m[2],right,row,col,m[3])
  nc=condition.startswith('!');value=condition[1:] if nc else condition
  c=next(c for c in self.cells if c['type']==20)
  if value=='SM0.0':
   # By its symbol when the project has one (Always_On, the compiled form). A project whose system symbol table was
   # deleted has none, and a symbol it can't resolve fails the compile (A1_NAMED_HEX_V1, 2026-10-31), so SM0.0 is then
   # written as the address itself, as Micro/WIN does (sample32q; the same bytes sit in the library).
   name=self.symbols.by_address.get('SM0.0')
   if name=='Always_On':op=copy.deepcopy(next(o for o in self.ops if o.get('tag')=='0203' and o.get('value')=='Always_On'))
   elif name:op=self.symbol_operand(name,0)
   else:op=copy.deepcopy(self.donor('0103','000100'));self.sm_address=True
  elif value.startswith('SM'):
   name=self.symbols.by_address.get(value);require(name is not None,f'{value} 需在符号表中有符号名才能使用')
   op=self.symbol_operand(name,0)
  elif re.fullmatch(r'[TC][0-9]+',value):op=self.operand(value,'timer' if value[0]=='T' else 'counter',0)
  elif value in self.symbols.by_name and self.symbols.info(value) and self.symbols.info(value)['area'] in ('T','C','SM'):
   info=self.symbols.info(value);require(info['size']==1,f'符号 {value} 不是位');self.note(value,info,'read',value);op=self.symbol_operand(value,0)
  else:op=self.operand(value,'vbit',0)
  # Micro/WIN draws a contact from its marker label: ' ' normally open, '/' normally closed (1187 native NC cells)
  return self.emit(c,row,col,[op],21 if nc else 20,label='/' if nc else None,label_at=2)
 # ---- enable layout: a list is a series, {"or": [branch, ...]} a parallel group ----
 def series(self,cond):
  s=cond if isinstance(cond,list) else [cond];require(s,'enable/分支不可为空')
  for e in s:
   if isinstance(e,dict):require(set(e)=={'or'} and isinstance(e['or'],list) and len(e['or'])>=2,'并联须写成 {"or": [分支1, 分支2, ...]}，至少两个分支')
   else:require(isinstance(e,str),f'条件须为地址字符串、P/N/NOT 或 {{"or": [...]}}，收到 {e!r}')
  require(not (isinstance(s[0],str) and s[0] in EDGE),f'{s[0]} 不能作为串联（或分支）的第一个条件')
  return s
 def height(self,e):
  return sum(self.height(b) for b in e['or']) if isinstance(e,dict) else max(self.height(x) for x in self.series(e)) if isinstance(e,list) else 1
 def box_filler(self,pin,row,col):
  """Blank box row under a parallel input (sample32o): a copy of a non-head pin row with its pin name cleared,
  subtype 2 and bytes 7/11 zero."""
  c=copy.deepcopy(pin)
  for lab in c['labels']:lab['text']='';lab['status']=0
  raw=bytearray(self.emit(c,row,col,blob=self.blobs.get(id(pin))));raw[7]=0;raw[8]=2;raw[11]=0
  return bytes(raw)
 def width(self,e):
  return max(self.width(b) for b in e['or']) if isinstance(e,dict) else sum(self.width(x) for x in self.series(e)) if isinstance(e,list) else 1
 def place(self,cond,row,col,W,out,vert):
  """Lay a series out in W columns. A shorter branch keeps its contacts on the left and is padded with wire
  cells on the right, as Micro/WIN lays it out (it re-laid the template's network 30 so on saving, a vertical
  line then sits on the last wire; compiled)."""
  s=list(self.series(cond));s+=[None]*(W-sum(self.width(e) for e in s))
  c=col;first=prev=None;h=1
  for k,e in enumerate(s):
   if isinstance(e,dict):
    w=self.width(e);r=row;ins=set();outs=set()
    for branch in e['or']:
     i,o,bh=self.place(branch,r,c,w,out,vert);ins|=i;outs|=o;r+=bh
    hh=r-row
   else:w=hh=1;ins=outs={row};out.append((row,c,e))
   if k==0:first=ins
   else:self.node(c-1,prev|ins,vert)
   prev=outs;c+=w;h=max(h,hh)
  return first,prev,h
 @staticmethod
 def node(edge,rows,vert):
  """Vertical line on the right edge of column `edge` joining rows (2 top, 3 through, 1 bottom)."""
  if len(rows)<2:return
  lo,hi=min(rows),max(rows)
  for r in range(lo,hi+1):
   require((r,edge) not in vert,'并联布局冲突');vert[(r,edge)]=2 if r==lo else 1 if r==hi else 3
 def conditions(self,cond,row=0,start=0):
  """Contacts for an enable. Returns (cells, width, multi): multi means the last column ends in a
  vertical line, so a box caller puts a wire cell before the box (as official networks do)."""
  s=self.series(cond);W=self.width(s);out=[];vert={}
  _,outs,_=self.place(s,row,start,W,out,vert);self.node(start+W-1,outs,vert)
  line=next(c for c in self.cells if c['type']==1 and c['subtype']==5)
  empty=next(c for c in self.cells if c['type']==0 and c['subtype']==0)
  cells={(r,c):bytearray(self.emit(line,r,c) if e is None else self.contact(e,r,c)) for r,c,e in out}
  for (r,c),flag in vert.items():
   if (r,c) not in cells:cells[(r,c)]=bytearray(self.emit(empty,r,c))
   cells[(r,c)][9]=flag
  return [bytes(cells[k]) for k in sorted(cells)],W,len(outs)>1
 def build(self,item):
  self.uses=[]
  if isinstance(item,str):
   words=shlex.split(item);require(words and words.pop(0)=='instruction','文本行须以instruction开头');name=words.pop(0);require(len(words)%2==0,'命名参数缺值');pairs=list(zip(words[::2],words[1::2]));require(len(dict(pairs))==len(pairs),'重复命名参数');item={'instruction':name,**dict(pairs)}
   for key in list(item):
    if re.fullmatch(r'-?[0-9]+',str(item[key])):item[key]=int(item[key])
    elif re.fullmatch(r'-?[0-9]+\.[0-9]*',str(item[key])):item[key]=float(item[key])
  name=item.get('instruction')
  if name=='CALL':return self.call(item)
  require(name in SPECS,f'未知指令 {name}')
  typ,params=SPECS[name];counter=name in ('CTU','CTD','CTUD')
  dtyp=SPECS[DERIVED[name]][0] if name in DERIVED else typ
  controls=['CU','R'] if name=='CTU' else ['CD','LD'] if name=='CTD' else ['CU','CD','R'] if name=='CTUD' else []
  allowed=set(params)|{'instruction','enable','edge','comment','title'}|set(controls)|set(LATCH_INPUTS.get(name,()))
  require(not set(item)-allowed,f'未知参数 {sorted(set(item)-allowed)}')
  require(set(params)<=set(item),f'缺少参数 {sorted(set(params)-set(item))}')
  require(set(controls)<=set(item),f'缺少输入条件 {controls}')
  latch=LATCH_INPUTS.get(name)
  if latch:
   require('enable' not in item and not item.get('edge'),f'{name} 用 {latch[0]}/{latch[1]} 两个输入条件，不用enable/edge')
   require(set(latch)<=set(item),f'{name} 缺少输入条件 {list(latch)}');allowed|=set(latch)
   require(not set(item)-allowed,f'未知参数 {sorted(set(item)-allowed)}')
  elif not counter:require('enable' in item,'缺少enable')
  require(type(item.get('edge',False))==bool,'edge须为布尔值')
  if counter:require(not item.get('edge'),'计数器使用各输入自身的边沿语义，不接受edge')
  main=next(c for c in self.cells if c['type']==dtyp and c['operands'] and (dtyp<100 or c['subtype']==1))
  # Select only the target block column and its real continuation rows.
  net=next(n for n in self.nets if any(c is main for c in n['cells']))
  selected=[c for c in net['cells'] if c['type']==dtyp and c['col']==main['col'] and c['row']>=main['row']]
  if typ<100:selected=[main]
  else:
   stop=next((c['row'] for c in selected[1:] if c['operands']),None)
   if stop is not None:selected=[c for c in selected if c['row']<stop]
  expected_rows=len(controls) if counter else 2 if latch else 1
  require(sum(c['subtype']==1 for c in selected)==expected_rows if typ>=100 else True,'模板多输入结构不匹配')
  bindings={idx:self.operand(item[key],kind,idx,'write' if key in ('OUT','T','C') else 'read') for key,(idx,kind) in params.items()}
  extra={}
  if name in TIMER_RANGES:
   t=item['T'];m=re.fullmatch(r'T([0-9]+)',str(t));number=int(m[1]) if m else self.symbols.info(t)['number']
   require(any(lo<=number<=hi for lo,hi in TIMER_RANGES[name]),f'{name} 不能用 T{number}：TONR 只能用 T0–T31、T64–T95；TON/TOF 只能用 T32–T63、T96–T255')
   extra['time_base_ms']=time_base(name,number)
  inputs=latch or (controls if counter and 'enable' not in item else None)
  if inputs:
   # official sample (sample30): each input row is a series of contacts, padded with wires, then one wire before the box.
   # An input may also be parallel ({"or": [...]}, sample32o): the box grows a blank row under that input's pin for each
   # extra branch row, and the later pins and the tail rows move down. Counters take this form when written without enable.
   rows=[]
   for key in inputs:
    try:rows.append(self.series(item[key]))
    except ConfigError as exc:raise ConfigError(f'{name} 的 {key}：{exc}') from exc
   heights=[self.height(r) for r in rows]
   col=max(self.width(r) for r in rows);wire=next(c for c in self.cells if c['type']==1 and c['subtype']==5);cells=[];starts=[];at=0
   for cond,h in zip(rows,heights):
    contacts,_,_=self.conditions(cond,at);cells+=contacts
    cells+=[self.emit(wire,at,k) for k in range(self.width(cond),col+1)]
    starts.append(at);at+=h
   col+=1
   pins=[c for c in selected if c['subtype']==1];tail=[c for c in selected if c['subtype']!=1]
   require(len(pins)==len(inputs) and [c['row']-main['row'] for c in pins]==list(range(len(pins))),'模板多输入结构不匹配')
   for c,start,h in zip(pins,starts,heights):
    cells.append(self.emit(c,start,col,[bindings.get(o['index'],o) for o in c['operands']]))
    cells+=[self.box_filler(pins[1],start+k,col) for k in range(1,h)]
   for c in tail:cells.append(self.emit(c,at+c['row']-main['row']-len(pins),col,[bindings.get(o['index'],o) for o in c['operands']]))
   if latch:cells.append(self.emit(next(c for c in self.cells if c['type']==0 and c['subtype']==7),0,col+1))
   cells.sort(key=lambda r:(r[1],r[2]));require(len({(r[1],r[2]) for r in cells})==len(cells),'网络单元坐标重叠')
   return cells,dict(instruction=name,parameters=item,cell_types=sorted(set(struct.unpack_from('<H',c,5)[0] for c in cells)),parallel=any(c[9] for c in cells),
                     box_parallel_input=any(h>1 for h in heights),counter_no_enable=bool(counter),uses=self.uses,**extra)
  cond=item['enable'];conditions=cond if isinstance(cond,list) else [cond];require(conditions,'enable不可为空')
  if counter:require(len(conditions)==1 and isinstance(conditions[0],str) and conditions[0] not in EDGE,'计数器enable仅支持一个普通条件（不支持并联/P/N）')
  if item.get('edge'):conditions=conditions+['P']
  cells=[];col=self.width(conditions)+(1 if counter else 0)
  for row in range(expected_rows):
   contacts,_,multi=self.conditions(conditions,row);cells+=contacts
   if counter:cells.append(self.contact(item[controls[row]],row,len(conditions)))
  if multi and typ>=100:  # official: a wire between a merge line and a box; coils sit right after the merge
   cells.append(self.emit(next(c for c in self.cells if c['type']==1 and c['subtype']==5),0,col));col+=1
  for c in selected:
   ops=[bindings.get(o['index'],o) for o in c['operands']]
   head=name in DERIVED and c['subtype']==1
   cells.append(self.emit(c,c['row']-main['row'],col,ops,typ if name in DERIVED else None,label=name if head else None))
  if main['subtype']==1 and not counter and typ not in (500,501,502):
   arrow=next(c for c in self.cells if c['type']==0 and c['subtype']==7)
   cells.append(self.emit(arrow,0,col+1))
  cells.sort(key=lambda r:(r[1],r[2]))
  require(len({(r[1],r[2]) for r in cells})==len(cells),'网络单元坐标重叠')
  return cells,dict(instruction=name,parameters=item,cell_types=sorted(set(struct.unpack_from('<H',c,5)[0] for c in cells)),
                    parallel=any(c[9] for c in cells),uses=self.uses,**extra)

class Kept:
 """A piece copied from an existing call network: 'band' = the contacts of EN or of one power-flow input
 (cells with rows relative to the band top, width), 'op' = the operand on one pin. Never comes from JSON."""
 def __init__(self,kind,data,col=0):self.kind=kind;self.data=data;self.col=col  # col: box column of the network it came from
 def __repr__(self):return '原有接线'
 def at(self,where):
  if self.kind=='band':
   cells,w=self.data;out=[]
   for raw in cells:raw=bytearray(raw);raw[1]+=where;out.append(bytes(raw))
   return out,w,False
  op=copy.deepcopy(self.data);r=bytearray.fromhex(op['raw']);struct.pack_into('<H',r,0,where);op.update(index=where,raw=r.hex());return op
def find_calls(d,name):
 """(POU index, 1-based network) of every network holding a call box of subroutine `name`."""
 return [(pi,ni) for pi,q in enumerate(d['pous']) for ni,n in enumerate(q['networks'],1)
         if any(c['type']==1001 and c['labels'] and c['labels'][0]['text']==name for c in n['cells'])]
def read_call(d,pi,ni):
 """Take an existing call network apart in the tool's call layout (sample32b–32g): EN and every power-flow
 input are bands of contacts (copied as they are, minus the wires that pad them up to the box), the pins are
 operands of the head cell. Returns a CALL item made of Kept pieces; the caller checks it rebuilds the network."""
 b=d['b'];ps=d['pous'];n=ps[pi]['networks'][ni-1];where=f'{ps[pi]["name"] or "MAIN"} 网络 {ni}'
 boxes=[c for c in n['cells'] if c['type']==1001];require(boxes,f'{where} 没有调用框')
 name=boxes[0]['labels'][0]['text'];p=next((q for q in ps[1:] if q['name']==name),None);require(p is not None,f'{where} 调用的 {name} 不是子程序')
 C=boxes[0]['col']
 require(all(c['col']==C for c in boxes) and boxes[0]['row']==0 and len({c['row'] for c in boxes})==len(boxes),f'{where} 不是单个调用框')
 require(sum(c['labels'][0]['text']==name for c in boxes)==1,f'{where} 含多个调用框')
 k=ps.index(p);_,rows=param_rows(b,p,ps[k+1]['offset'] if k+1<len(ps) else len(b))
 params=[r for r in rows[1:] if r['kind']=='var' and r['sec']<3];flow=[r for r in params if r['flow']];rest=[r for r in params if not r['flow']]
 tops=sorted(c['row'] for c in boxes if c['subtype']==1)  # head and power-flow rows are head cells, pin and filler rows continuation cells
 require(tops and tops[0]==0 and len(tops)==1+len(flow),f'{where} 的调用框行数和 {name} 的能流输入数对不上（调用框可能已失效，请先在 Micro/WIN 里改好）')
 for t,r in zip(tops[1:],flow):
  c=next(c for c in boxes if c['row']==t);require(c['labels'][2]['text']==r['name'],f'{where} 的能流输入 {c["labels"][2]["text"]} 和 {name} 的参数 {r["name"]} 对不上')
 others=[c for c in n['cells'] if c['type']!=1001];require(all(c['col']<C for c in others),f'{where} 调用框右边还有元件，不是单独的调用段')
 bands=[]
 for j,t in enumerate(tops):
  bottom=tops[j+1] if j+1<len(tops) else 1<<16
  mine={(c['row'],c['col']):c for c in others if t<=c['row']<bottom};w=C
  while w>0 and (t,w-1) in mine and mine[(t,w-1)]['type']==1 and mine[(t,w-1)]['subtype']==5 and b[mine[(t,w-1)]['offset']+9]==0:w-=1
  cells=[bytearray(b[c['offset']:c['end']]) for (r,col),c in sorted(mine.items()) if not (r==t and col>=w)]
  for raw in cells:raw[1]-=t
  bands.append(Kept('band',([bytes(x) for x in cells],w),C))
 ops=boxes[0]['operands']
 require(len(ops)==((1+len(flow)+len(rest)) if rest else 0),f'{where} 调用框的操作数个数和 {name} 的参数对不上（调用框可能已失效）')
 binds={r['name']:bands[j+1] for j,r in enumerate(flow)}
 binds.update({r['name']:Kept('op',ops[1+len(flow)+j]) for j,r in enumerate(rest)})
 return dict(instruction='CALL',pou=name,enable=bands[0],bindings=binds),dict(title=n['title'],comment=n['comment'])
def norm_cells(d,n,pin_number=False):
 """Cell bytes of a network with blank labels' status unified (Micro/WIN writes 0 or 1, both compile).
 pin_number: also ignore byte 7 of call-box continuation cells (0 in MBUS_CTRL, the subroutine number in
 official_inout_params; both officially compiled)."""
 out=[]
 for c in n['cells']:
  c=copy.deepcopy(c)
  for l in c['labels']:
   if not l['text']:l['status']=1
  raw=bytearray(encode_cell(c,d['b']))
  if pin_number and c['type']==1001 and c['subtype']==2:raw[7]=0
  out.append(bytes(raw))
 return out
def call_labels(name,params):
 """Labels of a call box as Micro/WIN draws them: head row (name, EN), then 3 pins per row,
 IN and IN_OUT on the left, OUT on the right. Power-flow inputs (BOOL right after EN) each get their own
 row between the head and the pins, like MBUS_CTRL's Mode. The last cell's byte 11 is 9 for a head or
 power-flow row, 3 x pins used for a pin row. Returns [(labels, byte10, byte11)] per cell."""
 flow=[r['name'] for r in params if r.get('flow')];params=[r for r in params if not r.get('flow')]
 left=[r['name'] for r in params if r['sec']<2];right=[r['name'] for r in params if r['sec']==2]
 n=max(-(-len(left)//3),-(-len(right)//3))
 out=[([(name,1),('',1),('EN',512),('',1),('',1),('',1)],2,0)]
 out+=[([('',1),('',1),(f,512),('',1),('',1),('',1)],0,0) for f in flow]
 if not n:out[-1]=(out[-1][0],out[-1][1],9)
 for j in range(n):
  labels=[];used=0
  for k in range(3*j,3*j+3):
   # with no left pin in the slot, the OUT label takes the slot's first position (sample32e: OU8)
   if k<len(left):labels+=[(left[k],512),(right[k],514) if k<len(right) else ('',1)]
   else:labels+=[(right[k],514) if k<len(right) else ('',1),('',1)]
   if k<len(left) or k<len(right):used=k-3*j+1
  out.append((labels,0,3*used if j==n-1 else 0))
 return out
def _call(self,item):
 """Call a subroutine from a new MAIN network: enable contacts, a wire, then the call box (layout of sample33)."""
 require(not set(item)-{'instruction','pou','enable','bindings','title','comment'},f'CALL 未知参数 {sorted(set(item)-{"instruction","pou","enable","bindings","title","comment"})}')
 require('enable' in item and 'pou' in item,'CALL 须给 pou 和 enable')
 require(self.project is not None,'CALL 只能写在 instructions（追加到 MAIN 末尾）或 edit_networks 的 replace 里')
 d=self.project;ps=d['pous'];b=d['b']
 p=next((q for q in ps[1:] if q['name']==item['pou']),None);require(p is not None and b[p['offset']+1]==233,f'找不到子程序 {item["pou"]}')
 k=ps.index(p);_,rows=param_rows(b,p,ps[k+1]['offset'] if k+1<len(ps) else len(b))
 require(k!=self.project_pou,f'{p["name"]} 不能调用它自己')
 number=struct.unpack_from('<H',b,p['offset']+5)[0];require(number<256,'子程序编号超出范围')
 params=[r for r in rows[1:] if r['kind']=='var' and r['sec']<3]
 flow=[r for r in params if r['flow']];rest=[r for r in params if not r['flow']]
 binds=item.get('bindings',{});require(isinstance(binds,dict),'bindings须为对象 {参数名: 地址/符号/常数}')
 names=[r['name'] for r in params]
 require(set(binds)==set(names),f'{p["name"]} 的 bindings 须正好给出 {names}'+(f'，缺 {[n for n in names if n not in binds]}' if set(names)-set(binds) else '')+(f'，多出 {sorted(set(binds)-set(names))}' if set(binds)-set(names) else ''))
 if self.call_cells is None:
  x=decode(CALL_DONOR);n=x['pous'][0]['networks'][8]
  head=next(c for c in n['cells'] if c['type']==1001 and c['subtype']==1);cont=next(c for c in n['cells'] if c['type']==1001 and c['subtype']==2)
  local=next(o for c in n['cells'] for o in c['operands'] if o.get('sub')=='020200')  # #TESTstr
  self.call_cells=(head,cont,x['b'],local)
 head,cont,blob,_=self.call_cells
 require(head['operands'][0]['index']==65535,'调用模板首操作数不是连线')
 # EN and each power-flow input take a wire operand, then pins are numbered after them (MBUS_CTRL/MBUS_MSG);
 # with no pin parameters there are no operands at all (sample32b, test2026)
 ops=[copy.deepcopy(head['operands'][0]) for _ in range(1+len(flow))] if rest else []
 for i,r in enumerate(rest,1+len(flow)):
  v=binds[r['name']];role=CALL_ROLE[r['sec']]
  if isinstance(v,Kept):require(v.kind=='op',f'{r["name"]} 原来是能流输入，加参数后不再是，暂不支持');ops.append(v.at(i));continue
  require(not (r['type']=='STRING' and r['sec']==0) or self.project_pou==0,f'参数 {r["name"]}：STRING 输入目前只能在 MAIN 里的调用中绑 MAIN 临时变量')
  if r['type']=='STRING' and r['sec']==0:ops.append(self.local_operand(v,i));continue
  if isinstance(v,str) and v.startswith('#'):ops.append(self.local_operand(v,i,r['type']));continue
  require(r['type'] in CALL_KIND,f'参数 {r["name"]} 是 {r["type"]} 类型，暂不支持绑定')
  require(role=='read' or isinstance(v,str),f'参数 {r["name"]} 是 {["IN","IN_OUT","OUT"][r["sec"]]}，须绑定地址或符号，不能是常数')
  kind=CALL_KIND[r['type']]
  if type(v)==int and r['type'] in ('BYTE','WORD','DWORD'):kind='u'+r['type'].lower()
  try:ops.append(self.operand(v,kind,i,role))
  except (ValueError,KeyError) as exc:raise ConfigError(f'参数 {r["name"]}（{r["type"]}）：{exc}') from exc
 wire=next(c for c in self.cells if c['type']==1 and c['subtype']==5)
 if flow:  # sample32b / MBUS_MSG: one row of series contacts per input, padded with wires, one wire before the box
  # EN and every power-flow input is a band of rows: contacts as for any enable (series or parallel), padded with
  # wires on its top row up to the box. Each input's box row sits at the top of its band; the rows a taller band
  # takes are blank pin rows in the box, except under the last input, whose extra rows are the pin rows
  # (sample32c: EN parallel; sample32d: EN, test and test3 each 2-way parallel, test3's second row = first pin row).
  bands=[item['enable']]
  for r in flow:
   cond=binds[r['name']]
   require(not isinstance(cond,Kept) or cond.kind=='band',f'{r["name"]} 原来不是能流输入，加参数后变成了能流输入，暂不支持')
   require(isinstance(cond,(str,list,dict,Kept)),f'{r["name"]} 是能流输入，须绑定触点条件（地址字符串、串联列表或并联 {{"or": [...]}}）');bands.append(cond)
  built=[];top=0
  for k,cond in enumerate(bands):
   try:contacts,w,_=cond.at(top) if isinstance(cond,Kept) else self.conditions(cond,top)
   except ConfigError as exc:raise ConfigError(f'{"enable" if k==0 else flow[k-1]["name"]}：{exc}') from exc
   built.append((top,contacts,w));top=max((c[1] for c in contacts),default=top)+1
  # a kept band keeps its box column (wires drawn longer, or none: official samples put the box right after the
  # contact or on a bare wire); new bands need at least one wire before the box
  kinds=[item['enable']]+[binds[r['name']] for r in flow]
  W=max([w if not isinstance(k,Kept) else k.col-1 for k,(_,_,w) in zip(kinds,built)]+[w-1 for _,_,w in built]);cells=[];tops=[t for t,_,_ in built]
  for t,contacts,w in built:cells+=list(contacts)+[self.emit(wire,t,k) for k in range(w,W+1)]
 else:
  if isinstance(item['enable'],Kept):
   contacts,w,_=item['enable'].at(0);W=max(w-1,item['enable'].col-1);cells=list(contacts)+[self.emit(wire,0,k) for k in range(w,W+1)]
  else:
   contacts,W,_=self.conditions(item['enable']);cells=list(contacts)+[self.emit(wire,0,W)]
  tops=[0]
 labels_=call_labels(p['name'],params);boxes=[]
 for k,t in enumerate(tops):boxes+=[([('',1)]*6,0,0)]*(t-len(boxes))+[labels_[k]]
 boxes+=labels_[len(tops):]
 for j,(labels,b10,b11) in enumerate(boxes):
  flowrow=j in tops
  c=copy.deepcopy(head if flowrow else cont)
  for l,(text,status) in zip(c['labels'],labels):l['text']=text;l['status']=status
  raw=bytearray(self.emit(c,j,W+1,ops if j==0 else [],blob=blob));raw[7]=number if flowrow else 0;raw[10]=b10;raw[11]=b11;cells.append(bytes(raw))  # head and power-flow rows carry the number, pin and filler rows 0 (MBUS_CTRL, A1_DIAG_FIXED, sample32c)
 cells.sort(key=lambda r:(r[1],r[2]));require(len({(r[1],r[2]) for r in cells})==len(cells),'网络单元坐标重叠')
 return cells,dict(instruction='CALL',parameters=item,pou=p['name'],number=number,cell_types=sorted(set(struct.unpack_from('<H',c,5)[0] for c in cells)),
                   parallel=any(c[9] for c in cells),uses=self.uses)
Library.call=_call
def _local_operand(self,value,index,typ='STRING'):
 """A MAIN TEMP variable as a call actual. STRING input: sample33 (#TESTstr, sub 020200);
 other types: sample32d (#test8 REAL on IN_OUT and OUT, sub 000200, otherwise the same bytes). Types must match.
 In a call inside a subroutine, "#X" is that subroutine's own parameter or TEMP, same bytes (sample32k: #test)."""
 require(isinstance(value,str),'STRING 参数须绑定 MAIN 的临时变量名（如 "#T_STR"）')
 name=value[1:] if value.startswith('#') else value
 if self.project_pou:
  ps=self.project['pous'];q=ps[self.project_pou];k=self.project_pou
  _,rows=param_rows(self.project['b'],q,ps[k+1]['offset'] if k+1<len(ps) else len(self.project['b']))
  r=next((r for r in rows[1:] if r['kind']=='var' and r['name']==name),None)
  require(r is not None,f'{q["name"]} 里没有参数或临时变量 {name}')
  require(r['type']==typ,f'{q["name"]} 的 {name} 是 {r["type"]}，参数要 {typ}，类型须一致');self.sbr_locals=True
 else:
  _,rows=main_temps(self.project['b'],self.project['pous'][0])
  r=next((r for r in rows if r['kind']=='var' and r['name']==name),None)
 if self.project_pou:pass
 elif typ=='STRING':
  require(r is not None and r['main_type']=='DWORD',f'STRING 参数须绑定 MAIN 的 DWORD 临时变量，MAIN 里没有 DWORD 变量 {name}（可用 main_temps 新建）')
  # a plain DWORD temp (90 00) may take a STRING input too; its row is left as it is (user, 2026-10-31)
  if not r['str_form']:self.plain_string=True
 else:
  require(r is not None,f'MAIN 里没有临时变量 {name}（可用 main_temps 新建）')
  require(r.get('main_type')==typ,f'MAIN 临时变量 {name} 是 {r.get("main_type")}，参数要 {typ}，类型须一致')
 op=copy.deepcopy(self.call_cells[3]);r_=bytearray.fromhex(op['raw']);struct.pack_into('<H',r_,0,index)
 sub='020200' if typ=='STRING' else '000200';require(r_[15:18].hex()=='020200','临时变量操作数模板未知');r_[15]=int(sub[:2],16)
 op.update(index=index,raw=r_.hex(),value=name,sub=sub)
 require(len(name.encode('cp936'))<=23,'变量名过长');self.subs.add(sub);return op
Library.local_operand=_local_operand

# ---------------- business templates ----------------
def _ins(name,enable,**kw):return dict(instruction=name,enable=enable,**kw)

def _keys(cfg,required,optional=()):
 require(set(required)<=set(cfg),f'业务模板 {cfg.get("template")} 缺少 {sorted(set(required)-set(cfg))}')
 require(not set(cfg)-set(required)-set(optional)-{'template'},f'业务模板 {cfg.get("template")} 未知参数 {sorted(set(cfg)-set(required)-set(optional)-{"template"})}')

def business_start_stop_alarm(cfg):
 required={'start','stop','fault','done','reset','running','alarm','timer','timeout_ticks','count','status'}
 optional={'power_on_init','start_edge'}
 if 'template' in cfg:_keys(cfg,required,optional)
 else:require(required<=set(cfg) and not set(cfg)-required-optional,f'business参数须为 {sorted(required)}，可选 {sorted(optional)}')
 s,t,f,d,r,run,a,timer,pt,count,status=(cfg[k] for k in ('start','stop','fault','done','reset','running','alarm','timer','timeout_ticks','count','status'))
 require(len({run,a,count,status})==4,'业务输出地址不得重复')
 mode=cfg.get('start_edge','combined');require(mode in ('combined','button'),'start_edge须为combined或button')
 # combined: edge after all permissives (V2 compiled form). button: edge right after start,
 # so a start held while blocked does not start the machine once the block clears.
 start=_ins('SET',[s,'!'+t,'!'+f,'!'+a,'!'+d],OUT=run,N=1,edge=True) if mode=='combined' else _ins('SET',[s,'P','!'+t,'!'+f,'!'+a,'!'+d],OUT=run,N=1)
 init=[_ins('RESET','SM0.1',OUT=run,N=1),_ins('RESET','SM0.1',OUT=a,N=1)] if cfg.get('power_on_init') else []
 # Reset alarm first; active fault/timer then wins. Start uses P and alarm interlock.
 return init+[
  _ins('RESET',r,OUT=a,N=1),
  start,
  _ins('RESET',t,OUT=run,N=1),_ins('RESET',f,OUT=run,N=1),_ins('RESET',d,OUT=run,N=1),
  _ins('TON',[run,'!'+d],T=timer,PT=pt),
  _ins('SET',timer,OUT=a,N=1),_ins('SET',f,OUT=a,N=1),_ins('RESET',a,OUT=run,N=1),
  _ins('INC_W',run,IN=count,OUT=count,edge=True),
  _ins('MOV_W','SM0.0',IN=0,OUT=status),_ins('MOV_W',run,IN=1,OUT=status),_ins('MOV_W',a,IN=2,OUT=status)
 ]

def business_start_stop(cfg):
 """Two-button start/stop with optional fault interlock."""
 _keys(cfg,{'start','stop','output'},{'fault','power_on_init'})
 block=['!'+cfg['stop']]+(['!'+cfg['fault']] if cfg.get('fault') else [])
 out=[_ins('RESET','SM0.1',OUT=cfg['output'],N=1)] if cfg.get('power_on_init') else []
 out+=[_ins('SET',[cfg['start'],'P']+block,OUT=cfg['output'],N=1),_ins('RESET',cfg['stop'],OUT=cfg['output'],N=1)]
 if cfg.get('fault'):out.append(_ins('RESET',cfg['fault'],OUT=cfg['output'],N=1))
 return out

def business_fwd_rev(cfg):
 """Forward/reverse with mutual interlock: one direction must stop before the other starts."""
 _keys(cfg,{'forward','reverse','stop','forward_out','reverse_out'},{'fault','power_on_init'})
 fo,ro=cfg['forward_out'],cfg['reverse_out'];require(fo!=ro,'正反转输出不得相同')
 block=['!'+cfg['stop']]+(['!'+cfg['fault']] if cfg.get('fault') else [])
 out=[_ins('RESET','SM0.1',OUT=fo,N=1),_ins('RESET','SM0.1',OUT=ro,N=1)] if cfg.get('power_on_init') else []
 out+=[_ins('SET',[cfg['forward'],'P']+block+['!'+ro,'!'+cfg['reverse']],OUT=fo,N=1),
       _ins('SET',[cfg['reverse'],'P']+block+['!'+fo,'!'+cfg['forward']],OUT=ro,N=1),
       _ins('RESET',cfg['stop'],OUT=fo,N=1),_ins('RESET',cfg['stop'],OUT=ro,N=1)]
 if cfg.get('fault'):out+=[_ins('RESET',cfg['fault'],OUT=fo,N=1),_ins('RESET',cfg['fault'],OUT=ro,N=1)]
 return out

def business_flash(cfg):
 """Alarm lamp: flashes with the clock while unacknowledged, steady after ack, off when alarm clears."""
 _keys(cfg,{'alarm','lamp'},{'ack','ack_memory','clock'})
 clock=cfg.get('clock','SM0.5');lamp=cfg['lamp'];alarm=cfg['alarm']
 require(('ack' in cfg)==('ack_memory' in cfg),'ack与ack_memory须同时提供')
 out=[]
 if cfg.get('ack'):out+=[_ins('SET',[alarm,cfg['ack']],OUT=cfg['ack_memory'],N=1),_ins('RESET','!'+alarm,OUT=cfg['ack_memory'],N=1)]
 out+=[_ins('RESET','SM0.0',OUT=lamp,N=1),_ins('SET',[alarm,clock],OUT=lamp,N=1)]
 if cfg.get('ack'):out.append(_ins('SET',[alarm,cfg['ack_memory']],OUT=lamp,N=1))
 return out

def business_sequence(cfg):
 """Step sequencer in one INT word: 0 idle, 1..n steps. One transition per scan."""
 _keys(cfg,{'step','start','steps'},{'reset','loop','power_on_init'})
 step=cfg['step'];steps=cfg['steps'];require(isinstance(steps,list) and 1<=len(steps)<=100,'steps须为1至100项')
 outputs=[s.get('output') for s in steps if s.get('output')];require(len(outputs)==len(set(outputs)),'各步输出不得重复（双线圈）')
 out=[_ins('MOV_W','SM0.1',IN=0,OUT=step)] if cfg.get('power_on_init') else []
 # Transitions run from the last step backwards so a step advances at most once per scan.
 for i in range(len(steps),0,-1):
  s=steps[i-1];require(isinstance(s,dict) and 'when' in s and not set(s)-{'when','output'},f'第{i}步须含when，可选output')
  when=s['when'] if isinstance(s['when'],list) else [s['when']]
  target=(1 if cfg.get('loop') else 0) if i==len(steps) else i+1
  out.append(_ins('MOV_W',[f'{step} == {i}']+when,IN=target,OUT=step))
 out.append(_ins('MOV_W',[f'{step} == 0',cfg['start'],'P'],IN=1,OUT=step))
 if cfg.get('reset'):out.append(_ins('MOV_W',cfg['reset'],IN=0,OUT=step))
 for i,s in enumerate(steps,1):
  if s.get('output'):out.append(_ins('COIL',f'{step} == {i}',OUT=s['output']))
 return out

TEMPLATES={'start_stop_alarm':business_start_stop_alarm,'start_stop':business_start_stop,'fwd_rev':business_fwd_rev,'flash':business_flash,'sequence':business_sequence}

def business(cfg):
 if isinstance(cfg,dict) and 'template' not in cfg:return business_start_stop_alarm(cfg)
 jobs=cfg if isinstance(cfg,list) else [cfg];items=[]
 for job in jobs:
  require(isinstance(job,dict) and job.get('template') in TEMPLATES,f'业务模板须为 {sorted(TEMPLATES)}')
  items+=TEMPLATES[job['template']](job)
 return items

# ---------------- project edits ----------------
def append(source,out,items,lib,header=None,pou=0):
 """Append LAD networks after the last network of one POU (0 = MAIN; a subroutine has the same network list layout)."""
 raw=source.read_bytes();d=decode(source);b=d['b'];main=d['pous'][pou];label=main['name'] if pou else 'MAIN'
 require(struct.unpack_from('<I',raw,108)[0]==len(b),'容器长度不匹配')
 require(main['networks'] and struct.unpack_from('<H',b,main['networks'][0]['offset']-2)[0]==len(main['networks']),f'{label} 网络数字段与预期不符，拒绝追加')
 header=header or lad_header(d)
 chunks=[];reports=[];lib.project=d;lib.project_pou=pou
 for i,item in enumerate(items):
  try:cells,report=lib.build(item)
  except (ValueError,KeyError,StopIteration,OverflowError,struct.error) as exc:raise ConfigError(f'{label} 网络 {len(main["networks"])+i+1}，指令 {item}，参数/原因：{exc}') from exc
  notes=dict(title=item.get('title',''),comment=item.get('comment','')) if isinstance(item,dict) else {}
  chunks.append(network_bytes(header,len(main['networks'])+i,cells,**notes));reports.append(report)
  for k,v in notes.items():
   if v:report[k]=v
  if pou:report['pou']=label
 lib.project=None;lib.project_pou=0
 insert=main['networks'][-1]['end'];body=bytearray(b[:insert]+b''.join(chunks)+b[insert:]);struct.pack_into('<H',body,main['networks'][0]['offset']-2,len(main['networks'])+len(items));out.write_bytes(pack_project(raw,body))
 v=decode(out);vm=v['pous'][pou];vb=v['b']
 require(len(vm['networks'])==len(main['networks'])+len(items),'新增网络数错误')
 require(vb[vm['networks'][-1]['end']:]==b[insert:] and vb[:insert]==b[:main['networks'][0]['offset']-2]+vb[main['networks'][0]['offset']-2:main['networks'][0]['offset']]+b[main['networks'][0]['offset']:insert],f'{label}以外数据改变')
 for old,new in zip(main['networks'],vm['networks']):require(b[old['offset']:old['end']]==vb[new['offset']:new['end']],'原网络改变')
 for n,chunk,report in zip(vm['networks'][len(main['networks']):],chunks,reports):
  require(vb[n['offset']:n['end']]==chunk and not n['prefix_raw'],'新增LAD网络回读失败')
  for c in n['cells']:require(encode_cell(c,vb)==vb[c['offset']:c['end']],'单元重编码失败')
  report['network']=n['index']+1
 return reports

EDIT_KEYS={'delete':({'network','action'},set()),'replace':({'network','action','instruction'},{'title','comment'}),'comment':({'network','action'},{'title','comment'})}

def edit_pou(source,out,edits,lib,header,pou=0):
 """Delete, replace or re-comment existing networks of one POU (1-based original numbers); renumbers the rest."""
 raw=source.read_bytes();d=decode(source);b=d['b'];p=d['pous'][pou];nets=p['networks'];label=p['name'] or 'MAIN'
 require(nets and struct.unpack_from('<H',b,nets[0]['offset']-2)[0]==len(nets),f'{label} 网络数字段与预期不符，拒绝修改')
 for i,n in enumerate(nets):
  require(struct.unpack_from('<H',b,n['offset'])[0]==i,'网络编号字段与预期不符，拒绝修改')
  require(i==0 or nets[i-1]['end']==n['offset'],f'{label} 网络不连续，拒绝修改')
 plan={}
 for e in edits:
  require(isinstance(e,dict) and e.get('action') in EDIT_KEYS,'edit_networks每项须含action: delete、replace或comment')
  need,optional=EDIT_KEYS[e['action']];keys=set(e)-{'pou'}
  require(need<=keys<=need|optional,'delete只需network；replace需network与instruction（可选title/comment）；comment需network与title/comment')
  if e['action']=='comment':require('title' in e or 'comment' in e,'comment操作需给出title或comment')
  num=e['network'];require(type(num)==int and 1<=num<=len(nets),f'网络号 {num} 不存在（{label}共{len(nets)}个）');require(num not in plan,f'{label} 网络 {num} 重复编辑');plan[num]=e
 chunks=[];reports=[];kept=[];lib.project=d;lib.project_pou=pou
 for i,n in enumerate(nets,1):
  e=plan.get(i);where=dict(pou=label) if pou else {}
  if e is None:chunks.append(bytearray(b[n['offset']:n['end']]));kept.append((n,len(chunks)-1,0));continue
  if e['action']=='delete':reports.append(dict(network=i,action='delete',**where));continue
  if e['action']=='comment':
   chunk=renote(b,n,e.get('title',n['title']),e.get('comment',n['comment']));chunks.append(bytearray(chunk))
   kept.append((n,len(chunks)-1,len(chunk)-(n['end']-n['offset'])))
   reports.append(dict(network=i,action='comment',**where,**{k:e[k] for k in ('title','comment') if k in e}));continue
  try:cells,report=lib.build(e['instruction'])
  except (ValueError,KeyError,StopIteration,OverflowError,struct.error) as exc:raise ConfigError(f'替换{label}网络 {i}，指令 {e["instruction"]}，原因：{exc}') from exc
  chunks.append(bytearray(network_bytes(header,0,cells,e.get('title',''),e.get('comment',''))))
  report.update(network=i,action='replace',new_position=len(chunks),**where,**{k:e[k] for k in ('title','comment') if e.get(k)});reports.append(report)
 lib.project=None;lib.project_pou=0
 require(chunks,f'不能删除{label}全部网络')
 for k,ch in enumerate(chunks):struct.pack_into('<H',ch,0,k)
 body=bytearray(b[:nets[0]['offset']]+b''.join(chunks)+b[nets[-1]['end']:])
 struct.pack_into('<H',body,nets[0]['offset']-2,len(chunks));out.write_bytes(pack_project(raw,body))
 v=decode(out);vb=v['b'];vn=v['pous'][pou]['networks']
 require(len(vn)==len(chunks) and len(v['pous'])==len(d['pous']),'修改后网络数错误')
 require(vb[vn[-1]['end']:]==b[nets[-1]['end']:] and vb[:nets[0]['offset']-2]==b[:nets[0]['offset']-2],f'{label}以外数据改变')
 for n,pos,grow in kept:
  x=vn[pos]
  if grow==0 and plan.get(n['index']+1) is None:require(vb[x['offset']+2:x['end']]==b[n['offset']+2:n['end']],'保留网络内容改变')
  else:
   require([vb[c['offset']:c['end']] for c in x['cells']]==[b[c['offset']:c['end']] for c in n['cells']],'改注释的网络单元改变')
   e=plan[n['index']+1];require(x['title']==e.get('title',n['title']) and x['comment']==e.get('comment',n['comment']),'注释回读失败')
 for r in reports:
  if r['action']=='replace':
   n=vn[r['new_position']-1]
   for c in n['cells']:require(encode_cell(c,vb)==vb[c['offset']:c['end']],'替换网络回读失败')
 return reports

def edit_main(source,out,edits,lib,header):
 return edit_pou(source,out,edits,lib,header,0)

def clone_module(source,out,job,tempname,lib,header):
 """Copy a parameter subroutine and append its call network (custom condition and any-area bindings)."""
 raw=source.read_bytes();d=decode(source);b=d['b'];ps=d['pous'];main=ps[0]
 p=next((p for p in ps if p['name']==job['source_pou']),None);require(p is not None,f'找不到源子程序 {job["source_pou"]}')
 end=ps[ps.index(p)+1]['offset']
 number=max(struct.unpack_from('<H',b,q['offset']+5)[0] for q in ps if b[q['offset']+1]==233)+1;require(number<256,'子程序编号已满')
 old=job['source_pou'].encode('cp936');new=tempname.encode('cp936');require(len(old)==len(new),'中间名称长度错误')
 calls=lambda n:any(c['type']==1001 and c['labels'] and c['labels'][0]['text']==job['source_pou'] for c in n['cells'])
 template=next((n for n in main['networks'] if calls(n) and len([c for c in n['cells'] if c['type']==20])==1 and not any(c['type'] in (21,25) for c in n['cells'])),None)
 require(template is not None,f'MAIN中找不到 {job["source_pou"]} 的单条件调用网络作模板')
 callcells=[c for c in template['cells'] if c['type']==1001];call=next(c for c in callcells if c['operands'])
 # Labels are real interface names; input/output labels appear on continuation too.
 labels=[l['text'] for c in callcells for l in c['labels'] if l['text'] and l['text'] not in (job['source_pou'],'EN')]
 tops={o['index']:o for o in call['operands'] if o['index']!=65535};indices=list(tops)
 require(len(labels)==len(indices),'接口标签与参数不对应，该模板暂不支持')
 require(set(job['bindings'])==set(labels),f'bindings须为 {labels}')
 lib.uses=[]
 def bind(label,top):
  value=job['bindings'][label];size=top['sub'][2:4] if top.get('tag')=='0103' else None
  require(top.get('tag')=='0103' and top['sub'][4:6]=='10' and size in ('01','02','04','08'),f'参数 {label} 模板类型未知')
  writes=not (label.startswith('In') and not label.startswith('InOut'))
  kind={'01':'bit','02':'byte','04':'word','08':'dword'}[size]
  if not writes and kind=='word':kind='word_int'
  if not writes and kind=='dword' and type(value)==float:kind='real'
  if not writes and kind=='dword' and type(value)==int:kind='dint'
  info=parse_address(value) if isinstance(value,str) else None
  if info and info['sub']==top['sub']:
   # Same area and width as the compiled template: patch only the address (V2 byte form).
   op=copy.deepcopy(top);op['address']=info['number'];lib.note(value,info,'write' if writes else 'read');return op
  return lib.operand(value,kind,top['index'],'write' if writes else 'read')
 ops={idx:bind(label,tops[idx]) for idx,label in zip(indices,labels)}
 enable=job.get('enable')
 if enable is None and lib.symbols.by_address.get('SM0.0')!='Always_On':enable='SM0.0'  # the template's Always_On would not resolve
 cells=[]
 if enable is None:
  # Default: reuse the template network exactly (Always_On form compiled in V2).
  for c in template['cells']:
   cc=copy.deepcopy(c)
   if c['type']==1001:cc['operands']=[ops.get(o['index'],o) for o in c['operands']]
   cells.append((c,cc,None,None))
 else:
  contacts,k,_=lib.conditions(enable)  # the wire cell below always sits between the conditions and the call
  line=next(c for c in template['cells'] if c['type']==1)
  cells=[(None,x,None,None) for x in contacts]+[(line,copy.deepcopy(line),0,k)]
  base=min(c['col'] for c in callcells)
  for c in callcells:
   cc=copy.deepcopy(c);cc['operands']=[ops.get(o['index'],o) for o in c['operands']];cells.append((c,cc,c['row'],k+1+c['col']-base))
 encoded=[]
 for c,cc,row,col in cells:
  if c is None:encoded.append(cc);continue
  e=bytearray(encode_cell(cc,b))
  if row is not None:e[1]=row;e[2]=col;e[9]=0
  if c['type']==1001:
   e[7]=number
   if c['subtype']==1:require(e[14:14+len(old)]==old,'调用单元名称位置未知');e[14:38]=new.ljust(24,b'\0')
  encoded.append(bytes(e))
 encoded.sort(key=lambda r:(r[1],r[2]))  # row-major like official networks (no-op for single-row conditions)
 require(len({(r[1],r[2]) for r in encoded})==len(encoded),'调用网络单元坐标重叠')
 net=network_bytes(header,len(main['networks']),encoded)
 block=bytearray(b[p['offset']:end]);struct.pack_into('<H',block,5,number)
 require(block[35:35+len(old)]==old,'块名称位置未知');block[35:35+len(old)]=new
 stamp_block(block,newest_time(b,ps))  # not the source block's own times
 body=bytearray(b);body[end:end]=block;insert=main['networks'][-1]['end'];body[insert:insert]=net
 struct.pack_into('<H',body,main['offset']-2,struct.unpack_from('<H',b,main['offset']-2)[0]+1)
 struct.pack_into('<H',body,main['networks'][0]['offset']-2,len(main['networks'])+1)
 cp,records=entries(bytes(body));rec=next(r for r in records if r[0]==job['source_pou']);_,s,e,ap=rec;last=records[-1][2]
 entry=bytearray(body[s:e]);struct.pack_into('<H',entry,0,len(records))
 require(entry[6:6+len(old)]==old,'POU符号位置未知');entry[6:6+len(old)]=new;struct.pack_into('<I',entry,ap-s,number)
 body[last:last]=entry;struct.pack_into('<H',body,cp,len(records)+1)
 out.write_bytes(pack_project(raw,body))
 v=decode(out);vb=v['b'];vm=v['pous'][0]
 require(len(v['pous'])==len(ps)+1 and len(vm['networks'])==len(main['networks'])+1,'复制后块或网络数错误')
 for q in ps:
  nq=next(x for x in v['pous'] if x['name']==q['name'])
  for x,y in zip(q['networks'],nq['networks']):require(b[x['offset']:x['end']]==vb[y['offset']:y['end']],'原网络改变')
 vp=next(x for x in v['pous'] if x['name']==tempname)
 for x,y in zip(p['networks'],vp['networks']):require(b[x['offset']:x['end']]==vb[y['offset']:y['end']],'复制子程序内容改变')
 nc=vm['networks'][-1];vc=[c for c in nc['cells'] if c['type']==1001]
 require(len(vc)==len(callcells) and all(vb[c['offset']+7]==number for c in vc) and vc[0]['labels'][0]['text']==tempname,'调用网络回读失败')
 for c in nc['cells']:require(encode_cell(c,vb)==vb[c['offset']:c['end']],'调用网络重编码失败')
 return number,list(lib.uses)

def empty_sbr():
 """The empty subroutine Micro/WIN makes (SBR_1 of sample36b): its block and its POU Symbols entry."""
 d=decode(EMPTY_SBR);b=d['b'];ps=d['pous'];k=next(i for i,p in enumerate(ps) if p['name']=='SBR_1');p=ps[k]
 _,records=entries(b);_,s,e,ap=next(r for r in records if r[0]=='SBR_1')
 return dict(block=bytes(b[p['offset']:ps[k+1]['offset']]),entry=bytes(b[s:e]),number_at=ap-s,networks=[bytes(b[n['offset']:n['end']]) for n in p['networks']])

def pou_name_ok(name,taken):
 nb=name.encode('cp936') if isinstance(name,str) else b''
 require(isinstance(name,str) and 1<=len(nb)<=23 and re.fullmatch(r'[\w一-鿿]+',name) and not name[0].isdigit(),f'子程序名 {name!r} 须为1至23个CP936字节的字母、汉字、数字、下划线，首位非数字')
 require(name not in taken,f'子程序名 {name} 重复');return nb

def block_time(b,p,which=1):
 """SYSTEMTIME of a block (0 created, 1 last modified): 95 bytes after its name."""
 at=p['offset']+35+struct.unpack_from('<H',b,p['offset']+33)[0]+95+16*which
 return bytes(b[at:at+16])

def newest_time(b,ps):
 """Newest block modification time in the project; new and copied blocks get it (Micro/WIN would stamp the
 current time; the newest time already there keeps the same config giving the same file)."""
 key=lambda t:struct.unpack('<8H',t)[:2]+struct.unpack('<8H',t)[3:]  # skip the weekday
 st=max((block_time(b,q) for q in ps),key=key);require(2000<=struct.unpack_from('<H',st)[0]<2100,'工程块时间格式未知')
 return st

def stamp_block(block,st):
 """Set a block's created and modified times (its name starts at 35)."""
 at=35+struct.unpack_from('<H',block,33)[0]+95
 for o in (at,at+16):require(2000<=struct.unpack_from('<H',block,o)[0]<2100,'程序块时间位置未知');block[o:o+16]=st

def add_pou(source,out,name):
 """One empty subroutine, as Micro/WIN adds it (sample36a -> 36b, nothing else differs except save times and the
 per-save bytes at block+89..131): Micro/WIN's empty block (10 empty networks) with the next free number and the name
 goes after the last subroutine (before the interrupts); the POU count before MAIN goes up by one; its POU Symbols entry
 goes after the last subroutine entry, the list count goes up by one and the entries after it get their leading
 position number raised. Micro/WIN stamps the new block with the time it was made; the tool uses the newest
 modification time already in the project, so the same config always gives the same file."""
 d=decode(source);b=d['b'];raw=source.read_bytes();ps=d['pous'];main=ps[0];t=empty_sbr()
 u16=lambda o:struct.unpack_from('<H',b,o)[0]
 require(all(q['name'] for q in ps),'工程里有库程序块（如 Modbus 库）时暂不支持新建子程序；同一配置里写 add_library 时，工具会先建子程序再加库')
 require(u16(main['offset']-2)==len(ps),'程序块计数与块数不符，此工程暂不支持新建子程序')
 require(b[main['offset']+1]==0xe8,'第一个程序块不是主程序，暂不支持')
 nb=pou_name_ok(name,[q['name'] for q in ps])
 k=0
 while k+1<len(ps) and b[ps[k+1]['offset']+1]==0xe9:k+=1
 require(all(b[q['offset']+1]!=0xe9 for q in ps[k+1:]),'中断程序后面还有子程序，块顺序未知，暂不支持')
 require(all(b[q['offset']+1]==0xea for q in ps[k+1:]),'程序块类型未知，暂不支持')
 sbrs=ps[1:k+1];number=max([u16(q['offset']+5) for q in sbrs],default=-1)+1;require(number<256,'子程序编号已满')
 if k+1<len(ps):at=ps[k+1]['offset']
 else:
  m=TABLE_RECORD.search(b,ps[k]['offset']);require(m is not None,'最后一个程序块结尾未知');at=m.start()-3
  require(b[at]==6 and b[at+2]==0,'最后一个程序块结尾未知')
 require(b[at-4:at]==b'\x64\0\0\0','程序块结尾未知')
 # same empty-network format as this project (the template came from Micro/WIN V2.x)
 hd=lad_header(d);empty=t['networks'][1];require(empty[2:len(hd)]==hd[2:] and len(empty)>len(hd),'本工程的网络格式与新建子程序模板不同，暂不支持')
 block=bytearray(t['block']);require(block[1]==0xe9 and block[33:40]==b'\x05\0SBR_1','新建子程序模板布局未知')
 st=newest_time(b,ps)
 for o in (135,151):require(struct.unpack_from('<H',block,o)[0]>=2020,'新建子程序模板时间位置未知');block[o:o+16]=st
 struct.pack_into('<H',block,5,number);block[33:40]=struct.pack('<H',len(nb))+nb
 cp,records=entries(b)
 require([u16(r[1]) for r in records]==list(range(len(records))),'POU 符号表序号布局未知')
 names=[q['name'] for q in sbrs];after=[i for i,r in enumerate(records) if r[0] in names]
 pos=after[-1]+1 if after else 0;where=records[pos][1] if pos<len(records) else records[-1][2]
 entry=bytearray(t['entry']);require(entry[4:11]==b'\x05\0SBR_1','新建子程序符号模板布局未知')
 struct.pack_into('<H',entry,0,pos);struct.pack_into('<I',entry,t['number_at'],number);entry[4:11]=struct.pack('<H',len(nb))+nb
 edits=[(main['offset']-2,main['offset'],struct.pack('<H',len(ps)+1)),(at,at,bytes(block)),(cp,cp+2,struct.pack('<H',len(records)+1)),(where,where,bytes(entry))]
 edits+=[(r[1],r[1]+2,struct.pack('<H',i+1)) for i,r in enumerate(records) if i>=pos]
 edits.sort()
 for x,y in zip(edits,edits[1:]):require(x[1]<=y[0],'修改区域重叠')
 body=bytearray(b)
 for start,end,value in reversed(edits):body[start:end]=value
 out.write_bytes(pack_project(raw,body));v=decode(out);vb=v['b']
 got=[q['name'] for q in v['pous']];want=[q['name'] for q in ps];want.insert(k+1,name)
 require(got==want,'新建后程序块回读失败')
 vp=v['pous'][k+1];require(u16(main['offset']-2)+1==struct.unpack_from('<H',vb,v['pous'][0]['offset']-2)[0] and struct.unpack_from('<H',vb,vp['offset']+5)[0]==number,'新建子程序编号回读失败')
 require([vb[n['offset']+2:n['end']] for n in vp['networks']]==[x[2:] for x in t['networks']],'新建子程序网络回读失败')
 for x in ps:
  y=v['pous'][got.index(x['name'])]
  require(len(x['networks'])==len(y['networks']) and all(b[m['offset']:m['end']]==vb[n['offset']:n['end']] for m,n in zip(x['networks'],y['networks'])),f'{x["name"] or "MAIN"} 内容改变')
 vr=entries(vb)[1];require([r[0] for r in vr]==[r[0] for r in records[:pos]]+[name]+[r[0] for r in records[pos:]] and struct.unpack_from('<I',vb,vr[pos][3])[0]==number,'新建后 POU 符号表回读失败')
 # take the intended changes back out: exact equality proves nothing else moved
 delta=0;reverse=[]
 for start,end,value in edits:reverse.append((start+delta,start+delta+len(value),b[start:end]));delta+=len(value)-(end-start)
 restored=bytearray(vb)
 for start,end,value in reversed(reverse):restored[start:end]=value
 require(bytes(restored)==b,'新建子程序影响了其他数据')
 return dict(name=name,number=number,networks=len(vp['networks']),after=ps[k]['name'] or 'MAIN')

def add_pous(source,out,names,folder):
 require(isinstance(names,list) and names and len(set(map(str,names)))==len(names),'new_pous须为不重复的子程序名列表')
 made=[]
 for i,name in enumerate(names):
  target=out if i==len(names)-1 else pathlib.Path(folder)/f'newpou{i}.smart'
  made.append(add_pou(source,target,name));source=target
 return made

TABLE_RECORD=re.compile(rb'\x08[\xb8-\xbf]\x0b\x00\x00')
BLANK_ROW_TAIL=bytes.fromhex('0200000000030000000000000000000000020000002a00')  # blank row after idx, as Micro/WIN writes it (test111.smart)
def add_tables(source,out,items):
 """Create new empty global symbol tables (layout from test111.smart, made in Micro/WIN): the record goes after the last
 global table, gets the next table number and 5 blank rows; the table count before the first table goes up by one."""
 raw=source.read_bytes();d=decode(source);body=bytearray(d['b']);made=[]
 for item in items:
  item={'name':item} if isinstance(item,str) else item
  require(isinstance(item,dict) and 'name' in item and not set(item)-{'name','rows'},'symbol_tables每项须为表名，或含name、可选rows的对象')
  sym=Symbols(bytes(body));name=str(item['name']);nb=name.encode('cp936');rows=item.get('rows',5)
  require(1<=len(nb)<=23 and re.fullmatch(r'[\w一-鿿 ]+',name) and name==name.strip(),f'符号表名 {name} 须为1至23字节字母/汉字/数字/下划线/空格')
  require(name not in [t['name'] for t in sym.tables],f'符号表 {name} 已存在')
  require(isinstance(rows,int) and 1<=rows<=100,'rows须为1至100的整数')
  glob=[t for t in sym.tables if not t['io']];require(glob,'工程里没有全局符号表可作模板')
  first=sym.tables[0]['start'];count=struct.unpack_from('<H',body,first-2)[0]
  require(count==len(TABLE_RECORD.findall(bytes(body))),'符号表总数字段与表记录数不符，不能安全新增')
  last=glob[-1];tpl=bytes(body[last['start']:last['start']+33]);nl=struct.unpack_from('<H',body,last['start']+33)[0]
  tail=bytes(body[last['start']+35+nl:last['start']+35+nl+22])
  require(tail==bytes(18)+b'\xff'*4,'模板表头格式不符')
  number=max(body[t['start']+5]|body[t['start']+6]<<8 for t in glob)+1
  record=bytearray(tpl);struct.pack_into('<H',record,5,number)
  record+=struct.pack('<H',len(nb))+nb+tail+struct.pack('<H',rows)+b''.join(struct.pack('<H',i)+BLANK_ROW_TAIL for i in range(rows))
  body[last['end']:last['end']]=record;struct.pack_into('<H',body,first-2,count+1)
  check=Symbols(bytes(body));t=next((t for t in check.tables if t['name']==name),None)
  require(t is not None and len(t['rows'])==rows and not any(r['name'] for r in t['rows']),f'符号表 {name} 回读失败')
  require([(x['name'],len(x['rows'])) for x in check.tables if x['name']!=name]==[(x['name'],len(x['rows'])) for x in sym.tables],'其他符号表被改变')
  made.append(dict(name=name,number=number,blank_rows=rows))
 out.write_bytes(pack_project(raw,bytes(body)));v=decode(out)
 require(len(v['pous'])==len(d['pous']) and all(len(x['networks'])==len(y['networks']) for x,y in zip(v['pous'],d['pous'])),'新建符号表影响程序块')
 return made

def delete_tables(source,out,names):
 """Delete whole global symbol tables. The table record (header and rows) goes and the table count before the first
 table goes down by one; the other tables keep their numbers, as in projects Micro/WIN saved after deleting tables
 (A1_NAMED_BOX_OR_V1 keeps only table test, number 4). Tables whose symbols the program uses are refused."""
 require(isinstance(names,list) and names and all(isinstance(x,str) for x in names),'delete_symbol_tables须为表名列表')
 require(len(set(names))==len(names),'delete_symbol_tables 表名重复')
 raw=source.read_bytes();d=decode(source);b=d['b'];body=bytearray(b);refs=program_symbols(d);made=[]
 u16=lambda o:struct.unpack_from('<H',body,o)[0]
 for name in names:
  sym=Symbols(bytes(body));t=next((t for t in sym.tables if t['name']==name),None)
  require(t is not None,f'找不到符号表 {name}')
  require(not t['io'],f'{name} 是 I/O、POU 或 PROFINET 表，不能删除')
  require(len([x for x in sym.tables if not x['io']])>1,'至少要留一张全局符号表')
  used=[r['name'] for r in t['rows'] if r['name'] in refs]
  require(not used,f'符号表 {name} 里的符号正被程序使用：{"、".join(used[:10])}{"…" if len(used)>10 else ""}，先改程序或删掉这些引用')
  first=sym.tables[0]['start'];count=u16(first-2)
  require(count==len(TABLE_RECORD.findall(bytes(body))),'符号表总数字段与表记录数不符，不能安全删除')
  require(TABLE_RECORD.match(bytes(body),t['end']) is not None,f'符号表 {name} 结尾未知')
  before=bytes(body);del body[t['start']:t['end']];struct.pack_into('<H',body,first-2,count-1)
  check=Symbols(bytes(body))
  require([(x['name'],len(x['rows'])) for x in check.tables]==[(x['name'],len(x['rows'])) for x in sym.tables if x is not t],f'删除符号表 {name} 回读失败')
  back=bytearray(body);back[t['start']:t['start']]=before[t['start']:t['end']];struct.pack_into('<H',back,first-2,count)
  require(bytes(back)==before,'删除符号表影响了其他数据')
  made.append(dict(name=name,number=before[t['start']+5]|before[t['start']+6]<<8,rows=len(t['rows']),symbols=len([r for r in t['rows'] if r['name']])))
 out.write_bytes(pack_project(raw,bytes(body)));v=decode(out)
 require(len(v['pous'])==len(d['pous']) and all(b[x['offset']:x['end']]==v['b'][y['offset']:y['end']] for p,q in zip(d['pous'],v['pous']) for x,y in zip(p['networks'],q['networks'])),'删除符号表影响程序块')
 return made

PARAM_DIRS={'IN':0,'IN_OUT':1,'OUT':2,'TEMP':3}
# type: (size code, row bytes [17:22], tail type id). Seen in sample32/33 (all types) and an officially compiled Modbus project (MBUS/PARAM_*).
PARAM_TYPES={'BOOL':(1,'0200000000',3),'BYTE':(2,'0400040000',1),'WORD':(4,'4800000000',1),'INT':(4,'4800000000',0),
             'DWORD':(8,'9000000000',1),'DINT':(8,'9000000000',0),'REAL':(8,'0010000000',4),'STRING':(8,'0000100000',6)}
# Row tail per (type, section) as Micro/WIN writes it; only combinations with an official sample are allowed.
PARAM_TAILS={('BOOL',0):'f32e0000030100',('BOOL',1):'f32e0000030100',('BOOL',2):'f32e0000030100',('BOOL',3):'f32e0000030100',
             ('BYTE',0):'337e0100010100',('BYTE',1):'337e0000010100',('BYTE',2):'337e0000010100',
             ('WORD',0):'f77e0100010100',('WORD',1):'f37e0000010100',('WORD',2):'fb7e0000010100',
             ('INT',0):'f77e0100000100',('INT',3):'00000000000100',
             # sample32d: IN_OUT INT/DWORD/DINT/REAL, OUT DINT/REAL
             ('INT',1):'f37e0000000100',('DWORD',1):'f37e0000010100',('DINT',1):'f37e0000000100',('REAL',1):'f37e0000040100',
             ('DINT',2):'f37e0000000100',('REAL',2):'f37e0000040100',
             # sample32e: OUT INT/DWORD, TEMP BYTE/WORD/DINT/REAL (IN_OUT/OUT STRING cannot be set in Micro/WIN: it becomes DWORD)
             ('INT',2):'fb7e0000000100',('DWORD',2):'f37e0000010100',
             ('BYTE',3):'337e0000010100',('WORD',3):'f37e0000010100',('DINT',3):'f37e0000000100',('REAL',3):'f37e0000040100',
             ('DWORD',0):'f3ff0100010100',('DWORD',3):'00000000010100',('DINT',0):'f3ff0100000100',
             ('REAL',0):'f37f0100040100',('STRING',0):'10600100060100'}
PARAM_BYTES={1:0,2:1,4:2,8:4}
def row_type(size,block,tail):
 """Data type of a variable row from its size code, [17:22] bytes (power-flow flag masked) and tail.
 DWORD has a second form, block 10 00 (sample33 MAIN #TESTstr after Micro/WIN bound it to a STRING input; sample32d OU5)."""
 block=bytearray(block);block[3]=0
 if size==8 and bytes(block)==bytes.fromhex(MAIN_TEMP_STRING_BLOCK) and tail[4]==1:return 'DWORD'
 return next((t for t,(z,blk,tid) in PARAM_TYPES.items() if z==size and bytes.fromhex(blk)==bytes(block) and tail[4]==tid),None)
def param_rows(b,p,end):
 """Parse a subroutine variable table: u16 row count, then rows of 02 00 + name + fixed body (blank rows: 22 bytes)."""
 at=b.find(b'\x02\x00\x02\x00EN\x00\x01\x02\x00',p['offset'],end);require(at>0,f'子程序 {p["name"]} 找不到变量表（EN行）')
 rows=table_rows(b,at,struct.unpack_from('<H',b,at-2)[0])
 require(rows[0].get('name')=='EN' and rows[0]['sec']==0,'变量表首行不是EN')
 require([r['sec'] for r in rows]==sorted(r['sec'] for r in rows),'变量表区段顺序未知')
 return at-2,rows
def table_rows(b,i,count):
 rows=[]
 for _ in range(count):
  require(b[i:i+2]==b'\x02\x00','变量表行头未知');L=struct.unpack_from('<H',b,i+2)[0];name=b[i+4:i+4+L].decode('cp936');r=i+4+L
  if b[r:r+2]==b'\x00\x03':
   require(L==0 and b[r+13]==2 and b[r+19:r+22]==b'\x09\x2b\x00','空行格式未知');rows.append(dict(kind='blank',start=i,end=r+22,sec=b[r+14]))
  else:
   require(b[r:r+4]==b'\x00\x01\x02\x00','变量行格式未知');clen=struct.unpack_from('<H',b,r+22)[0];t=r+24+clen
   require(b[t]==2 and b[t+1]<=3,'变量行区段未知')
   rows.append(dict(kind='var',start=i,end=t+9,name=name,sec=b[t+1],size=b[r+4],addr=b[r+9],addr_at=r+9,flag_at=r+20,
                    flow=bool(b[r+20]&0x80),type=row_type(b[r+4],b[r+17:r+22],b[t+2:t+9]),comment=b[r+24:t].decode('cp936')))
  i=rows[-1]['end']
 return rows
def param_layout(rows):
 """L addresses as Micro/WIN assigns them: BOOLs pack bit by bit, other types start on the next whole byte."""
 bit=0;out=[]
 for r in rows[1:]:
  if r['kind']!='var':continue
  require(r['size'] in PARAM_BYTES,f'变量 {r["name"]} 类型宽度未知')
  if r['size']==1:out.append(bit);bit+=1
  else:byte=(bit+7)//8;out.append(byte);bit=(byte+PARAM_BYTES[r['size']])*8
 return out
def param_flow(rows):
 """{id(row): power flow} for IN rows: BOOL INs directly after EN, before any other IN type, carry flag 0x80 (sample30/31/32)."""
 out={};run=True
 for r in rows[1:]:
  if r['kind']!='var' or r['sec']!=0:continue
  run=run and r['size']==1;out[id(r)]=run
 return out
def param_row(name,typ,sec,addr,comment=b'',flow=False):
 size,block,_=PARAM_TYPES[typ];block=bytearray.fromhex(block)
 if flow:block[3]|=0x80
 return (b'\x02\x00'+struct.pack('<H',len(name))+name+bytes([0,1,2,0,size,0,0x20,0,0,addr])+bytes(7)+bytes(block)
         +struct.pack('<H',len(comment))+comment+bytes([2,sec])+bytes.fromhex(PARAM_TAILS[typ,sec]))
# MAIN TEMP rows as Micro/WIN writes them: type block as in subroutine tables, own tails (sample32c).
# STRING is the DWORD Micro/WIN makes when a TEMP is created as a STRING actual (sample33, TESTstr): its own block.
MAIN_TEMP_TAILS={'BOOL':'f32e0000030100','BYTE':'337e0000010100','WORD':'f37e0000010100','INT':'f37e0000000100',
                 'DWORD':'f37e0000010100','DINT':'f37e0000000100','REAL':'f37e0000040100','STRING':'f37e0000010100'}
MAIN_TEMP_STRING_BLOCK='1000000000'
def main_temp_block(typ):return MAIN_TEMP_STRING_BLOCK if typ=='STRING' else PARAM_TYPES[typ][1]
def main_temp_size(typ):return 8 if typ=='STRING' else PARAM_TYPES[typ][0]
MAIN_TEMP_TAIL=bytes.fromhex('000000000100000064000000')
def main_temps(b,main):
 """MAIN's TEMP table: 00, u16 row count, rows (same layout as subroutine rows, section 3), fixed 12-byte tail."""
 at=main['networks'][-1]['end'];require(b[at]==0,'MAIN临时变量表位置未知')
 rows=table_rows(b,at+3,struct.unpack_from('<H',b,at+1)[0])
 require(all(r['sec']==3 for r in rows) and b[rows[-1]['end']:rows[-1]['end']+12]==MAIN_TEMP_TAIL,'MAIN临时变量表格式未知')
 require([r['kind'] for r in rows]==sorted((r['kind'] for r in rows),key=lambda k:k=='blank'),'MAIN临时变量表中变量与空行顺序未知')
 for r in rows:
  if r['kind']=='var':q=r['start']+4+len(r['name'].encode('cp936'));r['str_form']=r['size']==8 and b[q+17:q+22].hex()==MAIN_TEMP_STRING_BLOCK;r['main_type']=r['type']
 return at+1,rows
def string_bound_temps(source,instructions):
 """Names bound (as "#X" or "X") to STRING inputs of CALLs in the config: Micro/WIN stores such a DWORD temp in the 10 00 form."""
 d=decode(source);ps=d['pous'];b=d['b'];out=set()
 for item in instructions or []:
  if not isinstance(item,dict) or item.get('instruction')!='CALL' or not isinstance(item.get('bindings'),dict):continue
  p=next((q for q in ps[1:] if q['name']==item.get('pou')),None)
  if p is None:continue
  k=ps.index(p);_,rows=param_rows(b,p,ps[k+1]['offset'] if k+1<len(ps) else len(b))
  for r in rows[1:]:
   v=item['bindings'].get(r.get('name'))
   if r['kind']=='var' and r['sec']==0 and r['type']=='STRING' and isinstance(v,str):out.add(v[1:] if v.startswith('#') else v)
 return out
def add_main_temps(source,out,items,string_names=()):
 """Add TEMP variables to MAIN (sample32 -> 33 and 32b -> 32c). Each fills the first blank row; with none left it is
 appended (32c: 4 blank rows + 7 variables -> 7 variables, no blank rows)."""
 raw=source.read_bytes();d=decode(source);body=bytearray(d['b']);made=[];placed=[]
 for item in items:
  require(isinstance(item,dict) and {'name','type'}<=set(item) and not set(item)-{'name','type','comment'},'main_temps每项须含name/type，可选comment')
  require(item['type'] in MAIN_TEMP_TAILS,f'MAIN临时变量类型须为 {[t for t in MAIN_TEMP_TAILS if t!="STRING"]} 之一')
  # a DWORD bound to a STRING input is written in the form Micro/WIN gives it after binding; "STRING" is the old spelling
  form='STRING' if item['type']=='STRING' or (item['type']=='DWORD' and item['name'] in string_names) else item['type']
  nb=str(item['name']).encode('cp936');require(1<=len(nb)<=23 and re.fullmatch(r'[A-Za-z_一-鿿][\w一-鿿]*',item['name']),f'变量名 {item["name"]} 须为1至23字节标识符')
  comment=str(item.get('comment','')).encode('cp936');require(len(comment)<=79 and b'\0' not in comment,'注释最多79字节')
  b=bytes(body);main=decode_body(raw,b)['pous'][0];cnt_at,rows=main_temps(b,main)
  vars_=[r for r in rows if r['kind']=='var'];require(item['name'].upper() not in [r['name'].upper() for r in vars_],f'MAIN临时变量 {item["name"]} 已存在')
  size=main_temp_size(form)
  layout=param_layout([dict(kind='var')]+vars_+[dict(kind='var',size=size,name=item['name'])]);require(layout[:-1]==[r['addr'] for r in vars_],'MAIN临时变量地址与推算不符')
  addr=layout[-1];require(addr<=255 if size==1 else addr+PARAM_BYTES[size]<=64,'MAIN临时变量超出 L 区 64 字节')
  row=(b'\x02\x00'+struct.pack('<H',len(nb))+nb+bytes([0,1,2,0,size,0,0x20,0,0,addr])+bytes(7)+bytes.fromhex(main_temp_block(form))
       +struct.pack('<H',len(comment))+comment+bytes([2,3])+bytes.fromhex(MAIN_TEMP_TAILS[form]))
  blanks=[r for r in rows if r['kind']=='blank']
  if blanks:body[blanks[0]['start']:blanks[0]['end']]=row  # sample33: 4 blank rows -> 1 variable + 3 blank rows
  else:at=rows[-1]['end'] if rows else cnt_at+2;body[at:at]=row;struct.pack_into('<H',body,cnt_at,len(rows)+1)  # sample32c
  where=f'L{addr//8}.{addr%8}' if size==1 else 'L'+{2:'B',4:'W',8:'D'}[size]+str(addr)
  placed.append((item['name'],form=='STRING',addr))
  made.append(dict(name=item['name'],type='DWORD' if form=='STRING' else form,address=where,**({'comment':item['comment']} if item.get('comment') else {})))
 out.write_bytes(pack_project(raw,bytes(body)))
 v=decode(out);require(len(v['pous'])==len(d['pous']),'加临时变量后块数改变')
 for x,y in zip(d['pous'],v['pous']):
  require(x['name']==y['name'] and len(x['networks'])==len(y['networks']),'加临时变量后网络数改变')
  for n,m in zip(x['networks'],y['networks']):require(d['b'][n['offset']:n['end']]==v['b'][m['offset']:m['end']],'加临时变量后网络内容改变')
 _,rows=main_temps(v['b'],v['pous'][0])
 for name,sf,addr in placed:require(any(r.get('name')==name and r['str_form']==sf and r['addr']==addr for r in rows),'MAIN临时变量回读失败')
 require(v['b'][v['pous'][1]['offset']:]==d['b'][d['pous'][1]['offset']:],'MAIN以后的内容改变')
 return made
def decode_body(raw,body):
 with tempfile.TemporaryDirectory() as td:
  t=pathlib.Path(td)/'x.smart';t.write_bytes(pack_project(raw,body));return decode(t)
def add_params(source,out,items,allow_called=False):
 """Add IN / IN_OUT / OUT parameters to subroutine variable tables (layout from sample30→31, made in Micro/WIN)."""
 raw=source.read_bytes();body=bytearray(decode(source)['b']);made=[]
 for item in items:
  require(isinstance(item,dict) and {'pou','name','dir','type'}<=set(item) and not set(item)-{'pou','name','dir','type','before','after','comment','call_binding','call_bindings'},'sbr_params每项须含pou/name/dir/type，可选before或after、comment、call_binding/call_bindings')
  require(not ('before' in item and 'after' in item),'before与after只能给一个')
  out.write_bytes(pack_project(raw,bytes(body)));d=decode(out);ps=d['pous'];b=d['b'];require(b==bytes(body),'回读工程体不一致')
  p=next((q for q in ps if q['name']==item['pou']),None);require(p is not None and p is not ps[0] and b[p['offset']+1]==233,f'找不到子程序 {item["pou"]}')
  require(item['dir'] in PARAM_DIRS,'dir须为IN/IN_OUT/OUT/TEMP');require(item['type'] in PARAM_TYPES,f'type须为 {list(PARAM_TYPES)}')
  require((item['type'],PARAM_DIRS[item['dir']]) in PARAM_TAILS,f'{item["dir"]} {item["type"]} 还没有官方样本，目前可用：'+'、'.join(f'{d} {t}' for d,k in PARAM_DIRS.items() for t in PARAM_TYPES if (t,k) in PARAM_TAILS))
  comment=str(item.get('comment','')).encode('cp936');require(len(comment)<=79 and b'\0' not in comment,'参数注释最多79字节')
  nb=str(item['name']).encode('cp936');require(1<=len(nb)<=23 and re.fullmatch(r'[A-Za-z_一-鿿][\w一-鿿]*',item['name']),f'参数名 {item["name"]} 须为1至23字节标识符')
  k=ps.index(p);end=ps[k+1]['offset'] if k+1<len(ps) else len(b)
  cnt_at,rows=param_rows(b,p,end);names=[r['name'].upper() for r in rows if r['kind']=='var']
  require(item['name'].upper() not in names,f'参数 {item["name"]} 已存在')
  old=param_layout(rows);require(old==[r['addr'] for r in rows[1:] if r['kind']=='var'],'现有参数L地址与推算不符，不能安全插入')
  for q in ps if not allow_called else ():
   for n in q['networks']:
    require(not any(c['type']==1001 and c['labels'] and c['labels'][0]['text']==p['name'] for c in n['cells']),f'{p["name"]} 已被 {q["name"] or "MAIN"} 调用，加参数时须用 call_binding 给已有调用的新引脚接线')
  sec=PARAM_DIRS[item['dir']]
  ref=item.get('before',item.get('after'))
  if ref is not None:
   pos=next((j for j,r in enumerate(rows) if r['kind']=='var' and r['name']==ref),None);require(pos is not None and (pos>0 or 'after' in item),f'找不到参数 {ref}')
   require(rows[pos]['sec']==sec,f'{ref} 不在 {item["dir"]} 区');pos+=('after' in item)
  else:pos=max(j for j,r in enumerate(rows) if r['sec']<=sec and (r['kind']=='var' or r['sec']<sec))+1
  fresh=dict(kind='var',sec=sec,size=PARAM_TYPES[item['type']][0],name=item['name']);probe=rows[:pos]+[fresh]+rows[pos:];new=param_layout(probe);flow=param_flow(probe)
  vars_=[r for r in probe[1:] if r['kind']=='var'];moved=[r['name'] for r,a in zip(vars_,new) if 'addr' in r and r['addr']!=a]
  # instructions name parameters (0203/000200 "#test3"), not L addresses, so moving them needs no rewrite (sample32i→32j);
  # a direct operand in an area the tool can't read could be an L address and is refused
  odd=[o for n in p['networks'] for c in n['cells'] for o in c['operands'] if o.get('tag')=='0103' and o['sub'][4:6]!='00' and sub_span(o['sub'],o['address']) is None]
  with_code=bool(moved) and any(c['operands'] for n in p['networks'] for c in n['cells'])
  require(not moved or not odd,f'插入会移动 {moved} 的L地址，而子程序 {p["name"]} 里有工具认不出的直接地址操作数（可能是L区地址），请在 Micro/WIN 里手动插入')
  require(max(new)<256,'L地址超出范围')
  for r,a in zip(vars_,new):
   if 'addr' in r:body[r['addr_at']]=a
   if 'addr' in r and r['size']==1 and r['sec']==0:body[r['flag_at']]=(body[r['flag_at']]&0x7F)|(0x80 if flow[id(r)] else 0)
  addr=new[vars_.index(next(r for r in vars_ if 'addr' not in r))]
  at=rows[pos]['start'] if pos<len(rows) else rows[-1]['end']
  body[at:at]=param_row(nb,item['type'],sec,addr,comment,item['type']=='BOOL' and flow.get(id(fresh),False));struct.pack_into('<H',body,cnt_at,len(rows)+1)
  made.append(dict(pou=p['name'],name=item['name'],dir=item['dir'],type=item['type'],address=f'L{addr//8}.{addr%8}' if item['type']=='BOOL' else 'L'+{1:'B',2:'W',4:'D'}[PARAM_BYTES[PARAM_TYPES[item['type']][0]]]+str(addr),moved=moved,**({'code_untouched':True} if with_code else {}),**({'comment':item['comment']} if item.get('comment') else {})))
 out.write_bytes(pack_project(raw,bytes(body)))
 v=decode(out);d=decode(source);require(len(v['pous'])==len(d['pous']),'加参数后块数改变')
 for x,y in zip(d['pous'],v['pous']):
  require(x['name']==y['name'] and len(x['networks'])==len(y['networks']),'加参数后网络数改变')
  for n,m in zip(x['networks'],y['networks']):require(d['b'][n['offset']:n['end']]==v['b'][m['offset']:m['end']],'加参数后网络内容改变')
 for m in made:
  p=next(q for q in v['pous'] if q['name']==m['pou']);k=v['pous'].index(p);end=v['pous'][k+1]['offset'] if k+1<len(v['pous']) else len(v['b'])
  _,rows=param_rows(v['b'],p,end);r=next((r for r in rows if r.get('name')==m['name']),None)
  require(r is not None and r['sec']==PARAM_DIRS[m['dir']] and r['type']==m['type'] and r['comment']==m.get('comment','') and param_layout(rows)==[x['addr'] for x in rows[1:] if x['kind']=='var'],'加参数回读失败')
  flow=param_flow(rows);require(all(x['flow']==flow[id(x)] for x in rows[1:] if x['kind']=='var' and x['sec']==0 and x['size']==1),'能流标志回读失败')
 return made

def add_symbols(source,out,items,existing):
 """Write new global symbols into a symbol table (fills a blank row first, else appends)."""
 raw=source.read_bytes();d=decode(source);body=bytearray(d['b']);added=[]
 pous={p['name'] for p in d['pous']}
 for item in items:
  require(isinstance(item,dict) and {'name','address'}<=set(item) and not set(item)-{'name','address','comment','table','overlap'},'symbols每项须含name/address，可选comment/table/overlap')
  require(type(item.get('overlap',False))==bool,'overlap须为true或false')
  sym=Symbols(bytes(body));name=item['name'];nb=name.encode('cp936');comment=str(item.get('comment','')).encode('cp936')
  require(1<=len(nb)<=23 and re.fullmatch(r'[A-Za-z_一-鿿][\w一-鿿]*',name),f'符号名 {name} 须为1至23字节字母/汉字/数字/下划线')
  require(name not in sym.by_name and name not in pous,f'符号名 {name} 已存在')
  require(parse_address(name) is None and not re.fullmatch(r'(SM|T|C|AIW|AQW)[0-9.]+',name),f'符号名 {name} 与地址写法冲突')
  info=parse_address(item['address']);require(info is not None,f'符号地址 {item["address"]} 须为I/Q/V/M的位、字节、字或双字')
  # overlap: true allows a symbol over part of another one (a bit of a word, ...) or over addresses the program
  # uses; Micro/WIN writes such rows like any other (test2026: test1 VW7878 / test2 VW7879, compiled)
  shared=[]
  for r in sym.rows:
   ri=sym.info(r['name']) if r['name'] else None
   if ri and ri['area']!='SM' and r['address'] and overlap(span(ri),span(info)):
    require(item.get('overlap'),f'地址 {info["text"]} 已有{"I/O表" if r["io"] else ""}符号 {r["name"]}({r["address"]})；请直接用 {r["name"]}、换地址，或给这个符号加 "overlap": true 允许重叠')
    require(ri['size']!=info['size'],f'地址 {info["text"]} 已有同宽度符号 {r["name"]}，重叠只允许宽度不同（如字里的位）')
    shared.append(r['name'])
  for u in existing:
   if overlap(u['span'],span(info)):
    require(item.get('overlap'),f'地址 {info["text"]} 已被程序使用（{u["value"]}），请改用空闲地址，或加 "overlap": true 允许重叠')
    if u.get('role')!='symbol':shared.append(u['value'])
  tables=[t for t in sym.tables if t['name']!='系统符号' and not t['io']]
  t=next((t for t in tables if t['name']==item['table']),None) if item.get('table') else next((t for t in tables if t['name']=='控制位'),tables[0] if tables else None)
  require(t is not None,f'找不到符号表 {item.get("table")}')
  donor=next((r for r in sym.rows if r['extra'] and r['size']==info['size'] and r['area'] in (1,2,16,32)),None) or next((r for r in sym.rows if r['extra'] and r['size']==info['size']),None)
  require(donor is not None,'找不到同宽度符号作字段模板')
  blank=next((r for r in t['rows'] if r['flags'][1] not in (0,1) and not r['name']),None)
  idx=blank['idx'] if blank else len(t['rows'])
  text=lambda x:struct.pack('<H',len(x))+x
  row=struct.pack('<HH',idx,2)+text(nb)+bytes.fromhex('00010200')+bytes([info['size'],int(AREA_CODE[info['area']],16)])+b'\0\0\0'+struct.pack('<I',info['number'])+donor['extra']+b'\0'+text(comment)+b'\x02\x00'+text(b'')+b'\0\0'
  if blank:body[blank['start']:blank['end']]=row
  else:body[t['end']:t['end']]=row;struct.pack_into('<H',body,t['count_pos'],len(t['rows'])+1)
  check=Symbols(bytes(body));require(check.by_name.get(name,{}).get('address')==info['text'],f'符号 {name} 回读失败')
  require(len(check.rows)==len(sym.rows)+(0 if blank else 1),'符号表行数异常')
  added.append(dict(name=name,address=info['text'],table=t['name'],row=idx,filled_blank_row=bool(blank),**({'overlaps':sorted(set(shared))} if shared else {})))
  existing=existing+[dict(value=name,span=span(info),role='define')]
 out.write_bytes(pack_project(raw,bytes(body)));v=decode(out)
 require(len(v['pous'])==len(d['pous']) and all(len(x['networks'])==len(y['networks']) for x,y in zip(v['pous'],d['pous'])),'添加符号影响程序块')
 return added

def program_symbols(d):
 """Symbol names referenced by any network operand."""
 return {o['value'] for p in d['pous'] for n in p['networks'] for c in n['cells'] for o in c['operands'] if o['index']!=65535 and o.get('tag')=='0203'}

def edit_symbols(source,out,items,existing):
 """Delete, rename, re-address or re-comment global symbols (I/O symbols: rename and comment only). Deleted rows become blank rows. Deleting a symbol
 the program uses is refused; renaming one also rewrites every network operand that names it, because the
 networks store the name itself and Micro/WIN does not follow a rename (sample37a, edited there by hand)."""
 raw=source.read_bytes();d=decode(source);body=bytearray(d['b']);refs=program_symbols(d);done=[];text=lambda x:struct.pack('<H',len(x))+x
 renamed={}  # original program name -> final name
 for item in items:
  require(isinstance(item,dict) and item.get('action') in ('delete','modify') and 'name' in item,'symbol_edits每项须含name与action: delete或modify')
  require(set(item)<={'name','action'} if item['action']=='delete' else set(item)<={'name','action','rename','address','comment'},'delete只需name；modify可选rename/address/comment')
  if item['action']=='modify':require(set(item)&{'rename','address','comment'},'modify需给出rename、address或comment')
  sym=Symbols(bytes(body));name=item['name'];row=sym.by_name.get(name)
  require(row is not None,f'找不到符号 {name}')
  require(row['table']!='系统符号' and (not row['io'] or row['table']=='I/O 符号'),f'符号 {name} 在 {row["table"]} 中，本工具只改全局符号表和 I/O 符号表')
  # I/O rows have the global row layout; a row Micro/WIN renamed differs only in its name (sample30 WATCH01_…).
  # Their addresses come from the hardware, so only rename and comment.
  if row['io']:require(item['action']=='modify' and 'address' not in item,f'I/O 符号 {name} 只能改名和改注释（地址和行由硬件决定）')
  require(row['flags'][1]==1,f'符号 {name} 行格式未知')
  s,e=row['start'],row['end'];old=bytes(body[s:e])
  if item['action']=='delete':
   require(name not in refs,f'符号 {name} 正被程序使用，不能删除')
   blank=next((r for r in sym.rows if r['table']==row['table'] and r['flags'][1] not in (0,1) and not r['name']),None) or next((r for r in sym.rows if r['flags'][1] not in (0,1) and not r['name'] and not r['io']),None)
   require(blank is not None,'找不到空行作模板')
   new=bytearray(body[blank['start']:blank['end']]);struct.pack_into('<H',new,0,row['idx'])
   done.append(dict(name=name,action='delete',table=row['table'],row=row['idx']))
  else:
   new_name=item.get('rename',name);nb=new_name.encode('cp936')
   if new_name!=name:
    require(1<=len(nb)<=23 and re.fullmatch(r'[A-Za-z_一-鿿][\w一-鿿]*',new_name),f'符号名 {new_name} 须为1至23字节字母/汉字/数字/下划线')
    require(new_name not in sym.by_name and new_name not in {p['name'] for p in d['pous']},f'符号名 {new_name} 已存在')
    require(parse_address(new_name) is None and not re.fullmatch(r'(SM|T|C|AIW|AQW)[0-9.]+',new_name),f'符号名 {new_name} 与地址写法冲突')
   o=4+2+len(row['name'].encode('cp936'));flags=old[o:o+4];size,area=old[o+4],old[o+5];ext=old[o+6:o+9];number=row['number'];extra=row['extra']
   co=o+6+3+4+8;require(old[co]==0,'符号行布局未知');clen=struct.unpack_from('<H',old,co+1)[0];after=co+3+clen
   comment=str(item['comment']).encode('cp936') if 'comment' in item else old[co+3:after]
   if 'address' in item:
    info=parse_address(item['address']);require(info is not None,f'符号地址 {item["address"]} 须为I/Q/V/M的位、字节、字或双字')
    require(name not in refs or info['size']==row['size'],f'符号 {name} 正被程序使用，新地址宽度须与原来相同')
    for r in sym.rows:
     ri=sym.info(r['name']) if r['name'] and r is not row else None
     if ri and ri['area']!='SM' and r['address'] and overlap(span(ri),span(info)):raise ConfigError(f'地址 {info["text"]} 已有{"I/O表" if r["io"] else ""}符号 {r["name"]}({r["address"]})')
    for u in existing:
     if u.get('symbol')!=name:require(not overlap(u['span'],span(info)),f'地址 {info["text"]} 已被程序使用（{u["value"]}），请改用空闲地址')
    if info['size']!=size:
     donor=next((r for r in sym.rows if r['extra'] and r['size']==info['size']),None);require(donor is not None,'找不到同宽度符号作字段模板');extra=donor['extra']
    size,area,number=info['size'],int(AREA_CODE[info['area']],16),info['number'];ext=b'\0'+ext[1:]
   new=old[:4]+text(nb)+flags+bytes([size,area])+ext+struct.pack('<I',number)+extra+b'\0'+text(comment)+old[after:]
   done.append(dict(name=name,action='modify',table=row['table'],row=row['idx'],**{k:item[k] for k in ('rename','address','comment') if k in item}))
   if row['io']:done[-1]['io']=True
   if new_name!=name and name in refs:
    key=next((k for k,v in renamed.items() if v==name),name);renamed[key]=new_name
    refs=refs-{name}|{new_name};done[-1]['program_refs_renamed']=True
  body[s:e]=new
  check=Symbols(bytes(body));require(len(check.rows)==len(sym.rows),'符号表行数异常')
  others=lambda x:[(r['table'],r['idx'],r['name'],r['address'],r['comment'],r['flags']) for r in x.rows if not (r['table']==row['table'] and r['idx']==row['idx'])]
  require(others(check)==others(sym),'改符号影响其他行')
  if item['action']=='delete':require(name not in check.by_name,f'符号 {name} 删除回读失败')
  else:
   got=check.by_name.get(item.get('rename',name));require(got is not None and (got['address']==parse_address(item['address'])['text'] if 'address' in item else got['address']==row['address']),f'符号 {name} 修改回读失败')
 if renamed:
  # A symbol operand ends with u8 length + CP936 name; nothing else in the cell or network counts bytes.
  before=bytes(body);v=decode_body(raw,before);edits=[]
  for p in v['pous']:
   for n in p['networks']:
    for c in n['cells']:
     for o in c['operands']:
      if o['index']!=65535 and o.get('tag')=='0203' and o['value'] in renamed:
       r=bytes.fromhex(o['raw']);ob=o['value'].encode('cp936');nb=renamed[o['value']].encode('cp936')
       require(r[18]==len(ob) and r[19:]==ob and before[o['offset']:o['offset']+len(r)]==r,f'符号 {o["value"]} 操作数布局未知')
       edits.append((o['offset'],o['offset']+len(r),r[:18]+bytes([len(nb)])+nb))
  for a,e,value in sorted(edits,reverse=True):body[a:e]=value
  delta=0;restored=bytearray(body);back=[]
  for a,e,value in sorted(edits):back.append((a+delta,a+delta+len(value),before[a:e]));delta+=len(value)-(e-a)
  for a,e,value in reversed(back):restored[a:e]=value
  require(bytes(restored)==before,'改名改动了操作数以外的数据')
  done.append(dict(action='program_refs',renamed=dict(renamed),operands=len(edits)))
 out.write_bytes(pack_project(raw,bytes(body)));v=decode(out)
 require(len(v['pous'])==len(d['pous']) and all(len(x['networks'])==len(y['networks']) and [len(c['cells']) for c in x['networks']]==[len(c['cells']) for c in y['networks']] for x,y in zip(v['pous'],d['pous'])),'改符号影响程序块')
 require(program_symbols(v)=={renamed.get(x,x) for x in program_symbols(d)},'程序里的符号引用改名回读失败')
 return done

# ---------------- address check ----------------
def project_uses(d,symbols,skip=()):
 """All global addresses referenced by the source project, plus addresses defined in symbol tables."""
 uses=[];b=d['b']
 for pi,p in enumerate(d['pous']):
  for ni,n in enumerate(p['networks']):
   if (pi,ni+1) in skip:continue
   for c in n['cells']:
    for o in c['operands']:
     if o['index']==65535:continue
     if o.get('tag')=='0103' and o.get('sub','')[:2] in ('00','01'):
      s=sub_span(o['sub'],o['address'])
      if s:uses.append(dict(value=f'{p["name"] or "?"}网络{ni+1}',span=s,role='program'))
 for r in symbols.rows:
  info=symbols.info(r['name']) if r['name'] and not r['io'] else None
  if info and info['area'] in AREA_CODE:uses.append(dict(value=f'符号 {r["name"]}',span=span(info),role='symbol',symbol=r['name']))
 return uses

def check_addresses(existing,new,mode,allow):
 allowed=[span(parse_address(a) or dict(area=a[0],number=int(a[1:]))) for a in allow]
 problems=[]
 writes=[u for u in new if u['role'] in ('write','inout')]
 for u in writes:
  if u.get('symbol') or any(overlap(u['span'],a) for a in allowed):continue
  hit=next((e for e in existing if overlap(u['span'],e['span']) and not (e.get('symbol') and e['symbol']==u.get('symbol'))),None)
  if hit:problems.append(f'{u["value"]} 与已有 {hit["value"]} 地址重叠')
 for i,u in enumerate(writes):
  for w in writes[i+1:]:
   if u['span']!=w['span'] and overlap(u['span'],w['span']):problems.append(f'新写入 {u["value"]} 与 {w["value"]} 宽度不同但重叠')
 problems=sorted(set(problems))
 if problems and mode=='error':raise ConfigError('地址冲突：'+'；'.join(problems[:20])+('；…' if len(problems)>20 else '')+'。如确属有意复用，可在 allow_existing 中列出或设 address_check 为 warn')
 return problems

def plan_call_updates(source,items,groups,lib,header,td):
 """For sbr_params on subroutines that are already called: take every call network apart, check that it
 rebuilds as it is (else refuse), and pair it with the new pins' bindings (call_binding, or call_bindings
 {"MAIN:9": value} per call). Micro/WIN itself leaves such calls invalid until redrawn (sample32f);
 a call with the new pin added equals the one the user redrew (sample32g)."""
 d=decode(source);ps=d['pous'];plan={};called=False
 for item in items:
  if not isinstance(item,dict) or 'pou' not in item:continue
  calls=find_calls(d,item['pou'])
  keys={f'{ps[pi]["name"] or "MAIN"}:{ni}':(pi,ni) for pi,ni in calls}
  per=item.get('call_bindings',{});require(isinstance(per,dict),'call_bindings须为对象 {"MAIN:网络号": 值}')
  require(not set(per)-set(keys),f'call_bindings 里的 {sorted(set(per)-set(keys))} 不是 {item["pou"]} 的调用，现有调用：{sorted(keys) or "无"}')
  called|=bool(calls)
  if not calls or item.get('dir')=='TEMP':
   require('call_binding' not in item and not per,f'{item["pou"]} 没有被调用，不用写 call_binding' if not calls else 'TEMP 不在调用框上，不用写 call_binding');continue
  for key,(pi,ni) in keys.items():
   require(key in per or 'call_binding' in item,f'{item["pou"]} 已被 {key.replace(":"," 网络 ")} 调用，须用 call_binding（所有调用共用）或 call_bindings {{"{key}": ...}} 给新参数 {item.get("name")} 接线')
   require(not any(e.get('network')==ni and e.get('action')!='comment' for e in groups.get(pi,[])),f'{key} 要补新引脚，不能同时在 edit_networks 里删除或替换')
   c=plan.get((pi,ni))
   if c is None:
    try:old,notes=read_call(d,pi,ni)
    except ConfigError as exc:raise ConfigError(f'{exc}；这段调用需在 Micro/WIN 里手动改') from exc
    check=td/f'check{pi}_{ni}.smart';edit_pou(source,check,[dict(network=ni,action='replace',instruction=old,**notes)],lib,header,pi)
    v=decode(check);same=norm_cells(v,v['pous'][pi]['networks'][ni-1],True)==norm_cells(d,ps[pi]['networks'][ni-1],True);check.unlink()
    require(same,f'{key} 的调用画法工具复现不了（不是工具或 Micro/WIN 的标准画法），这段调用需在 Micro/WIN 里手动改')
    c=plan[(pi,ni)]=dict(pou_index=pi,pou=ps[pi]['name'] or 'MAIN',network=ni,sbr=item['pou'],item=old,notes=notes,added={})
   c['added'][item['name']]=per.get(key,item.get('call_binding'))
 return list(plan.values()),called
def delete_pous(source,out,names):
 """Delete whole subroutines (sample33r -> 33s, Micro/WIN deleting SBR_1): the block goes, from its 08 E9 03 record
 up to the next block (or, for the last one, up to the 06 NN 00 that precedes the symbol tables); the POU count before
 MAIN drops by one; the subroutine's POU Symbols entry goes, that list's count drops by one and the entries after it
 get their leading position number lowered. Nothing else changes. Only plain subroutines nobody calls any more can go."""
 d=decode(source);b=d['b'];raw=source.read_bytes();ps=d['pous'];main=ps[0]
 require(isinstance(names,list) and names and all(isinstance(n,str) for n in names) and len(set(names))==len(names),'delete_pous须为不重复的子程序名列表')
 real=[q for q in ps if q['name']]  # unnamed starts are byte patterns inside library blocks, not blocks
 count=struct.unpack_from('<H',b,main['offset']-2)[0];require(count==len(real),'程序块计数与块数不符，此工程暂不支持删除子程序')
 cp,records=entries(b);reg={r[0]:r for r in records}
 number=lambda q:struct.unpack_from('<H',b,q['offset']+5)[0]
 sbrs=[q for q in real if q is not main and b[q['offset']+1]==233];top=max(number(q) for q in sbrs) if sbrs else -1
 spans=[];made=[]
 for name in names:
  q=next((q for q in real if q['name']==name),None);require(q is not None,f'delete_pous 找不到子程序 {name}')
  require(q is not main and b[q['offset']+1]==233,f'{name} 不是子程序，只能删除子程序（不能删 MAIN 或中断程序）')
  require(q['networks'],f'{name} 是库程序块（如 Modbus 库），不能删除')
  require(name in reg and struct.unpack_from('<I',b,reg[name][3])[0]==number(q),f'{name} 没有在 POU 符号表里登记，暂不支持删除')
  calls=[(ps[pi]['name'] or 'MAIN',ni) for pi,ni in find_calls(d,name) if ps[pi]['name'] not in names]
  require(not calls,f'{name} 还被调用（'+'、'.join(f'{w} 网络{n}' for w,n in calls)+'），先在 edit_networks 里删除或替换这些网络')
  k=ps.index(q)
  if k+1<len(ps):end=ps[k+1]['offset'];require(ps[k+1]['name'],f'{name} 后面的数据块未知')
  else:
   t=TABLE_RECORD.search(b,q['offset']);require(t is not None,f'{name} 块结尾未知');end=t.start()-3
   require(b[end]==6 and b[end+2]==0,f'{name} 块结尾未知')
  require(b[end-4:end]==b'\x64\0\0\0',f'{name} 块结尾未知')
  spans+=[(q['offset'],end),(reg[name][1],reg[name][2])]
  made.append(dict(name=name,number=number(q),networks=len(q['networks']),last_block=k+1==len(ps),highest_number=number(q)==top))
 left=[number(q) for q in sbrs if q['name'] not in names]
 for m in made:m['gap']=any(n>m['number'] for n in left)
 require([struct.unpack_from('<H',b,r[1])[0] for r in records]==list(range(len(records))),'POU 符号表序号布局未知')
 kept=[r for r in records if r[0] not in names]  # each entry starts with its position; Micro/WIN renumbers the ones after
 renumber=[(r[1],r[1]+2,struct.pack('<H',i)) for i,r in enumerate(kept) if records.index(r)!=i]
 edits=sorted([(main['offset']-2,main['offset'],struct.pack('<H',count-len(names))),(cp,cp+2,struct.pack('<H',len(records)-len(names)))]+renumber+[(a,e,b'') for a,e in spans])
 for x,y in zip(edits,edits[1:]):require(x[1]<=y[0],'删除区域重叠')
 body=bytearray(b)
 for start,end,value in reversed(edits):body[start:end]=value
 out.write_bytes(pack_project(raw,body));v=decode(out);vb=v['b']
 keep=[q for q in real if q['name'] not in names];got=[q for q in v['pous'] if q['name']]
 require([q['name'] for q in got]==[q['name'] for q in keep],'删除后程序块回读失败')
 for x,y in zip(keep,got):
  require(len(x['networks'])==len(y['networks']) and all(b[m['offset']:m['end']]==vb[n['offset']:n['end']] for m,n in zip(x['networks'],y['networks'])),f'{x["name"]} 内容改变')
 require([r[0] for r in entries(vb)[1]]==[r[0] for r in records if r[0] not in names],'删除后 POU 符号表回读失败')
 # put the removed bytes back: exact equality proves nothing else moved
 restored=bytearray(vb)
 for start,end,value in edits:restored[start:start+len(value)]=b[start:end]  # ascending: earlier spans are already back, so offsets are the original ones
 require(bytes(restored)==b,'删除影响了其他数据')
 return made

# Modbus RTU Master (v2.0) library, taken from sample35b (35a + library = 35b apart from MAIN, project name, save times).
# Library symbol table: offsets (from its 08 BA 0B record) of the 27 variable addresses and the memory start, all V;
# the three bit symbols hold bit numbers (byte*8+bit). Checked against an officially compiled project (library at VB348, numbers 16-18/INT 1); see sample35b.
MODBUS_BASE=4000;MODBUS_SIZE=286
MODBUS_BYTE_FIELDS=(77,109,196,281,364,444,525,605,685,765,1103,1172,1245,1319,1414,1499,1578,1650,1733,1832,1918,1983,2054,2125,2190)
MODBUS_BIT_FIELDS=(843,922,1005)
MODBUS_BLOCKS=('MBUS_CTRL','MBUS_MSG','MBUSM1','MBUSM2')
# end of the last symbol table and the record after it; the byte after 03 01 00 00 00 is 4 in projects with a PROFINET
# IDevice table (sample30 lineage, A1) and 1 in those without (hw_A..G, sample36a); adding the library keeps it (35a -> 35b)
TAIL_MARK=re.compile(rb'\x02\x00\x00\x00\x00\x00\x03\x01\x00\x00\x00[\x01\x04]\x00\x08')

def blocks_end(b,ps):
 m=TABLE_RECORD.search(b,ps[-1]['offset']);require(m is not None,'程序块结尾未知');end=m.start()-3
 require(b[end]==6 and b[end+2]==0,'程序块结尾未知');return end

def modbus_parts():
 """Library blocks, symbol table and POU Symbols entries of the donor, with the places that depend on the project."""
 d=decode(MODBUS_DONOR);b=d['b'];ps=d['pous'];named={q['name']:q for q in ps if q['name']}
 require([q['name'] for q in ps if q['name']]==['MAIN',*MODBUS_BLOCKS],'Modbus 样本结构改变')
 end=blocks_end(b,ps);o=[named[n]['offset'] for n in MODBUS_BLOCKS]
 sbr=bytes(b[o[0]:o[3]]);intr=bytes(b[o[3]:end]);sbr_at=[x-o[0] for x in o[:3]]
 t=b.find(b'\x08\xba\x0b\x00\x00');require(t>0 and b.find(b'Modbus RTU Master (v2.0)',t)==t+35,'Modbus 样本库符号表未知')
 m=TAIL_MARK.search(b,t);require(m is not None,'Modbus 样本库符号表结尾未知');table=bytes(b[t:m.start()+6])
 for f in MODBUS_BYTE_FIELDS:require(MODBUS_BASE<=struct.unpack_from('<I',table,f)[0]<MODBUS_BASE+MODBUS_SIZE,'Modbus 样本库地址字段未知')
 for f in MODBUS_BIT_FIELDS:require(MODBUS_BASE*8<=struct.unpack_from('<I',table,f)[0]<(MODBUS_BASE+MODBUS_SIZE)*8,'Modbus 样本库地址字段未知')
 nums={n:table.index(b'\x00'+n.encode()+b'\x00')+16 for n in ('MBUSM1','MBUSM2')}
 cp,records=entries(b);ent=[r for r in records if r[0] in ('MBUS_CTRL','MBUS_MSG')]
 require([r[0] for r in ent]==['MBUS_CTRL','MBUS_MSG'],'Modbus 样本 POU 符号表未知')
 return dict(sbr=sbr,sbr_at=sbr_at,intr=intr,table=table,table_numbers=nums,entries=[(bytes(b[r[1]:r[2]]),r[3]-r[1]) for r in ent])

def modbus_table(table,nums,base,first,intno):
 t=bytearray(table)
 for f in MODBUS_BYTE_FIELDS:struct.pack_into('<I',t,f,struct.unpack_from('<I',t,f)[0]-MODBUS_BASE+base)
 for f in MODBUS_BIT_FIELDS:struct.pack_into('<I',t,f,struct.unpack_from('<I',t,f)[0]+(base-MODBUS_BASE)*8)
 struct.pack_into('<H',t,nums['MBUSM1'],first+2);struct.pack_into('<H',t,nums['MBUSM2'],intno)
 return bytes(t)

def add_modbus_library(source,out,spec,existing=(),mode='error'):
 """Add the Modbus RTU Master (v2.0) library (MBUS_CTRL, MBUS_MSG and their helpers MBUSM1, MBUSM2) to a project
 that has none, as Micro/WIN does when the instructions are dragged in (sample35a -> 35b): the three library
 subroutines go after the last subroutine and MBUSM2 after the last interrupt routine, numbered after the existing
 ones; the block count before MAIN grows by 4; the library symbol table goes after the last symbol table with its
 memory moved to the chosen start; MBUS_CTRL and MBUS_MSG get POU Symbols entries before the first non-subroutine
 entry. The library blocks keep the donor bytes (Micro/WIN rebuilds their cached addresses on compile, as in 35b)."""
 require(isinstance(spec,dict) and not set(spec)-{'name','base'} and spec.get('name')=='modbus_rtu_master','add_library 须为 {"name": "modbus_rtu_master", "base": "VB4000"}')
 at=parse_address(spec.get('base','VB4000'));require(at is not None and at['area']=='V' and at['size']==2,'add_library 的 base 须为 VB 地址，如 VB4000')
 base=at['byte'];require(base+MODBUS_SIZE-1<=BYTE_LIMIT['V'],'库存储区超出 V 区')
 lib_span=('V',base,base+MODBUS_SIZE-1,None)
 hits=sorted({e['value'] for e in existing if overlap(lib_span,e['span'])})
 require(not hits or mode!='error',f'库存储区 VB{base}~VB{base+MODBUS_SIZE-1} 与已有地址重叠：{"、".join(hits[:10])}。请换一个起始地址')
 d=decode(source);b=d['b'];raw=source.read_bytes();ps=d['pous'];main=ps[0]
 real=[q for q in ps if q['name']];names=[q['name'] for q in real]
 require(not set(MODBUS_BLOCKS)&set(names) and b.find(b'Modbus RTU Master')<0,'工程里已经有 Modbus 库')
 count=struct.unpack_from('<H',b,main['offset']-2)[0];require(count==len(real),'程序块计数与块数不符，此工程暂不支持加库')
 kind=lambda q:'MAIN' if q is main else {233:'SBR',234:'INT'}.get(b[q['offset']+1])
 require(all(kind(q) for q in real),'工程里有未知程序块')
 order=[kind(q) for q in real];require(order==sorted(order,key=['MAIN','SBR','INT'].index),'程序块顺序未知（须为 MAIN、子程序、中断程序）')
 number=lambda q:struct.unpack_from('<H',b,q['offset']+5)[0]
 sbrs=[q for q in real if kind(q)=='SBR'];ints=[q for q in real if kind(q)=='INT']
 first=max([number(q) for q in sbrs],default=-1)+1;intno=max([number(q) for q in ints],default=-1)+1
 require(first+2<256 and intno<128,'子程序或中断程序编号已满')
 symbols=Symbols(b);clash=sorted({r['name'] for r in symbols.rows if r['name'] and r['name'].startswith('mModbus')}|(set(names)&set(MODBUS_BLOCKS)))
 require(not clash,f'工程里已有和库同名的符号：{clash[:5]}')
 end=blocks_end(b,ps)
 def block_end(q):
  k=real.index(q);return real[k+1]['offset'] if k+1<len(real) else end
 parts=modbus_parts()
 sbr=bytearray(parts['sbr'])
 for k,o in enumerate(parts['sbr_at']):struct.pack_into('<H',sbr,o+5,first+k)
 intr=bytearray(parts['intr']);struct.pack_into('<H',intr,5,intno)
 sbr_pos=block_end(sbrs[-1] if sbrs else main);int_pos=block_end(ints[-1]) if ints else sbr_pos
 cp,records=entries(b)
 require([struct.unpack_from('<H',b,r[1])[0] for r in records]==list(range(len(records))),'POU 符号表序号布局未知')
 kinds={q['name']:kind(q) for q in real}
 k=next((i for i,r in enumerate(records) if kinds.get(r[0])!='SBR'),len(records))
 ent_pos=records[k][1] if k<len(records) else records[-1][2]
 new_ent=b''
 for i,(e,numat) in enumerate(parts['entries']):
  e=bytearray(e);struct.pack_into('<H',e,0,k+i);struct.pack_into('<I',e,numat,first+i);new_ent+=bytes(e)
 renumber=[(r[1],r[1]+2,struct.pack('<H',i+2)) for i,r in enumerate(records) if i>=k]
 last=list(TABLE_RECORD.finditer(b))[-1].start();marks=[m.start() for m in TAIL_MARK.finditer(b,last)]
 require(len(marks)==1,'符号表结尾未知');table_pos=marks[0]+6
 table=modbus_table(parts['table'],parts['table_numbers'],base,first,intno)
 tcount=struct.unpack_from('<H',b,end+1)[0]
 inserts={}
 for pos,val in ((sbr_pos,bytes(sbr)),(int_pos,bytes(intr)),(ent_pos,new_ent),(table_pos,table)):inserts[pos]=inserts.get(pos,b'')+val
 edits=sorted([(main['offset']-2,main['offset'],struct.pack('<H',count+4)),(end+1,end+3,struct.pack('<H',tcount+1)),(cp,cp+2,struct.pack('<H',len(records)+2))]
              +renumber+[(pos,pos,val) for pos,val in inserts.items()])
 for x,y in zip(edits,edits[1:]):require(x[1]<=y[0],'加库修改区域重叠')
 body=bytearray(b)
 for s0,e0,val in reversed(edits):body[s0:e0]=val
 out.write_bytes(pack_project(raw,body));v=decode(out);vb=v['b']
 got=[q['name'] for q in v['pous'] if q['name']]
 want=[q['name'] for q in [main]+sbrs]+list(MODBUS_BLOCKS[:3])+[q['name'] for q in ints]+['MBUSM2']
 require(got==want,'加库后程序块回读失败')
 gq={q['name']:q for q in v['pous'] if q['name']}
 for q in real:
  y=gq[q['name']];require(len(q['networks'])==len(y['networks']) and all(b[m['offset']:m['end']]==vb[n['offset']:n['end']] for m,n in zip(q['networks'],y['networks'])),f'{q["name"]} 内容改变')
 require([struct.unpack_from('<H',vb,gq[n]['offset']+5)[0] for n in MODBUS_BLOCKS]==[first,first+1,first+2,intno],'库程序块编号回读失败')
 ve=entries(vb)[1];require([r[0] for r in ve]==[r[0] for r in records[:k]]+['MBUS_CTRL','MBUS_MSG']+[r[0] for r in records[k:]],'加库后 POU 符号表回读失败')
 require([struct.unpack_from('<I',vb,r[3])[0] for r in ve[k:k+2]]==[first,first+1],'加库后 POU 符号表编号不符')
 restored=bytearray(vb)
 for s0,e0,val in edits:restored[s0:s0+len(val)]=b[s0:e0]
 require(bytes(restored)==b,'加库影响了其他数据')
 return dict(name='modbus_rtu_master',base=f'VB{base}',range=f'VB{base}~VB{base+MODBUS_SIZE-1}',numbers=dict(MBUS_CTRL=first,MBUS_MSG=first+1,MBUSM1=first+2,MBUSM2_INT=intno),
             after_existing_sbr=bool(sbrs),after_existing_int=bool(ints),base_moved=base!=MODBUS_BASE,no_profinet=b[marks[0]+11]==1,overlap_warnings=hits,span=lib_span)

# Hardware change (CPU model, expansion modules EM0..EM5). Layout from Micro/WIN samples hw_A..G (2026-11-01):
# rebuilding B..G from A/B with these rules gives the Micro/WIN files byte for byte (project name and save times aside).
HW_SAMPLES = {'A':'hw_A_ST40','B':'hw_B_SR60','E':'hw_E_SR30_6modules','F':'hw_F_SR40_6modules','G':'hw_G_SR60_6modules'}
HW_CPU_DONOR = {'ST40':'A','SR30':'E','SR40':'F','SR60':'B','ST60':'hw_PN_ST60_generated'}  # a PN sample's CPU record equals the plain one (checked for SR30, SR40)
HW_CPU_IO = {'ST40':(24,16),'SR30':(18,12),'SR40':(24,16),'SR60':(36,24),'ST60':(36,24)}  # onboard DI/DO
HW_CPU_FLAG = {'ST40':0x04,'SR30':0x14,'SR40':0x14,'SR60':0x14,'ST60':0x04}  # flag byte of byte-size rows in the system symbol table
HW_FLAG_INFERRED = {'ST60'}  # taken from ST40 (no ST60 sample with a system symbol table); confirmed by NEW_HW_PN_ST60_V1 compiling
# module type byte -> name, DI, DO, AI, AQ
HW_MODULES = {0x00:('DE08',8,0,0,0),0x16:('DE16',16,0,0,0),0x02:('DR08',0,8,0,0),0x01:('DT08',0,8,0,0),0x17:('QT16',0,16,0,0),0x18:('QR16',0,16,0,0),
 0x05:('DT32',16,16,0,0),0x06:('DR32',16,16,0,0),0x03:('DT16',8,8,0,0),0x07:('AE04',0,0,4,0),0x13:('AE08',0,0,8,0),0x08:('AQ02',0,0,0,2),
 0x15:('AQ04',0,0,0,4),0x12:('AM03',0,0,2,1),0x09:('AM06',0,0,4,2),0x10:('AR02',0,0,2,0),0x14:('AR04',0,0,4,0),0x11:('AT04',0,0,4,0)}
HW_BY_NAME = {v[0]:(k,)+v[1:] for k,v in HW_MODULES.items()}
HW_MODULE_DONOR = {'DT08':'E','QT16':'E','QR16':'E','AE04':'E','AE08':'E','AQ02':'E','DE08':'F','DE16':'F','DR08':'F','DT32':'F','DR32':'F','DT16':'F',
                   'AQ04':'G','AM03':'G','AM06':'G','AR02':'G','AR04':'G','AT04':'G'}
HW_EMPTY = b'\x00'*8
HW_END = b'\x03\x00\x00\x00'+b'\x00'*24+b'\x01'
HW_REC_END = b'\x01\x00\x00\x00\x00\x01'
HW_FLAG = re.compile(rb'\x01\x02\x00\x02\x00\x02\x00\x00[\x00-\xff]{4}\x00{4}\x04\x00([\x00-\xff])\x00')
HW_DTAIL = bytes.fromhex('0000000002000060000000020000000000')  # default digital I/O symbol row tail
HW_ATAIL = bytes.fromhex('0000000048000000000000020000000000')  # default analog I/O symbol row tail
# PROFINET IDevice projects: after Micro/WIN's PN wizard is run ("生成"), the PN block holds the CPU name and description
# and the CPU id once more (big-endian); the PROFINET IDevice symbol table carries the CPU flag byte. Samples: sample30 (SR60)
# and the same project changed to SR40 then regenerated. Without "生成" the description is missing and the project is refused.
HW_PN_DONOR = {'SR40':'hw_PN_SR40_generated','SR60':'pn_ip','SR30':'hw_PN_SR30_generated','ST60':'hw_PN_ST60_generated'}  # all saved right after "生成"
# (SR30, ST60: sample30 changed in Micro/WIN and regenerated; the tool's result matches them byte for byte)
HW_PN_DESC = re.compile(rb'[\x00-\xff][\x04-\x08]\x00\x00([\x00-\xff])\x00CPU S')  # last transfer area address, then the CPU name

def hw_gap(c):
 """An empty slot: 8 zero bytes, or what Micro/WIN leaves after deleting a module (its type byte, 30 00 80, 4 zeros;
 sample: sample30 with the last module DR08 deleted)."""
 return c==HW_EMPTY or (len(c)==8 and c[0] in HW_MODULES and c[1:]==b'\x30\x00\x80\x00\x00\x00\x00')

def hw_is_module(b,q):return b[q+1:q+4]==b'\x30\x00\x80' and b[q+4:q+10]==b'\x01\x00\x00\x00\x06\x01'

def hw_parts(b):
 """CPU record, tail parameter block, slot table (6 records or None) and I/O symbol table of a project body."""
 s=b.find(b'\x00\x80\x06\x01\x00\x00')-3;require(s>0 and b[s+4]==0x80,'找不到 CPU 硬件记录')
 for p in range(s,s+4000):
  if b[p:p+4]!=b'\x06\x00\x00\x00':continue
  q=p+4
  if hw_is_module(b,q) or hw_gap(b[q:q+8]):break
 else:raise ConfigError('找不到扩展模块槽位表')
 end=b.find(HW_END,q);require(0<end<q+4000,'扩展模块槽位表结尾未知')
 heads=[i for i in range(q,end) if hw_is_module(b,i)]+[end];pre=b[q:heads[0]]
 require(len(pre)%8==0 and all(hw_gap(pre[i:i+8]) for i in range(0,len(pre),8)),'扩展模块槽位表布局未知')
 slots=[None]*(len(pre)//8);gaps=[pre[i:i+8] for i in range(0,len(pre),8)]
 for h,n in zip(heads,heads[1:]):
  rec=b[h:n];tail=[]
  while len(rec)>8 and hw_gap(rec[-8:]) and not rec.endswith(HW_REC_END):tail.insert(0,rec[-8:]);rec=rec[:-8]
  require(rec.endswith(HW_REC_END) and rec[0] in HW_MODULES and rec[49]==len(slots),'扩展模块记录布局未知')
  gaps+=[None]+tail;slots+=[rec]+[None]*len(tail)
 require(len(slots)==6,'扩展模块槽位数不是 6')
 ts=b.find(b'\x08\x00CPU S');te=b.find(b'\x00\x04\x00\xcb\x00\xc8',ts);require(ts>0 and te>ts,'找不到 CPU 参数块')
 cpu=b[ts+2:ts+10].decode('ascii','replace').split()[-1]
 sym=Symbols(b);io=[t for t in sym.tables if t['io'] and t['name']=='I/O 符号'];system=[t for t in sym.tables if t['name']=='系统符号']
 require(len(io)==1,'找不到唯一的 I/O 符号表')
 flags=[m.end()-2 for m in HW_FLAG.finditer(b) if system and system[0]['start']<=m.start()<system[0]['end']]
 return dict(cpu=cpu,start=s,cpu_end=q-4,slots_at=q,slots_end=end,slots=slots,gaps=gaps,tail=(ts,te),io=io[0],flags=flags,has_system=bool(system),symbols=sym,pn=any(t['name']=='PROFINET IDevice' for t in sym.tables))

def hw_relocate(rec,slot):
 rec=bytearray(rec)
 if struct.unpack_from('<H',rec,15)[0]:st=16+16*slot;struct.pack_into('<HHHH',rec,13,st,st+14,st,st+14)  # analog: AIW/AQW start, end
 else:st=8+4*slot;struct.pack_into('<II',rec,13,st,st)  # digital: IB/QB start
 require(rec[42:45]==rec[1:4] and rec[45]==3,'扩展模块样本记录布局未知')
 rec[25]=slot;rec[49]=slot;return bytes(rec)

def hw_pn(b,cur):
 """PN block parts: description span (name + text), positions of the big-endian CPU id, PN table flag positions."""
 t=[x for x in cur['symbols'].tables if x['name']=='PROFINET IDevice']
 if not t:return None
 ms=list(HW_PN_DESC.finditer(b));require(len(ms)<=1,'PN 配置里的 CPU 描述不唯一')
 desc=None
 if ms:
  p=ms[0].start(1);q=p+2+b[p];dl=struct.unpack_from('<H',b,q)[0];desc=(p,q+2+dl)
 cid=b[cur['start']+1:cur['start']+5][::-1];be=[m.start() for m in re.finditer(re.escape(cid),b) if m.start()>cur['tail'][1]]
 flags=[m.end()-2 for m in HW_FLAG.finditer(b) if t[0]['start']<=m.start()<t[0]['end']]
 return dict(desc=desc,be=be,flags=flags,cid=cid)

def hw_donor(key):
 return decode(ROOT/f'samples/{HW_SAMPLES.get(key,key)}.smart')['b']

def hw_io_points(cpu,modules):
 """(area code, address, default name) in Micro/WIN order: AI, AQ by slot, then I, Q (CPU first, then modules by slot)."""
 di,do=HW_CPU_IO[cpu];rows={1:[(i,f'CPU_输入{i}') for i in range(di)],2:[(i,f'CPU_输出{i}') for i in range(do)],4:[],8:[]}
 for k,m in enumerate(modules):
  if not m:continue
  _,nI,nQ,nAI,nAQ=HW_BY_NAME[m]
  rows[4]+=[(16+16*k+2*i,f'EM{k}_输入{i}') for i in range(nAI)];rows[8]+=[(16+16*k+2*i,f'EM{k}_输出{i}') for i in range(nAQ)]
  rows[1]+=[((8+4*k)*8+i,f'EM{k}_输入{i}') for i in range(nI)];rows[2]+=[((8+4*k)*8+i,f'EM{k}_输出{i}') for i in range(nQ)]
 return [(a,addr,name) for a in (4,8,1,2) for addr,name in rows[a]]

def hw_provided(cpu,modules):
 """Bytes of the I and Q process image (0..31) the hardware provides."""
 di,do=HW_CPU_IO[cpu];got={'I':set(range((di+7)//8)),'Q':set(range((do+7)//8))}
 for k,m in enumerate(modules):
  if m:
   _,nI,nQ,_,_=HW_BY_NAME[m];got['I']|=set(range(8+4*k,8+4*k+(nI+7)//8));got['Q']|=set(range(8+4*k,8+4*k+(nQ+7)//8))
 return got

def change_hardware(source,out,spec,existing=(),mode='error'):
 """Change the CPU model and/or the expansion modules as Micro/WIN's system block does: the CPU record, the CPU
 parameter block and the system symbol flags come from a Micro/WIN sample of the new CPU; a new or changed module
 gets the sample record moved to its slot (an unchanged module keeps its own record and settings); the I/O symbol
 table is rebuilt in Micro/WIN order, keeping rows (renamed names, comments) whose address still exists."""
 require(isinstance(spec,dict) and spec and not set(spec)-{'cpu','modules'},'hardware 须为 {"cpu": "SR40", "modules": ["DE16", "DR08"]}，两项都可省略其一')
 d=decode(source);b=d['b'];raw=source.read_bytes();cur=hw_parts(b)
 require(cur['cpu'] in HW_CPU_IO,f'工程 CPU {cur["cpu"]} 还没有样本，暂不支持改硬件')
 cpu=spec.get('cpu',cur['cpu']);require(cpu in HW_CPU_DONOR,f'不支持的 CPU：{cpu}。目前有样本的：{"、".join(HW_CPU_DONOR)}')
 new_cpu=cpu!=cur['cpu']
 pn=hw_pn(b,cur) if new_cpu and cur['pn'] else None
 if new_cpu and cur['pn']:
  require(cpu in HW_PN_DONOR,f'此工程带 PROFINET IDevice 配置，目前只有换成 {"、".join(HW_PN_DONOR)} 的 PN 样本，不能换成 {cpu}')
  require(pn['desc'],'此工程的 PROFINET 配置还没在 Micro/WIN 的 PN 向导里点过“生成”，工具不能换 CPU；请先在 Micro/WIN 里打开 PN 设置点“生成”并保存')
  require(len(pn['be'])==1 and len(pn['flags'])>=1 and all(b[f] in (4,0x14) for f in pn['flags']),'PN 配置里 CPU 型号的布局未知')
 old=[HW_MODULES[r[0]][0] if r else None for r in cur['slots']]
 mods=spec.get('modules',old)
 require(isinstance(mods,list) and len(mods)<=6 and all(m is None or m in HW_BY_NAME for m in mods),
         f'modules 须为最多 6 项的列表（EM0 起），每项为模块名或 null。支持的模块：{"、".join(HW_BY_NAME)}')
 mods=list(mods)+[None]*(6-len(mods));k=next((i for i,m in enumerate(mods) if m is None),6)
 require(all(m is None for m in mods[k:]),'扩展模块须从 EM0 起连续排列，中间不能留空槽')
 require(new_cpu or mods!=old,'hardware 与工程现有硬件相同，无需修改')
 edits=[];donors={}
 def donor(key):
  if key not in donors:donors[key]=hw_donor(key)
  return donors[key]
 if new_cpu:
  dn=donor(HW_PN_DONOR[cpu] if pn else HW_CPU_DONOR[cpu]);dp=hw_parts(dn);require(dp['cpu']==cpu,'CPU 样本不符')
  if pn:
   dpn=hw_pn(dn,dp);require(dpn and dpn['desc'] and len(dpn['be'])==1 and len({dn[f] for f in dpn['flags']})==1,'PN 样本布局未知')
   edits.append(pn['desc']+(dn[dpn['desc'][0]:dpn['desc'][1]],))
   edits.append((pn['be'][0],pn['be'][0]+4,dpn['cid']))
   edits+=[(f,f+1,bytes([dn[dpn['flags'][0]]])) for f in pn['flags'] if b[f]!=dn[dpn['flags'][0]]]
  edits.append((cur['start'],cur['cpu_end'],dn[dp['start']:dp['cpu_end']]))
  edits.append(cur['tail']+(dn[dp['tail'][0]:dp['tail'][1]],))
  require((not cur['has_system'] or len(cur['flags'])>=40) and all(b[f] in (4,0x14) for f in cur['flags']),'系统符号表的 CPU 标志位布局未知')
  edits+=[(f,f+1,bytes([HW_CPU_FLAG[cpu]])) for f in cur['flags'] if b[f]!=HW_CPU_FLAG[cpu]]
 kept=[];recs=[]
 for i,m in enumerate(mods):
  if m is None:recs.append(cur['gaps'][i] if old[i] is None else bytes([cur['slots'][i][0]])+b'\x30\x00\x80\x00\x00\x00\x00')  # as Micro/WIN leaves a deleted slot
  elif m==old[i]:recs.append(cur['slots'][i]);kept.append(f'EM{i} {m}')
  else:
   dn=donor(HW_MODULE_DONOR[m]);rec=next(r for r in hw_parts(dn)['slots'] if r and HW_MODULES[r[0]][0]==m);recs.append(hw_relocate(rec,i))
 if mods!=old:edits.append((cur['slots_at'],cur['slots_end'],b''.join(recs)))
 # I/O symbol table
 io=cur['io'];rows={(r['area'],r['number']):r for r in io['rows']}
 points=hw_io_points(cpu,mods);want={(a,n) for a,n,_ in points}
 default={(a,n):name for a,n,name in hw_io_points(cur['cpu'],old)}
 dropped=[r['name'] for r in io['rows'] if (r['area'],r['number']) not in want and (r['name']!=default.get((r['area'],r['number'])) or r['comment'])]
 kept_rows=[r['name'] for r in io['rows'] if (r['area'],r['number']) in want and r['name']!=default.get((r['area'],r['number']))]
 mine={id(r) for r in io['rows']};others={r['name'] for r in cur['symbols'].rows if r['name'] and id(r) not in mine}
 table=b''
 for idx,(a,n,name) in enumerate(points):
  r=rows.get((a,n))
  if r:row=bytearray(b[r['start']:r['end']]);struct.pack_into('<H',row,0,idx);table+=bytes(row);continue
  require(name not in others,f'I/O 符号 {name} 与已有符号重名')
  nb=name.encode('cp936');size,tail=(4,HW_ATAIL) if a in (4,8) else (1,HW_DTAIL)
  table+=struct.pack('<HHH',idx,2,len(nb))+nb+b'\x00'+bytes([1,2,0,size,a,0,0,0])+struct.pack('<I',n)+tail
 edits.append((io['count_pos'],io['end'],struct.pack('<H',len(points))+table))
 # addresses the program or symbol tables use that the new hardware no longer has (process image bytes 0..31 only)
 got=hw_provided(cpu,mods);missing=[]
 for e in existing:
  a,lo,hi,_=e['span']
  if a in got and any(x<32 and x not in got[a] for x in range(lo,hi+1)):missing.append(e['value'])
 missing=sorted(set(missing))
 require(not missing or mode!='error','新硬件没有这些 I/Q 地址，但程序或符号表在用：'+'、'.join(missing[:15])+('…' if len(missing)>15 else '')+'。确属有意可设 address_check 为 warn')
 edits.sort()
 for x,y in zip(edits,edits[1:]):require(x[1]<=y[0],'改硬件的修改区域重叠')
 body=bytearray(b)
 for s0,e0,val in reversed(edits):body[s0:e0]=val
 out.write_bytes(pack_project(raw,body));v=decode(out);vb=v['b'];vp=hw_parts(vb)
 require(vp['cpu']==cpu and [HW_MODULES[r[0]][0] if r else None for r in vp['slots']]==mods,'改硬件后回读不符')
 require([(r['area'],r['number']) for r in vp['io']['rows']]==[(a,n) for a,n,_ in points],'改硬件后 I/O 符号表回读不符')
 require(all(vb[f]==HW_CPU_FLAG[cpu] for f in vp['flags']),'改硬件后系统符号标志位不符')
 if pn:vpn=hw_pn(vb,vp);require(vb[vpn['desc'][0]:vpn['desc'][1]]==dn[dpn['desc'][0]:dpn['desc'][1]] and len(vpn['be'])==1,'改硬件后 PN 配置回读不符')
 require([(p['name'],[vb[n['offset']:n['end']] for n in p['networks']]) for p in v['pous']]==[(p['name'],[b[n['offset']:n['end']] for n in p['networks']]) for p in d['pous']],'改硬件影响了程序')
 restored=bytearray(vb)
 for s0,e0,val in edits:restored[s0:s0+len(val)]=b[s0:e0]
 require(bytes(restored)==b,'改硬件影响了其他数据')
 flag_guess=new_cpu and cpu in HW_FLAG_INFERRED and bool(cur['flags'])
 notes=[]
 if flag_guess:notes.append(f'系统符号表的 CPU 标志位按 ST40 取 {HW_CPU_FLAG[cpu]:#04x}（已由 NEW_HW_PN_ST60_V1 编译确认）')
 if pn:notes.append('PROFINET IDevice 配置里的 CPU 型号/描述已按样本改好；PN 设备名、传送区等设置保留原样')
 if new_cpu:notes.append('CPU 的输入滤波等参数恢复为该型号默认值（来自样本），原设置未保留')
 if new_cpu and cpu.startswith('SR') and not cur['cpu'].startswith('SR'):notes.append('SR 为继电器输出，不能用高速脉冲输出（PTO/PWM/运动控制）')
 if any(m and HW_BY_NAME[m][3]+HW_BY_NAME[m][4] for i,m in enumerate(mods) if m!=old[i]):notes.append('新加模拟量模块为默认量程/滤波，需在 Micro/WIN 系统块里按实际设置')
 notes.append('只检查了 I/Q 过程映像区（字节 0~31）的地址；AIW/AQW 地址未检查')
 return dict(cpu_before=cur['cpu'],cpu=cpu,modules_before=old,modules=mods,modules_kept=kept,io_symbols=len(points),
             io_symbols_renamed_kept=kept_rows,io_symbols_dropped=dropped,missing_addresses=missing,pn_project=cur['pn'],pn_cpu_changed=bool(pn),cpu_changed=new_cpu,system_flag_inferred=flag_guess,notes=notes)

PN_NAME = re.compile(r'[a-z0-9]([a-z0-9.\-]*[a-z0-9])?')

def pn_station(b,cur):
 """The PROFINET device name in the system block (fixed zero-padded field right before the CPU record, after IP, mask,
 gateway) and in the PN block (u16 length, name, IP, mask, gateway)."""
 ns=cur['start']-92;z=b.find(b'\x00',ns);old=b[ns:z]
 require(PN_NAME.fullmatch(old.decode('ascii','replace')) and not any(b[z:cur['start']+1]),'系统块里的 PROFINET 设备名布局未知')
 pat=struct.pack('<H',len(old))+old+b[ns-12:ns];hits=[m.start() for m in re.finditer(re.escape(pat),b) if m.start()>cur['tail'][1]]
 require(len(hits)==1,'PN 配置块里的 PROFINET 设备名布局未知（可能还没在 PN 向导里点过“生成”）')
 return dict(name=old.decode('ascii'),field=(ns,cur['start']+1),pn=(hits[0],hits[0]+2+len(old)),addr=b[ns-12:ns])

def pn_ipv4(text,what):
 require(isinstance(text,str) and re.fullmatch(r'(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})',text) and all(int(x)<=255 for x in text.split('.')),f'{what} 须为 IPv4 地址，如 192.168.0.10')
 return [int(x) for x in text.split('.')]

PN_AREA_MAX = 8  # Micro/WIN's PN wizard allows up to 8 transfer areas (sample sample30 with 8 areas)

def pn_blen(b,pos):
 """Length of an expected-configuration block: a length byte, or ff and then the length - 2 as BE u16 at +2 (8-area sample)."""
 return struct.unpack_from('>H',b,pos+2)[0]+2 if b[pos]==0xff else b[pos]

def pn_set_blen(h,L):
 h[0],h[2:4]=(L,b'\x00\x00') if L<0xff else (0xff,struct.pack('>H',L-2))

def pn_area_rec(a):
 """A transfer area record in the PN block: id, length, name, type (1 = I, 2 = Q), byte address (1152 = IB1152)."""
 nb=a['name'].encode('cp936')
 return b'\x00'+struct.pack('<IIH',a['id'],a['length'],len(nb))+nb+b'\x00\x00\x02\x03\x02'+bytes([1 if a['type']=='I' else 2])+b'\x00\x00\x00'+struct.pack('<H',a['address'])+b'\x00\x00'

def pn_sub_rec(a):
 """A transfer area submodule record in the expected-configuration block (big-endian id and length)."""
 i=a['type']=='I'
 return struct.pack('>H',a['id'])+b'\x00\x00'+bytes([0x10 if i else 0x20,0])+struct.pack('>H',a['length'])+b'\x00'+bytes([0x82 if i else 0x81])+b'\x00\x00\x00'+bytes([0 if i else 1])+struct.pack('>H',a['length'])+b'\x00\x01\x00\x01\x00\x00\x00\x00'

def pn_cr(areas):
 """IO data lengths: (Q side, I side) = data + one status byte per area + 1, at least 40 bytes."""
 n=len(areas);q=sum(a['length'] for a in areas if a['type']=='Q');i=sum(a['length'] for a in areas if a['type']=='I')
 return max(40,q+n+1),max(40,i+n+1)

def pn_transfer(b,st):
 """The PN transfer areas. Front part (after the PN name/IP): 03 00 00 00 00, count, area records (pn_area_rec), then
 the CPU description. Tail (after the description): u32 total length, then four blocks [length byte, type byte]:
 1) IO CRs, each with its data length (BE u16 after ff ff ff ff; Q side first); 2) expected submodules: length - 12 at
 +11, length - 28 at +27, count at +45, 24-byte records from +46 (subslot 1, the areas, 8001, 8000); 3) at +17 the Q side
 length twice and doubled (LE u16); 4) address table: count (BE u16) at +14, then id, I bit address, Q bit address
 (BE, ffffffff when unused). Samples (sample30, 2 areas I/Q at 1152, length 40): both addresses 1160, both lengths 60,
 area 1 length 128, area 1 renamed, area 1 deleted, area 3 added as QB1192 or IB1192 (length 40)."""
 p=st['pn'][1]+12;require(b[p:p+5]==b'\x03\x00\x00\x00\x00' and 1<=b[p+5]<=8,'PN 传送区布局未知')
 n=b[p+5];q=p+6;areas=[]
 for k in range(n):
  require(b[q]==0,'PN 传送区布局未知')
  rid,ln,nl=struct.unpack_from('<IIH',b,q+1);e=q+11+nl
  require(b[e:e+5]==b'\x00\x00\x02\x03\x02' and b[e+5] in (1,2) and b[e+6:e+9]==b'\x00\x00\x00' and b[e+11:e+13]==b'\x00\x00','PN 传送区布局未知')
  a=dict(id=rid,name=b[q+11:e].decode('cp936'),type='IQ'[b[e+5]-1],length=ln,address=struct.unpack_from('<H',b,e+9)[0])
  require(pn_area_rec(a)==b[q:e+13],'PN 传送区布局未知');areas.append(a);q=e+13
 m=HW_PN_DESC.match(b,q-4);require(m,'PN 传送区之后不是 CPU 描述，布局未知')
 nl=b[q];de=q+2+nl;dl=struct.unpack_from('<H',b,de)[0];de+=2+dl
 x=b.find(b'\x42\xd0\x00\x00\x00\x00\x30\x80\x30\x80',de);require(de<x<de+400,'PN 配置里 IO 数据块的布局未知')
 blk=[];pos=x
 for typ in (0xd0,0xd0,0xd0,0xd7):
  require(b[pos+1]==typ and pn_blen(b,pos)>0 and (b[pos]==0xff or b[pos+2:pos+4]==b'\x00\x00'),'PN 配置里 IO 数据块的布局未知');blk.append(pos);pos+=pn_blen(b,pos)
 require(struct.unpack_from('<I',b,x-4)[0]==pos-x,'PN 配置里 IO 数据总长度不符')
 b1,b2,b3,b4=blk
 cr=[m.start()+4 for m in re.finditer(re.escape(b'\xff\xff\xff\xff'),b[b1:b2])];require(len(cr)==2,'PN 配置里 IO 数据长度的布局未知');cr=[b1+c for c in cr]
 require([struct.unpack_from('>H',b,c)[0] for c in cr]==list(pn_cr(areas)),'PN 配置里 IO 数据长度与传送区不符')
 L2=pn_blen(b,b2);cnt=b[b2+45]
 require(cnt==n+3 and L2==46+24*cnt and struct.unpack_from('>H',b,b2+10)[0]==L2-12 and struct.unpack_from('>H',b,b2+26)[0]==L2-28,'PN 配置里子模块表的布局未知')
 recs=[b[b2+46+24*k:b2+70+24*k] for k in range(cnt)]
 require(recs[0][:2]==b'\x00\x01' and recs[-2][:2]==b'\x80\x01' and recs[-1][:2]==b'\x80\x00' and recs[1:-2]==[pn_sub_rec(a) for a in areas],'PN 配置里子模块表与传送区不符')
 cq=pn_cr(areas)[0];require(b[b3+17:b3+23]==struct.pack('<HHH',cq,cq,2*cq),'PN 配置里 IO 数据长度的布局未知')
 require(pn_blen(b,b4)==16+10*n and struct.unpack_from('>H',b,b4+14)[0]==n and b[b4+16:b4+16+10*n]==b''.join(pn_table_rec(a) for a in areas),'PN 配置里传送区地址表与传送区不符')
 return dict(areas=areas,front=(p,q),total=x-4,cr=cr,sub=(b2,b2+L2),head=b[b2:b2+46],keep=(recs[0],recs[-2],recs[-1]),triple=b3+17,table=(b4,b4+pn_blen(b,b4)),table_head=b[b4:b4+14])

def pn_table_rec(a):
 return struct.pack('>HII',a['id'],a['address']*8 if a['type']=='I' else 0xffffffff,a['address']*8 if a['type']=='Q' else 0xffffffff)

def pn_transfer_edits(tr,areas):
 """Edits that replace the transfer areas of a project (tr from pn_transfer) by areas."""
 n=len(areas);cq,ci=pn_cr(areas);L2=46+24*(n+3);L4=16+10*n
 require(n<=PN_AREA_MAX and cq<256 and ci<256,f'传送区太多（最多 {PN_AREA_MAX} 个）')
 old=tr['areas'];oq,oi=pn_cr(old);d=(L2-tr['sub'][1]+tr['sub'][0])+(L4-tr['table'][1]+tr['table'][0])
 head=bytearray(tr['head']);pn_set_blen(head,L2);head[10:12]=struct.pack('>H',L2-12);head[26:28]=struct.pack('>H',L2-28);head[45]=n+3
 thead=bytearray(tr['table_head']);pn_set_blen(thead,L4)
 return [(tr['front'][0],tr['front'][1],b'\x03\x00\x00\x00\x00'+bytes([n])+b''.join(pn_area_rec(a) for a in areas)),
         (tr['total'],tr['total']+4,None,d),
         (tr['cr'][0],tr['cr'][0]+2,struct.pack('>H',cq)),(tr['cr'][1],tr['cr'][1]+2,struct.pack('>H',ci)),
         (tr['sub'][0],tr['sub'][1],bytes(head)+tr['keep'][0]+b''.join(pn_sub_rec(a) for a in areas)+tr['keep'][1]+tr['keep'][2]),
         (tr['triple'],tr['triple']+6,struct.pack('<HHH',cq,cq,2*cq)),
         (tr['table'][0],tr['table'][1],bytes(thead)+struct.pack('>H',n)+b''.join(pn_table_rec(a) for a in areas))]

def pn_new_areas(tr,spec):
 """The wanted transfer areas from the profinet spec: transfer_areas (full list; existing areas named by "area", the others
 are new and take the lowest free ids from 1000, as Micro/WIN does; existing areas left out are deleted) or the older transfer_address/transfer_length (all areas)."""
 old=tr['areas'];byname={a['name']:a for a in old}
 if 'transfer_areas' in spec:
  require(not {'transfer_address','transfer_length'}&set(spec),'transfer_areas 不能与 transfer_address/transfer_length 同时用')
  items=spec['transfer_areas']
  require(isinstance(items,list) and 1<=len(items)<=PN_AREA_MAX and all(isinstance(x,dict) and not set(x)-{'area','name','type','address','length'} for x in items),
   f'transfer_areas 须为 1~{PN_AREA_MAX} 项的列表，每项如 {{"area": "传送区01", "name": "输入", "length": 64}}（改现有区）或 {{"type": "Q", "address": 1192, "length": 40}}（新增）；没列出的现有传送区会被删除')
  kept=[];new=[];used=set()
  for x in items:
   if 'area' in x:
    require(x['area'] in byname,f'没有名为 {x["area"]} 的传送区（现有：{"、".join(byname)}）');require(x['area'] not in used,f'传送区 {x["area"]} 列了两次');used.add(x['area'])
    a=dict(byname[x['area']]);require(x.get('type',a['type'])==a['type'],f'不能改传送区 {x["area"]} 的类型（I/Q）；请删掉它再新增一个')
    a.update({k:x[k] for k in ('name','address','length') if k in x});kept.append(a)
   else:
    require(x.get('type') in ('I','Q') and 'address' in x and 'length' in x,'新增的传送区须写 type（"I" 或 "Q"）、address、length')
    new.append(x)
  taken={a['id'] for a in kept};free=(i for i in range(1000,2000) if i not in taken)  # sample: area 1 deleted, a new one is 1000 / 传送区01 again
  for x in new:
   nid=next(free);kept.append(dict(id=nid,name=x.get('name','传送区%02d'%(nid-999)),type=x['type'],length=x['length'],address=x['address']))
  areas=sorted(kept,key=lambda a:a['id'])  # records are kept in id order
 else:
  areas=[dict(a) for a in old]
  for a in areas:
   if 'transfer_address' in spec:a['address']=spec['transfer_address']
   if 'transfer_length' in spec:a['length']=spec['transfer_length']
 for a in areas:
  require(type(a['length']) is int and 1<=a['length']<=128,f'传送区 {a["name"]} 的长度须为 1~128 的整数')
  require(type(a['address']) is int and 1152<=a['address'] and a['address']+a['length']-1<=1279,f'传送区 {a["name"]} 须在 {a["type"]}B1152~{a["type"]}B1279 内：{a["address"]}~{a["address"]+a["length"]-1} 超出')
  require(isinstance(a['name'],str) and a['name'].strip()==a['name'] and a['name'],'传送区名称不能为空，首尾不能有空格')
  try:nb=a['name'].encode('cp936')
  except UnicodeEncodeError:raise ConfigError(f'传送区名称 {a["name"]} 含 GBK 编码不了的字符')
  require(len(nb)<=32 and b'\x00' not in nb,f'传送区名称 {a["name"]} 太长（最多 32 字节，汉字算 2 字节）')
 require(len({a['name'] for a in areas})==len(areas),'传送区名称重复')
 for k,a in enumerate(areas):
  for c in areas[k+1:]:
   require(a['type']!=c['type'] or a['address']+a['length']<=c['address'] or c['address']+c['length']<=a['address'],f'传送区 {a["name"]} 与 {c["name"]} 的 {a["type"]} 地址重叠')
 return areas

def change_profinet(source,out,spec,existing=(),mode='error'):
 """Change the PROFINET device name and/or the Ethernet address as Micro/WIN's PN wizard does ("生成"): the system block
 (IP, mask, gateway, name) and the copy in the PN block. Samples: name plc200b2 -> plc200a1; IP .18 -> .20; IP and
 gateway changed to 192.168.1.100 / 192.168.1.1 (only these two places change; addresses are stored little-endian);
 transfer areas: both start addresses 1152 -> 1160, both lengths 40 -> 60 (see pn_transfer)."""
 keys={'name','ip','subnet_mask','gateway','transfer_address','transfer_length','transfer_areas'}
 require(isinstance(spec,dict) and spec and not set(spec)-keys,'profinet 须为 {"name": "plc200a1", "ip": "192.168.0.10", "subnet_mask": "255.255.255.0", "gateway": "192.168.0.1", "transfer_address": 1152, "transfer_length": 40} 或 "transfer_areas": [...]，各项都可省略，至少一项')
 d=decode(source);b=d['b'];raw=source.read_bytes();cur=hw_parts(b)
 require(cur['pn'],'此工程没有 PROFINET IDevice 配置，不能改 PN 设置')
 st=pn_station(b,cur);a=st['addr'];old=dict(ip=a[3::-1],subnet_mask=a[7:3:-1],gateway=a[11:7:-1])
 name=spec.get('name',st['name'])
 require(isinstance(name,str) and len(name)<=63 and PN_NAME.fullmatch(name) and not re.fullmatch(r'[0-9.]+',name),
   'PROFINET 设备名须为 1~63 个小写字母、数字、“-”或“.”，首尾须为字母或数字，且不能全是数字')
 new={k:bytes(pn_ipv4(spec[k],{'ip':'ip','subnet_mask':'subnet_mask','gateway':'gateway'}[k])) if k in spec else old[k] for k in old}
 m=int.from_bytes(new['subnet_mask'],'big');ip=int.from_bytes(new['ip'],'big');gw=int.from_bytes(new['gateway'],'big')
 require(m and m!=0xffffffff and (~m&0xffffffff)&((~m&0xffffffff)+1)==0,'子网掩码须为连续的 1，如 255.255.255.0')
 host=lambda x:x&~m&0xffffffff
 require(new['ip'][0] not in (0,127) and new['ip'][0]<224 and host(ip) not in (0,~m&0xffffffff),'IP 地址不能是网络地址、广播地址、0.x、127.x 或组播地址')
 require(gw==0 or (gw&m==ip&m and host(gw) not in (0,~m&0xffffffff) and gw!=ip),'网关须与 IP 在同一子网、不能与 IP 相同（不用网关时写 0.0.0.0）')
 addr=new['ip'][::-1]+new['subnet_mask'][::-1]+new['gateway'][::-1]
 tr=pn_transfer(b,st);olda=tr['areas'];areas=pn_new_areas(tr,spec);tchg=areas!=olda
 require(name!=st['name'] or addr!=a or tchg,'PROFINET 设置与工程现有设置相同，无需修改')
 nb=name.encode('ascii');fs,fe=st['field'];ps,pe=st['pn']
 edits=[(fs-12,fe,addr+nb+b'\x00'*(fe-fs-len(nb))),(ps,pe+12,struct.pack('<H',len(nb))+nb+addr)]
 if tchg:
  te=pn_transfer_edits(tr,areas);s0,e0,_,dd=te[1];te[1]=(s0,e0,struct.pack('<I',struct.unpack_from('<I',b,s0)[0]+dd));edits+=te
 # I/Q addresses the program or symbol tables use in the old transfer areas but not in the new ones
 cover=lambda lst,ar:{x for c in lst if c['type']==ar for x in range(c['address'],c['address']+c['length'])}
 missing=[]
 if tchg:
  for e in existing:
   ar,lo,hi,_=e['span']
   if ar in ('I','Q') and any(x in cover(olda,ar) and x not in cover(areas,ar) for x in range(lo,hi+1)):missing.append(e['value'])
 missing=sorted(set(missing))
 require(not missing or mode!='error','新传送区不再包含这些程序或符号表在用的 I/Q 地址：'+'、'.join(missing[:15])+('…' if len(missing)>15 else '')+'。确属有意可设 address_check 为 warn')
 edits.sort()
 for x,y in zip(edits,edits[1:]):require(x[1]<=y[0],'改 PROFINET 设置的修改区域重叠')
 body=bytearray(b)
 for s0,e0,val in reversed(edits):body[s0:e0]=val
 out.write_bytes(pack_project(raw,body));v=decode(out);vb=v['b'];vst=pn_station(vb,hw_parts(vb))
 vtr=pn_transfer(vb,vst)
 require(vst['name']==name and vst['addr']==addr and vtr['areas']==areas,'改 PROFINET 设置后回读不符')
 require([(p['name'],[vb[n['offset']:n['end']] for n in p['networks']]) for p in v['pous']]==[(p['name'],[b[n['offset']:n['end']] for n in p['networks']]) for p in d['pous']],'改 PROFINET 设置影响了程序')
 restored=bytearray(vb)
 for s0,e0,val in edits:restored[s0:s0+len(val)]=b[s0:e0]
 require(bytes(restored)==b,'改 PROFINET 设置影响了其他数据')
 txt=lambda x:'.'.join(map(str,x))
 notes=['PN 控制器侧（如 S7-1200/1500 的 TIA 工程）里的设备名/IP 要改成一致']
 if addr!=a:notes.append('下载后 PLC 的 IP 会变；Micro/WIN 通信设置里要用新 IP 才能再连上')
 if tchg:notes.append('PN 控制器侧的 IDevice 传送区（个数、I/O 长度与地址）也要按新设置改；程序里读写传送区的 IB/QB 地址请自行核对')
 if tchg and any(x['length']<40 for x in areas):notes.append('有长度小于 40 的传送区：IO 数据不足 40 字节时补到 40（与 Micro/WIN 样本一致）')
 if tchg and pn_cr(areas)[0]*2>255:notes.append('Q 传送区合计较长，“IO 数据长度 × 2”超过 255，按两字节（低位在前）写入，没有样本')
 return dict(name_before=st['name'],name=name,**{k+'_before':txt(old[k]) for k in old},**{k:txt(new[k]) for k in new},
             mask_changed=new['subnet_mask']!=old['subnet_mask'],transfer_before=[dict(name=x['name'],type=x['type'],address=x['address'],length=x['length']) for x in olda],
             transfer=[dict(name=x['name'],type=x['type'],address=x['address'],length=x['length']) for x in areas],transfer_changed=tchg,
             transfer_areas_changed=tchg and 'transfer_areas' in spec,missing_addresses=missing,notes=notes)

def generate(config):
 config=pathlib.Path(config).resolve();cfg=json.loads(config.read_text(encoding='utf8'))
 if all(cfg.get(k) is None for k in ('add_library','hardware','profinet','new_pous')):return _generate(config,cfg,None)
 source=(config.parent/cfg['source']).resolve();out=(config.parent/cfg['output']).resolve()
 require(not out.exists() and not out.with_suffix('.audit.json').exists(),'输出或审计已存在，拒绝覆盖')
 mode=cfg.get('address_check','error');require(mode in ('error','warn','off'),'address_check须为error/warn/off')
 out.parent.mkdir(parents=True,exist_ok=True);made=dict(library=None,hardware=None,profinet=None,new_pous=None)
 with tempfile.TemporaryDirectory(prefix='smart-lib-',dir=out.parent) as pre:
  if cfg.get('new_pous') is not None:  # first, so a library added below goes after the new subroutines
   target=pathlib.Path(pre)/'newpous.smart';made['new_pous']=add_pous(source,target,cfg['new_pous'],pre);source=target
  if cfg.get('hardware') is not None:
   target=pathlib.Path(pre)/'hardware.smart';sd=decode(source)
   made['hardware']=change_hardware(source,target,cfg['hardware'],project_uses(sd,Symbols(sd['b'])) if mode!='off' else [],mode);source=target
  if cfg.get('profinet') is not None:
   target=pathlib.Path(pre)/'profinet.smart';sd=decode(source);made['profinet']=change_profinet(source,target,cfg['profinet'],project_uses(sd,Symbols(sd['b'])) if mode!='off' else [],mode);source=target
  if cfg.get('add_library') is not None:
   target=pathlib.Path(pre)/'library.smart';sd=decode(source)
   made['library']=add_modbus_library(source,target,cfg['add_library'],project_uses(sd,Symbols(sd['b'])) if mode!='off' else [],mode);source=target
  return _generate(config,cfg,(source,made))

def _generate(config,cfg,library):
 config=pathlib.Path(config).resolve();cfg=json.loads(config.read_text(encoding='utf8'))
 require(not set(cfg)-{'source','output','instructions','modules','business','symbols','symbol_edits','delete_symbol_tables','symbol_tables','sbr_params','main_temps','edit_networks','delete_pous','new_pous','sbr_networks','add_library','hardware','profinet','address_check','allow_existing'},'未知顶层配置项')
 source=(config.parent/cfg['source']).resolve();out=(config.parent/cfg['output']).resolve()
 require(not out.exists() and not out.with_suffix('.audit.json').exists(),'输出或审计已存在，拒绝覆盖')
 mode=cfg.get('address_check','error');require(mode in ('error','warn','off'),'address_check须为error/warn/off')
 allow=cfg.get('allow_existing',[]);require(isinstance(allow,list) and all(isinstance(a,str) and (parse_address(a) or re.fullmatch(r'[TC][0-9]+',a)) for a in allow),'allow_existing须为地址列表（I/Q/V/M或T/C）')
 original=source.read_bytes();libmade=hwmade=pnmade=newmade=None
 if library:source,made=library;libmade,hwmade,pnmade,newmade=made['library'],made['hardware'],made['profinet'],made['new_pous']
 sd=decode(source);header=lad_header(sd)
 symbols=Symbols(sd['b']);lib=Library(symbols=symbols);reports=[];modules=[];edits=[];added=[];new_uses=[]
 items=cfg.get('instructions',[])+(business(cfg['business']) if cfg.get('business') else [])
 require(items or cfg.get('modules') or cfg.get('symbols') or cfg.get('edit_networks') or cfg.get('symbol_edits') or cfg.get('symbol_tables') or cfg.get('delete_symbol_tables') or cfg.get('sbr_params') or cfg.get('main_temps') or cfg.get('delete_pous') or cfg.get('sbr_networks') or libmade or hwmade or pnmade or newmade,'未指定任何生成内容');out.parent.mkdir(parents=True,exist_ok=True)
 names=[p['name'] for p in sd['pous']];groups={}
 sbr_nets=cfg.get('sbr_networks') or []
 require(isinstance(sbr_nets,list) and all(isinstance(x,dict) and set(x)=={'pou','instructions'} and isinstance(x['instructions'],list) and x['instructions'] for x in sbr_nets),'sbr_networks每项须为 {"pou": 子程序名, "instructions": [...]}')
 for x in sbr_nets:
  require(x['pou'] in names[1:],f'sbr_networks 找不到子程序 {x["pou"]}')
  require(sd['pous'][names.index(x['pou'])]['networks'],f'{x["pou"]} 是库程序块，不能追加网络')
 require(len({x['pou'] for x in sbr_nets})==len(sbr_nets),'sbr_networks 同一子程序只能写一项')
 for e in cfg.get('edit_networks',[]):
  require(isinstance(e,dict),'edit_networks每项须为对象')
  pou=e.get('pou');require(pou is None or pou in names,f'edit_networks 找不到子程序 {pou}')
  groups.setdefault(0 if pou in (None,names[0]) else names.index(pou),[]).append(e)
 skip={(pi,e.get('network')) for pi,es in groups.items() for e in es if e.get('action')!='comment'}
 existing=project_uses(sd,symbols,skip) if mode!='off' else []
 if libmade:existing.append(dict(value=f'Modbus 库存储区 {libmade["range"]}',span=libmade.pop('span'),role='library'))
 sym_edits=[];tables_made=[];tables_deleted=[];params_made=[];temps_made=[];calls_plan=[];calls_updated=[];touched_called=False;deleted=[]
 with tempfile.TemporaryDirectory(prefix='smart-named-',dir=out.parent) as td:
  td=pathlib.Path(td)
  if cfg.get('symbol_edits'):
   require(isinstance(cfg['symbol_edits'],list),'symbol_edits须为列表')
   target=td/'symbol_edits.smart';sym_edits=edit_symbols(source,target,cfg['symbol_edits'],existing if mode=='error' else []);source=target
   symbols=Symbols(decode(source)['b']);lib.symbols=symbols
   if mode!='off':existing=project_uses(decode(source),symbols,skip)
   new_uses+=[dict(value=s['name'],span=span(parse_address(s['address'])),role='define',symbol=s.get('rename',s['name'])) for s in sym_edits if 'address' in s]
  if cfg.get('delete_symbol_tables'):
   target=td/'tables_deleted.smart';tables_deleted=delete_tables(source,target,cfg['delete_symbol_tables']);source=target
   symbols=Symbols(decode(source)['b']);lib.symbols=symbols
   if mode!='off':existing=project_uses(decode(source),symbols,skip)
  if cfg.get('symbol_tables'):
   require(isinstance(cfg['symbol_tables'],list),'symbol_tables须为列表')
   target=td/'tables.smart';tables_made=add_tables(source,target,cfg['symbol_tables']);source=target
   lib.symbols=Symbols(decode(source)['b'])
  if cfg.get('symbols'):
   target=td/'symbols.smart';added=add_symbols(source,target,cfg['symbols'],existing if mode=='error' else []);source=target
   lib.symbols=Symbols(decode(source)['b'])
   new_uses+=[dict(value=s['name'],span=span(parse_address(s['address'])),role='define',symbol=s['name']) for s in added]
  if cfg.get('sbr_params'):
   require(isinstance(cfg['sbr_params'],list),'sbr_params须为列表')
   calls_plan,touched_called=plan_call_updates(source,cfg['sbr_params'],groups,lib,header,td)
   target=td/'params.smart';params_made=add_params(source,target,cfg['sbr_params'],allow_called=touched_called);source=target
  if cfg.get('main_temps'):
   require(isinstance(cfg['main_temps'],list),'main_temps须为列表')
   pseudo=[dict(instruction='CALL',pou=c['sbr'],bindings=c['added']) for c in calls_plan]
   target=td/'temps.smart';temps_made=add_main_temps(source,target,cfg['main_temps'],string_bound_temps(source,(cfg.get('instructions') or [])+pseudo));source=target
  for pi in sorted({c['pou_index'] for c in calls_plan}):
   todo=[c for c in calls_plan if c['pou_index']==pi]
   target=td/f'calls{pi}.smart'
   try:got=edit_pou(source,target,[dict(network=c['network'],action='replace',instruction=dict(c['item'],bindings=dict(c['item']['bindings'],**c['added'])),**c['notes']) for c in todo],lib,header,pi)
   except ConfigError as exc:raise ConfigError(f'给已有调用补新引脚时出错：{exc}') from exc
   source=target
   for c,r in zip(todo,got):new_uses+=r.pop('uses',[]);calls_updated.append(dict(pou=c['pou'],network=c['network'],sbr=c['sbr'],added=c['added']))
  for pi in sorted(groups):
   target=td/f'edited{pi}.smart';got=edit_pou(source,target,groups[pi],lib,header,pi);source=target;edits+=got
   for r in got:new_uses+=r.pop('uses',[])
  if cfg.get('delete_pous') is not None:
   gone=cfg['delete_pous'];require(isinstance(gone,list),'delete_pous须为列表')
   still=[w for w in [names[pi] for pi in groups if pi]+[x.get('pou') for x in cfg.get('sbr_params') or [] if isinstance(x,dict)]
          +[j.get('source_pou') for j in cfg.get('modules') or [] if isinstance(j,dict)]+[x['pou'] for x in sbr_nets]+[x.get('pou') for x in items if isinstance(x,dict) and x.get('instruction')=='CALL'] if w in gone]
   require(not still,f'要删除的子程序 {sorted(set(still))} 还在本配置的 edit_networks/sbr_params/modules/调用里使用')
   target=td/'deleted.smart';deleted=delete_pous(source,target,gone);source=target
  for i,job in enumerate(cfg.get('modules',[])):
   require(isinstance(job,dict) and {'source_pou','name','bindings'}<=set(job) and not set(job)-{'source_pou','name','bindings','enable'},'module须提供source_pou/name/bindings，可选enable')
   d=decode(source);require(job['name'] not in [p['name'] for p in d['pous']],'子程序名重复')
   nb=job['name'].encode('cp936');require(1<=len(nb)<=23,'名称CP936字节长度须1至23')
   tempname=('Z'+str(i).zfill(len(job['source_pou'].encode('cp936'))-1));require(tempname not in [p['name'] for p in d['pous']],'中间名称冲突')
   a=td/f'clone{i}.smart'
   try:number,uses=clone_module(source,a,job,tempname,lib,header)
   except (ValueError,KeyError,StopIteration,OverflowError,struct.error) as exc:raise ConfigError(f'模块 {job["name"]}：{exc}') from exc
   target=td/f'rename{i}.smart';require(rename_clone(a,target,tempname,job['name'])==number,'改名编号不符');source=target;new_uses+=uses
   modules.append(dict(name=job['name'],number=number,bindings=job['bindings'],enable=job.get('enable','SM0.0'),opaque_bytes_preserved=True))
  sbr_reports=[]
  for i,x in enumerate(sbr_nets):
   d=decode(source);pi=[p['name'] for p in d['pous']].index(x['pou'])
   target=td/f'sbr_networks{i}.smart';got=append(source,target,x['instructions'],lib,header,pi);source=target
   for r in got:new_uses+=r.pop('uses',[])
   sbr_reports+=got
  if items:
   target=td/'networks.smart';reports=append(source,target,items,lib,header);source=target
   for r in reports:new_uses+=r.pop('uses',[])
  problems=check_addresses(existing,new_uses,mode,allow) if mode!='off' else []
  payload=source.read_bytes()
 require((config.parent/cfg['source']).read_bytes()==original,'源工程改变')
 used={r['instruction'] for r in reports+edits+sbr_reports if 'instruction' in r}
 built=reports+sbr_reports+[r for r in edits if 'instruction' in r]
 known_types=KNOWN_CELL_TYPES  # cell types of the official / officially compiled projects the library was built from
 new_types=sorted({t for r in built for t in r.get('cell_types',[])}-known_types-COMPILED_TYPES)
 notes=[r for r in reports+edits+sbr_reports if r.get('comment') or r.get('title')]
 module_or=any('"or"' in json.dumps(j.get('enable')) for j in cfg.get('modules',[]))
 feature_flags=[('new_pou',bool(newmade)),('sbr_append',bool(sbr_reports)),('symbols',bool(added)),('edit_networks',bool(edits)),('module_enable',any('enable' in j for j in cfg.get('modules',[]))),
                ('comparison_contacts',any(t in COMPARE.values() or t==172 for r in built for t in r.get('cell_types',[]))),
                ('parallel_branches',any(r.get('parallel') for r in built) or module_or),('network_comments',any(r.get('comment') for r in notes)),
                ('network_titles',any(r.get('title') for r in notes)),('symbol_edits',bool(sym_edits)),('symbol_rename_used',any(r.get('program_refs_renamed') for r in sym_edits or [])),('io_symbol_edit',any(r.get('io') for r in sym_edits or [])),('symbol_tables',bool(tables_made)),('symbol_table_delete',bool(tables_deleted)),('symbol_overlap',any(s.get('overlaps') for s in added or [])),('sbr_params',bool(params_made)),('main_temps',bool(temps_made)),('sbr_network_edits',any(r.get('pou') for r in edits)),('call_update',touched_called),('param_move',any(m.get('code_untouched') for m in params_made)),('sbr_call_locals',lib.sbr_locals),('string_plain_dword',lib.plain_string),('box_parallel_input',any(r.get('box_parallel_input') for r in built)),('hex_constants',lib.hex_used),('sm00_address',lib.sm_address),('mov_byte_dword_const',lib.mov_const),('counter_no_enable',any(r.get('counter_no_enable') for r in built)),('delete_pou',bool(deleted)),('delete_pou_not_last',any(not m['last_block'] for m in deleted)),('delete_pou_gap',any(m['gap'] for m in deleted)),('modbus_library',bool(libmade)),('modbus_library_base_moved',bool(libmade and libmade['base_moved'])),('modbus_library_after_sbr',bool(libmade and libmade['after_existing_sbr'])),('modbus_library_after_int',bool(libmade and libmade['after_existing_int'])),('modbus_library_no_profinet',bool(libmade and libmade['no_profinet'])),
                ('hardware_cpu',bool(hwmade and hwmade['cpu_changed'])),('hardware_modules',bool(hwmade and hwmade['modules']!=hwmade['modules_before'])),
                ('hardware_pn_project',bool(hwmade and hwmade['pn_project'])),('hardware_pn_cpu',bool(hwmade and hwmade['pn_cpu_changed'])),('hardware_cpu_flag_inferred',bool(hwmade and hwmade['system_flag_inferred'])),('profinet_name',bool(pnmade and pnmade['name']!=pnmade['name_before'])),('profinet_address',bool(pnmade and (pnmade['ip'],pnmade['gateway'],pnmade['subnet_mask'])!=(pnmade['ip_before'],pnmade['gateway_before'],pnmade['subnet_mask_before']))),('profinet_mask',bool(pnmade and pnmade['mask_changed'])),('profinet_transfer',bool(pnmade and pnmade['transfer_changed'] and not pnmade['transfer_areas_changed'])),('profinet_transfer_areas',bool(pnmade and pnmade['transfer_areas_changed']))]
 unverified=dict(operand_codes=sorted(lib.subs-OBSERVED),instructions=sorted(used-COMPILED),cell_types=new_types,
                 features=sorted(f for f,on in feature_flags if on and f not in COMPILED_FEATURES))
 with out.open('xb') as stream:stream.write(payload)
 result=dict(output=str(out),modules=modules,networks=reports,offline_verified=True,source_unchanged=True,existing_networks_preserved=not edits,official_compile_verified=False,plc_runtime_verified=False,sha256=hashlib.sha256(payload).hexdigest())
 if sym_edits:result['symbol_edits']=sym_edits
 if tables_deleted:result['delete_symbol_tables']=tables_deleted
 if tables_made:result['symbol_tables']=tables_made
 if params_made:result['sbr_params']=params_made
 if calls_updated:result['calls_updated']=calls_updated
 if temps_made:result['main_temps']=temps_made
 if added:result['symbols_added']=added
 if edits:result['edited_networks']=edits
 if deleted:result['deleted_pous']=deleted
 if newmade:result['new_pous']=newmade
 if sbr_reports:result['sbr_networks']=sbr_reports
 if libmade:result['library_added']=libmade
 if hwmade:result['hardware']=hwmade
 if pnmade:result['profinet']=pnmade
 result['address_check']=dict(mode=mode,warnings=problems)
 if any(unverified.values()):result['needs_official_compile']=unverified
 out.with_suffix('.audit.json').write_text(json.dumps({**result,'output':out.name},ensure_ascii=False,indent=2),encoding='utf8')  # audit sits next to the output: no local path
 return result

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('config');args=parser.parse_args()
 try:print(json.dumps(generate(args.config),ensure_ascii=False,indent=2))
 except (ValueError,AssertionError,KeyError,IndexError,StopIteration,OSError,struct.error,OverflowError,TypeError) as exc:
  print(f'生成失败：网络/模块配置，指令/参数：{exc or "模板结构不匹配"}',file=sys.stderr);sys.exit(2)
if __name__=='__main__':main()
