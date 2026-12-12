"""Public offline tests (no client project needed): the instruction template rebuilds itself, every example
config regenerates its recorded output, and Micro/WIN byte-for-byte rebuilds on the public samples:
parameters, calls, constants, deleting subroutines, the Modbus library, PROFINET and hardware.
No Siemens software, no PLC."""

import copy, itertools, json, pathlib, struct, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'src'))

import smart_named

from smart_named import ROOT, generate, decode, Symbols, add_params, pack_project, param_rows, call_labels, Library, ConfigError, read_call, norm_cells, find_calls, lad_header, edit_pou
BASE = ROOT / 'samples/instruction_template.smart'  # the library's base project (built from hw_B_SR60)

from smart_writer import encode_cell

from smart_sim import Sim



def grid_ok(n, b):

    """Every vertical segment is closed (2 … 3 … 1) and every cell re-encodes (a vertical may sit on a wire, as Micro/WIN lays a shorter branch out)."""

    g = {(c['row'], c['col']): c for c in n['cells']}

    for col in {c for _, c in g}:

        open_ = False

        for r in sorted({r for r, _ in g}):

            c = g.get((r, col)); f = c['vertical'] if c else 0

            if f == 2: assert not open_; open_ = True

            elif f == 3: assert open_

            elif f == 1: assert open_; open_ = False

            else: assert not open_, ('gap in vertical', n['index'] + 1, r, col)

        assert not open_

    for c in n['cells']: assert encode_cell(c, b) == b[c['offset']:c['end']]

    return True



def main():

    checks = []

    with tempfile.TemporaryDirectory(prefix='smart-public-', dir=ROOT / 'samples') as td:

        td = pathlib.Path(td)

        def run(c, name, source=BASE):

            c = copy.deepcopy(c); c['source'] = str(source); c['output'] = str(td / (name + '.smart'))

            p = td / (name + '.json'); p.write_text(json.dumps(c, ensure_ascii=False), encoding='utf8')

            return generate(p), td / (name + '.smart')
        original = decode(BASE); ob = original['b']; n0 = len(original['pous'][0]['networks'])

        # the instruction template rebuilds itself byte for byte (the library uses it as its cell / operand source)
        tc = json.loads((ROOT / 'examples/named/instruction_template.json').read_text(encoding='utf8'))
        rt_, ot_ = run(tc, 'instruction_template', (ROOT / 'examples/named' / tc['source']).resolve())
        assert ot_.read_bytes() == BASE.read_bytes()
        checks.append('instruction template: instruction_template.json on hw_B_SR60 rebuilds samples/instruction_template.smart byte-identical')

        # every example config regenerates the output recorded in examples/output (chained sources first)
        EXN, EXO = ROOT / 'examples/named', ROOT / 'examples/output'; made = {}; (td / 'ex').mkdir()
        cfgs = {c.stem: json.loads(c.read_text(encoding='utf8')) for c in sorted(EXN.glob('*.json')) if c.stem != 'instruction_template'}
        while len(made) < len(cfgs):
            for k, c in cfgs.items():
                if k in made: continue
                src = (EXN / c['source']).resolve()
                if src.parent == EXO.resolve():
                    if src.stem not in made: continue
                    src = made[src.stem]
                r, o = run(c, 'ex/' + k, src); made[k] = o
                want = json.loads((EXO / (k + '.audit.json')).read_text(encoding='utf8'))
                assert r['sha256'] == want['sha256'] and o.read_bytes() == (EXO / (k + '.smart')).read_bytes(), k
                assert 'needs_official_compile' not in r, (k, r.get('needs_official_compile'))
        checks.append(f'examples: all {len(cfgs)} configs in examples/named regenerate their examples/output files byte-identical; nothing left in needs_official_compile')
        # a contact is drawn from its marker label (' ' open, '/' closed), not from its type: every NC cell must carry '/'
        nc = [(k, c['labels'][2]['text']) for k, o in list(made.items()) + [('template', BASE)] for p in decode(o)['pous'] for n in p['networks'] for c in n['cells'] if c['type'] == 21]
        assert nc and all(t == '/' for _, t in nc), [x for x in nc if x[1] != '/'][:5]
        checks.append(f'normally closed contacts: all {len(nc)} type-21 cells in the examples and the template carry the "/" marker Micro/WIN draws them by')


        n0 = len(decode(made['module_base'])['pous'][0]['networks'])

        cfg = json.loads((ROOT / 'examples/named/new_features.json').read_text(encoding='utf8'))

        rep, out = run(cfg, 'next', made['module_base']); d = decode(out); b = d['b']; main_nets = d['pous'][0]['networks']

        nets = [r['network'] for r in rep['networks']]; assert len(nets) == len(cfg['instructions'])

        assert 'needs_official_compile' not in rep, rep.get('needs_official_compile')  # all proven by an official test compile

        for n in main_nets[n0:]: grid_ok(n, b)

        checks.append(f'next example: {len(nets)} networks + 1 module call, all grids well formed, nothing left in needs_official_compile')



        # layout details: wire before a box after a merge, none before a coil; module call with OR enable

        mov = main_nets[nets[1] - 1]['cells']; g = {(c['row'], c['col']): c for c in mov}

        assert g[(0, 3)]['type'] == 1 and g[(0, 4)]['type'] == 416 and g[(0, 2)]['vertical'] == 2

        coil = {(c['row'], c['col']): c for c in main_nets[nets[3] - 1]['cells']}

        assert coil[(2, 0)]['type'] in (20, 21) and coil[(2, 1)]['type'] == 1 and coil[(0, 2)]['type'] == 27 and [coil[(r, 1)]['vertical'] for r in range(3)] == [2, 3, 1]  # short branch: contact left, wire right (Micro/WIN's layout), coil right after the merge

        call = main_nets[n0]['cells']; assert any(c['type'] == 1001 for c in call) and [c['vertical'] for c in call if c['col'] == 0] == [2, 1]

        assert main_nets[nets[0] - 1]['comment'] == '并联：启停自锁' and main_nets[nets[3] - 1]['title'] == '嵌套并联'



        # truth tables of the parallel networks (each simulated alone, every input combination)

        def table(net, inputs, output, expect, setup=()):

            for bits in itertools.product((0, 1), repeat=len(inputs)):

                sim = Sim(out, [net])

                for k, v in setup: sim.put(k, v)

                for k, v in zip(inputs, bits): sim.put(k, v)

                sim.scan(); got = sim.get(output); want = int(expect(*bits))

                assert got == want, (net, dict(zip(inputs, bits)), got, want)

        table(nets[1], ['V7000.3', 'V7000.4', 'V7000.5', 'V7000.6'], 'VW7010', lambda a, b_, c, e: 5 * (a and (b_ or (c and not e))))

        table(nets[3], ['V7002.3', 'V7002.4', 'V7002.5', 'V7002.6'], 'V7001.2', lambda a, b_, c, e: (a and (b_ or c)) or e)

        table(nets[4], ['V7003.1', 'V7003.2', 'V7003.3', 'V7003.4'], 'V7001.5', lambda a, b_, c, e: (a and b_) or c or e)

        sim = Sim(out, [nets[0]])  # seal-in: start latches, stop drops, start alone again latches

        for start, stop, run_ in [(0, 0, 0), (1, 0, 1), (0, 0, 1), (0, 1, 0), (0, 0, 0), (1, 1, 0), (1, 0, 1)]:

            sim.put('NX_Start', start); sim.put('NX_Stop', stop); sim.scan(); assert sim.get('NX_Run') == run_, (start, stop)

        sim = Sim(out, [nets[2]]); sim.put('V7000.7', 1)

        sim.put('V7002.1', 1); sim.scan(); assert sim.get('V7001.1') == 1

        sim.put('V7001.1', 0); sim.scan(); assert sim.get('V7001.1') == 0  # edge only once

        sim.put('V7002.1', 0); sim.scan(); sim.put('V7002.2', 1); sim.scan(); assert sim.get('V7001.1') == 1

        checks.append('parallel: 3 networks match their boolean expression for all 16 input combinations; seal-in and OR+P edge behave')



        # N edge, NOT, comparisons, new boxes, timers (all generated networks together)

        sim = Sim(out, nets)

        sim.put('V7003.5', 1); sim.scan(); assert sim.get('V7001.3') == 0

        sim.put('V7003.5', 0); sim.scan(); assert sim.get('V7001.3') == 1

        sim.scan(); assert sim.get('V7001.3') == 0

        sim.put('V7003.6', 0); sim.scan(); assert sim.get('V7001.4') == 1

        sim.put('V7003.6', 1); sim.scan(); assert sim.get('V7001.4') == 0

        s32 = lambda a: struct.unpack('>i', sim.read(sim.where(a)).to_bytes(4, 'big'))[0]

        cmp_bits = lambda: [sim.get(f'V7006.{i}') for i in range(8)]

        for k, v in {'VB7005': 3, 'VB7007': 3, 'VD7020': 70000, 'VD7024': 70000, 'VD7030': 2.0, 'VD7034': 3.0, 'VW7040': 5, 'VW7042': 4}.items(): sim.put(k, v)

        sim.scan(); assert cmp_bits() == [1, 0, 1, 1, 0, 1, 1, 1], cmp_bits()

        for k, v in {'VB7005': 4, 'VD7020': 69999, 'VD7024': 1, 'VD7030': 1.0, 'VD7034': 0.5, 'VW7042': 5}.items(): sim.put(k, v)

        sim.scan(); assert cmp_bits() == [0, 1, 0, 0, 1, 0, 0, 0], cmp_bits()

        for k, v in {'VD7100': 5, 'VW7108': 3, 'VD7112': 0, 'VW7120': 0x0F0F, 'VW7124': 300, 'VW7134': 0x00FF, 'VW7136': 0x0F0F, 'VD7144': 0x00FF00FF, 'VD7148': 0x0F0F0F0F}.items(): sim.put(k, v)

        sim.scan()

        assert (s32('VD7104'), sim.get('VW7110'), s32('VD7116'), sim.get('VW7122') & 0xFFFF) == (6, 2, -1, 0xF0F0)

        assert s32('VD7126') == 90000 and s32('VD7130') == (100 << 16 | 3)  # 1000/300: remainder 100, quotient 3

        assert [sim.get(a) & 0xFFFF for a in ('VW7138', 'VW7140', 'VW7142')] == [0x000F, 0x0FFF, 0x0FF0]

        assert [s32(a) for a in ('VD7152', 'VD7156', 'VD7160')] == [0x000F000F, 0x0FFF0FFF, 0x0FF00FF0]

        sim.put('V7003.7', 1)

        for _ in range(20): sim.scan()

        assert sim.get('T120') == 1 and sim.get('T20') == 0

        for _ in range(10): sim.scan()

        sim.put('V7003.7', 0); sim.scan(); assert sim.get('T120') == 0 and sim.get('T20') == 1  # TONR keeps its value

        assert [r.get('time_base_ms') for r in rep['networks'][-2:]] == [100, 100]

        checks.append('N/NOT, 6 new comparison cell types (byte ==/<>/<=, DINT >=/<>, REAL >/<, INT > address), 12 new boxes and TON/TONR simulated')




        # subroutine parameters: rebuild Micro/WIN's sample31 from sample30 (TESTIN1 went into IN_OUT there)

        s30, s31 = ROOT / 'samples/sample30.smart', ROOT / 'samples/sample31.smart'

        def table_bytes(path, name):

            dd = decode(path); ps = dd['pous']; p = next(q for q in ps if q['name'] == name); k = ps.index(p)

            at, rows = param_rows(dd['b'], p, ps[k + 1]['offset'] if k + 1 < len(ps) else len(dd['b'])); return dd['b'][at:rows[-1]['end']], rows

        add_params(s30, td / 'p31.smart', [dict(pou='SBR_0', name='TESTIN1', dir='IN_OUT', type='BOOL', before='TESTINOUT'),

                                         dict(pou='SBR_0', name='TESTINOUT1', dir='IN_OUT', type='BOOL', after='TESTINOUT'),

                                         dict(pou='SBR_0', name='TESTOUT1', dir='OUT', type='BOOL')])

        assert table_bytes(td / 'p31.smart', 'SBR_0')[0] == table_bytes(s31, 'SBR_0')[0]

        a, b31 = decode(td / 'p31.smart')['b'], decode(s31)['b']

        assert len(a) == len(b31) and all(i < 13000 for i in range(len(a)) if a[i] != b31[i])  # rest differs only in timestamps / project name



        checks.append('sbr_params: sample30 + 3 BOOL params = Micro/WIN sample31 table byte-identical')



        # 8 instructions from sample30 + IN/IN_OUT/OUT BOOL/INT params, in one project for official compile

        ip = json.loads((ROOT / 'examples/named/new_instructions_and_params.json').read_text(encoding='utf8'))

        rep_i, out_i = run(ip, 'instr', s30); di = decode(out_i); bi = di['b']; mi = di['pous'][0]['networks']

        ni = [r['network'] for r in rep_i['networks']]

        for k in ni: grid_ok(mi[k - 1], bi)

        d30 = decode(s30)

        sample = {c['type']: c for n in d30['pous'][0]['networks'] for c in n['cells'] if c['operands'] and c['type'] in (140, 141, 272, 274, 277, 278, 471, 474)}

        for k in ni:

            box = next(c for c in mi[k - 1]['cells'] if c['type'] in sample and c['operands']); ref = sample[box['type']]

            assert [l['text'] for l in box['labels']] == [l['text'] for l in ref['labels']] and bi[box['offset'] + 7] == d30['b'][ref['offset'] + 7]

        rows = table_bytes(out_i, 'SBR_0')[1]

        assert [(r['name'], r['sec'], r['addr']) for r in rows if r['kind'] == 'var'] == [('EN', 0, 0), ('TESTIN', 0, 0), ('P_IN1', 0, 1), ('P_INW', 0, 1), ('TESTINOUT', 1, 24), ('P_INOUT1', 1, 25), ('TESTOUT', 2, 26), ('P_OUT1', 2, 27), ('P_OUTW', 2, 4)]

        sim = Sim(out_i, ni)

        for k, v in {'V3000.0': 1, 'VW3010': -5, 'VD3030': -2.5, 'VW3040': 0x0F0F, 'VB3044': 4}.items(): sim.put(k, v)

        sim.scan(); s32 = lambda a: struct.unpack('<i', struct.pack('<I', sim.read(sim.where(a)) & 0xFFFFFFFF))[0]

        f32 = lambda a: struct.unpack('<f', struct.pack('<I', sim.read(sim.where(a)) & 0xFFFFFFFF))[0]

        assert (s32('VD3020'), f32('VD3024'), s32('VD3034'), s32('VD3050')) == (-5, -5.0, -3, -2)

        assert (sim.get('VW3042') & 0xFFFF, sim.get('VW3046') & 0xFFFF) == (0x7878, 0x00F0)

        for s1, r1, r2, q in [(1, 0, 0, 1), (0, 0, 0, 1), (0, 1, 0, 1), (0, 1, 1, 0), (1, 1, 1, 1), (0, 0, 0, 1)]:  # SR: set wins

            sim.put('V3001.0', s1); sim.put('V3001.1', r1); sim.put('V3001.2', r2); sim.scan(); assert sim.get('V3002.0') == q, (s1, r1, r2)

        for s1, s2, r, q in [(1, 1, 0, 1), (0, 0, 0, 1), (1, 1, 1, 0), (1, 0, 0, 0), (0, 0, 1, 0)]:  # RS: reset wins

            sim.put('V3001.3', s1); sim.put('V3001.4', s2); sim.put('V3001.5', r); sim.scan(); assert sim.get('V3002.1') == q, (s1, s2, r)

        assert 'needs_official_compile' not in rep_i, rep_i.get('needs_official_compile')  # proven by an official test compile


        checks.append('new instructions: I_DI/DI_R/ROUND/TRUNC/SHL_W/SHR_W/SR/RS box labels match sample30, simulated; SBR_0 gets 5 params with L addresses repacked')





        # more parameter types + comments + TEMP: sample31 -> Micro/WIN's sample33 table (no comments) / sample32 rows (comments)

        s32, s33 = ROOT / 'samples/sample32.smart', ROOT / 'samples/sample33.smart'

        notes = {'TEST1': '1', 'TEST2': '2', 'TEST3': '3', 'TEST4': '4', 'TEST5': '5', 'TEST6': '6', 'TEST8': 'test'}

        for withc in (False, True):

            items = [dict(pou='SBR_0', name=n, dir='IN', type=t, before='TESTIN') for n, t in

                     [('TEST1', 'BYTE'), ('TEST2', 'WORD'), ('TEST3', 'INT'), ('TEST4', 'DWORD'), ('TEST5', 'DINT'), ('TEST6', 'STRING'), ('TEST7', 'REAL')]]

            items += [dict(pou='SBR_0', name='TEST8', dir='IN_OUT', type='BYTE', before='TESTIN1'), dict(pou='SBR_0', name='TESTtemp', dir='TEMP', type='BOOL')]

            for it in items:

                if withc and it['name'] in notes: it['comment'] = notes[it['name']]

            add_params(s31, td / f'p33{withc}.smart', items)

            mine, rows = table_bytes(td / f'p33{withc}.smart', 'SBR_0')

            if not withc: assert mine == table_bytes(s33, 'SBR_0')[0]  # also clears TESTIN's power-flow flag

            else:

                bm = decode(td / f'p33{withc}.smart')['b']; b32 = decode(s32)['b']; r32 = table_bytes(s32, 'SBR_0')[1]

                assert len(rows) == len(r32) and [r['name'] for r, q in zip(rows, r32) if bm[r['start']:r['end']] != b32[q['start']:q['end']]] == ['TESTIN']  # Micro/WIN sample also commented TESTIN

        checks.append('sbr_params types: sample31 + BYTE/WORD/INT/DWORD/DINT/STRING/REAL IN, BYTE IN_OUT, BOOL TEMP = Micro/WIN sample33 table byte-identical; with comments every new row = sample32')



        # MAIN TEMP + call box: sample32 + main_temps TESTstr + CALL = sample33's MAIN temp table and call box, byte-identical

        call33 = dict(source=str(s32), output=str(td / 'c33.smart'), address_check='off', main_temps=[dict(name='TESTstr', type='DWORD')],

                      instructions=[dict(instruction='CALL', pou='SBR_0', enable='I0.0', bindings=dict(

                          TEST1='VB100', TEST2='VW102', TEST3='VW104', TEST4='VD108', TEST5='VD110', TEST6='#TESTstr', TEST7=3.14, TESTIN='CPU_输入0', TEST8='VB100',

                          TESTIN1='CPU_输入2', TESTINOUT='CPU_输入3', TESTINOUT1='CPU_输入4', TESTOUT='CPU_输出8', TESTOUT1='CPU_输出10'))])

        (td / 'c33.json').write_text(json.dumps(call33, ensure_ascii=False), encoding='utf8'); generate(td / 'c33.json')

        dg, d33 = decode(td / 'c33.smart'), decode(s33); gb, rb = dg['b'], d33['b']

        tail = lambda d: d['b'][d['pous'][0]['networks'][-1]['end']:d['pous'][1]['offset']]

        assert tail(dg) == tail(d33)  # MAIN temp table: TESTstr fills the first of 4 blank rows

        net9 = d33['pous'][0]['networks'][8]; mine = dg['pous'][0]['networks'][-1]

        ref = [rb[c['offset']:c['end']] for c in net9['cells']]; cells = [gb[c['offset']:c['end']] for c in mine['cells']]

        assert cells[2:] == ref[2:] and [len(c) for c in cells] == [len(c) for c in ref]  # contact/wire differ only in empty-label status (0 vs 1)

        # power-flow input: sample32b (SBR_0 with only BOOL `test` after EN) network 9 rebuilt, blank-label status aside

        s32b = ROOT / 'samples/sample32b_power_flow_input.smart'

        cfg = dict(source=str(s32b), output=str(td / 'c32b.smart'), address_check='off',

                   instructions=[dict(instruction='CALL', pou='SBR_0', enable='CPU_输入1', bindings=dict(test='CPU_输入0'))])

        (td / 'c32b.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); generate(td / 'c32b.json')

        def norm(d, n):

            out = []

            for c in n['cells']:

                c = copy.deepcopy(c)

                for l in c['labels']:

                    if not l['text']: l['status'] = 1

                out.append(encode_cell(c, d['b']))

            return out

        dg, d32b = decode(td / 'c32b.smart'), decode(s32b)

        assert norm(dg, dg['pous'][0]['networks'][-1]) == norm(d32b, d32b['pous'][0]['networks'][8])

        calls = 0; flows = 0

        for f in [s33, s32b, ROOT / 'samples/sample35b_modbus_library.smart', ROOT / 'samples/sample33.smart']:

            d = decode(f); b = d['b']; ps = d['pous']

            for n in (n for q in ps for n in q['networks']):

                cs = [c for c in n['cells'] if c['type'] == 1001]

                if not cs: continue

                q = next(x for x in ps if x['name'] == cs[0]['labels'][0]['text']); k = ps.index(q)

                params = [r for r in param_rows(b, q, ps[k + 1]['offset'] if k + 1 < len(ps) else len(b))[1][1:] if r['kind'] == 'var' and r['sec'] < 3]

                nf = sum(r['flow'] for r in params); flows += bool(nf)

                got = [([(l['text'], l['status'] or 1) for l in c['labels']], b[c['offset'] + 10], b[c['offset'] + 11]) for c in cs]

                assert got == call_labels(q['name'], params), (f.name, n['index'] + 1)

                assert [c['subtype'] for c in cs] == [1] * (1 + nf) + [2] * (len(cs) - 1 - nf)

                assert [o['index'] for o in cs[0]['operands']] == ([65535] * (1 + nf) + list(range(1 + nf, len(params) + 1)) if len(params) > nf else [])

                num = struct.unpack_from('<H', b, q['offset'] + 5)[0]

                assert all(b[c['offset'] + 7] == num for c in cs[:1 + nf]) and all(b[c['offset'] + 7] in (0, num) for c in cs[1 + nf:])  # pin rows: 0, or the number again (MBUS_MSG in 35b)

                calls += 1

        assert flows >= 3

        checks.append(f'CALL + main_temps: sample33 MAIN temp table and call box (head + 4 pin rows, 14 bindings incl. #TESTstr) rebuilt from sample32 byte-identical; '

                      f'power-flow call of sample32b rebuilt; box rule matches all {calls} existing calls ({flows} with power-flow inputs, incl. MBUS_CTRL/MBUS_MSG)')



        # compile project: sample31 + 13 params of every supported type/direction + 2 CALL networks

        pc = json.loads((ROOT / 'examples/named/param_types_and_calls.json').read_text(encoding='utf8'))

        rep_c, out_c = run(pc, 'paramcall', s31); dc = decode(out_c); mc = dc['pous'][0]['networks']

        for r in rep_c['networks']: grid_ok(mc[r['network'] - 1], dc['b'])

        rows = table_bytes(out_c, 'SBR_0')[1]

        assert [(r['name'], r['sec'], r['type'], r['addr']) for r in rows if r['kind'] == 'var'][1:] == [

            ('P_BYTE', 0, 'BYTE', 0), ('P_WORD', 0, 'WORD', 1), ('P_INT', 0, 'INT', 3), ('P_DWORD', 0, 'DWORD', 5), ('P_DINT', 0, 'DINT', 9), ('P_REAL', 0, 'REAL', 13), ('P_STR', 0, 'STRING', 17),

            ('TESTIN', 0, 'BOOL', 168), ('TESTIN1', 1, 'BOOL', 169), ('TESTINOUT', 1, 'BOOL', 170), ('TESTINOUT1', 1, 'BOOL', 171), ('P_IOB', 1, 'BYTE', 22), ('P_IOW', 1, 'WORD', 23),

            ('TESTOUT', 2, 'BOOL', 200), ('TESTOUT1', 2, 'BOOL', 201), ('P_OB', 2, 'BYTE', 26), ('P_OW', 2, 'WORD', 27), ('T_BOOL', 3, 'BOOL', 232), ('T_INT', 3, 'INT', 30), ('T_DW', 3, 'DWORD', 32)]

        assert not any(r.get('flow') for r in rows[1:]) and [r['comment'] for r in rows if r.get('comment')] == ['字节输入', '整数输入', 'real input', '字输出']

        for r in rep_c['networks']:

            box = [c for c in mc[r['network'] - 1]['cells'] if c['type'] == 1001]

            assert [l['text'] for l in box[0]['labels']][:3] == ['SBR_0', '', 'EN'] and len(box) == 6 and len(box[0]['operands']) == 18 and box[0]['operands'][7].get('value') == 'T_STR'

        consts = [o for o in [c for c in mc[rep_c['networks'][1]['network'] - 1]['cells'] if c['type'] == 1001][0]['operands'] if o.get('tag') == '0003']

        assert [(o['index'], o['sub'], o['value']) for o in consts] == [(3, '020401', -123), (5, '020801', 100000), (6, '070801', struct.unpack('<i', struct.pack('<f', 2.5))[0])]

        assert rep_c['main_temps'] == [dict(name='T_STR', type='DWORD', address='LD0')] and [r['name'] for r in smart_named.main_temps(dc['b'], dc['pous'][0])[1] if r['kind'] == 'var'] == ['T_STR']

        assert 'needs_official_compile' not in rep_c  # CALL, main_temps and their operand codes are officially compiled

        checks.append('compile project param_types_and_calls: 14 params (BYTE/WORD/INT/DWORD/DINT/REAL/STRING IN, BYTE/WORD IN_OUT+OUT, BOOL/INT/DWORD TEMP, 4 comments) + MAIN TEMP T_STR + 2 CALL networks (addresses; constants + parallel enable)')




        pf = json.loads((ROOT / 'examples/named/power_flow_call.json').read_text(encoding='utf8'))

        rep_f, out_f = run(pf, 'flowcall', s31); df = decode(out_f); mf = df['pous'][0]['networks']

        for r in rep_f['networks']: grid_ok(mf[r['network'] - 1], df['b'])

        boxes = [[c for c in mf[r['network'] - 1]['cells'] if c['type'] == 1001] for r in rep_f['networks']]

        assert [[(c['subtype'], c['row'], c['col'], [l['text'] for l in c['labels'] if l['text']]) for c in bx] for bx in boxes] == [

            [(1, 0, 2, ['SBR_0', 'EN']), (1, 1, 2, ['TESTIN']), (2, 2, 2, ['TESTIN1', 'TESTOUT', 'TESTINOUT', 'TESTOUT1', 'TESTINOUT1'])],

            [(1, 0, 4, ['SBR_0', 'EN']), (1, 1, 4, ['TESTIN']), (2, 2, 4, ['TESTIN1', 'TESTOUT', 'TESTINOUT', 'TESTOUT1', 'TESTINOUT1'])]]

        assert all([o['index'] for o in bx[0]['operands']] == [65535, 65535, 2, 3, 4, 5, 6] for bx in boxes)

        assert 'needs_official_compile' not in rep_f  # CALL, main_temps and their operand codes are officially compiled

        checks.append('CALL power flow: compile project power_flow_call (sample31 SBR_0 with TESTIN power flow, 2 calls incl. NOT/P on the TESTIN row)')



        # sample32c (Micro/WIN): 32b + MAIN TEMP of 7 types + the power-flow call's EN made a 2-way parallel

        s32c = ROOT / 'samples/sample32c_parallel_and_temp.smart'

        T7 = [('test1', 'BOOL'), ('test2', 'BYTE'), ('test3', 'WORD'), ('test4', 'INT'), ('test6', 'DWORD'), ('test7', 'DINT'), ('test8', 'REAL')]

        cfg = dict(source=str(s32b), output=str(td / 'c32c.smart'), address_check='off', main_temps=[dict(name=n, type=t) for n, t in T7],

                   instructions=[dict(instruction='CALL', pou='SBR_0', enable={'or': ['CPU_输入1', 'CPU_输入1']}, bindings=dict(test='CPU_输入0'))])

        (td / 'c32c.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); rep_32c = generate(td / 'c32c.json')

        dg, d32c = decode(td / 'c32c.smart'), decode(s32c)

        assert tail(dg) == tail(d32c)  # 4 blank rows filled, 3 rows appended, no blank row left

        assert norm(dg, dg['pous'][0]['networks'][-1]) == norm(d32c, d32c['pous'][0]['networks'][8])

        assert [m['address'] for m in rep_32c['main_temps']] == ['L0.0', 'LB1', 'LW2', 'LW4', 'LD6', 'LD10', 'LD14']

        assert [(r['name'], r['main_type']) for r in smart_named.main_temps(d32c['b'], d32c['pous'][0])[1]] == T7

        pt = json.loads((ROOT / 'examples/named/parallel_flow_and_temp.json').read_text(encoding='utf8'))

        rep_t, out_t = run(pt, 'partemp', s31); dt = decode(out_t); mt = dt['pous'][0]['networks']

        for r in rep_t['networks']: grid_ok(mt[r['network'] - 1], dt['b'])

        boxes = [[c for c in mt[r['network'] - 1]['cells'] if c['type'] == 1001] for r in rep_t['networks']]

        assert [[(c['subtype'], c['row'], c['col'], [l['text'] for l in c['labels'] if l['text']]) for c in bx] for bx in boxes] == [

            [(1, 0, 2, ['SBR_0', 'EN']), (2, 1, 2, []), (1, 2, 2, ['TESTIN']), (2, 3, 2, ['TESTIN1', 'TESTOUT', 'TESTINOUT', 'TESTOUT1', 'TESTINOUT1'])],

            [(1, 0, 4, ['SBR_0', 'EN']), (2, 1, 4, []), (2, 2, 4, []), (1, 3, 4, ['TESTIN']), (2, 4, 4, ['TESTIN1', 'TESTOUT', 'TESTINOUT', 'TESTOUT1', 'TESTINOUT1'])]]

        assert all([o['index'] for o in bx[0]['operands']] == [65535, 65535, 2, 3, 4, 5, 6] for bx in boxes)

        assert [(r['name'], r['main_type'], r['comment']) for r in smart_named.main_temps(dt['b'], dt['pous'][0])[1]] == [

            ('T_BOOL', 'BOOL', '位'), ('T_BYTE', 'BYTE', ''), ('T_WORD', 'WORD', ''), ('T_INT', 'INT', '整数'), ('T_DWORD', 'DWORD', ''), ('T_DINT', 'DINT', ''), ('T_REAL', 'REAL', '实数')]

        assert 'needs_official_compile' not in rep_t  # CALL, main_temps and their operand codes are officially compiled

        # sample32d (Micro/WIN): 32c + SBR_0 test3 (2nd power-flow input), IN_OUT INT/DWORD/DINT/REAL, OUT DINT/REAL;

        # the call: EN, test, test3 each 2-way parallel, IN_OUT/OUT REAL bound to MAIN TEMP #test8

        s32d = ROOT / 'samples/sample32d_param_types.smart'

        items = [dict(pou='SBR_0', name='test3', dir='IN', type='BOOL')] + [dict(pou='SBR_0', name=n, dir=dr, type=t) for n, dr, t in [

            ('IO1', 'IN_OUT', 'INT'), ('IO2', 'IN_OUT', 'DWORD'), ('IO3', 'IN_OUT', 'DINT'), ('IO4', 'IN_OUT', 'REAL'), ('IO5', 'IN_OUT', 'DWORD'),

            ('OU1', 'OUT', 'BYTE'), ('OU2', 'OUT', 'WORD'), ('OU3', 'OUT', 'DINT'), ('OU4', 'OUT', 'REAL')]]

        add_params(s32c, td / 'p32d.smart', items, allow_called=True)

        def sbr_rows(path):

            d = decode(path); b = d['b']; return {r['name']: b[r['start']:r['end']] for r in param_rows(b, d['pous'][1], len(b))[1] if r['kind'] == 'var'}

        mine, ref = sbr_rows(td / 'p32d.smart'), sbr_rows(s32d)

        assert all(mine[n] == ref[n] for n in mine) and set(ref) - set(mine) == {'OU5'}  # OU5: TEMP DWORD in the 10 00 form (user: declared DWORD), not built

        assert [(r['type'], r['sec']) for r in param_rows(decode(s32d)['b'], decode(s32d)['pous'][1], len(decode(s32d)['b']))[1] if r.get('name') == 'OU5'] == [('DWORD', 3)]

        cfg = dict(source=str(s32d), output=str(td / 'c32d.smart'), address_check='off', instructions=[dict(instruction='CALL', pou='SBR_0', enable={'or': ['CPU_输入1', 'CPU_输入1']},

                   bindings=dict(test={'or': ['CPU_输入0', 'CPU_输入1']}, test3={'or': ['CPU_输出5', 'CPU_输出6']}, IO1='VW100', IO2='VD1100', IO3='VD100', IO4='#test8', IO5='VD101',

                                 OU1='VB100', OU2='VW100', OU3='VD105', OU4='#test8'))])

        (td / 'c32d.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); rep_32d = generate(td / 'c32d.json')

        dg, d32d = decode(td / 'c32d.smart'), decode(s32d)

        assert norm(dg, dg['pous'][0]['networks'][-1]) == norm(d32d, d32d['pous'][0]['networks'][8])

        assert 'needs_official_compile' not in rep_32d  # 000200 proven by an official test compile

        # BYTE/WORD/DWORD constants on CALL inputs: unsigned, sized by value; operands equal the official MBUS_CTRL/MBUS_MSG ones

        official = {0: '0101010000000000', 2: '0102010200000000', 1000: '010401e803000000', 9600: '0104018025000000', 40100: '010401a49c000000'}

        pc = made['param_types_and_calls']

        base = json.loads((ROOT / 'examples/named/param_types_and_calls.json').read_text(encoding='utf8'))['instructions'][0]['bindings']

        for k, (pin, val) in enumerate([('P_BYTE', 0), ('P_BYTE', 2), ('P_WORD', 1000), ('P_DWORD', 9600), ('P_DWORD', 40100), ('P_DWORD', 100000)]):

            cfg = dict(source=str(pc), output=str(td / f'k{k}.smart'), address_check='off', instructions=[dict(instruction='CALL', pou='SBR_0', enable='V3500.0', bindings=dict(base, **{pin: val}))])

            (td / f'k{k}.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); rk = generate(td / f'k{k}.json')

            dk = decode(td / f'k{k}.smart'); op = next(o for c in dk['pous'][0]['networks'][-1]['cells'] if c['type'] == 1001 for o in c['operands'] if o.get('tag') == '0003')

            assert op['value'] == val and (op['raw'][30:46] == official[val] if val in official else op['sub'] == '010801')

            assert 'needs_official_compile' not in rk

        checks.append('CALL BYTE/WORD/DWORD constants 0/2/1000/9600/40100 = official MBUS_CTRL/MBUS_MSG operands; 100000 -> 010801 (compiled in constant_actuals)')

        checks.append('sample32d: SBR_0 rows for test3 + IN_OUT INT/DWORD/DINT/REAL + OUT BYTE/WORD/DINT/REAL rebuilt from 32c byte-identical; '

                      'call with EN/test/test3 each 2-way parallel and #test8 on IN_OUT/OUT REAL rebuilt (blank-label status aside)')

        # sample32e (Micro/WIN): 32d + in6 IN_OUT DWORD, OU6 OUT INT, OU7/OU8 OUT DWORD, temp1-4 TEMP BYTE/WORD/DINT/REAL;

        # OU8 was set to STRING and Micro/WIN made it DWORD in the 10 00 form, OU5 was retyped from that form to plain DWORD

        s32e = ROOT / 'samples/sample32e_param_types2.smart'

        items = [dict(pou='SBR_0', name='in6', dir='IN_OUT', type='DWORD')] + [dict(pou='SBR_0', name=n, dir=dr, type=t) for n, dr, t in [

            ('OU6', 'OUT', 'INT'), ('OU7', 'OUT', 'DWORD'), ('OU8', 'OUT', 'DWORD'), ('temp1', 'TEMP', 'BYTE'), ('temp2', 'TEMP', 'WORD'), ('temp3', 'TEMP', 'DINT'), ('temp4', 'TEMP', 'REAL')]]

        add_params(s32d, td / 'p32e.smart', items, allow_called=True)

        mine, ref = sbr_rows(td / 'p32e.smart'), sbr_rows(s32e)

        assert set(mine) == set(ref) and [n for n in ref if mine[n] != ref[n]] == ['OU8', 'OU5']

        assert all(len(mine[n]) == len(ref[n]) and [i for i in range(len(ref[n])) if mine[n][i] != ref[n][i]] == [24] and {mine[n][24], ref[n][24]} == {0x10, 0x90} for n in ('OU8', 'OU5'))

        cfg = dict(source=str(s32e), output=str(td / 'c32e.smart'), address_check='off', instructions=[dict(instruction='CALL', pou='SBR_0', enable={'or': ['CPU_输入1', 'CPU_输入1']},

                   bindings=dict(test={'or': ['CPU_输入0', 'CPU_输入1']}, test3={'or': ['CPU_输出5', 'CPU_输出6']}, IO1='VW123', IO2='VD123', IO3='VD123', IO4='#test8', IO5='VD123', in6='VD123',

                                 OU1='VB125', OU2='VW125', OU3='VD123', OU4='VD123', OU6='VW123', OU7='VD123', OU8='VD123'))])

        (td / 'c32e.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); generate(td / 'c32e.json')

        dg, d32e = decode(td / 'c32e.smart'), decode(s32e)

        assert norm(dg, dg['pous'][0]['networks'][-1]) == norm(d32e, d32e['pous'][0]['networks'][8])

        checks.append('sample32e: in6 IN_OUT DWORD, OU6 OUT INT, OU7/OU8 OUT DWORD, temp1-4 TEMP BYTE/WORD/DINT/REAL rebuilt from 32d byte-identical '

                      '(OU8/OU5 differ only in the DWORD form byte); call with 7 OUT vs 6 IN_OUT pins (OUT label first in an empty slot) rebuilt')

        # sample32f (Micro/WIN): 32e + SBR_0 test4 (IN BOOL) while SBR_0 is called; MAIN untouched -> Micro/WIN reports invalid references.

        # sample32g: the user repaired the call in Micro/WIN (test4 <- CPU_输出6); the tool's fresh call equals it

        s32f, s32g = ROOT / 'samples/sample32f_called_add_param.smart', ROOT / 'samples/sample32g_call_box_pin_added.smart'

        add_params(s32e, td / 'p32f.smart', [dict(pou='SBR_0', name='test4', dir='IN', type='BOOL')], allow_called=True)

        mine, ref = sbr_rows(td / 'p32f.smart'), sbr_rows(s32f)

        assert set(mine) == set(ref) and all(mine[n] == ref[n] for n in mine if n not in ('OU8', 'OU5'))

        df, dE = decode(s32f), decode(s32e)

        assert all(norm(df, x) == norm(dE, y) for x, y in zip(df['pous'][0]['networks'], dE['pous'][0]['networks']))  # Micro/WIN leaves the old calls as they were

        cfg = dict(source=str(s32g), output=str(td / 'c32g.smart'), address_check='off', instructions=[dict(instruction='CALL', pou='SBR_0', enable={'or': ['CPU_输入1', 'CPU_输入1']},

                   bindings=dict(test={'or': ['CPU_输入0', 'CPU_输入1']}, test3={'or': ['CPU_输出5', 'CPU_输出6']}, test4='CPU_输出6', IO1='VW123', IO2='VD123', IO3='VD123', IO4='#test8', IO5='VD123', in6='VD123',

                                 OU1='VB125', OU2='VW125', OU3='VD123', OU4='VD123', OU6='VW123', OU7='VD123', OU8='VD123'))])

        (td / 'c32g.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); generate(td / 'c32g.json')

        dg, d32g = decode(td / 'c32g.smart'), decode(s32g)

        assert norm(dg, dg['pous'][0]['networks'][-1]) == norm(d32g, d32g['pous'][0]['networks'][8])

        checks.append('sample32f/32g: test4 added to called SBR_0 rebuilt; Micro/WIN leaves MAIN calls unchanged (invalid until repaired); '

                      'the call the user repaired in Micro/WIN (3rd power-flow input) equals the tool fresh call')

        # adding parameters to a called subroutine rewrites its calls: 32e + test4 (call_binding) in one config = 32f + the user's repair = 32g

        cfg = dict(source=str(s32e), output=str(td / 'u32g.smart'), address_check='off', sbr_params=[dict(pou='SBR_0', name='test4', dir='IN', type='BOOL', call_binding='CPU_输出6')])

        (td / 'u32g.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); ru = generate(td / 'u32g.json')

        assert ru['calls_updated'] == [dict(pou='MAIN', network=9, sbr='SBR_0', added=dict(test4='CPU_输出6'))] and 'needs_official_compile' not in ru

        du = decode(td / 'u32g.smart')

        assert all(norm(du, x) == norm(d32g, y) for x, y in zip(du['pous'][0]['networks'], d32g['pous'][0]['networks'])) and len(du['pous'][0]['networks']) == len(d32g['pous'][0]['networks'])

        mine, ref = sbr_rows(td / 'u32g.smart'), sbr_rows(s32g)

        assert set(mine) == set(ref) and all(mine[n] == ref[n] for n in mine if n not in ('OU8', 'OU5'))

        # every call network in the official and sample projects takes apart and rebuilds as it is (EN/flow bands kept, box column kept)

        rt = 0

        for f in [s33, s32b, s32c, s32d, s32e, s32g, ROOT / 'samples/param_types_more_saved.smart', made['param_types_and_calls'], made['constant_actuals'], made['power_flow_call'], made['nested_subroutine_call'], made['complete_demo']]:


            f = f if f.exists() else ROOT / 'samples' / f.name

            d = decode(f)

            for q in d['pous'][1:]:

                for pi, ni in find_calls(d, q['name']):

                    old, notes = read_call(d, pi, ni); t = td / 'rt.smart'; t.unlink(missing_ok=True)

                    edit_pou(f, t, [dict(network=ni, action='replace', instruction=old, **notes)], Library(symbols=Symbols(d['b'])), lad_header(d), pi)

                    v = decode(t); assert norm_cells(v, v['pous'][pi]['networks'][ni - 1], True) == norm_cells(d, d['pous'][pi]['networks'][ni - 1], True), (f.name, pi, ni); rt += 1

        assert rt >= 24

        try: read_call(decode(s32f), 0, 9); raise AssertionError('invalid call box taken apart')

        except ConfigError: pass

        # compile project: 2 calls of SBR_0 (power-flow inputs, parallel, MAIN temps) get a 3rd power-flow input, IN WORD, IN_OUT WORD, OUT WORD (+ a TEMP)

        uc = json.loads((ROOT / 'examples/named/add_param_to_called_sbr.json').read_text(encoding='utf8'))

        cfg = dict(uc, source=str(ROOT / 'examples/named' / uc['source']), output=str(td / 'upd.smart')); (td / 'upd.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); rv = generate(td / 'upd.json')

        assert [c['network'] for c in rv['calls_updated']] == [11, 12] and 'needs_official_compile' not in rv  # call_update proven by an official test compile

        # each rewritten call equals the call the tool writes from scratch with the old bindings plus the new ones

        old_calls = json.loads((ROOT / 'examples/named/param_types_more.json').read_text(encoding='utf8'))['instructions']

        fresh = [dict(c, bindings=dict(c['bindings'], **u['added'])) for c, u in zip(old_calls, rv['calls_updated'])]

        cfg = dict(source=str(td / 'upd.smart'), output=str(td / 'upd2.smart'), address_check='off', instructions=fresh); (td / 'upd2.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); generate(td / 'upd2.json')

        # (the source was re-saved by Micro/WIN after its compile, which redrew some contacts: the rewrite keeps them as they are)

        d2 = decode(td / 'upd2.smart'); n2 = d2['pous'][0]['networks']; d0 = decode(ROOT / 'examples/named' / uc['source']); n0 = d0['pous'][0]['networks']

        def part(d, n, keep):

            return [x for c, x in zip(n['cells'], norm(d, n)) if keep(c)]

        for k in (10, 11):

            top = max(c['row'] for c in n0[k]['cells'] if c['type'] != 1001)

            assert part(d2, n2[k], lambda c: c['type'] != 1001 and c['row'] <= top) == part(d0, n0[k], lambda c: c['type'] != 1001)

            assert part(d2, n2[k], lambda c: c['type'] == 1001 or c['row'] > top) == part(d2, n2[k + 2], lambda c: c['type'] == 1001 or c['row'] > top)

        assert all((n2[k]['title'], n2[k]['comment']) == (n0[k]['title'], n0[k]['comment']) for k in (10, 11))  # notes kept


        checks.append(f'call update: 32e + test4 with call_binding = 32g (MAIN identical); {rt} official/sample call networks take apart and rebuild as they are; '

                      'add_param_to_called_sbr calls equal fresh calls with the added bindings')

        # inserting parameters in the middle of a subroutine that already has code (sample32i -> 32j, made in Micro/WIN):

        # instructions name parameters (#test3, #IO1, #OU6), so they stay byte for byte; table rows equal Micro/WIN up to OU7

        s32i, s32j = ROOT / 'samples/sample32i_sbr_with_code.smart', ROOT / 'samples/sample32j_insert_param_with_code.smart'

        cfg = dict(source=str(s32i), output=str(td / 'r32j.smart'), address_check='off', sbr_params=[

            dict(pou='SBR_0', name='test_新', dir='IN', type='BOOL', before='test3', call_binding='CPU_输入0'),

            dict(pou='SBR_0', name='OU新', dir='OUT', type='BOOL', after='OU3', call_binding='V200.0')])

        (td / 'r32j.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); rm = generate(td / 'r32j.json')

        assert [m['moved'][:1] for m in rm['sbr_params']] == [['test3'], ['OU4']] and all(m['code_untouched'] for m in rm['sbr_params'])

        assert 'needs_official_compile' not in rm

        mine, ref = sbr_rows(td / 'r32j.smart'), sbr_rows(s32j)

        assert list(mine) == list(ref) and [n for n in mine if mine[n] != ref[n]] == ['OU8', 'OU5', 'temp1', 'temp2', 'temp3', 'temp4']

        dm, dj = decode(td / 'r32j.smart'), decode(s32j)

        assert [dm['b'][x['offset']:x['end']] for x in dm['pous'][1]['networks']] == [dj['b'][y['offset']:y['end']] for y in dj['pous'][1]['networks']]

        # a direct operand in an area the tool can't read (could be an L address) still blocks a moving insert

        di = decode(s32i); op = next(o for c in di['pous'][1]['networks'][0]['cells'] for o in c['operands'] if o.get('tag') == '0103')

        body = bytearray(di['b']); body[op['offset'] + 17] = 0x04; odd = td / 'odd.smart'; odd.write_bytes(pack_project(s32i.read_bytes(), bytes(body)))

        try: add_params(odd, td / 'odd2.smart', [dict(pou='SBR_0', name='X', dir='IN', type='BOOL', before='test3')], allow_called=True); raise AssertionError('unknown direct operand not refused')

        except ConfigError as e: assert '认不出' in str(e)

        add_params(odd, td / 'odd3.smart', [dict(pou='SBR_0', name='X', dir='TEMP', type='BYTE')], allow_called=True)  # nothing moves: allowed

        checks.append('insert in the middle of a subroutine with code: 32i + test_新/OU新 = 32j up to OU7, SBR instructions unchanged; unknown direct operand refused')

        # a call inside a subroutine binding that subroutine's own parameter (sample32k: SBR_0 network 3 calls SBR_1, IO1 <- #test)

        s32k = ROOT / 'samples/sample32k_nested_call.smart'; dk = decode(s32k)

        def sbr_edit(name, ins, net=3):

            t = td / f'{name}.smart'; t.unlink(missing_ok=True)

            (td / f'{name}.json').write_text(json.dumps(dict(source=str(s32k), output=str(t), address_check='off', edit_networks=[dict(pou='SBR_0', network=net, action='replace', instruction=ins)]), ensure_ascii=False), encoding='utf8')

            return generate(td / f'{name}.json'), decode(t)

        kcall = dict(instruction='CALL', pou='SBR_1', enable='SM0.0', bindings={'IO1': '#test'})

        rk, vk = sbr_edit('k_call', kcall)

        box = lambda dd: [bytes(c[:2]) + b'\0' + c[3:] for c in norm_cells(dd, dd['pous'][1]['networks'][2], True) if c[5:7] == b'\xe9\x03']

        assert box(vk) == box(dk) and len(box(dk)) == 2 and 'needs_official_compile' not in rk  # 32k has no system symbol table: SM0.0 as an address (an official test compile)

        old, notes = read_call(dk, 1, 3); assert repr(old['bindings']['IO1']) == '原有接线'

        for bad, ins, msg in [('k_self', dict(kcall, pou='SBR_0', bindings={}), '不能调用它自己'), ('k_type', dict(kcall, bindings={'IO1': '#IO1'}), '类型须一致'),

                              ('k_missing', dict(kcall, bindings={'IO1': '#nope'}), '没有参数或临时变量')]:

            try: sbr_edit(bad, ins, 4); raise AssertionError(bad)

            except ConfigError as e: assert msg in str(e), (bad, e)

        uc = json.loads((ROOT / 'examples/named/nested_subroutine_call.json').read_text(encoding='utf8'))

        cfg = dict(uc, source=str(ROOT / 'examples/named' / uc['source']), output=str(td / 'sbrcall.smart')); (td / 'sbrcall.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); generate(td / 'sbrcall.json')

        dc = decode(td / 'sbrcall.smart'); assert find_calls(dc, 'SBR_1') == [(1, 3), (1, 4), (1, 5)]

        checks.append('call inside a subroutine: 32k SBR_0 -> SBR_1 with #test, call box equals Micro/WIN; self call, type mismatch, unknown local refused')

        # STRING inputs and MAIN temps (sample32l -> 32m): a temp made as STRING is stored by Micro/WIN as DWORD in the 10 00 form and

        # binding it leaves its row alone; the tool's call equals Micro/WIN's (apart from SM0.0 written as its symbol)

        s32l, s32m = ROOT / 'samples/sample32l_dword_temp_unbound.smart', ROOT / 'samples/sample32m_dword_temp_string.smart'

        cfg = dict(source=str(s32l), output=str(td / 'r32m.smart'), address_check='off', edit_networks=[dict(network=9, action='replace', instruction=dict(instruction='CALL', pou='SBR_1', enable='SM0.0', bindings={'STR1': '#str1'}))])

        (td / 'r32m.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); r32m = generate(td / 'r32m.json'); dm, dref = decode(td / 'r32m.smart'), decode(s32m)

        x, y = norm_cells(dm, dm['pous'][0]['networks'][8], True), norm_cells(dref, dref['pous'][0]['networks'][8], True)

        assert x == y and 'needs_official_compile' not in r32m  # 32l has no system symbol table: SM0.0 as an address, now equal to Micro/WIN

        tt = lambda dd: dd['b'][dd['pous'][0]['networks'][-1]['end']:dd['pous'][1]['offset']]

        assert tt(dm) == tt(dref)

        # a plain DWORD temp (90 00) takes a STRING input too; its row stays plain

        b1 = json.loads((ROOT / 'examples/named/dword_temp.json').read_text(encoding='utf8')); b2 = json.loads((ROOT / 'examples/named/dword_temp_string.json').read_text(encoding='utf8'))

        (td / 'b1.json').write_text(json.dumps(dict(b1, source=str(ROOT / 'examples/named' / b1['source']), output=str(td / 'b1.smart')), ensure_ascii=False), encoding='utf8'); generate(td / 'b1.json')

        (td / 'b2.json').write_text(json.dumps(dict(b2, source=str(td / 'b1.smart'), output=str(td / 'b2.smart')), ensure_ascii=False), encoding='utf8'); rb2 = generate(td / 'b2.json')

        assert 'needs_official_compile' not in rb2

        rows2 = {r['name']: r for r in smart_named.main_temps(decode(td / 'b2.smart')['b'], decode(td / 'b2.smart')['pous'][0])[1] if r['kind'] == 'var'}

        assert rows2['dw2']['str_form'] is False and rows2['str1']['str_form'] is True and tt(decode(td / 'b1.smart')) == tt(decode(td / 'b2.smart'))

        checks.append('STRING input: 32l + call with #str1 = 32m; a plain DWORD temp binds to STRING and keeps its plain row')

        # parallel inputs on CTU/CTD/SR/RS (sample32n -> 32o): the box grows a blank row under the parallel pin; every cell equals

        # Micro/WIN's except the SR/RS output, where the sample has a coil and the tool keeps its arrow

        s32n, s32o = ROOT / 'samples/sample32n_counter_sr_before.smart', ROOT / 'samples/sample32o_counter_sr_parallel.smart'

        cfg = dict(source=str(s32n), output=str(td / 'r32o.smart'), address_check='off', instructions=[

            dict(instruction='CTU', C='C10', PV=10, CU={'or': ['V400.0', 'V400.1']}, R='V400.2'),

            dict(instruction='SR', S1={'or': ['V400.3', 'V400.4']}, R='V400.5', OUT='V401.0'),

            dict(instruction='CTD', C='C11', PV=10, CD={'or': ['V400.0', 'V400.1']}, LD='V400.2'),

            dict(instruction='RS', S={'or': ['V400.3', 'V400.4']}, R1='V400.5', OUT='V401.1')])

        (td / 'r32o.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); r32o = generate(td / 'r32o.json')

        assert 'needs_official_compile' not in r32o

        do, dref = decode(td / 'r32o.smart'), decode(s32o)

        cellmap = lambda dd, n, latch: {(c['row'], c['col']): dd['b'][c['offset']:c['end']] for c in n['cells'] if not (latch and c['row'] == 0 and c['col'] >= 3)}

        for k, latch in enumerate((False, True, False, True)):

            assert cellmap(do, do['pous'][0]['networks'][k + 1], latch) == cellmap(dref, dref['pous'][0]['networks'][k], latch), k

        checks.append('parallel CTU/CTD/SR/RS inputs: 32n + 4 instructions = 32o cell for cell (SR/RS output aside)')

        # hex constants (sample32p -> 32q): code 04 + pin width + 01, value bytes as decimal; MOV_B/MOV_DW take constants

        s32p, s32q = ROOT / 'samples/sample32p_hex_before.smart', ROOT / 'samples/sample32q_hex_constants.smart'

        movs = [('MOV_B', '16#FF', 'VB500'), ('MOV_W', '16#1234', 'VW502'), ('MOV_DW', '16#12345678', 'VD504'), ('MOV_B', 255, 'VB510'), ('MOV_W', 4660, 'VW512'), ('MOV_DW', 305419896, 'VD514')]

        cfg = dict(source=str(s32p), output=str(td / 'r32q.smart'), address_check='off',

                   edit_networks=[dict(network=k + 1, action='replace', instruction=dict(instruction=n, enable='SM0.0', IN=v, OUT=o)) for k, (n, v, o) in enumerate(movs)])

        (td / 'r32q.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf8'); r32q = generate(td / 'r32q.json')

        assert 'needs_official_compile' not in r32q

        dq, dref = decode(td / 'r32q.smart'), decode(s32q)

        mops = lambda dd, k: [o['raw'] for c in dd['pous'][0]['networks'][k]['cells'] if c['col'] > 0 for o in c['operands'] if o['index'] != 65535]

        for k in (0, 1, 2, 3, 5): assert mops(dq, k) == mops(dref, k), k  # MOV_W 4660 stays the compiled signed form 020401 (Micro/WIN: 010401)

        # 32p has no system symbol table, so SM0.0 is written as the address, the same operand bytes as Micro/WIN's

        first = lambda dd, k: [o['raw'] for c in dd['pous'][0]['networks'][k]['cells'] if (c['row'], c['col']) == (0, 0) for o in c['operands']]  # label status bytes differ, as for every library cell

        for k in range(6): assert first(dq, k) == first(dref, k), k

        checks.append('hex constants: MOV_B/W/DW 16#.. operands equal 样本32q byte for byte; decimal MOV_B/MOV_DW constants too')

        # delete a subroutine (sample33r -> 33s, Micro/WIN deleting SBR_1): same bytes apart from the project name and save times

        s33r, s33s = ROOT / 'samples/sample33r_delete_sbr_before.smart', ROOT / 'samples/sample33s_delete_sbr_after.smart'

        r33, o33 = run({'delete_pous': ['SBR_1'], 'address_check': 'off'}, 'r33s', s33r)

        assert 'needs_official_compile' not in r33 and r33['deleted_pous'][0]['last_block'] and r33['deleted_pous'][0]['highest_number']

        x, y = bytearray(decode(o33)['b']), bytearray(decode(s33s)['b'])

        assert x[46] == 10 and y[46] == 14 and y[58:62] == b' (1)'; del y[58:62]; y[46] = 10  # project name = file name (sample33 / sample33 (1))

        for at in (1384, 1386, 1387, 1401, 2428, 2430, 2431, 2629, 2631, 2632): x[at] = y[at] = 0  # save time stamps

        assert x == y


        checks.append('delete_pous: sample33r minus SBR_1 equals Micro/WIN 33s byte for byte (project name and save times aside)')
        # new empty subroutine (sample36a -> 36b, Micro/WIN adding SBR_1): same bytes apart from the project name and save times
        s36a, s36b = ROOT / 'samples/sample36a_base.smart', ROOT / 'samples/sample36b_new_sbr.smart'
        r36, o36 = run({'new_pous': ['SBR_1'], 'address_check': 'off'}, 'r36b', s36a)
        assert r36['new_pous'] == [dict(name='SBR_1', number=1, networks=10, after='SBR_0')]
        d36 = decode(o36); x, y = bytearray(d36['b']), bytearray(decode(s36b)['b'])
        assert x[:46] == y[:46] and x[48:62] == b'sample36a_base' and y[48:65] == b'sample36b_new_sbr'  # project name = file name
        p36 = next(p for p in d36['pous'] if p['name'] == 'SBR_1')['offset']
        for at in [1386, 1388, 1390, 1391, 1403, 1405, 2145, 2147, 2149, 2150, 2348, 2350, 2352, 2353] + list(range(p36 + 135, p36 + 167)): x[at] = y[at + 3] = 0  # save / creation times
        assert x[200:] == y[203:] and len(x) + 3 == len(y)
        r36x, o36x = run({'new_pous': ['SBR_1', '阀门控制'], 'address_check': 'off'}, 'r36x', s36a)
        assert [p['name'] for p in decode(o36x)['pous']] == ['程序块', 'SBR_0', 'SBR_1', '阀门控制', 'INT_0'] and [m['number'] for m in r36x['new_pous']] == [1, 2]
        assert [r[0] for r in smart_named.entries(decode(o36x)['b'])[1]] == ['SBR_0', 'SBR_1', '阀门控制', 'INT_0', '程序块']
        checks.append('new_pous: sample36a plus SBR_1 equals Micro/WIN 36b byte for byte (project name and save times aside); a second, Chinese-named one gets number 2')
        # append networks to a subroutine: sbr_networks (same network list layout as MAIN)
        ne = json.loads((ROOT / 'examples/named/new_subroutine.json').read_text(encoding='utf8'))
        dn = decode(made['new_subroutine']); pn = {p['name']: p for p in dn['pous']}
        assert [len(pn[k]['networks']) for k in ('SBR_0', 'SBR_1', '阀门控制', 'INT_0')] == [11, 10, 12, 10] and len(dn['pous'][0]['networks']) == 25 + len(ne['instructions'])
        assert pn['阀门控制']['networks'][10]['comment'] == '追加在第10个空网络后面' and [len(n['cells']) for n in pn['阀门控制']['networks'][10:]] == [2, 2]
        checks.append('sbr_networks: example new_subroutine appends 2 networks to a new subroutine and 1 to SBR_0, after their 10 empty networks')
        # rename symbols the program uses (sample37a: symbols_demo with DEMO_Stop/DEMO_Speed renamed in Micro/WIN, network names edited there by hand)
        s37a = ROOT / 'samples/sample37a_symbols_renamed.smart'; g37, m37 = decode(made['symbol_rename_used']), decode(s37a)
        cells = lambda d, n: [d['b'][c['offset']:c['end']] for c in d['pous'][0]['networks'][n]['cells']]
        assert cells(g37, 28) == cells(m37, 28) and cells(g37, 29) == cells(m37, 29) and cells(g37, 28) != cells(decode(made['symbols_demo']), 28)
        assert {r['name']: (r['address'], r['comment']) for r in Symbols(g37['b']).rows if r['name']} == {r['name']: (r['address'], r['comment']) for r in Symbols(m37['b']).rows if r['name']}
        assert smart_named.program_symbols(g37) == smart_named.program_symbols(m37) and not {'DEMO_Stop', 'DEMO_Speed'} & smart_named.program_symbols(g37)
        rch, och = run({'symbol_edits': [{'name': 'DEMO_Stop', 'action': 'modify', 'rename': 'S1'}, {'name': 'S1', 'action': 'modify', 'rename': '停止_2', 'comment': '两次改名'}], 'address_check': 'error'}, 'ren_chain', made['symbols_demo'])
        dch = decode(och); assert rch['symbol_edits'][-1] == dict(action='program_refs', renamed={'DEMO_Stop': '停止_2'}, operands=1)
        assert '停止_2' in smart_named.program_symbols(dch) and not {'DEMO_Stop', 'S1'} & smart_named.program_symbols(dch) and Symbols(dch['b']).by_name['停止_2']['address'] == 'V7300.1'
        checks.append('symbol rename in use: symbols_demo with DEMO_Stop/DEMO_Speed renamed equals Micro/WIN sample37a in the renamed networks and symbol table; a chained rename rewrites the program once')
        # copied subroutines get the newest block time already in the project, not the source block's own times
        dcd, dsrc = decode(made['complete_demo']), decode((EXN / cfgs['complete_demo']['source']).resolve())
        newest = smart_named.newest_time(dsrc['b'], dsrc['pous']); old = {p['name'] for p in dsrc['pous']}
        clones = [p for p in dcd['pous'] if p['name'] not in old]
        assert clones and all(smart_named.block_time(dcd['b'], p, w) == newest for p in clones for w in (0, 1))
        assert newest != smart_named.block_time(dsrc['b'], dsrc['pous'][1], 1)  # the source subroutine is older than MAIN here
        checks.append(f'modules: {len(clones)} copied subroutines carry the newest block time of the project (created and modified), not the source block times')
        # delete whole symbol tables: undoing add_tables gives the source back byte for byte; symbol_cleanup example
        ra, oa = run({'symbol_tables': ['临时表'], 'address_check': 'off'}, 'tbl_add', made['symbols_demo'])
        rd, od = run({'delete_symbol_tables': ['临时表'], 'address_check': 'off'}, 'tbl_del', oa)
        assert decode(od)['b'] == decode(made['symbols_demo'])['b'] and rd['delete_symbol_tables'] == [dict(name='临时表', number=4, rows=5, symbols=0)]
        dsc = decode(made['symbol_cleanup']); ssc = Symbols(dsc['b'])
        num = lambda d, s: {t['name']: d['b'][t['start'] + 5] for t in s.tables}
        before = num(decode(made['symbols_demo']), Symbols(decode(made['symbols_demo'])['b'])); del before['表格 1']
        assert num(dsc, ssc) == before  # other tables keep their numbers
        assert ssc.by_name['SPD_Low']['address'] == 'V7310.0' and ssc.by_name['Total_Hi']['address'] == 'VW7312' and ssc.by_name['DEMO_Speed']['address'] == 'VW7310'
        checks.append('delete_symbol_tables: deleting a table add_tables made gives the project back byte for byte; other tables keep their numbers. symbols with overlap: true (a bit of a word, the high word of a double word)')
        # I/O symbols: rename and comment (example io_symbols), a rename in use rewrites the program too
        dio = decode(made['io_symbols']); sio = Symbols(dio['b'])
        assert [(sio.by_name[k]['address'], sio.by_name[k]['table'], sio.by_name[k]['comment']) for k in ('启动按钮', 'CPU_输入1', '运行指示灯')] == [('I0.0', 'I/O 符号', 'I0.0 现场启动按钮'), ('I0.1', 'I/O 符号', 'I0.1 只改注释'), ('Q0.7', 'I/O 符号', 'Q0.7 运行指示')]
        assert not {'CPU_输入0', 'CPU_输出7'} & set(sio.by_name) and [len(t['rows']) for t in sio.tables] == [len(t['rows']) for t in Symbols(decode(made['symbol_cleanup'])['b']).tables]
        rio, oio = run({'symbol_edits': [{'name': '启动按钮', 'action': 'modify', 'rename': '启动'}], 'address_check': 'error'}, 'io_ren', made['io_symbols'])
        assert rio['symbol_edits'][-1] == dict(action='program_refs', renamed={'启动按钮': '启动'}, operands=1) and Symbols(decode(oio)['b']).by_name['启动']['address'] == 'I0.0'
        checks.append('I/O symbols: rename and comment in the I/O table (rows stay in place, addresses kept); a rename in use rewrites the program reference')

        # add the Modbus RTU Master library (sample35a new project -> 35b: MBUS_CTRL/MBUS_MSG dragged in, library memory VB4000)

        s35a, s35b = ROOT / 'samples/sample35a_new_empty.smart', ROOT / 'samples/sample35b_modbus_library.smart'

        lib4000 = td / 'lib4000.smart'; lib_made = smart_named.add_modbus_library(s35a, lib4000, {'name': 'modbus_rtu_master', 'base': 'VB4000'})

        assert lib_made['numbers'] == dict(MBUS_CTRL=0, MBUS_MSG=1, MBUSM1=2, MBUSM2_INT=0)

        X, Y = decode(lib4000), decode(s35b); x, y = bytearray(X['b']), bytearray(Y['b'])

        assert x[X['pous'][1]['offset']:] == y[Y['pous'][1]['offset']:]  # library blocks, POU entries, library table: Micro/WIN bytes (MAIN differs: 35b also has the two calls)

        hx, hy = x[:X['pous'][0]['offset']], y[:Y['pous'][0]['offset']]

        assert hy[46] == 14 and hy[58:62] == b' (1)'; del hy[58:62]; hy[46] = 10; hy[57] = hx[57]  # project name sample30 (35a was saved from 30) / sample35 (1)

        for at in (1382, 1384, 1386, 1387, 1399, 1401, 2426, 2428, 2430, 2431): hx[at] = hy[at] = 0  # save time stamps

        assert hx == hy


        calls = json.loads((ROOT / 'examples/named/add_modbus_library.json').read_text(encoding='utf8'))['instructions']

        rl, ol = run({'add_library': {'name': 'modbus_rtu_master', 'base': 'VB4000'}, 'instructions': calls}, 'lib_new', s35a)

        assert 'needs_official_compile' not in rl and rl['library_added']['range'] == 'VB4000~VB4285'

        dl = decode(ol); assert [q['name'] for q in dl['pous'] if q['name']] == ['MAIN', 'MBUS_CTRL', 'MBUS_MSG', 'MBUSM1', 'MBUSM2']

        assert [read_call(dl, 0, k)[0]['pou'] for k in (3, 4)] == ['MBUS_CTRL', 'MBUS_MSG']

        ptr = next(o for c in dl['pous'][0]['networks'][-1]['cells'] if c['type'] == 1001 for o in c['operands'] if o.get('sub') == '010210')


        assert ptr['address'] == 3200  # &VB3200 (DataPtr)

        rs, os_ = run({'add_library': {'name': 'modbus_rtu_master', 'base': 'VB2000'}, 'instructions': calls}, 'lib_sbr', ROOT / 'samples/sample33r_delete_sbr_before.smart')

        assert 'needs_official_compile' not in rs and rs['library_added']['after_existing_sbr'] and rs['library_added']['base_moved'] and rs['library_added']['numbers']['MBUS_CTRL'] == 2

        assert [q['name'] for q in decode(os_)['pous'] if q['name']] == ['MAIN', 'SBR_0', 'SBR_1', 'MBUS_CTRL', 'MBUS_MSG', 'MBUSM1', 'MBUSM2']
        # projects without a PROFINET IDevice table (hw_B_SR60 and everything made from it): the record after the last
        # symbol table has 1 where the sample30 lineage has 4; the library table goes in the same place, the byte stays
        hwb = ROOT / 'samples/hw_B_SR60.smart'; rh, oh = run({'add_library': {'name': 'modbus_rtu_master', 'base': 'VB4000'}, 'instructions': calls}, 'lib_hwb', hwb)
        lh = rh['library_added']; assert lh['no_profinet'] and lh['after_existing_int'] and lh['numbers'] == dict(MBUS_CTRL=1, MBUS_MSG=2, MBUSM1=3, MBUSM2_INT=1)
        dh = decode(oh); assert [q['name'] for q in dh['pous'] if q['name']] == ['MAIN', 'SBR_0', 'MBUS_CTRL', 'MBUS_MSG', 'MBUSM1', 'INT_0', 'MBUSM2']
        assert [read_call(dh, 0, k)[0]['pou'] for k in (26, 27)] == ['MBUS_CTRL', 'MBUS_MSG']
        th, t35 = Symbols(dh['b']).tables, Symbols(decode(lib4000)['b']).tables
        assert [t['name'] for t in th] == [t['name'] for t in Symbols(decode(hwb)['b']).tables]  # the library table is not a symbol table the tool edits
        lib_tab = lambda b: b[b.find(b'\x08\xba\x0b\x00\x00'):][:smart_named.TAIL_MARK.search(b, b.find(b'\x08\xba\x0b\x00\x00')).start() + 6 - b.find(b'\x08\xba\x0b\x00\x00')]
        xa, xb = bytearray(lib_tab(dh['b'])), bytearray(lib_tab(decode(lib4000)['b'])); nums = smart_named.modbus_parts()['table_numbers']
        for n in nums.values(): xa[n:n + 2] = xb[n:n + 2]
        assert xa == xb  # same library table as Micro/WIN's 35b apart from the MBUSM1 / MBUSM2 numbers
        assert smart_named.TAIL_MARK.search(dh['b'], dh['b'].find(b'\x08\xba\x0b\x00\x00')).group()[11] == 1

        for c, why in (({'add_library': {'name': 'modbus_rtu_master', 'base': 'VB0'}}, '与已有地址重叠'),

                       ({'add_library': {'name': 'modbus_rtu_master', 'base': 'VB4000'}, 'instructions': [dict(calls[0], bindings=dict(calls[0]['bindings'], Done='V4000.0'))]}, 'Modbus 库存储区')):

            try: run(c, 'lib_bad', ROOT / 'samples/sample33r_delete_sbr_before.smart' if 'VB0' in json.dumps(c) else s35a); raise AssertionError('library overlap accepted')

            except ConfigError as exc: assert why in str(exc), exc

        checks.append('add_library modbus_rtu_master: sample35a + library at VB4000 equals Micro/WIN 35b outside MAIN (project name and save times aside); '

                      'MBUS_CTRL/MBUS_MSG calls with &VB DataPtr; library range overlaps refused; hw_B_SR60 (SBR_0, INT_0, no PROFINET table) gets the same library table')
        # hardware and PROFINET checks run on sample30 (PROFINET IDevice, SR60 + DE16 DE16 DR08; its I/O symbol WATCH01 is renamed)
        def runpn(c, name, source=ROOT / 'samples/sample30.smart'): return run(c, name, source)
        ob = decode(ROOT / 'samples/sample30.smart')['b']

        # hardware change: rebuilding each Micro/WIN hardware sample from another equals the sample (project name and save times aside)

        HW = {k: next((ROOT / 'samples').glob(f'hw_{k}_*.smart')) for k in 'ABCDEFG'}

        def hw_of(p): q = smart_named.hw_parts(decode(p)['b']); return q['cpu'], [smart_named.HW_MODULES[r[0]][0] if r else None for r in q['slots']]

        def same_hw_body(x, y):

            x = x[smart_named.hw_parts(x)['start'] - 400:]; y = y[smart_named.hw_parts(y)['start'] - 400:]

            return len(x) == len(y) and all(x[i] == y[i] or b'\xea\x07\x0b' in y[max(0, i - 18):i + 3] for i in range(len(x)))

        for a, z in (('A', 'B'), ('B', 'C'), ('C', 'D'), ('B', 'E'), ('B', 'F'), ('B', 'G'), ('D', 'E'), ('A', 'F'), ('E', 'A')):

            (ca, ma), (cz, mz) = hw_of(HW[a]), hw_of(HW[z]); spec = {}

            if ca != cz: spec['cpu'] = cz

            if ma != mz: spec['modules'] = mz

            o = td / f'hw_{a}{z}.smart'; smart_named.change_hardware(HW[a], o, spec); x = bytearray(decode(o)['b']); q = smart_named.hw_parts(bytes(x))

            for k, g in enumerate(q['gaps']):  # sample A was made fresh (empty slots all zero); the tool marks deleted slots as Micro/WIN does

                if g and g != smart_named.HW_EMPTY: i = x.find(g, q['slots_at'] + 8 * k); x[i:i + 8] = smart_named.HW_EMPTY

            assert same_hw_body(bytes(x), decode(HW[z])['b']), (a, z)

        for k, (name, nI, nQ, nAI, nAQ) in smart_named.HW_MODULES.items():  # point counts match the sample I/O tables

            src = HW[smart_named.HW_MODULE_DONOR[name]]; q = smart_named.hw_parts(decode(src)['b']); slot = next(i for i, r in enumerate(q['slots']) if r and r[0] == k)

            got = [sum(1 for r in q['io']['rows'] if r['name'].startswith(f'EM{slot}_') and r['area'] == a) for a in (1, 2, 4, 8)]

            assert got == [nI, nQ, nAI, nAQ], (name, got)

        # sample30 (PROFINET IDevice, SR60 + DE16 DE16 DR08): add modules, keep the renamed I/O symbol; CPU change only to SR40/SR60

        rh, oh = runpn({'hardware': {'modules': ['DE16', 'DE16', 'DR08', 'AE04', 'DT16']}}, 'hw_mod')

        assert rh['hardware']['io_symbols_renamed_kept'] == ['WATCH01_____________'] and rh['hardware']['modules_kept'] == ['EM0 DE16', 'EM1 DE16', 'EM2 DR08']

        assert 'needs_official_compile' not in rh  # NEW_HW_MOD_V1 compiled 2026-11-01

        ph = smart_named.hw_parts(decode(oh)['b']); assert ph['io']['rows'][0]['name'] == 'EM3_输入0' and len(ph['io']['rows']) == 100 + 4 + 16

        assert ph['slots'][:3] == smart_named.hw_parts(ob)['slots'][:3] and ph['tail'] and ph['pn']

        for c, why in (({'hardware': {'cpu': 'ST40'}}, 'PROFINET'), 

                       ({'hardware': {'modules': ['DE16', None, 'DR08']}}, '连续'), ({'hardware': {'modules': ['DE16', 'DE16', 'DR08', 'EM231']}}, '支持的模块'),

                       ({'hardware': {'cpu': 'ST20'}}, '不支持的 CPU'), ({'hardware': {'modules': ['DE16', 'DE16', 'DR08']}}, '相同')):

            try: runpn(c, 'hw_bad'); raise AssertionError(f'hardware accepted: {c}')

            except ConfigError as exc: assert why in str(exc), (c, exc)

        rw, _ = runpn({'hardware': {'modules': ['DE16']}, 'address_check': 'warn'}, 'hw_warn')

        assert 'WATCH01_____________' in rw['hardware']['io_symbols_dropped']

        rc, oc = runpn({'hardware': {'cpu': 'ST40', 'modules': ['DE16', 'DR08', 'AE04', 'AQ04']}}, 'hw_cpu', HW['D'])

        assert hw_of(oc) == ('ST40', ['DE16', 'DR08', 'AE04', 'AQ04', None, None]) and 'needs_official_compile' not in rc  # NEW_HW_CPU_V1 compiled 2026-11-01

        # PROFINET IDevice project. SR40: sample30 changed to SR40 and regenerated; SR60: sample30 with the IP changed to .20 and regenerated
        def same_from_cpu(x, y):
            x = x[smart_named.hw_parts(x)['start'] - 400:]; y = y[smart_named.hw_parts(y)['start'] - 400:]
            return len(x) == len(y) and all(x[i] == y[i] or b'\xea\x07' in y[max(0, i - 19):i + 3] for i in range(len(x)))
        D = ROOT / 'samples'; PN = {k: D / f'{v}.smart' for k, v in smart_named.HW_PN_DONOR.items()}; PIP, PGW = D / 'pn_ip.smart', D / 'pn_gateway_and_ip.smart'
        r = smart_named.change_hardware(D / 'sample30.smart', td / 'hw_pn_SR40.smart', {'cpu': 'SR40'})
        assert r['pn_cpu_changed'] and same_from_cpu(decode(td / 'hw_pn_SR40.smart')['b'], decode(PN['SR40'])['b'])
        for a, z, ip, ref in (('SR40', 'SR60', '192.168.41.20', PIP), ('SR60', 'SR40', '192.168.41.18', PN['SR40'])):  # change the CPU, then the IP
            smart_named.change_hardware(PN[a], td / f'pn_{z}.smart', {'cpu': z}); smart_named.change_profinet(td / f'pn_{z}.smart', td / f'pn_{z}_ip.smart', {'ip': ip})
            assert same_from_cpu(decode(td / f'pn_{z}_ip.smart')['b'], decode(ref)['b']), (a, z)
        try: smart_named.change_hardware(D / 'hw_PN_SR40_not_generated.smart', td / 'hw_pn_bad.smart', {'cpu': 'SR60'}); raise AssertionError('ungenerated PN accepted')
        except ConfigError as exc: assert '生成' in str(exc)
        rp, op = runpn({'hardware': {'cpu': 'SR40'}, 'address_check': 'warn'}, 'hw_pn_cpu')  
        assert hw_of(op)[0] == 'SR40' and rp['hardware']['pn_cpu_changed'] and 'needs_official_compile' not in rp
        for src in ('sample30', 'hw_PN_SR40_generated'):  # SR30 / ST60 PN samples: sample30 changed in Micro/WIN and regenerated
            for z in ('SR30', 'ST60'):
                o = td / f'pn_{z}_{src}.smart'; smart_named.change_hardware(D / f'{src}.smart', o, {'cpu': z}); assert same_from_cpu(decode(o)['b'], decode(PN[z])['b']), (src, z)
        rs, os_ = run({'hardware': {'cpu': 'ST60'}}, 'hw_st60')  # the template has a system symbol table: the ST60 flag is inferred from ST40
        assert hw_of(os_)[0] == 'ST60' and rs['hardware']['system_flag_inferred'] and 'needs_official_compile' not in rs
        # PROFINET name and address: Micro/WIN changes them in the system block and in the PN block only
        rn = smart_named.change_profinet(PN['SR40'], td / 'pn_a1.smart', {'name': 'plc200a1'})
        assert rn['name_before'] == 'plc200b2' and same_from_cpu(decode(td / 'pn_a1.smart')['b'], decode(D / 'hw_PN_SR40_renamed_a1.smart')['b'])
        smart_named.change_profinet(td / 'pn_a1.smart', td / 'pn_b2.smart', {'name': 'plc200b2'}); assert same_from_cpu(decode(td / 'pn_b2.smart')['b'], decode(PN['SR40'])['b'])
        rg = smart_named.change_profinet(PIP, td / 'pn_gw.smart', {'ip': '192.168.1.100', 'gateway': '192.168.1.1'})
        assert (rg['ip_before'], rg['gateway_before']) == ('192.168.41.20', '192.168.41.100') and same_from_cpu(decode(td / 'pn_gw.smart')['b'], decode(PGW)['b'])
        PMK = D / 'pn_mask.smart'  # sample30 with the mask 255.255.255.0 -> 255.255.0.0, regenerated
        rm = smart_named.change_profinet(PIP, td / 'pn_mask.smart', {'ip': '192.168.41.18', 'subnet_mask': '255.255.0.0'})
        assert rm['mask_changed'] and rm['subnet_mask_before'] == '255.255.255.0' and same_from_cpu(decode(td / 'pn_mask.smart')['b'], decode(PMK)['b'])
        smart_named.change_profinet(PMK, td / 'pn_mask_back.smart', {'ip': '192.168.41.20', 'subnet_mask': '255.255.255.0'}); assert same_from_cpu(decode(td / 'pn_mask_back.smart')['b'], decode(PIP)['b'])
        smart_named.change_profinet(PGW, td / 'pn_ip.smart', {'ip': '192.168.41.20', 'gateway': '192.168.41.100'}); assert same_from_cpu(decode(td / 'pn_ip.smart')['b'], decode(PIP)['b'])
        rq, oq = runpn({'profinet': {'name': 'line3-station.robot-cell-01'}}, 'pn_name')
        xq = decode(oq)['b']; assert smart_named.pn_station(xq, smart_named.hw_parts(xq))['name'] == 'line3-station.robot-cell-01' and 'needs_official_compile' not in rq
        smart_named.change_profinet(oq, td / 'pn_back.smart', {'name': 'plc200b2'}); assert same_from_cpu(decode(td / 'pn_back.smart')['b'], ob)
        ra, oa = runpn({'profinet': {'ip': '192.168.41.30'}}, 'pn_addr')
        assert ra['profinet']['ip'] == '192.168.41.30' and 'needs_official_compile' not in ra
        for c, why in (({'profinet': {'name': 'PLC_1'}}, '小写'), ({'profinet': {'name': 'plc200b2'}}, '无需修改'), ({'profinet': {'name': 'a' * 64}}, '63'), ({'profinet': {'port': 1}}, 'profinet 须为'),
                       ({'profinet': {'ip': '192.168.42.5'}}, '同一子网'), ({'profinet': {'ip': '192.168.41.255'}}, '广播'), ({'profinet': {'subnet_mask': '255.0.255.0'}}, '连续'), ({'profinet': {'ip': '300.1.1.1'}}, 'IPv4')):
            try: runpn(c, 'pn_bad'); raise AssertionError(f'profinet accepted: {c}')
            except ConfigError as exc: assert why in str(exc), (c, exc)
        try: smart_named.change_profinet(HW['A'], td / 'pn_bad.smart', {'name': 'x1'}); raise AssertionError('non-PN accepted')
        except ConfigError as exc: assert 'PROFINET' in str(exc)
        # Micro/WIN deletes a module together with all modules after it, and leaves the deleted module's type byte in the slot
        rd = smart_named.change_hardware(D / 'sample30.smart', td / 'hw_del.smart', {'modules': ['DE16', 'DE16']})
        xd, yd = decode(td / 'hw_del.smart')['b'], decode(D / 'pn_last_area_deleted.smart')['b']; qx, qy = smart_named.hw_parts(xd), smart_named.hw_parts(yd)
        assert rd['modules'][:3] == ['DE16', 'DE16', None] and xd[qx['slots_at']:qx['slots_end']] == yd[qy['slots_at']:qy['slots_end']]  # rest differs only by Micro/WIN save noise (checked by hand)
        assert xd[qx['io']['count_pos']:qx['io']['end']] == yd[qy['io']['count_pos']:qy['io']['end']]
        assert hw_of(D / 'pn_last_area_deleted.smart')[1] == ['DE16', 'DE16', None, None, None, None]
        smart_named.change_hardware(D / 'pn_last_area_deleted.smart', td / 'hw_readd.smart', {'modules': ['DE16', 'DE16', 'DR08']}); assert hw_of(td / 'hw_readd.smart')[1][2] == 'DR08'
        # deleting EM1 takes EM2 with it; every vacated slot keeps its own module's type byte (sample: sample30 -> DE16 only)
        smart_named.change_hardware(D / 'sample30.smart', td / 'hw_del2.smart', {'modules': ['DE16']})
        xd, yd = bytearray(decode(td / 'hw_del2.smart')['b']), decode(D / 'hw_two_modules_deleted.smart')['b']; qx, qy = smart_named.hw_parts(xd), smart_named.hw_parts(yd)
        assert b''.join(qy['gaps'][1:3]) == bytes.fromhex('16300080000000000230008000000000') and qx['gaps'][1:3] == qy['gaps'][1:3]
        xd[qx['tail'][0]:qx['tail'][1]] = yd[qy['tail'][0]:qy['tail'][1]]  # Micro/WIN rewrites the CPU parameter block (firmware version) whenever the system block is confirmed
        assert same_from_cpu(bytes(xd), yd)
        checks.append('hardware PN: sample30 -> SR40 equals the regenerated sample; SR40 <-> SR60 plus an IP change equal the samples; ungenerated PN refused; sample30 -> SR40 built')
        # sample30 code does not touch the transfer areas: read IW1152 and write QW1152 first, so moving the areas loses them
        _, PNU = run({'instructions': [{'instruction': 'MOV_W', 'enable': 'SM0.0', 'IN': 'IW1152', 'OUT': 'VW7000'}, {'instruction': 'MOV_W', 'enable': 'SM0.0', 'IN': 'VW7002', 'OUT': 'QW1152'}]}, 'pn_uses', ROOT / 'samples/sample30.smart')
        def runpn(c, name, source=PNU): return run(c, name, source)
        # PN transfer areas: both start addresses 1152 -> 1160, both lengths 40 -> 60 (Micro/WIN samples, each saved after "生成")
        PAD, PAR = D / 'pn_address.smart', D / 'pn_address_range.smart'
        for src, spec, ref in ((PIP, {'ip': '192.168.41.18', 'transfer_address': 1160}, PAD), (PIP, {'ip': '192.168.41.18', 'transfer_length': 60}, PAR),
                               (PAD, {'transfer_address': 1152, 'transfer_length': 60}, PAR), (PAR, {'transfer_address': 1160, 'transfer_length': 40}, PAD), (PAD, {'ip': '192.168.41.20', 'transfer_address': 1152}, PIP)):
            o = td / 'pn_tr.smart'; o.unlink(missing_ok=True); smart_named.change_profinet(src, o, spec); assert same_from_cpu(decode(o)['b'], decode(ref)['b']), (src.name, spec)
        smart_named.change_hardware(PAD, td / 'pn_tr_cpu.smart', {'cpu': 'SR40'})  # the CPU description follows the transfer address: still found at 1160
        rt, ot = runpn({'profinet': {'transfer_length': 60}}, 'pn_len')
        assert rt['profinet']['transfer'][1] == dict(name='传送区02', type='Q', address=1152, length=60) and not rt['profinet']['missing_addresses'] and 'needs_official_compile' not in rt
        rt2, _ = runpn({'profinet': {'transfer_address': 1160, 'transfer_length': 60}, 'address_check': 'warn'}, 'pn_move')
        assert rt2['profinet']['missing_addresses'] == ['MAIN网络11', 'MAIN网络12']
        for c, why in (({'profinet': {'transfer_address': 1160}}, '新传送区不再包含'), ({'profinet': {'transfer_length': 129}}, '1~128'), ({'profinet': {'transfer_address': 1250}}, 'B1152~'),
                       ({'profinet': {'transfer_areas': [{'area': '传送区09'}]}}, '没有名为'), ({'profinet': {'transfer_areas': [{'area': '传送区01', 'type': 'Q'}, {'area': '传送区02'}]}}, '类型'),
                       ({'profinet': {'transfer_areas': [{'area': '传送区01'}, {'area': '传送区02'}, {'type': 'Q', 'address': 1180, 'length': 10}]}, 'address_check': 'warn'}, '重叠'),
                       ({'profinet': {'transfer_areas': [{'area': '传送区01'}, {'area': '传送区02', 'name': '传送区01'}]}}, '名称重复'), ({'profinet': {'transfer_areas': []}}, 'transfer_areas 须为'),
                       ({'profinet': {'transfer_areas': [{'area': '传送区01'}, {'area': '传送区02'}, {'type': 'I', 'address': 1200}]}}, '新增的传送区须写'),
                       ({'profinet': {'transfer_areas': [{'area': '传送区01'}], 'transfer_length': 50}}, '不能与'),
                       ({'profinet': {'transfer_areas': [{'area': '传送区01'}, {'area': '传送区02'}] + [{'type': 'I', 'address': 1192 + k, 'length': 1} for k in range(7)]}}, 'transfer_areas 须为')):
            try: runpn(c, 'pn_bad'); raise AssertionError(f'profinet accepted: {c}')
            except ConfigError as exc: assert why in str(exc), (c, exc)
        # PN transfer areas one by one (Micro/WIN samples from sample30, each saved after "生成"): area 1 renamed, area 1 length 128, area 1 deleted, area 3 added as QB1192 / IB1192
        TS = {k: D / f'pn_{v}.smart' for k, v in dict(ren='area1_renamed', l128='area1_length128', del1='area1_deleted', addQ='area3_added_q', addI='area3_added_i').items()}
        for a, z, areas in (('l128', 'ren', [{'area': '传送区01', 'name': '输入传送区', 'length': 40}, {'area': '传送区02'}]), ('ren', 'l128', [{'area': '输入传送区', 'name': '传送区01', 'length': 128}, {'area': '传送区02'}]),
                            ('ren', 'del1', [{'area': '传送区02'}]), ('l128', 'del1', [{'area': '传送区02'}]), ('addI', 'del1', [{'area': '传送区02'}]),
                            ('ren', 'addQ', [{'area': '输入传送区', 'name': '传送区01'}, {'area': '传送区02'}, {'type': 'Q', 'address': 1192, 'length': 40}]),
                            ('l128', 'addI', [{'area': '传送区01', 'length': 40}, {'area': '传送区02'}, {'type': 'I', 'address': 1192, 'length': 40}]),
                            ('addQ', 'l128', [{'area': '传送区01', 'length': 128}, {'area': '传送区02'}]), ('addQ', 'ren', [{'area': '传送区01', 'name': '输入传送区'}, {'area': '传送区02'}])):
            o = td / 'pn_ta.smart'; o.unlink(missing_ok=True); smart_named.change_profinet(TS[a], o, {'transfer_areas': areas}); assert same_from_cpu(decode(o)['b'], decode(TS[z])['b']), (a, z)
        o = td / 'pn_ta.smart'; o.unlink(missing_ok=True); smart_named.change_profinet(PAD, o, {'ip': '192.168.41.20', 'transfer_areas': [{'area': '传送区01', 'address': 1152}, {'area': '传送区02', 'address': 1152}]}); assert same_from_cpu(decode(o)['b'], decode(PIP)['b'])
        ta, _ = runpn({'profinet': {'transfer_areas': [{'area': '传送区02'}, {'type': 'I', 'address': 1152, 'length': 20}]}, 'address_check': 'warn'}, 'pn_areas')
        assert [x['name'] for x in ta['profinet']['transfer']] == ['传送区01', '传送区02'] and 'needs_official_compile' not in ta  # the new area takes the freed id 1000
        assert ta['profinet']['transfer'][0]['type'] == 'I' and any('小于 40' in n for n in ta['profinet']['notes'])
        o = td / 'pn_ta.smart'; o.unlink(missing_ok=True)  # Micro/WIN: delete area 1, add one (IB1153, length 1) -> 1000 / 传送区01 again, placed first
        smart_named.change_profinet(TS['del1'], o, {'transfer_areas': [{'area': '传送区02'}, {'type': 'I', 'address': 1153, 'length': 1}]}); assert same_from_cpu(decode(o)['b'], decode(D / 'pn_area1_deleted_readded.smart')['b'])
        o.unlink(); smart_named.change_profinet(D / 'pn_area1_deleted_readded.smart', o, {'transfer_areas': [{'area': '传送区01', 'address': 1152, 'length': 128}, {'area': '传送区02'}]}); assert same_from_cpu(decode(o)['b'], decode(TS['l128'])['b'])
        E8, AI3 = D / 'pn_8_areas.smart', TS['addI']  # 8 areas (the wizard's maximum): the submodule block is longer than 255 -> ff + BE u16 length
        up = [{'area': '传送区01'}, {'area': '传送区02'}, {'area': '传送区03', 'length': 1}] + [{'type': 'I', 'address': 1193 + k, 'length': 1} for k in range(4)] + [{'type': 'Q', 'address': 1192, 'length': 1}]
        for src, areas, ref in ((AI3, up, E8), (E8, [{'area': '传送区01'}, {'area': '传送区02'}, {'area': '传送区03', 'length': 40}], AI3), (E8, [{'area': '传送区02'}], TS['del1'])):
            o.unlink(missing_ok=True); smart_named.change_profinet(src, o, {'transfer_areas': areas}); assert same_from_cpu(decode(o)['b'], decode(ref)['b']), ref.name
        checks.append('profinet transfer areas: rename, single length 128, delete area 1, add area 3 (QB1192 / IB1192), delete area 1 then add one (id 1000 reused, length 1), 3 <-> 8 areas, 8 -> 1: 14 rebuilds between the Micro/WIN samples equal them; overlaps, type changes, unknown areas and more than 5 areas refused')
        checks.append('profinet transfer: address 1152 <-> 1160 and length 40 <-> 60 (with and without an IP change) equal the Micro/WIN samples; symbols left outside the moved areas refused')
        checks.append('profinet: rename plc200b2 <-> plc200a1 and IP/gateway .20/.100 <-> 192.168.1.100/.1 equal the Micro/WIN samples; longer name on sample30 and back; bad names/addresses refused')
        checks.append('hardware: 9 rebuilds between Micro/WIN samples hw_A..G (ST40/SR30/SR40/SR60, 18 modules, add/remove/reverse) equal the samples (project name and save times aside); '

                      'sample30 + AE04/DT16 keeps EM0..EM2 records and the renamed I/O symbol; CPU change on the PROFINET sample30, gaps and unknown names refused')

        checks.append('sample32c rebuilt from 32b: MAIN TEMP table of BOOL/BYTE/WORD/INT/DWORD/DINT/REAL byte-identical, power-flow call with parallel EN identical (blank-label status aside); '

                      'compile project parallel_flow_and_temp (7 MAIN TEMP types with comments, 2 power-flow calls with 2- and 3-row parallel EN)')
        MBUS_OK = dict(Baud='VD3010', Parity='VB3014', Port='VB3015', Timeout=1000, Done='V3016.0', Error='VB3017')



        bad = {

            'tonr_range': {'instructions': [{'instruction': 'TONR', 'enable': 'V7003.7', 'T': 'T120', 'PT': 5}]},

            'ton_range': {'instructions': [{'instruction': 'TON', 'enable': 'V7003.7', 'T': 'T10', 'PT': 5}]},

            'or_one_branch': {'instructions': [{'instruction': 'COIL', 'enable': [{'or': ['V7000.0']}], 'OUT': 'V7001.0'}]},

            'or_bad_key': {'instructions': [{'instruction': 'COIL', 'enable': [{'and': ['V7000.0', 'V7000.1']}], 'OUT': 'V7001.0'}]},

            'branch_starts_with_edge': {'instructions': [{'instruction': 'COIL', 'enable': [{'or': ['V7000.0', ['N', 'V7000.1']]}], 'OUT': 'V7001.0'}]},

            'not_first': {'instructions': [{'instruction': 'COIL', 'enable': ['NOT', 'V7000.1'], 'OUT': 'V7001.0'}]},

            'counter_or': {'instructions': [{'instruction': 'CTU', 'enable': {'or': ['V7000.0', 'V7000.1']}, 'C': 'C100', 'PV': 3, 'CU': 'V7000.2', 'R': 'V7000.3'}]},

            'dint_float': {'instructions': [{'instruction': 'COIL', 'enable': 'VD7020 >=D 1.5', 'OUT': 'V7001.0'}]},

            'compare_kind_width': {'instructions': [{'instruction': 'COIL', 'enable': 'VW7040 >=R 1.5', 'OUT': 'V7001.0'}]},

            'byte_const_range': {'instructions': [{'instruction': 'COIL', 'enable': 'VB7005 == 300', 'OUT': 'V7001.0'}]},

            'logic_const': {'instructions': ['instruction WAND_W enable SM0.0 IN1 255 IN2 VW7136 OUT VW7138']},

            'comment_too_long': {'instructions': [{'instruction': 'COIL', 'enable': 'V7000.0', 'OUT': 'V7001.0', 'comment': '注' * 3000}]},

            'delete_used_symbol': {'symbol_edits': [{'name': 'Always_On', 'action': 'delete'}]},
            'io_symbol_address': {'symbol_edits': [{'name': 'CPU_输入0', 'action': 'modify', 'address': 'I0.1'}]},
            'io_symbol_delete': {'symbol_edits': [{'name': 'CPU_输入0', 'action': 'delete'}]},
            'io_symbol_rename_taken': {'symbol_edits': [{'name': 'CPU_输入0', 'action': 'modify', 'rename': 'Always_On'}]},
            'delete_table_used': {'delete_symbol_tables': ['系统符号']},
            'delete_table_io': {'delete_symbol_tables': ['I/O 符号']},
            'delete_table_unknown': {'delete_symbol_tables': ['没有这张表']},
            'symbol_overlap_same_width': {'symbols': [{'name': 'Q00_bit', 'address': 'Q0.0', 'overlap': True}]},
            'symbol_overlap_flag_type': {'symbols': [{'name': 'V0bit', 'address': 'V7000.0', 'overlap': 'yes'}]},
            'symbol_overlap_no_flag': {'symbols': [{'name': 'V00_bit', 'address': 'V0.0'}]},
            'delete_renamed_used_symbol': {'symbol_edits': [{'name': 'Always_On', 'action': 'modify', 'rename': 'AON'}, {'name': 'AON', 'action': 'delete'}]},
            'rename_used_to_pou_name': {'symbol_edits': [{'name': 'Always_On', 'action': 'modify', 'rename': 'MAIN'}]},


            'edit_unknown_symbol': {'symbol_edits': [{'name': 'NoSuchSymbol', 'action': 'delete'}]},

            'edit_system_symbol': {'symbol_edits': [{'name': 'First_Scan_On', 'action': 'modify', 'comment': 'x'}]},




            'edit_unknown_pou': {'edit_networks': [{'pou': 'NOPE', 'network': 1, 'action': 'delete'}]},

            'sbr_range': {'edit_networks': [{'pou': 'SBR_0', 'network': 11, 'action': 'delete'}]},

            'sbr_delete_all': {'edit_networks': [{'pou': 'SBR_0', 'network': k, 'action': 'delete'} for k in range(1, 11)]},

            'table_exists': {'symbol_tables': ['表格 1']},

            'table_bad_name': {'symbol_tables': ['a/b']},

            'table_rows': {'symbol_tables': [{'name': 'T9', 'rows': 0}]},

            'symbol_unknown_table': {'symbols': [{'name': 'X1', 'address': 'V7500.0', 'table': '没有这张表'}]},

            'comment_without_text': {'edit_networks': [{'network': 1, 'action': 'comment'}]},

            'counter_enable_or_input': {'instructions': [{'instruction': 'CTU', 'enable': 'V7000.0', 'C': 'C100', 'PV': 3, 'CU': {'or': ['V7000.1', 'V7000.2']}, 'R': 'V7000.3'}]},

            'hex_too_big': {'instructions': [{'instruction': 'MOV_W', 'enable': 'SM0.0', 'IN': '16#10000', 'OUT': 'VW3000'}]},

            'hex_on_out': {'instructions': [{'instruction': 'MOV_B', 'enable': 'SM0.0', 'IN': 'VB3000', 'OUT': '16#FF'}]},

            'hex_real': {'instructions': [{'instruction': 'ADD_R', 'enable': 'SM0.0', 'IN1': '16#1', 'IN2': 'VD3000', 'OUT': 'VD3004'}]},

            'del_called': {'delete_pous': ['SBR_0']},

            'lib_twice': {'add_library': {'name': 'modbus_rtu_master', 'base': 'VB6000'}},

            'lib_bad_name': {'add_library': {'name': 'modbus_tcp'}},

            'lib_bad_base': {'add_library': {'name': 'modbus_rtu_master', 'base': 'VW4000'}},

            'lib_too_high': {'add_library': {'name': 'modbus_rtu_master', 'base': 'VB65400'}},

            'pointer_word': {'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_MSG', 'enable': 'V3000.0', 'bindings': {'First': 'V3000.1', 'Slave': 1, 'RW': 0, 'Addr': 40001, 'Count': 1, 'DataPtr': '&VW3200', 'Done': 'V3000.2', 'Error': 'VB3001'}}]},

            'pointer_on_byte': {'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_MSG', 'enable': 'V3000.0', 'bindings': {'First': 'V3000.1', 'Slave': 1, 'RW': 0, 'Addr': 40001, 'Count': 1, 'DataPtr': '&VB3200', 'Done': 'V3000.2', 'Error': '&VB3001'}}]},

            'del_library': {'delete_pous': ['MBUS_CTRL']},

            'del_int': {'delete_pous': ['INT_0']},


            'del_unknown': {'delete_pous': ['NOPE']},

            'del_duplicate': {'delete_pous': ['SBR_0', 'SBR_0']},

            'del_not_list': {'delete_pous': 'SBR_0'},

            'del_then_edit': {'delete_pous': ['SBR_0'], 'edit_networks': [{'pou': 'SBR_0', 'network': 1, 'action': 'comment', 'comment': 'x'}]},

            'del_then_call': {'delete_pous': ['SBR_0'], 'edit_networks': [{'network': 26, 'action': 'delete'}], 'instructions': [{'instruction': 'CALL', 'pou': 'SBR_0', 'enable': 'V3000.0', 'bindings': {}}]},

            'sr_or_one_branch': {'instructions': [{'instruction': 'SR', 'S1': {'or': ['V3001.0']}, 'R': 'V3001.2', 'OUT': 'V3002.0'}]},

            'sr_enable': {'instructions': [{'instruction': 'SR', 'enable': 'V3000.0', 'S1': 'V3001.0', 'R': 'V3001.2', 'OUT': 'V3002.0'}]},

            'sr_missing_r': {'instructions': [{'instruction': 'SR', 'S1': 'V3001.0', 'OUT': 'V3002.0'}]},

            'rs_wrong_input': {'instructions': [{'instruction': 'RS', 'S1': 'V3001.0', 'R1': 'V3001.2', 'OUT': 'V3002.0'}]},

            'shift_range': {'instructions': [{'instruction': 'SHL_W', 'enable': 'V3000.0', 'IN': 'VW3040', 'N': 300, 'OUT': 'VW3042'}]},

            'param_called_sbr': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'OUT', 'type': 'BOOL'}]},


            'param_call_bindings_key': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'OUT', 'type': 'BOOL', 'call_bindings': {'MAIN:26': 'V3000.0', 'MAIN:1': 'V3000.1'}}]},


            'param_call_temp_binding': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'TEMP', 'type': 'INT', 'call_binding': 'VW3000'}]},

            'param_call_const_out': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'OUT', 'type': 'WORD', 'call_binding': 5}]},

            'param_call_edit_conflict': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'OUT', 'type': 'BOOL', 'call_binding': 'V3000.0'}], 'edit_networks': [{'network': 26, 'action': 'delete'}]},


            'param_exists': {'sbr_params': [{'pou': 'SBR_0', 'name': 'en', 'dir': 'IN', 'type': 'BOOL'}]},

            'param_bad_dir': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'VAR', 'type': 'BOOL'}]},

            'param_bad_type': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'IN', 'type': 'LREAL'}]},

            'param_no_sample': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'IN_OUT', 'type': 'STRING'}]},

            'param_comment_long': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'IN', 'type': 'BOOL', 'comment': '注' * 40}]},

            'call_missing_binding': {'instructions': [{'instruction': 'CALL', 'pou': 'SBR_0', 'enable': 'V3000.0', 'bindings': {'InWord': 'VW3010'}}]},

            'call_extra_binding': {'instructions': [{'instruction': 'CALL', 'pou': 'SBR_0', 'enable': 'V3000.0', 'bindings': {'InWord': 'VW3010', 'OutWord': 'VW3012', 'X': 'VW3014'}}]},

            'call_out_const': {'instructions': [{'instruction': 'CALL', 'pou': 'SBR_0', 'enable': 'V3000.0', 'bindings': {'InWord': 'VW3010', 'OutWord': 5}}]},

            'call_word_const': {'instructions': [{'instruction': 'CALL', 'pou': 'SBR_0', 'enable': 'V3000.0', 'bindings': {'InWord': 5, 'OutWord': 'VW3012'}}]},

            'call_width': {'instructions': [{'instruction': 'CALL', 'pou': 'SBR_0', 'enable': 'V3000.0', 'bindings': {'InWord': 'VD3010', 'OutWord': 'VW3012'}}]},

            'call_flow_or_edge_branch': {'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_CTRL', 'enable': 'V3000.0', 'bindings': dict(MBUS_OK, Mode={'or': ['V3000.2', ['P', 'V3000.3']]})}]},

            'call_local_type': {'main_temps': [{'name': 'X', 'type': 'INT'}], 'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_CTRL', 'enable': 'V3000.0', 'bindings': dict(MBUS_OK, Mode='V3000.2', Baud='#X')}]},

            'call_const_byte_range': {'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_CTRL', 'enable': 'V3000.0', 'bindings': dict(MBUS_OK, Mode='V3000.2', Port=256)}]},

            'call_const_dword_negative': {'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_CTRL', 'enable': 'V3000.0', 'bindings': dict(MBUS_OK, Mode='V3000.2', Baud=-1)}]},

            'call_local_missing': {'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_CTRL', 'enable': 'V3000.0', 'bindings': dict(MBUS_OK, Mode='V3000.2', Baud='#NOPE')}]},

            'call_flow_address': {'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_CTRL', 'enable': 'V3000.0', 'bindings': dict(MBUS_OK, Mode=1)}]},

            'call_flow_edge_first': {'instructions': [{'instruction': 'CALL', 'pou': 'MBUS_CTRL', 'enable': 'V3000.0', 'bindings': dict(MBUS_OK, Mode=['P', 'V3000.2'])}]},

            'call_unknown_pou': {'instructions': [{'instruction': 'CALL', 'pou': 'NOPE', 'enable': 'V3000.0', 'bindings': {}}]},

            'main_temp_type': {'main_temps': [{'name': 'X', 'type': 'TIME'}]},

            'main_temp_full': {'main_temps': [{'name': f'X{i}', 'type': 'REAL'} for i in range(17)]},

            'main_temp_name': {'main_temps': [{'name': '1X', 'type': 'DWORD'}]},

            'main_temp_twice': {'main_temps': [{'name': 'X', 'type': 'DWORD'}, {'name': 'x', 'type': 'DWORD'}]},

            'call_no_enable': {'instructions': [{'instruction': 'CALL', 'pou': 'SBR_0', 'bindings': {}}]},

            'param_main': {'sbr_params': [{'pou': 'MAIN', 'name': 'X', 'dir': 'IN', 'type': 'BOOL'}]},

            'param_after_other_dir': {'sbr_params': [{'pou': 'SBR_0', 'name': 'X', 'dir': 'OUT', 'type': 'BOOL', 'after': 'EN'}]},

            'param_bad_name': {'sbr_params': [{'pou': 'SBR_0', 'name': '1X', 'dir': 'IN', 'type': 'BOOL'}]},
            'new_pou_duplicate': {'new_pous': ['SBR_0']},
            'new_pou_twice': {'new_pous': ['NEW1', 'NEW1']},
            'new_pou_bad_name': {'new_pous': ['1X']},
            'new_pou_with_library': {'new_pous': ['MBUS_NEW']},
            'sbr_networks_missing_pou': {'sbr_networks': [{'pou': 'NOPE', 'instructions': [{'instruction': 'COIL', 'enable': 'I0.0', 'OUT': 'Q0.0'}]}]},
            'sbr_networks_main': {'sbr_networks': [{'pou': 'MAIN', 'instructions': [{'instruction': 'COIL', 'enable': 'I0.0', 'OUT': 'Q0.0'}]}]},
            'sbr_networks_empty': {'sbr_networks': [{'pou': 'SBR_0', 'instructions': []}]},
            'sbr_networks_library': {'sbr_networks': [{'pou': 'MBUS_CTRL', 'instructions': [{'instruction': 'COIL', 'enable': 'I0.0', 'OUT': 'Q0.0'}]}]},

        }

        for name, c in bad.items():

            j = json.dumps(c, ensure_ascii=False); src = made['add_modbus_library'] if 'MBUS' in j or name == 'lib_twice' else made['module_base'] if 'SBR_0' in j else BASE;     c = dict(c, source=str(src), output=str(td / (name + '.smart'))); p = td / (name + '.json'); p.write_text(json.dumps(c, ensure_ascii=False), encoding='utf8')

            proc = subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'src/smart_named.py'), str(p)], capture_output=True, text=True, encoding='utf8')

            assert proc.returncode == 2 and not pathlib.Path(c['output']).exists(), (name, proc.stdout, proc.stderr)

            assert 'Traceback' not in proc.stderr, (name, proc.stderr)

        checks.append(f'negative CLI: {len(bad)} invalid configs rejected with exit 2, no output, no traceback')


    result = dict(passed=True, checks=checks, official_compile_verified=False, plc_runtime_verified=False,

                  note='模拟器为离线逐扫描解释，不等同于PLC运行；官方编译记录见 CHANGELOG 与 examples/output/*.verification.json')

    (ROOT / 'tests/reports').mkdir(exist_ok=True); (ROOT / 'tests/reports/test_public.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')

    print(json.dumps(result, ensure_ascii=False, indent=2))



if __name__ == '__main__': main()

