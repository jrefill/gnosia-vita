/* The Vita program for LLD (port/vita/llvm.py): the sections, addresses and symbols of the default script of VitaSDK's ld, which LLD
   cannot read. The import stubs (.vitalink.*) are not named here: vita-elf-create needs each library's in a section of its own. */
ENTRY(_start)
PHDRS { text PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); exidx 0x70000001 FLAGS(4); }
SECTIONS
{
  PROVIDE(__executable_start = 0x81000000);
  . = 0x81000000;
  .init : { KEEP(*(SORT_NONE(.init))) } :text
  .text : { *(.text.unlikely .text.*_unlikely .text.unlikely.*) *(.text.exit .text.exit.*) *(.text.startup .text.startup.*) *(.text.hot .text.hot.*) *(.text .stub .text.* .gnu.linkonce.t.*) *(.glue_7t) *(.glue_7) *(.vfp11_veneer) *(.v4_bx) } :text
  .fini : { KEEP(*(SORT_NONE(.fini))) } :text
  PROVIDE(__etext = .); PROVIDE(_etext = .); PROVIDE(etext = .);
  .rodata : { *(.rodata .rodata.* .gnu.linkonce.r.*) } :text
  .ARM.extab : { *(.ARM.extab* .gnu.linkonce.armextab.*) } :text
  .ARM.exidx : { __exidx_start = .; *(.ARM.exidx* .gnu.linkonce.armexidx.*) __exidx_end = .; } :text :exidx
  .eh_frame : { KEEP(*(.eh_frame)) *(.eh_frame.*) } :text
  . = ALIGN(0x10000) + 0x10000;
  .preinit_array : { PROVIDE_HIDDEN(__preinit_array_start = .); KEEP(*(.preinit_array)) PROVIDE_HIDDEN(__preinit_array_end = .); } :data
  .init_array : { PROVIDE_HIDDEN(__init_array_start = .); KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*) SORT_BY_INIT_PRIORITY(.ctors.*))) KEEP(*(.init_array .ctors)) PROVIDE_HIDDEN(__init_array_end = .); } :data
  .fini_array : { PROVIDE_HIDDEN(__fini_array_start = .); KEEP(*(SORT_BY_INIT_PRIORITY(.fini_array.*) SORT_BY_INIT_PRIORITY(.dtors.*))) KEEP(*(.fini_array .dtors)) PROVIDE_HIDDEN(__fini_array_end = .); } :data
  .data : { PROVIDE(__data_start = .); *(.data .data.* .gnu.linkonce.d.*) } :data
  .tm_clone_table : { *(.tm_clone_table) } :data
  dn2cpp_roots : { PROVIDE(__start_dn2cpp_roots = .); KEEP(*(dn2cpp_roots)) PROVIDE(__stop_dn2cpp_roots = .); } :data
  _edata = .; PROVIDE(edata = .);
  . = ALIGN(8);
  __bss_start = .; __bss_start__ = .;
  .bss : { *(.dynbss) *(.bss .bss.* .gnu.linkonce.b.*) *(COMMON) . = ALIGN(4); } :data
  _bss_end__ = .; __bss_end__ = .; . = ALIGN(4); __end__ = .; _end = .; PROVIDE(end = .);
  /DISCARD/ : { *(.note.GNU-stack) *(.gnu_debuglink) }
}
