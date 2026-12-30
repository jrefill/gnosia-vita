/* The program in the VPK, when the game's code is a module of its own on the memory card (port/vita/split.py): loads the module before
   main() and ties the two together. If it can't, the engine shows radical_split_problem()'s text and ends. */
#include <psp2/kernel/modulemgr.h>
#include <psp2/kernel/threadmgr.h>
#include <stdio.h>
#include "split.h"

void *GC_stackbottom;  /* the engine sets it; the module copies it (split_game.c) */
extern void *engine_table[], *game_exports[];
extern const unsigned game_exports_count, game_exports_thread;
extern char _ZTINSt6thread6_StateE[], _ZTVN10__cxxabiv117__class_type_infoE[], _ZTVN10__cxxabiv120__si_class_type_infoE[], __exidx_start[], __exidx_end[];
int __real_main(void);
SceUID __real_sceKernelCreateThread(const char *, SceKernelThreadEntry, int, SceSize, SceUInt, int, const SceKernelThreadOptParam *);

static struct link L;
static SceKernelModuleInfo module;
static char problem[400];

/* The unwinder asks here which exception table covers an address: the module's or the program's. */
void *__gnu_Unwind_Find_exidx(unsigned pc, int *count) {
    for (int i = 0; i < 4; i++) {
        const unsigned at = (unsigned)module.segments[i].vaddr;
        if (at && pc - at < module.segments[i].memsz) { *count = ((char *)L.exidx_end - (char *)L.exidx) / 8; return L.exidx; }
    }
    *count = (__exidx_end - __exidx_start) / 8;
    return __exidx_start;
}

const char *radical_split_problem(unsigned *base, unsigned *size) {
    *base = (unsigned)module.segments[0].vaddr; *size = module.segments[0].memsz;
    return problem[0] ? problem : 0;
}

static int nothing(void) { return 0; }

int __wrap_main(void) {
    struct link *to = &L; int status = 0;
    L.abi = SPLIT_ABI; L.imports = engine_table; L.stack_bottom = &GC_stackbottom;
    L.copies[0] = _ZTINSt6thread6_StateE; L.copies[1] = _ZTVN10__cxxabiv117__class_type_infoE;
    L.copies[2] = _ZTVN10__cxxabiv120__si_class_type_infoE; L.copies[3] = &_impure_ptr;
    const SceUID id = sceKernelLoadStartModule(SPLIT_FILE, sizeof to, &to, 0, 0, &status);
    module.size = sizeof module;
    if (id < 0)
        snprintf(problem, sizeof problem, "The game data is missing or incomplete.\n\nThis file could not be loaded (0x%08X):\n%s\n\n"
                 "Make the data folder with the patcher and copy it there.", (unsigned)id, SPLIT_FILE);
    else if (!L.exports)
        snprintf(problem, sizeof problem, "The game data and this package were made by different versions of the patcher.\n\n"
                 "Install the package that belongs to the data folder, or make the folder again.");
    else sceKernelGetModuleInfo(id, &module);
    /* Without the module the engine still starts its thread and shows the message: its few calls until then do nothing. */
    for (unsigned i = 0; i < game_exports_count; i++) game_exports[i] = problem[0] ? (void *)nothing : L.exports[i];
    if (problem[0]) game_exports[game_exports_thread] = (void *)__real_sceKernelCreateThread;
    return __real_main();
}
