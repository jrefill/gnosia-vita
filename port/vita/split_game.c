/* The start of game.suprx: the game's code and dn2cpp's runtime, apart from the engine (port/vita/split.py). It has no C library of its
   own beyond plain memory and text functions: memory, threads and exceptions are the program's, through import_table. */
#include "split.h"

char _ZTINSt6thread6_StateE[8] __attribute__((aligned(8)));  /* filled in below, before anything uses them */
char _ZTVN10__cxxabiv117__class_type_infoE[44] __attribute__((aligned(8)));
char _ZTVN10__cxxabiv120__si_class_type_infoE[44] __attribute__((aligned(8)));
void *_impure_ptr;
void *__stack_base__, *__dso_handle;
extern char *GC_stackbottom, __exidx_start[], __exidx_end[];
extern void *import_table[], *export_table[];
extern const unsigned import_table_count;
extern void (*__init_array_start[])(void), (*__init_array_end[])(void);
void GC_set_abort_func(void *);
static void **stack_bottom;

/* The engine calls this first on the game's thread, right after it has set its own copies of the stack's end. */
void split_set_abort_func(void *f) { GC_stackbottom = __stack_base__ = *stack_bottom; GC_set_abort_func(f); }

static void copy(void *to, const void *from, unsigned n) { while (n--) ((volatile char *)to)[n] = ((const char *)from)[n]; }

__attribute__((used)) int module_start(unsigned size, struct link **arg) {
    struct link *l = size == sizeof l ? *arg : 0;
    if (!l || l->abi != SPLIT_ABI) return 0;  /* exports stays empty: the program says why */
    for (unsigned i = 0; i < import_table_count; i++) import_table[i] = l->imports[i];
    copy(_ZTINSt6thread6_StateE, l->copies[0], sizeof _ZTINSt6thread6_StateE);
    copy(_ZTVN10__cxxabiv117__class_type_infoE, l->copies[1], sizeof _ZTVN10__cxxabiv117__class_type_infoE);
    copy(_ZTVN10__cxxabiv120__si_class_type_infoE, l->copies[2], sizeof _ZTVN10__cxxabiv120__si_class_type_infoE);
    copy(&_impure_ptr, l->copies[3], sizeof _impure_ptr);
    stack_bottom = l->stack_bottom; l->exidx = __exidx_start; l->exidx_end = __exidx_end;
    for (void (**f)(void) = __init_array_start; f < __init_array_end; f++) (*f)();
    l->exports = export_table;
    return 0;
}

__attribute__((used)) int module_stop(void) { return 0; }
