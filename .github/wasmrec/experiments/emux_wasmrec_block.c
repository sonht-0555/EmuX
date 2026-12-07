/*
 * EmuX: MIPS R3000A -> WebAssembly block recompiler for pcsx_rearmed (wasm builds only).
 * Included at the end of psxinterpreter.c so it can reuse the interpreter for everything it does not compile.
 *
 * A block is a run of straight-line instructions (ALU, immediates, loads, stores) inside one 4 KB page. It is turned
 * into a tiny wasm module, compiled by the browser, and put in the core's function table; later visits call it
 * directly. Branches, jumps, mult/div, coprocessors, syscalls and anything else are executed by the interpreter one
 * instruction at a time, so branch delay slots, events, exceptions and idle-loop skipping keep their exact behaviour.
 * Cycle counting, load delay slots and memory access order match the interpreter.
 */
#include <emscripten.h>
#include <stdlib.h>
#include <stddef.h>
#include <string.h>
#include "psxcounters.h"
#include "psxevents.h"
#include "psxbios.h"

#define REC_MAX_INSNS 64
#define REC_BAIL 1u                      /* table marker: interpret this pc */
#define REC_COUNT 0x80000000u            /* table marker: not compiled yet, low bits count visits */
#define REC_HOT 4                        /* compile a block on its 4th visit; one-off code stays interpreted */
#define REC_BUDGET_MS 2.0                /* compile time allowed per frame; the rest waits for the next frame */

static u32 *recRam;                      /* block per RAM word (2 MB / 4), 0 = not compiled */
static u32 *recBios;                     /* block per BIOS word (512 KB / 4) */
static u32 *recShadow;                   /* RAM words as they were when compiled, to keep blocks across state loads */
static u8 recPageCode[0x200000 >> 12];   /* RAM 4 KB pages that hold blocks or markers */
static u8 recCodeBits[0x200000 >> 5];    /* one bit per RAM word that is part of a compiled block */
static u8 recMod[96 * 1024], recCode[80 * 1024];
static u32 recModLen, recCodeLen;
#ifdef EMUX_REC_STATS
static u32 recStats[8];                  /* blocks compiled, insns compiled, block runs, bails, invalidations, bytes */
static u32 recDbg[96];
EMSCRIPTEN_KEEPALIVE u32 *emux_rec_stats(void) { return recStats; }
EMSCRIPTEN_KEEPALIVE u32 *emux_rec_dbg(void) { return recDbg; }
#define REC_STAT(i, n) (recStats[i] += (n))
#else
#define REC_STAT(i, n)
#endif

EM_JS(u32, recInstantiate, (const u8 *p, u32 n), {
	var mod = new WebAssembly.Module(HEAPU8.subarray(p, p + n));
	var inst = new WebAssembly.Instance(mod, {e: {m: wasmMemory, t: wasmTable}});
	var free = Module.recFreeSlots || (Module.recFreeSlots = []);
	var idx = free.length ? free.pop() : wasmTable.grow(1);
	wasmTable.set(idx, inst.exports.f);
	return idx;
});
EM_JS(void, recRelease, (u32 idx), {
	wasmTable.set(idx, null);
	(Module.recFreeSlots || (Module.recFreeSlots = [])).push(idx);
});

/* ---------- block table ---------- */

static u32 *recSlot(u32 pc)
{
	u32 seg = pc >> 29, a = pc & 0x1fffffff;
	if (seg != 0 && seg != 4 && seg != 5) return NULL;
	if (a < 0x800000) return &recRam[(a & 0x1fffff) >> 2];
	if (a >= 0x1fc00000 && a < 0x1fc80000) return &recBios[(a - 0x1fc00000) >> 2];
	return NULL;
}

static int recIsBlock(u32 e) { return e > REC_BAIL && !(e & REC_COUNT); }
static void recFreeEntry(u32 *e)
{
	if (recIsBlock(*e)) recRelease(*e);
	*e = 0;
}

static void recInvalidatePage(u32 page)
{
	u32 i, *t = &recRam[page << 10];
	for (i = 0; i < 1024; i++)
		if (t[i]) recFreeEntry(&t[i]);
	memset(&recCodeBits[page << 7], 0, 128);
	recPageCode[page] = 0;
	REC_STAT(4, 1);
}

static void recInvalidateAll(void)
{
	u32 i;
	if (!recRam) return;
	for (i = 0; i < (0x200000 >> 12); i++)
		if (recPageCode[i]) recInvalidatePage(i);
	for (i = 0; i < (0x80000 >> 2); i++)
		if (recBios[i]) recFreeEntry(&recBios[i]);
}

/* after a state load: keep every RAM page whose compiled instructions are still the same (same game, same
 * overlay), drop the others; BIOS blocks are dropped (rarely hot in game) */
static void recVerifyAll(void)
{
	u32 page, w, i;
	if (!recRam) return;
	for (page = 0; page < (0x200000 >> 12); page++) {
		const u32 *ram = (const u32 *)psxRegs.ptrs.psxM + (page << 10);
		if (!recPageCode[page]) continue;
		for (i = 0; i < 1024; i++) {
			w = (page << 10) + i;
			if ((recCodeBits[w >> 3] >> (w & 7) & 1) && ram[i] != recShadow[w]) { recInvalidatePage(page); break; }
		}
	}
	for (i = 0; i < (0x80000 >> 2); i++)
		if (recBios[i]) recFreeEntry(&recBios[i]);
}

static void recClearRange(u32 addr, u32 words)
{
	u32 a = addr & 0x1fffffff, seg = addr >> 29, first, last;
	if ((seg != 0 && seg != 4 && seg != 5) || a >= 0x800000 || !words) return;
	a &= 0x1fffff;
	first = a >> 12;
	last = ((a + words * 4 - 1) & 0x1fffff) >> 12;
	for (;;) {
		if (recPageCode[first]) {
			/* a write only matters when it hits a compiled instruction (interpreted markers stay correct) */
			int hit = 0;
			u32 w, w0 = (first == (a >> 12)) ? (a >> 2) : first << 10, w1 = first == last ? ((a + words * 4 - 1) & 0x1fffff) >> 2 : (first << 10) + 1023;
			for (w = w0; !hit && w <= w1; ) {
				if (!(w & 7) && w + 7 <= w1) { hit = recCodeBits[w >> 3] != 0; w += 8; continue; }
				hit = recCodeBits[w >> 3] >> (w & 7) & 1;
				w++;
			}
			if (hit) {
#ifdef EMUX_REC_STATS
				u32 j = recStats[6]++ & 31; recDbg[j * 3] = addr; recDbg[j * 3 + 1] = words; recDbg[j * 3 + 2] = psxRegs.pc;
#endif
				recInvalidatePage(first);
			}
		}
		if (first == last) break;
		first = (first + 1) & ((0x200000 >> 12) - 1);
	}
}

/* RAM writes (from compiled code and the interpreter alike) reach recClear through psxMemWrite* */
static void recW8(u32 a, u32 v)  { psxMemWrite8(&psxRegs, a, v); }
static void recW16(u32 a, u32 v) { psxMemWrite16(&psxRegs, a, v); }
static void recW32(u32 a, u32 v) { psxMemWrite32(&psxRegs, a, v); }

/* ---------- wasm encoding ---------- */

static void cb(u8 x) { recCode[recCodeLen++] = x; }
static void cu(u32 v) { do { u8 c = v & 0x7f; v >>= 7; if (v) c |= 0x80; cb(c); } while (v); }
static void cs(s32 v)
{
	for (;;) {
		u8 c = v & 0x7f;
		v >>= 7;
		if ((v == 0 && !(c & 0x40)) || (v == -1 && (c & 0x40))) { cb(c); return; }
		cb(c | 0x80);
	}
}
static void mb(u8 x) { recMod[recModLen++] = x; }
static void mu(u32 v) { do { u8 c = v & 0x7f; v >>= 7; if (v) c |= 0x80; mb(c); } while (v); }
static void mbytes(const u8 *p, u32 n) { while (n--) mb(*p++); }

enum { L_A, L_P, L_DONE, L_T, L_LD0, L_LD1, L_COND, L_TAR, L_COUNT };
enum { T_VOID, T_READ, T_WRITE, T_BRANCH };  /* () -> (), (i32 i32) -> i32, (i32 i32) -> (), (i32 x4) -> () */

#define W_CONST(v)   (cb(0x41), cs((s32)(v)))
#define W_GET(l)     (cb(0x20), cu(l))
#define W_SET(l)     (cb(0x21), cu(l))
#define W_TEE(l)     (cb(0x22), cu(l))
#define W_LOAD32(o)  (cb(0x28), cu(2), cu(o))
#define W_LOAD8U(o)  (cb(0x2d), cu(0), cu(o))
#define W_STORE32(o) (cb(0x36), cu(2), cu(o))
#define W_OP(x)      cb(x)

static u32 A(const void *p) { return (u32)(uintptr_t)p; }
#define GPR_ADDR(x)  A(&psxRegs.GPR.r[x])

static void wGpr(u32 r)                  /* push GPR value */
{
	if (!r) { W_CONST(0); return; }
	W_CONST(0); W_LOAD32(GPR_ADDR(r));
}

/* add the interpreter's per-instruction cycles up to instruction count k (runtime 'done' tracks what is added) */
static void wFlushCycles(u32 k)
{
	W_CONST(0);
	W_CONST(0); W_LOAD32(A(&psxRegs.subCycle));
	W_CONST(k); W_GET(L_DONE); W_OP(0x6b);
	W_CONST(0); W_LOAD32(A(&psxRegs.subCycleStep)); W_OP(0x6c);
	W_OP(0x6a); W_TEE(L_T); W_CONST(0xffff); W_OP(0x71);
	W_STORE32(A(&psxRegs.subCycle));
	W_CONST(0);
	W_CONST(0); W_LOAD32(A(&psxRegs.cycle));
	W_GET(L_T); W_CONST(16); W_OP(0x76); W_OP(0x6a);
	W_STORE32(A(&psxRegs.cycle));
	W_CONST(k); W_SET(L_DONE);
}

/* before calling into C: the interpreter's view of time and pc at instruction k (address pc) */
static void wSync(u32 k, u32 pc)
{
	wFlushCycles(k + 1);
	W_CONST(0); W_CONST(pc + 4); W_STORE32(A(&psxRegs.pc));
}

static int recSupported(u32 c)
{
	u32 op = c >> 26, fn = c & 63;
	if (op == 0)
		return fn == 0 || fn == 2 || fn == 3 || fn == 4 || fn == 6 || fn == 7 || fn == 0x21 || fn == 0x23 ||
			(fn >= 0x24 && fn <= 0x27) || fn == 0x2a || fn == 0x2b;
	return (op >= 0x09 && op <= 0x0f) || op == 0x20 || op == 0x21 || op == 0x23 || op == 0x24 || op == 0x25 ||
		op == 0x28 || op == 0x29 || op == 0x2b;
}
static int recIsLoad(u32 c) { u32 op = c >> 26; return op >= 0x20 && op <= 0x25; }
static u32 recDest(u32 c)               /* register written, 0 if none */
{
	u32 op = c >> 26;
	if (op == 0) return (c >> 11) & 31;
	if (op >= 0x28) return 0;
	return (c >> 16) & 31;
}

static void recEmitStoreCall(u32 k, u32 pc, u32 op, u32 rt)
{
	wSync(k, pc);
	W_GET(L_A); wGpr(rt);
	W_CONST(A(op == 0x28 ? (void *)recW8 : op == 0x29 ? (void *)recW16 : (void *)recW32));
	cb(0x11); cu(T_WRITE); cu(0);
}

/* compile one instruction; a load leaves its value in local 'ld' for the delay slot logic */
static void recEmit(u32 k, u32 pc, u32 c, u32 ld)
{
	u32 op = c >> 26, rs = (c >> 21) & 31, rt = (c >> 16) & 31, rd = (c >> 11) & 31, sa = (c >> 6) & 31, fn = c & 63;
	s32 simm = (s16)c;
	u32 uimm = c & 0xffff;

	if (op == 0) {
		if (!rd) return;
		W_CONST(0);
		switch (fn) {
		case 0x00: wGpr(rt); W_CONST(sa); W_OP(0x74); break;            /* SLL */
		case 0x02: wGpr(rt); W_CONST(sa); W_OP(0x76); break;            /* SRL */
		case 0x03: wGpr(rt); W_CONST(sa); W_OP(0x75); break;            /* SRA */
		case 0x04: wGpr(rt); wGpr(rs); W_OP(0x74); break;               /* SLLV (wasm masks by 31) */
		case 0x06: wGpr(rt); wGpr(rs); W_OP(0x76); break;               /* SRLV */
		case 0x07: wGpr(rt); wGpr(rs); W_OP(0x75); break;               /* SRAV */
		case 0x21: wGpr(rs); wGpr(rt); W_OP(0x6a); break;               /* ADDU */
		case 0x23: wGpr(rs); wGpr(rt); W_OP(0x6b); break;               /* SUBU */
		case 0x24: wGpr(rs); wGpr(rt); W_OP(0x71); break;               /* AND */
		case 0x25: wGpr(rs); wGpr(rt); W_OP(0x72); break;               /* OR */
		case 0x26: wGpr(rs); wGpr(rt); W_OP(0x73); break;               /* XOR */
		case 0x27: wGpr(rs); wGpr(rt); W_OP(0x72); W_CONST(-1); W_OP(0x73); break;   /* NOR */
		case 0x2a: wGpr(rs); wGpr(rt); W_OP(0x48); break;               /* SLT */
		case 0x2b: wGpr(rs); wGpr(rt); W_OP(0x49); break;               /* SLTU */
		}
		W_STORE32(GPR_ADDR(rd));
		return;
	}
	if (op >= 0x09 && op <= 0x0f) {
		if (!rt) return;
		W_CONST(0);
		switch (op) {
		case 0x09: wGpr(rs); W_CONST(simm); W_OP(0x6a); break;          /* ADDIU */
		case 0x0a: wGpr(rs); W_CONST(simm); W_OP(0x48); break;          /* SLTI */
		case 0x0b: wGpr(rs); W_CONST(simm); W_OP(0x49); break;          /* SLTIU */
		case 0x0c: wGpr(rs); W_CONST(uimm); W_OP(0x71); break;          /* ANDI */
		case 0x0d: wGpr(rs); W_CONST(uimm); W_OP(0x72); break;          /* ORI */
		case 0x0e: wGpr(rs); W_CONST(uimm); W_OP(0x73); break;          /* XORI */
		case 0x0f: W_CONST(uimm << 16); break;                          /* LUI */
		}
		W_STORE32(GPR_ADDR(rt));
		return;
	}
	/* address = rs + imm, masked like the interpreter (LH/LHU & ~1, LW & ~3) */
	wGpr(rs); W_CONST(simm); W_OP(0x6a);
	if (op == 0x21 || op == 0x25) { W_CONST(~1); W_OP(0x71); }
	if (op == 0x23) { W_CONST(~3); W_OP(0x71); }
	W_SET(L_A);
	if (op >= 0x28) {                                                   /* SB SH SW */
		W_GET(L_A); W_CONST(19); W_OP(0x76); W_CONST(2); W_OP(0x74);
		W_LOAD32(A(psxRegs.ptrs.memWLUT)); W_TEE(L_P); W_CONST(-1); W_OP(0x47);
		cb(0x04); cb(0x40);                                             /* if writable memory */
		W_GET(L_A); W_CONST(0x1fffff); W_OP(0x71); W_CONST(5); W_OP(0x76);
		W_LOAD8U(A(recCodeBits));
		W_GET(L_A); W_CONST(2); W_OP(0x76); W_CONST(7); W_OP(0x71); W_OP(0x76); W_CONST(1); W_OP(0x71);
		cb(0x04); cb(0x40);                                             /* if it holds compiled code */
		recEmitStoreCall(k, pc, op, rt);
		cb(0x05);
		W_GET(L_P); W_GET(L_A); W_OP(0x6a); wGpr(rt);
		if (op == 0x28) { cb(0x3a); cu(0); cu(0); }                     /* i32.store8 */
		else if (op == 0x29) { cb(0x3b); cu(1); cu(0); }                /* i32.store16 */
		else W_STORE32(0);
		cb(0x0b);
		cb(0x05);                                                       /* else: hardware, isolated cache... */
		recEmitStoreCall(k, pc, op, rt);
		cb(0x0b);
		return;
	}
	/* loads: inline memRLUT lookup, C helper for hardware registers and unmapped space */
	W_GET(L_A); W_CONST(19); W_OP(0x76); W_CONST(2); W_OP(0x74);
	W_LOAD32(A(psxRegs.ptrs.memRLUT)); W_TEE(L_P); W_CONST(-1); W_OP(0x47);
	cb(0x04); cb(0x7f);                                                 /* if (result i32) */
	W_GET(L_P); W_GET(L_A); W_OP(0x6a);
	switch (op) {
	case 0x20: cb(0x2c); cu(0); cu(0); break;                           /* i32.load8_s */
	case 0x24: cb(0x2d); cu(0); cu(0); break;                           /* i32.load8_u */
	case 0x21: cb(0x2e); cu(1); cu(0); break;                           /* i32.load16_s */
	case 0x25: cb(0x2f); cu(1); cu(0); break;                           /* i32.load16_u */
	default:   W_LOAD32(0); break;
	}
	cb(0x05);                                                           /* else */
	wSync(k, pc);
	W_CONST(A(&psxRegs)); W_GET(L_A);
	W_CONST(A(op == 0x20 || op == 0x24 ? (void *)psxMemRead8 : op == 0x23 ? (void *)psxMemRead32 : (void *)psxMemRead16));
	cb(0x11); cu(T_READ); cu(0);
	switch (op) {
	case 0x20: W_CONST(24); W_OP(0x74); W_CONST(24); W_OP(0x75); break;
	case 0x24: W_CONST(0xff); W_OP(0x71); break;
	case 0x21: W_CONST(16); W_OP(0x74); W_CONST(16); W_OP(0x75); break;
	case 0x25: W_CONST(0xffff); W_OP(0x71); break;
	}
	cb(0x0b);                                                           /* end if */
	W_SET(ld);
}

static void recCommit(u32 r, u32 ld)
{
	W_CONST(0); W_GET(ld); W_STORE32(GPR_ADDR(r));
}

/* hand a load still in flight to the interpreter's delay-load slots: 'next' = it lands after the next instruction
 * the interpreter runs (block exit), otherwise after the instruction about to run (an interpreted op) */
static void recPendToInterp(u32 r, u32 ld, int next)
{
	W_CONST(0); W_LOAD8U(A(&psxRegs.dloadSel)); if (next) { W_CONST(1); W_OP(0x73); } W_SET(L_T);
	W_GET(L_T); W_CONST(r); cb(0x3a); cu(0); cu(A(&psxRegs.dloadReg[0]));                /* i32.store8 */
	W_GET(L_T); W_CONST(2); W_OP(0x74); W_GET(ld); W_STORE32(A(&psxRegs.dloadVal[0]));
}

/* everything the recompiler does not translate: run the interpreter's handler for this one instruction */
static void recInterpOp(u32 code, u32 unused)
{
	(void)unused;
	psxRegs.code = code;
	psxBSC[code >> 26](&psxRegs, code);
}

/* next_interupt as a lower bound of every pending event (set_event only ever lowers it) */
static void recEventBound(psxRegisters *regs)
{
	u32 i, irqs = regs->interrupt;
	s32 min = PSXCLK;
	for (i = 0; irqs; i++, irqs >>= 1)
		if (irqs & 1) {
			s32 d = regs->event_cycles[i] - regs->cycle;
			if (d < min) min = d;
		}
	regs->next_interupt = regs->cycle + min;
}

/* psxBranchTest(), but the event scan only runs when the earliest event may be due */
static void recBranchTest(psxRegisters *regs)
{
	psxCP0Regs *cp0 = &regs->CP0;
	if ((regs->cycle - regs->psxNextsCounter) >= regs->psxNextCounter)
		psxRcntUpdate();
	if ((s32)(regs->cycle - regs->next_interupt) >= 0) {
		irq_test(cp0);
		recEventBound(regs);
	} else {
		cp0->n.Cause &= ~0x400;
		if (psxHu32_(regs, 0x1070) & psxHu32_(regs, 0x1074))
			cp0->n.Cause |= 0x400;
		if (((cp0->n.Cause | 1) & cp0->n.SR & 0x401) == 0x401)
			psxException(0, 0, cp0);
	}
	if (unlikely(regs->pc == regs->biosBranchCheck))
		psxBiosCheckBranch();
}

/* end of a compiled branch: the same steps doBranch() takes after the delay slot */
static void recBranchEnd(u32 tar, u32 taken, u32 ds, u32 jr)
{
	psxRegisters *regs = &psxRegs;
	regs->pc = taken ? tar : ds + 4;
	if (taken && tar < ds && ds - tar < IDLE_MAX_INSNS * 4)
		idleSkip(regs, tar, ds);
	recBranchTest(regs);
	if (jr && unlikely(regs->biosFuncsHooked && (regs->pc & 0x1fffff) <= 0xc0))
		psxBiosJumpTest(regs);
}

enum { K_NATIVE, K_INTERP, K_BRANCH };
static int recKind(u32 c)
{
	if (isBranch(c)) return K_BRANCH;
	return recSupported(c) ? K_NATIVE : K_INTERP;
}

/* branch at index k (address bpc): condition into L_COND, target into L_TAR, link register written */
static u32 recEmitBranch(u32 bpc, u32 c, u32 *isJr)
{
	u32 op = c >> 26, rs = (c >> 21) & 31, rt = (c >> 16) & 31, rd = (c >> 11) & 31, fn = c & 63;
	u32 tar = (s16)c * 4 + bpc + 4, link = 0;
	*isJr = 0;
	if (op == 0) {                                                      /* JR / JALR */
		wGpr(rs); W_CONST(~3); W_OP(0x71); W_SET(L_TAR);
		W_CONST(1); W_SET(L_COND);
		if (fn == 9 && rd) link = rd;
		*isJr = fn == 8;
	} else if (op == 2 || op == 3) {                                    /* J / JAL */
		W_CONST(((c & 0x3ffffff) << 2) | ((bpc + 4) & 0xf0000000)); W_SET(L_TAR);
		W_CONST(1); W_SET(L_COND);
		if (op == 3) link = 31;
	} else {
		W_CONST(tar); W_SET(L_TAR);
		if (op == 4 || op == 5) { wGpr(rs); wGpr(rt); W_OP(op == 4 ? 0x46 : 0x47); }
		else if (op == 6) { wGpr(rs); W_CONST(1); W_OP(0x48); }                    /* BLEZ: rs < 1 */
		else if (op == 7) { wGpr(rs); W_CONST(0); W_OP(0x4a); }                    /* BGTZ: rs > 0 */
		else {                                                                     /* REGIMM */
			wGpr(rs); W_CONST(0);
			W_OP((rt & 1) ? 0x4e : 0x48);                                  /* BGEZ: >= 0, BLTZ: < 0 */
			if (rt == 0x10 || rt == 0x11) link = 31;
		}
		W_SET(L_COND);
	}
	if (link) { W_CONST(0); W_CONST(bpc + 8); W_STORE32(GPR_ADDR(link)); }
	return link;
}

/* compile the block at pc; returns its table index or REC_BAIL */
static u32 recCompile(u32 pc)
{
	static const u8 head[] = {
		0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00,
		0x01, 0x16, 0x04, 0x60, 0x00, 0x00, 0x60, 0x02, 0x7f, 0x7f, 0x01, 0x7f, 0x60, 0x02, 0x7f, 0x7f, 0x00,  /* types */
		0x60, 0x04, 0x7f, 0x7f, 0x7f, 0x7f, 0x00,
		0x02, 0x10, 0x02, 0x01, 0x65, 0x01, 0x6d, 0x02, 0x00, 0x00, 0x01, 0x65, 0x01, 0x74, 0x01, 0x70, 0x00, 0x00, /* imports e.m, e.t */
		0x03, 0x02, 0x01, 0x00,                                                                               /* one function, type 0 */
		0x07, 0x05, 0x01, 0x01, 0x66, 0x00, 0x00,                                                             /* export "f" */
	};
	u32 codes[REC_MAX_INSNS + 1], kinds[REC_MAX_INSNS + 1], n = 0, k, pendReg = 0, pendLd = 0, ldTurn = 0, idx;
	int branch = 0;

	while (n < REC_MAX_INSNS) {
		u32 a = pc + n * 4, c, kind;
		if (n && (a & 0xfff) == 0) break;                               /* stay inside one page */
		c = intFakeFetch(a);
		kind = recKind(c);
		if (kind == K_BRANCH) {
			u32 ds = intFakeFetch(a + 4);
			/* the delay slot must be translatable here; otherwise the interpreter takes the branch */
			if (((a + 4) & 0xfff) == 0 || recKind(ds) != K_NATIVE) break;
			codes[n] = c; kinds[n++] = K_BRANCH;
			codes[n] = ds; kinds[n++] = K_NATIVE;
			branch = 1;
			break;
		}
		codes[n] = c; kinds[n++] = kind;
	}
	if (!n) return REC_BAIL;

	recCodeLen = 0;
	cu(1); cu(L_COUNT); cb(0x7f);                                       /* locals */
	for (k = 0; k < n; k++) {
		u32 c = codes[k], kpc = pc + k * 4, dst = recDest(c), ld = ldTurn ? L_LD1 : L_LD0, isJr = 0;
		if (kinds[k] == K_INTERP) {
			if (pendReg) { recPendToInterp(pendReg, pendLd, 0); pendReg = 0; }
			wSync(k, kpc);
			W_CONST(c); W_CONST(0); W_CONST(A((void *)recInterpOp)); cb(0x11); cu(T_WRITE); cu(0);
			/* exception, HLE call, or a coprocessor load now in flight: leave and let the dispatcher continue */
			W_CONST(0); W_LOAD32(A(&psxRegs.pc)); W_CONST(kpc + 4); W_OP(0x47);
			W_CONST(0); cb(0x2f); cu(1); cu(A(&psxRegs.dloadReg[0])); W_OP(0x72);
			cb(0x04); cb(0x40); cb(0x0f); cb(0x0b);                     /* if: return */
			continue;
		}
		if (kinds[k] == K_BRANCH) {
			dst = recEmitBranch(kpc, c, &isJr);
			if (pendReg && pendReg != dst) recCommit(pendReg, pendLd);
			pendReg = 0;
			/* delay slot */
			k++;
			c = codes[k]; kpc += 4; ld = ldTurn ? L_LD1 : L_LD0;
			recEmit(k, kpc, c, ld);
			if (recIsLoad(c) && (c >> 16 & 31)) recPendToInterp(c >> 16 & 31, ld, 1);
			wFlushCycles(n);
			W_GET(L_TAR); W_GET(L_COND); W_CONST(kpc); W_CONST(isJr); W_CONST(A((void *)recBranchEnd));
			cb(0x11); cu(T_BRANCH); cu(0);
			break;
		}
		recEmit(k, kpc, c, ld);
		/* the previous load lands now, unless this instruction wrote (or reloaded) the same register */
		if (pendReg && pendReg != dst) recCommit(pendReg, pendLd);
		pendReg = 0;
		if (recIsLoad(c) && (c >> 16 & 31)) { pendReg = c >> 16 & 31; pendLd = ld; ldTurn ^= 1; }
	}
	if (!branch) {
		if (pendReg) recPendToInterp(pendReg, pendLd, 1);
		wFlushCycles(n);
		W_CONST(0); W_CONST(pc + n * 4); W_STORE32(A(&psxRegs.pc));
	}
	cb(0x0b);

	recModLen = 0;
	mbytes(head, sizeof(head));
	mb(0x0a); mu(recCodeLen + 1 + (recCodeLen >= 128) + (recCodeLen >= 16384) + 1);   /* code section */
	mu(1); mu(recCodeLen); mbytes(recCode, recCodeLen);
	idx = recInstantiate(recMod, recModLen);
	if ((pc & 0x1fffffff) < 0x800000)
		for (k = 0; k < n; k++) {
			u32 w = ((pc + k * 4) & 0x1fffff) >> 2;
			recCodeBits[w >> 3] |= 1 << (w & 7);
			recShadow[w] = codes[k];
		}
	REC_STAT(0, 1); REC_STAT(1, n); REC_STAT(5, recModLen);
	return idx;
}

/* ---------- CPU interface ---------- */

static void recStepInterp(psxRegisters *regs)
{
	execI_(regs->ptrs.intFetch, regs->ptrs.memRLUT, regs);
}

/* run the interpreter up to and including the next branch (a block's worth) */
static void recInterpBlock(psxRegisters *regs)
{
	regs->branchSeen = 0;
	while (!regs->branchSeen && !regs->stop)
		recStepInterp(regs);
}

static void recExecute(psxRegisters *regs)
{
	double budgetEnd = emscripten_get_now() + REC_BUDGET_MS;
	int budgetLeft = 1;
	while (!regs->stop) {
		u32 *slot, e;
		if (regs->dloadReg[0] | regs->dloadReg[1]) { recStepInterp(regs); continue; }   /* a load is in flight */
		slot = recSlot(regs->pc);
		if (!slot) { recStepInterp(regs); continue; }
		e = *slot;
		if (!e || (e & REC_COUNT)) {
			/* cold code and code met while this frame's compile budget is spent run in the interpreter */
			u32 visits = e & 0xff;
			if (visits + 1 < REC_HOT || !budgetLeft) {
				if (visits + 1 < REC_HOT) *slot = REC_COUNT | (visits + 1);
				recInterpBlock(regs);
				continue;
			}
			e = *slot = recCompile(regs->pc);
			if ((regs->pc & 0x1fffffff) < 0x800000) recPageCode[(regs->pc & 0x1fffff) >> 12] = 1;
			if (emscripten_get_now() > budgetEnd) budgetLeft = 0;
		}
		if (e == REC_BAIL) { REC_STAT(3, 1); recStepInterp(regs); continue; }
		REC_STAT(2, 1);
		((void (*)(void))(uintptr_t)e)();
	}
}

static int recInit(void)
{
	if (!recRam) {
		recRam = calloc(0x200000 >> 2, sizeof(u32));
		recBios = calloc(0x80000 >> 2, sizeof(u32));
		recShadow = calloc(0x200000 >> 2, sizeof(u32));
	}
	return psxInt.Init();
}
static void recReset(void) { recInvalidateAll(); psxInt.Reset(); }
static void recExecuteBlock(psxRegisters *regs, enum blockExecCaller caller) { psxInt.ExecuteBlock(regs, caller); }
static void recClear(u32 addr, u32 size) { recClearRange(addr, size); psxInt.Clear(addr, size); }
static void recNotify(enum R3000Anote note, void *data)
{
	/* a non-NULL data with AFTER_LOAD is the HLE BIOS calling back into the game, not new RAM contents */
	if ((note == R3000ACPU_NOTIFY_AFTER_LOAD && !data) || note == R3000ACPU_NOTIFY_AFTER_LOAD_STATE) recVerifyAll();
	psxInt.Notify(note, data);
	if (note == R3000ACPU_NOTIFY_AFTER_LOAD || note == R3000ACPU_NOTIFY_AFTER_LOAD_STATE) recEventBound(&psxRegs);
}
static void recApplyConfig(void) { psxInt.ApplyConfig(); }
static void recShutdown(void) { recInvalidateAll(); psxInt.Shutdown(); }

R3000Acpu psxWasmRec = {
	recInit, recReset, recExecute, recExecuteBlock, recClear, recNotify, recApplyConfig, recShutdown
};

/* test hook: 0 = interpreter, 1 = recompiler */
EMSCRIPTEN_KEEPALIVE void emux_rec_mode(int on)
{
	R3000Acpu *want = on ? &psxWasmRec : &psxInt;
	if (psxCpu == want) return;
	psxCpu->Notify(R3000ACPU_NOTIFY_BEFORE_SAVE, NULL);
	recInvalidateAll();
	psxCpu = want;
	psxCpu->Notify(R3000ACPU_NOTIFY_AFTER_LOAD, NULL);
}
