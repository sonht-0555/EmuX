/*
 * EmuX: MIPS R3000A -> WebAssembly recompiler for pcsx_rearmed (wasm builds only).
 * Included at the end of psxinterpreter.c so it can reuse the interpreter for everything it does not compile.
 *
 * Code is compiled one 4 KB page (a "region") at a time into a single wasm function: a loop around a br_table picks
 * the block to run, and blocks hand over to each other inside the page with plain wasm branches. Entry points are
 * found by following branch targets and return addresses; new ones found at run time recompile the page.
 * ALU ops, loads, stores and branches with their delay slot are translated; anything else calls the interpreter's
 * handler for that one instruction. Cycle counting, load delay slots, event checks and idle-loop skipping match
 * the interpreter exactly (bit-identical RAM in differential runs).
 */
#include <emscripten.h>
#include <stdlib.h>
#include <stddef.h>
#include <string.h>
#include "psxcounters.h"
#include "psxevents.h"
#include "psxbios.h"

#define REC_PAGES ((0x200000 >> 12) + (0x80000 >> 12))   /* RAM pages, then BIOS pages */
#define E_NONE 0                                         /* entry table: unknown pc */
#define E_BAIL 1                                         /* interpret this pc; else entry index + 2 */
#define E_HINT 0xffff                                    /* uncompiled region: a known entry point */
#define REC_HOT 4                                        /* compile an entry on its 4th visit; one-off code stays interpreted */
#define REC_BUDGET_MS 2.0                                /* compile time allowed per frame; the rest waits for the next frame */

typedef struct {
	u32 fn;                              /* function table index, 0 = none */
	u32 vbase;                           /* virtual address of the page the code was compiled for */
	u32 vbaseNext;                       /* same, for the version being compiled in the background */
	u16 *entry;                          /* per word of the page, for fn */
	u16 *entryNext;                      /* entry table of the version being compiled in the background */
	u32 gen;                             /* bumped when the region is dropped: late compile results are discarded */
	u8 valid;
	u8 pending;                          /* a background compile is running */
} recRegion;

static recRegion recRegions[3][REC_PAGES];   /* kuseg, kseg0, kseg1 views of the same memory */
static u8 recPageCode[0x200000 >> 12];   /* RAM pages with a compiled region */
static u32 recDirty;                     /* set when a region is dropped while compiled code may be running */
static u8 recCodeBits[0x200000 >> 5];    /* one bit per RAM word that is part of compiled code */
static u32 recShadow[0x200000 >> 2];     /* RAM words as they were when compiled, to keep code across state loads */
static u8 recVisits[REC_PAGES << 10];    /* visits of not-yet-compiled entry points */
static u8 recMod[600 * 1024], recCode[580 * 1024];
static u32 recModLen, recCodeLen;
#ifdef EMUX_REC_STATS
static u32 recStats[8];                  /* regions compiled, insns compiled, dispatcher calls, bails, invalidations, bytes */
static u32 recDbg[96];
EMSCRIPTEN_KEEPALIVE u32 *emux_rec_stats(void) { return recStats; }
EMSCRIPTEN_KEEPALIVE u32 *emux_rec_dbg(void) { return recDbg; }
#define REC_STAT(i, n) (recStats[i] += (n))
#else
#define REC_STAT(i, n)
#endif

/* memory, table and module are captured now: the result arrives later, when the page may already run another core */
EM_JS(void, recCompileAsync, (const u8 *p, u32 n, u32 region, u32 gen), {
	var bytes = HEAPU8.slice(p, p + n), mem = wasmMemory, tbl = wasmTable, mod0 = Module, ready = Module['_emux_rec_ready'];
	WebAssembly.compile(bytes).then(function (mod) {
		if (Module !== mod0) return;                                    /* another core was loaded meanwhile */
		var inst = new WebAssembly.Instance(mod, {e: {m: mem, t: tbl}});
		var free = mod0.recFreeSlots || (mod0.recFreeSlots = []);
		var idx = free.length ? free.pop() : tbl.grow(1);
		tbl.set(idx, inst.exports.f);
		ready(region, gen, idx);
	}, function () { if (Module === mod0) ready(region, gen, 0); });
});
EM_JS(void, recRelease, (u32 idx), {
	wasmTable.set(idx, null);
	(Module.recFreeSlots || (Module.recFreeSlots = [])).push(idx);
});

/* ---------- region table ---------- */

static recRegion *recRegionOf(u32 pc)
{
	u32 seg = pc >> 29, a = pc & 0x1fffffff;
	if (seg != 0 && seg != 4 && seg != 5) return NULL;
	seg = seg ? seg - 3 : 0;
	if (a < 0x800000) return &recRegions[seg][(a & 0x1fffff) >> 12];
	if (a >= 0x1fc00000 && a < 0x1fc80000) return &recRegions[seg][512 + ((a - 0x1fc00000) >> 12)];
	return NULL;
}
static u32 recPageOf(recRegion *r) { return (r - &recRegions[0][0]) % REC_PAGES; }

static void recFreeRegion(recRegion *r)
{
	if (r->fn) recRelease(r->fn);
	r->fn = 0;
	r->valid = 0;
	r->pending = 0;
	r->gen++;
	recDirty = 1;
	if (r->entry) memset(r->entry, 0, 1024 * sizeof(u16));
}

/* drop every view of a page (its code changed) */
static void recInvalidatePage(u32 page)
{
	u32 v;
	for (v = 0; v < 3; v++)
		if (recRegions[v][page].valid || recRegions[v][page].pending) recFreeRegion(&recRegions[v][page]);
	if (page < 512) { memset(&recCodeBits[page << 7], 0, 128); recPageCode[page] = 0; }
	memset(&recVisits[page << 10], 0, 1024);
	REC_STAT(4, 1);
}

static void recInvalidateAll(void)
{
	u32 i;
	for (i = 0; i < REC_PAGES; i++) recInvalidatePage(i);
}

/* after a state load: keep every RAM page whose compiled instructions are still the same, drop the rest;
 * BIOS pages are dropped (rarely hot in game) */
static void recVerifyAll(void)
{
	u32 page, i;
	for (page = 0; page < (0x200000 >> 12); page++) {
		const u32 *ram = (const u32 *)psxRegs.ptrs.psxM + (page << 10);
		if (!recPageCode[page]) continue;
		for (i = 0; i < 1024; i++) {
			u32 w = (page << 10) + i;
			if ((recCodeBits[w >> 3] >> (w & 7) & 1) && ram[i] != recShadow[w]) { recInvalidatePage(page); break; }
		}
	}
	for (page = 512; page < REC_PAGES; page++) recInvalidatePage(page);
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
			/* a write only matters when it hits a compiled instruction */
			int hit = 0;
			u32 w, w0 = (first == (a >> 12)) ? (a >> 2) : first << 10, w1 = first == last ? ((a + words * 4 - 1) & 0x1fffff) >> 2 : (first << 10) + 1023;
			for (w = w0; !hit && w <= w1; ) {
				if (!(w & 7) && w + 7 <= w1) { hit = recCodeBits[w >> 3] != 0; w += 8; continue; }
				hit = recCodeBits[w >> 3] >> (w & 7) & 1;
				w++;
			}
			if (hit) recInvalidatePage(first);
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

enum { L_E, L_A, L_P, L_DONE, L_T, L_LD0, L_LD1, L_COND, L_TAR, L_COUNT };   /* L_E is the parameter */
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

/* called from compiled branch ends only when something is due: events, counters, an interrupt, BIOS hooks */
static void recBranchSlow(u32 jr, u32 unused)
{
	psxRegisters *regs = &psxRegs;
	(void)unused;
	recBranchTest(regs);
	if (jr && unlikely(regs->biosFuncsHooked && (regs->pc & 0x1fffff) <= 0xc0))
		psxBiosJumpTest(regs);
}
static void recIdle(u32 tar, u32 ds) { idleSkip(&psxRegs, tar, ds); }

/* after a compiled branch's delay slot: doBranch()'s tail, with the common case (nothing due) inline */
static void wBranchEnd(u32 bpc, u32 c, u32 ds, u32 jr)
{
	u32 op = c >> 26, tar = (s16)c * 4 + bpc + 4, constTar = op != 0, cpu_h = A(psxRegs.ptrs.psxH);
	if (op == 2 || op == 3) tar = ((c & 0x3ffffff) << 2) | ((bpc + 4) & 0xf0000000);
	W_CONST(0); W_GET(L_TAR); W_CONST(ds + 4); W_GET(L_COND); cb(0x1b); W_STORE32(A(&psxRegs.pc));
	/* idle-loop skip candidates: short backward loops */
	if (!constTar) {
		W_GET(L_COND); W_GET(L_TAR); W_CONST(ds); W_OP(0x49); W_OP(0x71);
		W_CONST(ds); W_GET(L_TAR); W_OP(0x6b); W_CONST(IDLE_MAX_INSNS * 4); W_OP(0x49); W_OP(0x71);
		cb(0x04); cb(0x40); W_GET(L_TAR); W_CONST(ds); W_CONST(A((void *)recIdle)); cb(0x11); cu(T_WRITE); cu(0); cb(0x0b);
	} else if (tar < ds && ds - tar < IDLE_MAX_INSNS * 4) {
		W_GET(L_COND);
		cb(0x04); cb(0x40); W_CONST(tar); W_CONST(ds); W_CONST(A((void *)recIdle)); cb(0x11); cu(T_WRITE); cu(0); cb(0x0b);
	}
	/* Cause.IP2 from I_STAT & I_MASK, exactly as irq_test() leaves it */
	W_CONST(0);
	W_CONST(0); W_LOAD32(A(&psxRegs.CP0.n.Cause)); W_CONST(~0x400); W_OP(0x71);
	W_CONST(0); W_LOAD32(cpu_h + 0x1070); W_CONST(0); W_LOAD32(cpu_h + 0x1074); W_OP(0x71);
	W_CONST(0); W_OP(0x47); W_CONST(10); W_OP(0x74); W_OP(0x72);
	W_TEE(L_A); W_STORE32(A(&psxRegs.CP0.n.Cause));
	/* due: root counters, an event, an interrupt to take, the BIOS branch check, a hooked BIOS jump */
	W_CONST(0); W_LOAD32(A(&psxRegs.cycle)); W_CONST(0); W_LOAD32(A(&psxRegs.psxNextsCounter)); W_OP(0x6b);
	W_CONST(0); W_LOAD32(A(&psxRegs.psxNextCounter)); W_OP(0x4f);
	W_CONST(0); W_LOAD32(A(&psxRegs.cycle)); W_CONST(0); W_LOAD32(A(&psxRegs.next_interupt)); W_OP(0x6b);
	W_CONST(0); W_OP(0x4e); W_OP(0x72);
	W_GET(L_A); W_CONST(1); W_OP(0x72); W_CONST(0); W_LOAD32(A(&psxRegs.CP0.n.SR)); W_OP(0x71);
	W_CONST(0x401); W_OP(0x71); W_CONST(0x401); W_OP(0x46); W_OP(0x72);
	W_CONST(0); W_LOAD32(A(&psxRegs.pc)); W_CONST(0); W_LOAD32(A(&psxRegs.biosBranchCheck)); W_OP(0x46); W_OP(0x72);
	if (jr) {
		W_CONST(0); W_LOAD8U(A(&psxRegs.biosFuncsHooked)); W_CONST(0); W_OP(0x47);
		W_CONST(0); W_LOAD32(A(&psxRegs.pc)); W_CONST(0x1fffff); W_OP(0x71); W_CONST(0xc0); W_OP(0x4d);
		W_OP(0x71); W_OP(0x72);
	}
	cb(0x04); cb(0x40); W_CONST(jr); W_CONST(0); W_CONST(A((void *)recBranchSlow)); cb(0x11); cu(T_WRITE); cu(0); cb(0x0b);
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

/* ---------- region compiler ---------- */

static u8 recStart[1024];                /* 0 none, 1 block start, 2 interpreted pc */
static u16 recIndex[1024];               /* entry index of each block start */
static u16 recWork[1024];
static u32 recVbase, recNBlocks;
static u16 *recEntryTab;

static u32 recFetchW(u32 w) { return intFakeFetch(recVbase + w * 4); }

/* is target pc a block start of the region being compiled */
static int recInRegion(u32 t) { return (t & ~0xfff) == recVbase && recStart[(t >> 2) & 1023] == 1; }

/* continue at pc t: a wasm branch to its block when it is in this region, else back to the dispatcher */
#ifdef EMUX_REC_STATS
static int recNoGoto;
EMSCRIPTEN_KEEPALIVE void emux_rec_nogoto(int on) { recNoGoto = on; }
#else
#define recNoGoto 0
#endif
/* continue at t inside this region when pc is t (the branch test may have redirected it to an exception
 * vector) and no region was dropped meanwhile; otherwise fall through to the caller's return */
static void wGotoIf(u32 t, u32 depth)
{
	if (recNoGoto || !recInRegion(t)) return;
	W_CONST(0); W_LOAD32(A(&psxRegs.pc)); W_CONST(t); W_OP(0x46);
	W_CONST(0); W_LOAD32(A(&recDirty)); W_OP(0x45); W_OP(0x71);
	cb(0x04); cb(0x40); W_CONST(recIndex[(t >> 2) & 1023]); W_SET(L_E); cb(0x0c); cu(depth + 1); cb(0x0b);
}

/* find block starts: requested pcs plus everything reachable by fallthrough, branch targets and return addresses */
static void recDiscover(void)
{
	u32 sp = 0, w;
	for (w = 0; w < 1024; w++)
		if (recStart[w] == 1) recWork[sp++] = w;
	while (sp) {
		u32 s = recWork[--sp], i = s;
		if (s == 0xffff) continue;
		for (;;) {
			u32 c = recFetchW(i), kind = recKind(c);
			if (kind == K_BRANCH) {
				u32 op = c >> 26, bpc = recVbase + i * 4, ds = recFetchW(i + 1);
				if (i + 1 >= 1024 || recKind(ds) != K_NATIVE) { recStart[i] = 2; break; }   /* the interpreter takes it */
				if (op != 0) {
					u32 t = (op == 2 || op == 3) ? (((c & 0x3ffffff) << 2) | ((bpc + 4) & 0xf0000000)) : (u32)((s16)c * 4 + bpc + 4);
					if ((t & ~0xfff) == recVbase) {
						if (!recStart[(t >> 2) & 1023]) { recStart[(t >> 2) & 1023] = 1; recWork[sp++] = (t >> 2) & 1023; }
					} else {                                        /* another page: remember it as an entry there */
						recRegion *tr = recRegionOf(t);
						if (tr && !tr->valid) {
							if (!tr->entry) tr->entry = calloc(1024, sizeof(u16));
							if (tr->entry) tr->entry[(t >> 2) & 1023] = E_HINT;
						}
					}
				}
				/* the next instruction after the delay slot: not-taken path or return address */
				if (!(op == 2 || (op == 0 && (c & 63) == 8)) && i + 2 < 1024 && !recStart[i + 2]) { recStart[i + 2] = 1; recWork[sp++] = i + 2; }
				break;
			}
			if (++i >= 1024 || recStart[i]) break;
		}
	}
}

/* emit the block starting at word s (entry index bi of nb), ending in a jump/fallthrough or a return */
static void recEmitBlock(u32 s, u32 bi, u32 nb)
{
	u32 depth = nb - 1 - bi, n = 0, k, pendReg = 0, pendLd = 0, ldTurn = 0, i;
	u32 codes[1025], kinds[1025], pc = recVbase + s * 4, end;
	for (i = s; i < 1024; i++) {
		u32 c;
		if (i != s && recStart[i]) break;
		c = recFetchW(i);
		kinds[n] = recKind(c); codes[n++] = c;
		if (kinds[n - 1] == K_BRANCH) { codes[n] = recFetchW(i + 1); kinds[n++] = K_NATIVE; break; }
	}
	end = s + n;
	{
		u32 page = recPageOf(recRegionOf(pc));
		if (page < 512)
			for (i = s; i < end; i++) { u32 w = (page << 10) + i; recCodeBits[w >> 3] |= 1 << (w & 7); recShadow[w] = recFetchW(i); }
	}
	W_CONST(0); W_SET(L_DONE);
	for (k = 0; k < n; k++) {
		u32 c = codes[k], kpc = pc + k * 4, dst = recDest(c), ld = ldTurn ? L_LD1 : L_LD0, isJr = 0;
		if (kinds[k] == K_INTERP) {
			if (pendReg) { recPendToInterp(pendReg, pendLd, 0); pendReg = 0; }
			wSync(k, kpc);
			W_CONST(c); W_CONST(0); W_CONST(A((void *)recInterpOp)); cb(0x11); cu(T_WRITE); cu(0);
			W_CONST(0); W_LOAD32(A(&psxRegs.pc)); W_CONST(kpc + 4); W_OP(0x47);
			W_CONST(0); cb(0x2f); cu(1); cu(A(&psxRegs.dloadReg[0])); W_OP(0x72);
			cb(0x04); cb(0x40); cb(0x0f); cb(0x0b);
			continue;
		}
		if (kinds[k] == K_BRANCH) {
			u32 op = c >> 26, bpc = kpc, dsLoad;
			dst = recEmitBranch(kpc, c, &isJr);
			if (pendReg && pendReg != dst) recCommit(pendReg, pendLd);
			pendReg = 0;
			k++;
			c = codes[k]; kpc += 4; ld = ldTurn ? L_LD1 : L_LD0;
			recEmit(k, kpc, c, ld);
			dsLoad = recIsLoad(c) && (c >> 16 & 31);
			if (dsLoad) recPendToInterp(c >> 16 & 31, ld, 1);
			wFlushCycles(n);
			wBranchEnd(bpc, codes[k - 1], kpc, isJr);
			if (dsLoad) { cb(0x0f); return; }                           /* the interpreter lands the load */
			W_CONST(0); W_LOAD8U(A(&psxRegs.stop)); cb(0x04); cb(0x40); cb(0x0f); cb(0x0b);
			if (op == 0) {                                                  /* JR / JALR: look the target up */
				W_CONST(0); W_LOAD32(A(&psxRegs.pc)); W_TEE(L_T); W_CONST(~0xfff); W_OP(0x71); W_CONST(recVbase); W_OP(0x46);
				W_CONST(0); W_LOAD32(A(&recDirty)); W_OP(0x45); W_OP(0x71);
				cb(0x04); cb(0x40);
				W_GET(L_T); W_CONST(0xffc); W_OP(0x71); W_CONST(1); W_OP(0x76);
				cb(0x2f); cu(1); cu(A(recEntryTab)); W_TEE(L_T); W_CONST(2); W_OP(0x4f);
				cb(0x04); cb(0x40); W_GET(L_T); W_CONST(2); W_OP(0x6b); W_SET(L_E); cb(0x0c); cu(depth + 2); cb(0x0b);
				cb(0x0b);
				cb(0x0f);
			} else {
				u32 tar = (op == 2 || op == 3) ? (((codes[k - 1] & 0x3ffffff) << 2) | ((bpc + 4) & 0xf0000000)) : (u32)((s16)codes[k - 1] * 4 + bpc + 4);
				wGotoIf(tar, depth);
				if (op != 2 && op != 3) wGotoIf(kpc + 4, depth);
				cb(0x0f);
			}
			return;
		}
		recEmit(k, kpc, c, ld);
		if (pendReg && pendReg != dst) recCommit(pendReg, pendLd);
		pendReg = 0;
		if (recIsLoad(c) && (c >> 16 & 31)) { pendReg = c >> 16 & 31; pendLd = ld; ldTurn ^= 1; }
	}
	/* fell into the next block start, or off the page */
	if (pendReg) recPendToInterp(pendReg, pendLd, 1);
	wFlushCycles(n);
	W_CONST(0); W_CONST(pc + n * 4); W_STORE32(A(&psxRegs.pc));
	if (pendReg || end >= 1024 || recStart[end] != 1 || recNoGoto) { cb(0x0f); return; }
	W_CONST(0); W_LOAD32(A(&recDirty)); cb(0x04); cb(0x40); cb(0x0f); cb(0x0b);
	if (recIndex[end] != bi + 1) { W_CONST(recIndex[end]); W_SET(L_E); cb(0x0c); cu(depth); }
	/* else: the next block's code follows right here */
}

static u32 recUlebLen(u32 v) { u32 n = 1; while (v >= 0x80) { v >>= 7; n++; } return n; }

/* (re)compile the region holding pc, keeping the block starts it already had */
static void recCompileRegion(recRegion *r, u32 pc)
{
	static const u8 head[] = {
		0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00,
		0x01, 0x1a, 0x05, 0x60, 0x00, 0x00, 0x60, 0x02, 0x7f, 0x7f, 0x01, 0x7f, 0x60, 0x02, 0x7f, 0x7f, 0x00,  /* types */
		0x60, 0x04, 0x7f, 0x7f, 0x7f, 0x7f, 0x00, 0x60, 0x01, 0x7f, 0x00,
		0x02, 0x10, 0x02, 0x01, 0x65, 0x01, 0x6d, 0x02, 0x00, 0x00, 0x01, 0x65, 0x01, 0x74, 0x01, 0x70, 0x00, 0x00, /* imports e.m, e.t */
		0x03, 0x02, 0x01, 0x04,                                                                               /* one function, type 4 */
		0x07, 0x05, 0x01, 0x01, 0x66, 0x00, 0x00,                                                             /* export "f" */
	};
	u32 vbase = pc & ~0xfff, w, nb = 0, bi;
	memset(recStart, 0, sizeof(recStart));
	if (r->entry)                                                       /* keep known entries and hints */
		for (w = 0; w < 1024; w++)
			if (r->entry[w]) recStart[w] = r->entry[w] == E_BAIL ? 2 : 1;
#ifdef EMUX_REC_STATS
	{ u32 j = recStats[7]++ & 31; recDbg[j * 3] = pc; recDbg[j * 3 + 1] = r->valid; recDbg[j * 3 + 2] = psxRegs.GPR.n.ra; }
	if (!r->valid) recStats[6]++;
#endif
	if (!r->entry) r->entry = calloc(1024, sizeof(u16));
	if (!r->entryNext) r->entryNext = calloc(1024, sizeof(u16));
	recVbase = vbase;
	recEntryTab = r->entryNext;                                         /* the new code looks targets up in its own table */
	if (recStart[(pc >> 2) & 1023] != 2) recStart[(pc >> 2) & 1023] = 1;
	recDiscover();
	for (w = 0; w < 1024; w++)
		if (recStart[w] == 1) recIndex[w] = nb++;
	recNBlocks = nb;
	if (nb) {
		recCodeLen = 0;
		cu(1); cu(L_COUNT - 1); cb(0x7f);                               /* locals after the parameter */
		cb(0x03); cb(0x40);                                             /* loop */
		for (bi = 0; bi < nb; bi++) { cb(0x02); cb(0x40); }             /* one block per entry */
		W_GET(L_E); cb(0x0e); cu(nb); for (bi = 0; bi < nb; bi++) cu(bi); cu(0);
		for (w = 0, bi = 0; w < 1024; w++) {
			if (recStart[w] != 1) continue;
			cb(0x0b);                                                   /* end of block bi: its code follows */
			recEmitBlock(w, bi, nb);
			bi++;
		}
		cb(0x0b);                                                       /* end loop */
		cb(0x0b);                                                       /* end function */
		recModLen = 0;
		mbytes(head, sizeof(head));
		mb(0x0a); mu(1 + recUlebLen(recCodeLen) + recCodeLen);
		mu(1); mu(recCodeLen); mbytes(recCode, recCodeLen);
		REC_STAT(0, 1); REC_STAT(5, recModLen);
	}
	for (w = 0; w < 1024; w++)
		r->entryNext[w] = recStart[w] == 1 ? recIndex[w] + 2 : recStart[w] == 2 ? E_BAIL : E_NONE;
	if (recPageOf(r) < 512) recPageCode[recPageOf(r)] = 1;
	if (nb) {
		r->pending = 1;
		r->vbaseNext = vbase;
		recCompileAsync(recMod, recModLen, r - &recRegions[0][0], r->gen);
	} else {                                                            /* nothing to compile: switch now */
		u16 *t = r->entry; r->entry = r->entryNext; r->entryNext = t;
		if (r->fn) { recRelease(r->fn); r->fn = 0; }
		r->vbase = vbase;
		r->valid = 1;
	}
}

/* a background compile finished (called from JS between frames): switch the region to the new version */
EMSCRIPTEN_KEEPALIVE void emux_rec_ready(u32 region, u32 gen, u32 idx)
{
	recRegion *r = &recRegions[0][0] + region;
	u16 *t;
	if (region >= 3 * REC_PAGES || gen != r->gen || !r->pending) { if (idx) recRelease(idx); return; }
	r->pending = 0;
	if (!idx) return;                                                   /* compile failed: keep interpreting */
	if (r->fn) recRelease(r->fn);
	r->fn = idx;
	t = r->entry; r->entry = r->entryNext; r->entryNext = t;
	r->vbase = r->vbaseNext;
	r->valid = 1;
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
		recRegion *r;
		u32 pc = regs->pc, v;
		if (regs->dloadReg[0] | regs->dloadReg[1]) { recStepInterp(regs); continue; }   /* a load is in flight */
		r = recRegionOf(pc);
		if (!r) { recStepInterp(regs); continue; }
		v = (r->valid && r->vbase == (pc & ~0xfff)) ? r->entry[(pc >> 2) & 1023] : E_NONE;
		if (v == E_NONE) {
			/* cold entry points, and new ones met after this frame's compile budget is spent, run interpreted */
			u8 *visits = &recVisits[(recPageOf(r) << 10) | ((pc >> 2) & 1023)];
			if (*visits < 255) (*visits)++;
			/* hot: generate the code and let the browser compile it in the background; interpret until then */
			if (*visits >= REC_HOT && budgetLeft && !r->pending) {
				recCompileRegion(r, pc);
				if (emscripten_get_now() > budgetEnd) budgetLeft = 0;
			}
			v = (r->valid && r->vbase == (pc & ~0xfff)) ? r->entry[(pc >> 2) & 1023] : E_NONE;
			if (v == E_NONE) { recInterpBlock(regs); continue; }
		}
		if (v < 2) { REC_STAT(3, 1); recStepInterp(regs); continue; }
		REC_STAT(2, 1);
		recDirty = 0;
		((void (*)(u32))(uintptr_t)r->fn)(v - 2);
	}
}

static int recInit(void)
{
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
