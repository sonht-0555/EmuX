"""Sum a Chrome CPU profile's self time per function and per PS1 subsystem. Usage: prof_sum.py <profile.json> [top]"""
import json, re, sys
from collections import Counter
p = json.load(open(sys.argv[1])); top = int(sys.argv[2]) if len(sys.argv) > 2 else 40
nodes = {n['id']: n for n in p['nodes']}
dt = Counter()
for sid, d in zip(p['samples'], p['timeDeltas']):
    dt[sid] += d
self_t = Counter()
for nid, t in dt.items():
    self_t[nodes[nid]['callFrame']['functionName'] or '(anon:' + nodes[nid]['callFrame']['url'].split('/')[-1] + ')'] += t
skip = {'(idle)', '(program)', '(garbage collector)', '(root)'}
total = sum(t for f, t in self_t.items() if f not in skip)
CATS = [('cpu_interp', r'psxBSC|psxSPECIAL|psxREGIMM|psxCOP|execI|intExec|doBranch|psx(ADD|SUB|AND|OR|XOR|NOR|SLT|SLL|SRL|SRA|LUI|J|JAL|JR|JALR|BEQ|BNE|BLEZ|BGTZ|BLTZ|BGEZ|MULT|DIV|MF|MT|L[BHW]|S[BHW]|LWL|LWR|SWL|SWR)|psxNULL|intExecute|execute|psxBranchTest|dloadRt|dloadStep|addCycle|fetch|psxInt|^ps[xX][A-Z]'),
        ('cpu_mem', r'psxMem|psxHw|psxRead|psxWrite|memR|memW|mem_'),
        ('gte', r'gte|GTE|RTPS|RTPT|NCLIP|MVMVA|NC|AVSZ|INTPL|DPC|OP_|SQR|GPF|GPL|CDP|CC_'),
        ('gpu', r'gpu|GPU|render|setup_blocks|texture|shade|blend|psx_gpu|flush_render|do_cmd|sprite|poly|line|tile|vout|blit|cspace|bgr'),
        ('spu', r'SPU|spu|do_samples|decode|adsr|reverb|MixADSR|interpol|chan'),
        ('cdrom/events', r'cdr|psxRcnt|event|Rcnt|schedule|irq'),
        ('emux_js', r'^\(anon|^[a-z][A-Za-z]+$')]
cat = Counter(); per = []
for f, t in self_t.most_common():
    if f in skip: continue
    c = next((n for n, rx in CATS if re.search(rx, f)), 'other')
    cat[c] += t; per.append((f, t, c))
print(f'total busy {total/1000:.0f} ms')
for c, t in cat.most_common(): print(f'  {c:14s} {100*t/total:5.1f}%')
print('top functions:')
for f, t, c in per[:top]: print(f'  {100*t/total:5.1f}%  {c:12s} {f}')
