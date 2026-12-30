/* What the program in the VPK and the game's module (game.suprx) tell each other at start: port/vita/split.py. */
#define COPIES 4  /* data the module needs a copy of: three of libsupc++'s type tables and newlib's state pointer */
struct link {
    unsigned abi;                  /* must be the same on both sides */
    void **imports, **exports;     /* functions the module calls in the program; those the program calls in the module */
    void *copies[COPIES];
    void **stack_bottom;           /* the program's GC_stackbottom, which the module's collector needs */
    void *exidx, *exidx_end;       /* the module's exception tables */
};
