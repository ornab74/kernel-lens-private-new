savedcmd_fs/smb/client/cifs_spnego_negtokeninit.asn1.o := gcc -Wp,-MMD,fs/smb/client/.cifs_spnego_negtokeninit.asn1.o.d -nostdinc -I/workspace/scratch/kernel-system/linux-6.12.123/arch/x86/include -I./arch/x86/include/generated -I/workspace/scratch/kernel-system/linux-6.12.123/include -I./include -I/workspace/scratch/kernel-system/linux-6.12.123/arch/x86/include/uapi -I./arch/x86/include/generated/uapi -I/workspace/scratch/kernel-system/linux-6.12.123/include/uapi -I./include/generated/uapi -include /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler-version.h -include /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kconfig.h -include /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler_types.h -D__KERNEL__ -fmacro-prefix-map=/workspace/scratch/kernel-system/linux-6.12.123/= -Werror -std=gnu11 -fshort-wchar -funsigned-char -fno-common -fno-PIE -fno-strict-aliasing -mno-sse -mno-mmx -mno-sse2 -mno-3dnow -mno-avx -fcf-protection=branch -fno-jump-tables -m64 -falign-jumps=1 -falign-loops=1 -mno-80387 -mno-fp-ret-in-387 -mpreferred-stack-boundary=3 -mskip-rax-setup -mtune=generic -mno-red-zone -mcmodel=kernel -Wno-sign-compare -fno-asynchronous-unwind-tables -mindirect-branch=thunk-extern -mindirect-branch-register -mindirect-branch-cs-prefix -mfunction-return=thunk-extern -fno-jump-tables -fpatchable-function-entry=16,16 -fno-delete-null-pointer-checks -O2 -fno-allow-store-data-races -fstack-protector-strong -ftrivial-auto-var-init=zero -fno-stack-clash-protection -pg -mrecord-mcount -mfentry -DCC_USING_FENTRY -fmin-function-alignment=16 -fstrict-flex-arrays=3 -fno-strict-overflow -fno-stack-check -fconserve-stack -fno-builtin-wcslen -fno-builtin-wcslen -Wall -Wextra -Wundef -Werror=implicit-function-declaration -Werror=implicit-int -Werror=return-type -Werror=strict-prototypes -Wno-format-security -Wno-trigraphs -Wno-frame-address -Wno-address-of-packed-member -Wmissing-declarations -Wmissing-prototypes -Wframe-larger-than=2048 -Wno-main -Wno-dangling-pointer -Wvla -Wno-pointer-sign -Wcast-function-type -Wno-array-bounds -Wno-stringop-overflow -Wno-alloc-size-larger-than -Wimplicit-fallthrough=5 -Werror=date-time -Werror=incompatible-pointer-types -Werror=designated-init -Wenum-conversion -Wunused -Wno-unused-but-set-variable -Wno-unused-const-variable -Wno-packed-not-aligned -Wno-format-overflow -Wno-format-truncation -Wno-stringop-truncation -Wno-override-init -Wno-missing-field-initializers -Wno-type-limits -Wno-shift-negative-value -Wno-maybe-uninitialized -Wno-sign-compare -Wno-unused-parameter -g -gdwarf-4 -fno-var-tracking -femit-struct-debug-baseonly -gz=zstd -g1 -I/workspace/scratch/kernel-system/linux-6.12.123/fs/smb/client -I/workspace/scratch/kernel-system/linux-6.12.123/fs/smb/client -Ifs/smb/client  -DMODULE  -DKBUILD_BASENAME='"cifs_spnego_negtokeninit.asn1"' -DKBUILD_MODNAME='"cifs"' -D__KBUILD_MODNAME=kmod_cifs -c -o fs/smb/client/cifs_spnego_negtokeninit.asn1.o fs/smb/client/cifs_spnego_negtokeninit.asn1.c  

source_fs/smb/client/cifs_spnego_negtokeninit.asn1.o := fs/smb/client/cifs_spnego_negtokeninit.asn1.c

deps_fs/smb/client/cifs_spnego_negtokeninit.asn1.o := \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler-version.h \
    $(wildcard include/config/CC_VERSION_TEXT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kconfig.h \
    $(wildcard include/config/CPU_BIG_ENDIAN) \
    $(wildcard include/config/BOOGER) \
    $(wildcard include/config/FOO) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler_types.h \
    $(wildcard include/config/DEBUG_INFO_BTF) \
    $(wildcard include/config/PAHOLE_HAS_BTF_TAG) \
    $(wildcard include/config/FUNCTION_ALIGNMENT) \
    $(wildcard include/config/CC_HAS_SANE_FUNCTION_ALIGNMENT) \
    $(wildcard include/config/X86_64) \
    $(wildcard include/config/ARM64) \
    $(wildcard include/config/LD_DEAD_CODE_DATA_ELIMINATION) \
    $(wildcard include/config/LTO_CLANG) \
    $(wildcard include/config/HAVE_ARCH_COMPILER_H) \
    $(wildcard include/config/KCSAN) \
    $(wildcard include/config/CC_HAS_COUNTED_BY) \
    $(wildcard include/config/UBSAN_SIGNED_WRAP) \
    $(wildcard include/config/CC_HAS_ASM_INLINE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler-context-analysis.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler_attributes.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler-gcc.h \
    $(wildcard include/config/MITIGATION_RETPOLINE) \
    $(wildcard include/config/ARCH_USE_BUILTIN_BSWAP) \
    $(wildcard include/config/SHADOW_CALL_STACK) \
    $(wildcard include/config/KCOV) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/asn1_ber_bytecode.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/types.h \
    $(wildcard include/config/HAVE_UID16) \
    $(wildcard include/config/UID16) \
    $(wildcard include/config/ARCH_DMA_ADDR_T_64BIT) \
    $(wildcard include/config/PHYS_ADDR_T_64BIT) \
    $(wildcard include/config/64BIT) \
    $(wildcard include/config/ARCH_32BIT_USTAT_F_TINODE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/types.h \
  arch/x86/include/generated/uapi/asm/types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/int-ll64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/int-ll64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/x86/include/uapi/asm/bitsperlong.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitsperlong.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/bitsperlong.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/posix_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/stddef.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/stddef.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/x86/include/asm/posix_types.h \
    $(wildcard include/config/X86_32) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/x86/include/uapi/asm/posix_types_64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/posix_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/asn1.h \
  fs/smb/client/cifs_spnego_negtokeninit.asn1.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/asn1_decoder.h \

fs/smb/client/cifs_spnego_negtokeninit.asn1.o: $(deps_fs/smb/client/cifs_spnego_negtokeninit.asn1.o)

$(deps_fs/smb/client/cifs_spnego_negtokeninit.asn1.o):
