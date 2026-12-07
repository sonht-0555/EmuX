#!/bin/bash
# Build pcsx_rearmed (+ pcsx_wasmrec.patch) locally the same way as the EmuX workflow, keeping function names
# for profiling and the EMUX_*_STATS counters/test hooks. Needs emscripten (brew install emscripten).
# Usage: build_pcsx_local.sh <work_dir> <out.zip>
#   work_dir/src is cloned on first run; edit work_dir/src/libpcsxcore/emux_wasmrec.c and rerun.
set -e
WORK=$(cd "$1" && pwd); OUT=$2
EMUX=$(cd "$(dirname "$0")/../../.." && pwd)
WF="$EMUX/.github/workflows"
OPT="-O2 -ffast-math -flto -DNDEBUG -ffunction-sections -fdata-sections"
Z="-s USE_ZLIB=1 -DHAVE_ZLIB=1"
if [ ! -d "$WORK/src" ]; then
  git clone -q --depth 1 --recursive https://github.com/libretro/pcsx_rearmed.git "$WORK/src"
  (cd "$WORK/src" && git apply "$WF/retro/pcsx_wasmrec.patch")
fi
( cd "$WORK/src" && CFLAGS="$OPT $Z -DEMUX_IDLE_STATS -DEMUX_REC_STATS" CXXFLAGS="$OPT $Z" LDFLAGS="$OPT -Wl,--gc-sections -s USE_ZLIB=1" \
  LTO="-flto" fPIC="" SHARED="" emmake make -f Makefile.libretro DYNAREC="" platform=emscripten STATIC_LINKING=0 WANT_ZLIB=1 WANT_VFS=1 -j8 > "$WORK/build.log" 2>&1 )
emcc -c "$WF/retro/retro_utils.c" -o "$WORK/utils.o" $OPT
emcc -c "$WF/retro/retro_glue.c" -o "$WORK/glue.o" $OPT $Z
find "$WORK/src" -name "*.o" -not -path "*/test*" -not -path "*/example*" > "$WORK/objs.txt"
METH=$(grep -o "EXPORTED_METHODS: '.*'" "$WF/build-core-test.yml" | sed "s/EXPORTED_METHODS: '//;s/'$//")
FUNCS=$(grep -o "EXPORTED_FUNCS: '.*'" "$WF/build-core-test.yml" | sed "s/EXPORTED_FUNCS: '//;s/'$//;s/\]$/,\"_emux_idle_stats\",\"_emux_rec_stats\",\"_emux_rec_mode\",\"_emux_rec_dbg\"]/")
rm -rf "$WORK/out" && mkdir "$WORK/out"
emcc @"$WORK/objs.txt" "$WORK/glue.o" "$WORK/utils.o" $OPT -s WASM=1 $Z -s ENVIRONMENT=web -s MALLOC=emmalloc -s ALLOW_MEMORY_GROWTH=1 \
  -s WASM_BIGINT=1 --no-heap-copy -s ALLOW_TABLE_GROWTH=1 -s INITIAL_MEMORY=128mb -s STACK_SIZE=4mb -s FORCE_FILESYSTEM=1 \
  -s EXPORTED_RUNTIME_METHODS="$METH" -s EXPORTED_FUNCTIONS="$FUNCS" -s ERROR_ON_UNDEFINED_SYMBOLS=0 -s ASSERTIONS=0 \
  -s TEXTDECODER=2 -Wno-error=undefined -s SUPPORT_LONGJMP=1 --profiling-funcs -o "$WORK/out/ps1.js"
rm -f "$OUT" && zip -qj "$OUT" "$WORK/out/ps1.js" "$WORK/out/ps1.wasm" && ls -la "$OUT"
