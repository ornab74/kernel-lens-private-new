/* Relative addresses. The library has no application entry or data. */
SECTIONS {
    . = 0;
    .service : { *(.text*) *(.rodata*) }
    . = ALIGN(4096);
    .state (NOLOAD) : { *(.bss*) *(COMMON) }
    /DISCARD/ : { *(.comment*) *(.note*) *(.eh_frame*) }
}
