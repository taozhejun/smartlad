"""Offline scan simulator for decoded SMART LAD networks (series and parallel rungs produced by smart_named).

Not a PLC: 1 scan = 1 timer tick, no I/O update timing, no interrupts. Unknown cells raise an error
instead of being skipped, so a passing run means every cell in the selected networks was interpreted.
Scenario JSON:
 {"project": "x.smart", "audit": "x.audit.json" | null, "networks": [125, 126] | "125-140" | null,
  "clock_half_period": 5,
  "steps": [{"set": {"V6200.0": 1}, "scans": 1, "expect": {"V6201.0": 1, "VW6210": 1}}]}
With "audit", only the networks that smart_named generated are simulated.
"""
import argparse, json, math, pathlib, re, struct, sys
from smart_decode import decode
from smart_named import Symbols, parse_address, SPECS, COMPARE

BOX = {typ: (name, params) for name, (typ, params) in SPECS.items() if typ >= 100}
COMPARES = set(range(170, 194))  # byte, INT, DINT, REAL families; == <> >= <= > <
CONTACTS = {20, 21, 24, 25, 26} | COMPARES | set(COMPARE.values())
CMP_FUNC = [lambda a, b: a == b, lambda a, b: a != b, lambda a, b: a >= b, lambda a, b: a <= b, lambda a, b: a > b, lambda a, b: a < b]

class SimError(ValueError): pass

def s16(v): v &= 0xFFFF; return v - 0x10000 if v & 0x8000 else v
def s32(v): v &= 0xFFFFFFFF; return v - 0x100000000 if v & 0x80000000 else v

class Sim:
    def __init__(self, project, networks=None, clock_half_period=5):
        self.d = decode(project); self.symbols = Symbols(self.d['b'])
        main = self.d['pous'][0]['networks']
        self.nets = [main[i - 1] for i in networks] if networks else list(main)
        self.mem = {a: bytearray(65536) for a in 'IQVM'}
        self.timers = {}; self.counters = {}; self.edges = {}; self.scan_no = 0; self.half = clock_half_period
        self.skipped = []

    # ---- memory ----
    def where(self, text):
        info = parse_address(text) if isinstance(text, str) else None
        if info is None and text in self.symbols.by_name: info = self.symbols.info(text)
        if info is None and isinstance(text, str) and re.fullmatch(r'[TC][0-9]+', text): info = dict(area=text[0], number=int(text[1:]), size=1)
        if info is None and isinstance(text, str) and text.startswith('SM'):
            m = re.fullmatch(r'SM([0-9]+)\.([0-7])', text)
            if m: info = dict(area='SM', size=1, number=int(m[1]) * 8 + int(m[2]))
        if info is None: raise SimError(f'无法解析地址 {text}')
        return info
    def read(self, info):
        a = info['area']
        if a == 'SM':
            if info['size'] != 1: raise SimError('仅模拟 SM 位')
            n = info['number']
            if n == 0: return 1
            if n == 1: return 1 if self.scan_no == 1 else 0
            if n == 5: return 1 if ((self.scan_no - 1) // self.half) % 2 == 0 else 0
            raise SimError(f'未模拟 SM{n // 8}.{n % 8}')
        if a == 'T': return int(self.timers.get(info['number'], (0, False))[1])
        if a == 'C': return int(self.counters.get(info['number'], (0, False))[1])
        m = self.mem[a]; s = info['size']
        if s == 1: return (m[info['byte']] >> info['bit']) & 1
        width = {2: 1, 4: 2, 8: 4}[s]
        return int.from_bytes(m[info['byte']:info['byte'] + width], 'big')
    def write(self, info, value):
        a = info['area']
        if a not in self.mem: raise SimError(f'不能写 {info.get("text", a)}')
        m = self.mem[a]; s = info['size']
        if s == 1:
            if value: m[info['byte']] |= 1 << info['bit']
            else: m[info['byte']] &= ~(1 << info['bit']) & 0xFF
            return
        width = {2: 1, 4: 2, 8: 4}[s]
        m[info['byte']:info['byte'] + width] = (int(value) & ((1 << (8 * width)) - 1)).to_bytes(width, 'big')
    def get(self, text):
        info = self.where(text); v = self.read(info)
        return s16(v) if info['size'] == 4 else v
    def put(self, text, value):
        info = self.where(text)
        if info['area'] not in self.mem: raise SimError(f'{text} 不能由场景设置')
        if info['size'] == 8 and isinstance(value, float): value = struct.unpack('>I', struct.pack('>f', value))[0]
        self.write(info, int(value))

    # ---- operands ----
    def op_info(self, o):
        if o.get('tag') == '0203': return self.where(o['value'])
        if o.get('tag') == '0103':
            sub = o['sub']; area = {'01': 'I', '02': 'Q', '10': 'V', '20': 'M', '40': 'T', '80': 'C'}.get(sub[4:6]); size = {'01': 1, '02': 2, '04': 4, '08': 8}.get(sub[2:4])
            if sub[:2] != '00' or not area or not size: raise SimError(f'未模拟操作数 {sub}')
            n = o['address']
            if area in 'TC': return dict(area=area, number=n, size=1)
            return dict(area=area, size=size, byte=n // 8 if size == 1 else n, bit=n % 8 if size == 1 else None, number=n)
        raise SimError(f'未模拟操作数标签 {o.get("tag")}')
    def value(self, o, kind='int'):
        if o.get('tag') == '0003':
            if o['sub'] == '070801': return struct.unpack('<f', struct.pack('<i', o['value']))[0]
            return o['value']
        info = self.op_info(o); v = self.read(info)
        if kind == 'real': return struct.unpack('>f', v.to_bytes(4, 'big'))[0]
        if info['size'] == 4: return s16(v)
        if info['size'] == 8: return s32(v)
        return v
    def store(self, o, v, kind='int'):
        info = self.op_info(o)
        if kind == 'real': v = struct.unpack('>I', struct.pack('>f', v))[0]
        self.write(info, v)

    # ---- execution ----
    def scan(self):
        self.scan_no += 1
        for ni, n in enumerate(self.nets): self.network(ni, n)
    def network(self, ni, n):
        """Sweep columns left to right. Power enters column 0 from the rail; a vertical flag on a cell's
        right edge (2 top, 3 through, 1 bottom) joins rows into one node: the OR of the cells in that
        column feeds every cell in the next column within the span."""
        grid = {(c['row'], c['col']): c for c in n['cells'] if c['subtype'] != 2 or c['type'] in CONTACTS}
        if not grid: return
        rows = sorted({r for r, _ in grid}); left = {r: True for r in rows}
        powers = {}; outputs = []
        for col in range(max(c for _, c in grid) + 1):
            out = {}
            for r in rows:
                c = grid.get((r, col))
                if c is None: continue
                t = c['type']; p = left.get(r, False); ops = {o['index']: o for o in c['operands'] if o['index'] != 65535}
                if t == 0: continue  # empty cell or the arrow after a box: carries no power
                if t == 1: out[r] = p
                elif t == 20: out[r] = p and bool(self.value(ops[0]))
                elif t == 21: out[r] = p and not self.value(ops[0])
                elif t == 24: out[r] = not p
                elif t in (25, 26):
                    key = (ni, r, col); prior = self.edges.get(key, False); self.edges[key] = p
                    out[r] = (p and not prior) if t == 25 else (prior and not p)
                elif t in COMPARES:
                    fam, op = divmod(t - 170, 6); kind = 'real' if fam == 3 else 'int'
                    out[r] = p and CMP_FUNC[op](self.value(ops[0], kind), self.value(ops[1], kind))
                else: outputs.append((c, p, ops)); powers[r] = p
            nxt = {}; seg = []
            for r in rows:
                c = grid.get((r, col)); flag = c['vertical'] if c else 0
                if flag in (2, 3) or (flag == 1 and seg): seg.append(r)
                if flag == 1 and seg:
                    node = any(out.get(x, False) for x in seg)
                    for x in seg: nxt[x] = node
                    seg = []
                elif not flag and not seg: nxt[r] = out.get(r, False)
            if seg: raise SimError(f'网络 {ni + 1} 第 {col} 列竖线未闭合')
            left = nxt
        for c, p, ops in outputs:
            if c['row'] != 0 and c['type'] in BOX: continue  # counter input rows feed the row-0 box
            self.output(ni, c, p, ops, powers)
    def output(self, ni, c, p, ops, powers):
        t = c['type']
        if t == 27: self.store(ops[0], int(p)); return
        if t in (29, 32):
            if p: self.store(ops[0], 1 if t == 29 else 0)
            return
        if t == 1001: self.skipped.append('CALL'); return
        if t not in BOX: raise SimError(f'未模拟单元类型 {t}')
        name, params = BOX[t]
        if name in ('TON', 'TOF', 'TONR'):
            k = self.op_info(ops[0])['number']; pt = self.value(ops[2]); acc, bit = self.timers.get(k, (0, False))
            if name == 'TON': acc, bit = (min(acc + 1, 32767), min(acc + 1, 32767) >= pt) if p else (0, False)
            elif name == 'TONR':
                if p: acc = min(acc + 1, 32767)
                bit = acc >= pt
            else:
                if p: acc, bit = 0, True
                elif bit:
                    acc += 1; bit = acc < pt
            self.timers[k] = (acc, bit); return
        if name in ('CTU', 'CTD', 'CTUD'):
            k = self.op_info(ops[0])['number']; pv = self.value(ops[params['PV'][0]]); cv, bit = self.counters.get(k, (0, False))
            def rise(row):
                key = (ni, 'ctr', row); prior = self.edges.get(key, False); now = powers.get(row, False); self.edges[key] = now; return now and not prior
            if name == 'CTU':
                if rise(0): cv = min(cv + 1, 32767)
                if powers.get(1): cv = 0
                bit = cv >= pv
            elif name == 'CTD':
                if rise(0) and cv > 0: cv -= 1
                if powers.get(1): cv = pv
                bit = cv == 0
            else:
                if rise(0): cv = min(cv + 1, 32767)
                if rise(1): cv = max(cv - 1, -32768)
                if powers.get(2): cv = 0
                bit = cv >= pv
            self.counters[k] = (cv, bit); return
        if name in ('SR', 'RS'):  # row 0 set input, row 1 reset input; SR set wins, RS reset wins
            st, rs = powers.get(0, False), powers.get(1, False); cur = int(bool(self.value(ops[0])))
            new = (1 if st else 0 if rs else cur) if name == 'SR' else (0 if rs else 1 if st else cur)
            self.store(ops[0], new); return
        if not p: return
        v = lambda key, kind='int': self.value(ops[params[key][0]], kind)
        out = lambda val, kind='int': self.store(ops[params['OUT'][0]], val, kind)
        if name in ('MOV_B', 'MOV_W', 'MOV_DW'): out(v('IN'))
        elif name == 'MOV_R': out(v('IN', 'real'), 'real')
        elif name in ('INC_W', 'INC_DW'): out(v('IN') + 1)
        elif name in ('DEC_W', 'DEC_DW'): out(v('IN') - 1)
        elif name in ('INV_W', 'INV_DW'): out(~v('IN'))
        elif name == 'MUL': out(v('IN1') * v('IN2'))
        elif name == 'DIV':
            a, b = v('IN1'), v('IN2')
            if b == 0: return
            q = int(a / b); out(((a - q * b) & 0xFFFF) << 16 | (q & 0xFFFF))  # high word remainder, low word quotient
        elif name.startswith(('WAND', 'WOR', 'WXOR')):
            a, b = v('IN1'), v('IN2'); op = name.split('_')[0]
            out(a & b if op == 'WAND' else a | b if op == 'WOR' else a ^ b)
        elif name == 'I_DI': out(v('IN'))
        elif name == 'DI_R': out(float(v('IN')), 'real')
        elif name in ('ROUND', 'TRUNC'):
            x = v('IN', 'real'); r = int(x) if name == 'TRUNC' else int(math.floor(abs(x) + 0.5)) * (1 if x >= 0 else -1)
            if -2**31 <= r < 2**31: out(r)
        elif name in ('SHL_W', 'SHR_W'):
            x, k = v('IN') & 0xFFFF, min(v('N') & 0xFF, 16)
            out((x << k) & 0xFFFF if name == 'SHL_W' else x >> k)
        elif name == 'BLKMOV_W':
            src = self.op_info(ops[1]); dst = self.op_info(ops[4]); count = self.value(ops[2])
            data = [self.read(dict(src, byte=src['byte'] + 2 * i)) for i in range(count)]
            for i, val in enumerate(data): self.write(dict(dst, byte=dst['byte'] + 2 * i), val)
        else:
            op, kind = name.split('_'); real = kind == 'R'; a = v('IN1', 'real' if real else 'int'); b = v('IN2', 'real' if real else 'int')
            if op == 'DIV' and b == 0: return
            r = {'ADD': a + b, 'SUB': a - b, 'MUL': a * b, 'DIV': (a / b if real else int(a / b))}[op]
            if real: out(r, 'real')
            else: out(r)

def select(project, networks=None, audit=None):
    if audit:
        a = json.loads(pathlib.Path(audit).read_text(encoding='utf8'))
        return [n['network'] for n in a['networks']]
    if isinstance(networks, str):
        lo, hi = (int(x) for x in networks.split('-')); return list(range(lo, hi + 1))
    return networks

def run(scenario, base=pathlib.Path('.')):
    project = (base / scenario['project']).resolve()
    sim = Sim(project, select(project, scenario.get('networks'), scenario.get('audit') and (base / scenario['audit'])), scenario.get('clock_half_period', 5))
    results = []; ok = True
    for i, step in enumerate(scenario['steps'], 1):
        for k, val in step.get('set', {}).items(): sim.put(k, val)
        for _ in range(step.get('scans', 1)): sim.scan()
        for k, want in step.get('expect', {}).items():
            got = sim.get(k)
            if isinstance(want, float) and sim.where(k)['size'] == 8: got = struct.unpack('>f', sim.read(sim.where(k)).to_bytes(4, 'big'))[0]
            good = abs(got - want) < 1e-6 if isinstance(want, float) else got == want
            ok &= good; results.append(dict(step=i, scan=sim.scan_no, address=k, expected=want, actual=got, passed=good))
    return dict(passed=ok, scans=sim.scan_no, checks=results, networks=len(sim.nets), plc_runtime_verified=False)

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); parser.add_argument('scenario'); args = parser.parse_args()
    path = pathlib.Path(args.scenario).resolve()
    try: result = run(json.loads(path.read_text(encoding='utf8')), path.parent)
    except (SimError, ValueError, KeyError, OSError) as exc:
        print(f'模拟失败：{exc}', file=sys.stderr); sys.exit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2)); sys.exit(0 if result['passed'] else 1)

if __name__ == '__main__': main()
