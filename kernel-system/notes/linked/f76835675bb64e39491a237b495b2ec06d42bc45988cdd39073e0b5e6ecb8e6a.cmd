savedcmd_net/wireless/shipped-certs.o := aarch64-linux-gnu-gcc -Wp,-MMD,net/wireless/.shipped-certs.o.d -nostdinc -I/workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include -I./arch/arm64/include/generated -I/workspace/scratch/kernel-system/linux-6.12.123/include -I./include -I/workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi -I./arch/arm64/include/generated/uapi -I/workspace/scratch/kernel-system/linux-6.12.123/include/uapi -I./include/generated/uapi -include /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler-version.h -include /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kconfig.h -include /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler_types.h -D__KERNEL__ -mlittle-endian -DCC_USING_PATCHABLE_FUNCTION_ENTRY -DKASAN_SHADOW_SCALE_SHIFT= -fmacro-prefix-map=/workspace/scratch/kernel-system/linux-6.12.123/= -std=gnu11 -fshort-wchar -funsigned-char -fno-common -fno-PIE -fno-strict-aliasing -mgeneral-regs-only -DCONFIG_CC_HAS_K_CONSTRAINT=1 -Wno-psabi -mabi=lp64 -fno-asynchronous-unwind-tables -fno-unwind-tables -mbranch-protection=pac-ret -Wa,-march=armv8.5-a -DARM64_ASM_ARCH='"armv8.5-a"' -DKASAN_SHADOW_SCALE_SHIFT= -fno-delete-null-pointer-checks -O2 -fno-allow-store-data-races -fstack-protector-strong -fno-omit-frame-pointer -fno-optimize-sibling-calls -ftrivial-auto-var-init=zero -fno-stack-clash-protection -fpatchable-function-entry=4,2 -fmin-function-alignment=8 -fstrict-flex-arrays=3 -fno-strict-overflow -fno-stack-check -fconserve-stack -fno-builtin-wcslen -fno-builtin-wcslen -Wall -Wextra -Wundef -Werror=implicit-function-declaration -Werror=implicit-int -Werror=return-type -Werror=strict-prototypes -Wno-format-security -Wno-trigraphs -Wno-frame-address -Wno-address-of-packed-member -Wmissing-declarations -Wmissing-prototypes -Wframe-larger-than=2048 -Wno-main -Wno-dangling-pointer -Wvla -Wno-pointer-sign -Wcast-function-type -Wno-array-bounds -Wno-stringop-overflow -Wno-alloc-size-larger-than -Wimplicit-fallthrough=5 -Werror=date-time -Werror=incompatible-pointer-types -Werror=designated-init -Wenum-conversion -Wunused -Wno-unused-but-set-variable -Wno-unused-const-variable -Wno-packed-not-aligned -Wno-format-overflow -Wno-format-truncation -Wno-stringop-truncation -Wno-override-init -Wno-missing-field-initializers -Wno-type-limits -Wno-shift-negative-value -Wno-maybe-uninitialized -Wno-sign-compare -Wno-unused-parameter -g -gdwarf-4 -fno-var-tracking -femit-struct-debug-baseonly -gz=zstd -g1 -mstack-protector-guard=sysreg -mstack-protector-guard-reg=sp_el0 -mstack-protector-guard-offset=1480 -I/workspace/scratch/kernel-system/linux-6.12.123/net/wireless -Inet/wireless  -DMODULE  -DKBUILD_BASENAME='"shipped_certs"' -DKBUILD_MODNAME='"cfg80211"' -D__KBUILD_MODNAME=kmod_cfg80211 -c -o net/wireless/shipped-certs.o net/wireless/shipped-certs.c  

source_net/wireless/shipped-certs.o := net/wireless/shipped-certs.c

deps_net/wireless/shipped-certs.o := \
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
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/compiler.h \
    $(wildcard include/config/ARM64_PTR_AUTH_KERNEL) \
    $(wildcard include/config/ARM64_PTR_AUTH) \
    $(wildcard include/config/BUILTIN_RETURN_ADDRESS_STRIPS_PAC) \
  /workspace/scratch/kernel-system/linux-6.12.123/net/wireless/reg.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/cfg80211.h \
    $(wildcard include/config/OF) \
    $(wildcard include/config/CFG80211) \
    $(wildcard include/config/NL80211_TESTMODE) \
    $(wildcard include/config/PM) \
    $(wildcard include/config/CFG80211_WEXT) \
    $(wildcard include/config/CFG80211_DEBUGFS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ethtool.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bitmap.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/align.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/const.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/const.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/const.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bitops.h \
  arch/arm64/include/generated/uapi/asm/types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/int-ll64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/int-ll64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/bitsperlong.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitsperlong.h \
    $(wildcard include/config/64BIT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/bitsperlong.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bits.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/bits.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/bits.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/build_bug.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler.h \
    $(wildcard include/config/TRACE_BRANCH_PROFILING) \
    $(wildcard include/config/PROFILE_ALL_BRANCHES) \
    $(wildcard include/config/OBJTOOL) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/rwonce.h \
    $(wildcard include/config/LTO) \
    $(wildcard include/config/AS_HAS_LDAPR) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/rwonce.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kasan-checks.h \
    $(wildcard include/config/KASAN_GENERIC) \
    $(wildcard include/config/KASAN_SW_TAGS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/types.h \
    $(wildcard include/config/HAVE_UID16) \
    $(wildcard include/config/UID16) \
    $(wildcard include/config/ARCH_DMA_ADDR_T_64BIT) \
    $(wildcard include/config/PHYS_ADDR_T_64BIT) \
    $(wildcard include/config/ARCH_32BIT_USTAT_F_TINODE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/posix_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/stddef.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/stddef.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/posix_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/posix_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kcsan-checks.h \
    $(wildcard include/config/KCSAN_WEAK_MEMORY) \
    $(wildcard include/config/KCSAN_IGNORE_ATOMICS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/overflow.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/limits.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/limits.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/limits.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/typecheck.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/kernel.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/sysinfo.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/generic-non-atomic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/barrier.h \
    $(wildcard include/config/ARM64_PSEUDO_NMI) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/alternative-macros.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/cpucaps.h \
    $(wildcard include/config/ARM64_PAN) \
    $(wildcard include/config/ARM64_EPAN) \
    $(wildcard include/config/ARM64_SVE) \
    $(wildcard include/config/ARM64_SME) \
    $(wildcard include/config/ARM64_CNP) \
    $(wildcard include/config/ARM64_MTE) \
    $(wildcard include/config/ARM64_BTI) \
    $(wildcard include/config/ARM64_TLB_RANGE) \
    $(wildcard include/config/UNMAP_KERNEL_AT_EL0) \
    $(wildcard include/config/ARM64_ERRATUM_843419) \
    $(wildcard include/config/ARM64_ERRATUM_1742098) \
    $(wildcard include/config/ARM64_ERRATUM_2645198) \
    $(wildcard include/config/ARM64_ERRATUM_2658417) \
    $(wildcard include/config/CAVIUM_ERRATUM_23154) \
    $(wildcard include/config/NVIDIA_CARMEL_CNP_ERRATUM) \
    $(wildcard include/config/ARM64_WORKAROUND_REPEAT_TLBI) \
    $(wildcard include/config/ARM64_ERRATUM_3194386) \
  arch/arm64/include/generated/asm/cpucap-defs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/insn-def.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/brk-imm.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/stringify.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/barrier.h \
    $(wildcard include/config/SMP) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/bitops.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/builtin-__ffs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/builtin-ffs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/builtin-__fls.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/builtin-fls.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/ffz.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/fls64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/sched.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/hweight.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/arch_hweight.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/const_hweight.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/atomic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/atomic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/atomic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/cmpxchg.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/lse.h \
    $(wildcard include/config/ARM64_LSE_ATOMICS) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/atomic_ll_sc.h \
    $(wildcard include/config/CC_HAS_K_CONSTRAINT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/export.h \
    $(wildcard include/config/MODVERSIONS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/linkage.h \
    $(wildcard include/config/ARCH_USE_SYM_ANNOTATIONS) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/linkage.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/alternative.h \
    $(wildcard include/config/MODULES) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/init.h \
    $(wildcard include/config/MEMORY_HOTPLUG) \
    $(wildcard include/config/HAVE_ARCH_PREL32_RELOCATIONS) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/atomic_lse.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/atomic/atomic-arch-fallback.h \
    $(wildcard include/config/GENERIC_ATOMIC64) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/atomic/atomic-long.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/atomic/atomic-instrumented.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/instrumented.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kmsan-checks.h \
    $(wildcard include/config/KMSAN) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/instrumented-atomic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/lock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/instrumented-lock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/non-atomic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/non-instrumented-non-atomic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/le.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/byteorder.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/byteorder/little_endian.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/byteorder/little_endian.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/swab.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/swab.h \
  arch/arm64/include/generated/uapi/asm/swab.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/swab.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/byteorder/generic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bitops/ext2-atomic-setbit.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cleanup.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/errno.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/errno.h \
  arch/arm64/include/generated/uapi/asm/errno.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/errno.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/errno-base.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/find.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/string.h \
    $(wildcard include/config/BINARY_PRINTF) \
    $(wildcard include/config/FORTIFY_SOURCE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/args.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/array_size.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/err.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/stdarg.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/string.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/string.h \
    $(wildcard include/config/ARCH_HAS_UACCESS_FLUSHCACHE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bitmap-str.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compat.h \
    $(wildcard include/config/ARCH_HAS_SYSCALL_WRAPPER) \
    $(wildcard include/config/X86_X32_ABI) \
    $(wildcard include/config/COMPAT_OLD_SIGACTION) \
    $(wildcard include/config/HARDENED_USERCOPY) \
    $(wildcard include/config/ODD_RT_SIGACTION) \
    $(wildcard include/config/MMU) \
    $(wildcard include/config/COMPAT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/time.h \
    $(wildcard include/config/POSIX_TIMERS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cache.h \
    $(wildcard include/config/ARCH_HAS_CACHE_LINE_SIZE) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/cache.h \
    $(wildcard include/config/KASAN_HW_TAGS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kasan-enabled.h \
    $(wildcard include/config/KASAN) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/static_key.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/jump_label.h \
    $(wildcard include/config/JUMP_LABEL) \
    $(wildcard include/config/HAVE_ARCH_JUMP_LABEL_RELATIVE) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/jump_label.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/insn.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/cputype.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/sysreg.h \
    $(wildcard include/config/BROKEN_GAS_INST) \
    $(wildcard include/config/ARM64_PA_BITS_52) \
    $(wildcard include/config/ARM64_4K_PAGES) \
    $(wildcard include/config/ARM64_16K_PAGES) \
    $(wildcard include/config/ARM64_64K_PAGES) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kasan-tags.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/gpr-num.h \
  arch/arm64/include/generated/asm/sysreg-defs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bitfield.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/mte-def.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/math64.h \
    $(wildcard include/config/ARCH_SUPPORTS_INT128) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/math.h \
  arch/arm64/include/generated/asm/div64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/div64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/math64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/time64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/time64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/time.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/time_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/time32.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/timex.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/timex.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/param.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/param.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/param.h \
    $(wildcard include/config/HZ) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/param.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/timex.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/arch_timer.h \
    $(wildcard include/config/ARM_ARCH_TIMER_OOL_WORKAROUND) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/hwcap.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/hwcap.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/cpufeature.h \
    $(wildcard include/config/ARM64_SW_TTBR0_PAN) \
    $(wildcard include/config/ARM64_DEBUG_PRIORITY_MASKING) \
    $(wildcard include/config/ARM64_BTI_KERNEL) \
    $(wildcard include/config/ARM64_POE) \
    $(wildcard include/config/ARM64_PA_BITS) \
    $(wildcard include/config/ARM64_HW_AFDBM) \
    $(wildcard include/config/ARM64_AMU_EXTN) \
    $(wildcard include/config/ARM64_LPA2) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bug.h \
    $(wildcard include/config/GENERIC_BUG) \
    $(wildcard include/config/BUG_ON_DATA_CORRUPTION) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/bug.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/asm-bug.h \
    $(wildcard include/config/DEBUG_BUGVERBOSE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/bug.h \
    $(wildcard include/config/BUG) \
    $(wildcard include/config/GENERIC_BUG_RELATIVE_POINTERS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/instrumentation.h \
    $(wildcard include/config/NOINSTR_VALIDATION) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/once_lite.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/panic.h \
    $(wildcard include/config/PANIC_TIMEOUT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/printk.h \
    $(wildcard include/config/MESSAGE_LOGLEVEL_DEFAULT) \
    $(wildcard include/config/CONSOLE_LOGLEVEL_DEFAULT) \
    $(wildcard include/config/CONSOLE_LOGLEVEL_QUIET) \
    $(wildcard include/config/EARLY_PRINTK) \
    $(wildcard include/config/PRINTK) \
    $(wildcard include/config/PRINTK_INDEX) \
    $(wildcard include/config/DYNAMIC_DEBUG) \
    $(wildcard include/config/DYNAMIC_DEBUG_CORE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kern_levels.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ratelimit_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/spinlock_types_raw.h \
    $(wildcard include/config/DEBUG_SPINLOCK) \
    $(wildcard include/config/DEBUG_LOCK_ALLOC) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/spinlock_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/qspinlock_types.h \
    $(wildcard include/config/NR_CPUS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/qrwlock_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/lockdep_types.h \
    $(wildcard include/config/PROVE_RAW_LOCK_NESTING) \
    $(wildcard include/config/LOCKDEP) \
    $(wildcard include/config/LOCK_STAT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kernel.h \
    $(wildcard include/config/PREEMPT_VOLUNTARY_BUILD) \
    $(wildcard include/config/PREEMPT_DYNAMIC) \
    $(wildcard include/config/HAVE_PREEMPT_DYNAMIC_CALL) \
    $(wildcard include/config/HAVE_PREEMPT_DYNAMIC_KEY) \
    $(wildcard include/config/PREEMPT_) \
    $(wildcard include/config/DEBUG_ATOMIC_SLEEP) \
    $(wildcard include/config/PROVE_LOCKING) \
    $(wildcard include/config/TRACING) \
    $(wildcard include/config/FTRACE_MCOUNT_RECORD) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/container_of.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/hex.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kstrtox.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/log2.h \
    $(wildcard include/config/ARCH_HAS_ILOG2_U32) \
    $(wildcard include/config/ARCH_HAS_ILOG2_U64) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/minmax.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sprintf.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/static_call_types.h \
    $(wildcard include/config/HAVE_STATIC_CALL) \
    $(wildcard include/config/HAVE_STATIC_CALL_INLINE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/instruction_pointer.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/wordpart.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cpumask.h \
    $(wildcard include/config/FORCE_NR_CPUS) \
    $(wildcard include/config/HOTPLUG_CPU) \
    $(wildcard include/config/DEBUG_PER_CPU_MAPS) \
    $(wildcard include/config/CPUMASK_OFFSTACK) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cpumask_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/threads.h \
    $(wildcard include/config/BASE_SMALL) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/gfp_types.h \
    $(wildcard include/config/SLAB_OBJ_EXT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/numa.h \
    $(wildcard include/config/NODES_SHIFT) \
    $(wildcard include/config/NUMA_KEEP_MEMINFO) \
    $(wildcard include/config/NUMA) \
    $(wildcard include/config/HAVE_ARCH_NODE_DEV_GROUP) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/sparsemem.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/pgtable-prot.h \
    $(wildcard include/config/HAVE_ARCH_USERFAULTFD_WP) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/memory.h \
    $(wildcard include/config/ARM64_VA_BITS) \
    $(wildcard include/config/KASAN_SHADOW_OFFSET) \
    $(wildcard include/config/VMAP_STACK) \
    $(wildcard include/config/RANDOMIZE_BASE) \
    $(wildcard include/config/DEBUG_VIRTUAL) \
    $(wildcard include/config/EFI) \
    $(wildcard include/config/ARM_GIC_V3_ITS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sizes.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/page-def.h \
    $(wildcard include/config/PAGE_SHIFT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mmdebug.h \
    $(wildcard include/config/DEBUG_VM) \
    $(wildcard include/config/DEBUG_VM_IRQSOFF) \
    $(wildcard include/config/DEBUG_VM_PGFLAGS) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/boot.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/sections.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/sections.h \
    $(wildcard include/config/HAVE_FUNCTION_DESCRIPTORS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/memory_model.h \
    $(wildcard include/config/FLATMEM) \
    $(wildcard include/config/SPARSEMEM_VMEMMAP) \
    $(wildcard include/config/SPARSEMEM) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pfn.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/pgtable-hwdef.h \
    $(wildcard include/config/PGTABLE_LEVELS) \
    $(wildcard include/config/ARM64_CONT_PTE_SHIFT) \
    $(wildcard include/config/ARM64_CONT_PMD_SHIFT) \
    $(wildcard include/config/ARM64_VA_BITS_52) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/pgtable-types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/percpu.h \
    $(wildcard include/config/MEM_ALLOC_PROFILING) \
    $(wildcard include/config/RANDOM_KMALLOC_CACHES) \
    $(wildcard include/config/PAGE_SIZE_4KB) \
    $(wildcard include/config/NEED_PER_CPU_PAGE_FIRST_CHUNK) \
    $(wildcard include/config/HAVE_SETUP_PER_CPU_AREA) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/alloc_tag.h \
    $(wildcard include/config/MEM_ALLOC_PROFILING_DEBUG) \
    $(wildcard include/config/MEM_ALLOC_PROFILING_ENABLED_BY_DEFAULT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/codetag.h \
    $(wildcard include/config/CODE_TAGGING) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/preempt.h \
    $(wildcard include/config/PREEMPT_RT) \
    $(wildcard include/config/PREEMPT_COUNT) \
    $(wildcard include/config/DEBUG_PREEMPT) \
    $(wildcard include/config/TRACE_PREEMPT_TOGGLE) \
    $(wildcard include/config/PREEMPTION) \
    $(wildcard include/config/PREEMPT_NOTIFIERS) \
    $(wildcard include/config/PREEMPT_NONE) \
    $(wildcard include/config/PREEMPT_VOLUNTARY) \
    $(wildcard include/config/PREEMPT) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/preempt.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/thread_info.h \
    $(wildcard include/config/THREAD_INFO_IN_TASK) \
    $(wildcard include/config/GENERIC_ENTRY) \
    $(wildcard include/config/HAVE_ARCH_WITHIN_STACK_FRAMES) \
    $(wildcard include/config/SH) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/restart_block.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/current.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/thread_info.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/stack_pointer.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/percpu.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/percpu.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/percpu-defs.h \
    $(wildcard include/config/DEBUG_FORCE_WEAK_PER_CPU) \
    $(wildcard include/config/AMD_MEM_ENCRYPT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/smp.h \
    $(wildcard include/config/UP_LATE_INIT) \
    $(wildcard include/config/CSD_LOCK_WAIT_DEBUG) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/list.h \
    $(wildcard include/config/LIST_HARDENED) \
    $(wildcard include/config/DEBUG_LIST) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/poison.h \
    $(wildcard include/config/ILLEGAL_POINTER_VALUE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/smp_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/llist.h \
    $(wildcard include/config/ARCH_HAVE_NMI_SAFE_CMPXCHG) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/smp.h \
    $(wildcard include/config/ARM64_ACPI_PARKING_PROTOCOL) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/irqflags.h \
    $(wildcard include/config/TRACE_IRQFLAGS) \
    $(wildcard include/config/IRQSOFF_TRACER) \
    $(wildcard include/config/PREEMPT_TRACER) \
    $(wildcard include/config/DEBUG_IRQFLAGS) \
    $(wildcard include/config/TRACE_IRQFLAGS_SUPPORT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/irqflags_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/irqflags.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/ptrace.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/ptrace.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/sve_context.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/irqchip/arm-gic-v3-prio.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched.h \
    $(wildcard include/config/VIRT_CPU_ACCOUNTING_NATIVE) \
    $(wildcard include/config/SCHED_INFO) \
    $(wildcard include/config/SCHEDSTATS) \
    $(wildcard include/config/SCHED_CORE) \
    $(wildcard include/config/FAIR_GROUP_SCHED) \
    $(wildcard include/config/RT_GROUP_SCHED) \
    $(wildcard include/config/RT_MUTEXES) \
    $(wildcard include/config/UCLAMP_TASK) \
    $(wildcard include/config/UCLAMP_BUCKETS_COUNT) \
    $(wildcard include/config/KMAP_LOCAL) \
    $(wildcard include/config/SCHED_CLASS_EXT) \
    $(wildcard include/config/CGROUP_SCHED) \
    $(wildcard include/config/BLK_DEV_IO_TRACE) \
    $(wildcard include/config/PREEMPT_RCU) \
    $(wildcard include/config/TASKS_RCU) \
    $(wildcard include/config/TASKS_TRACE_RCU) \
    $(wildcard include/config/MEMCG_V1) \
    $(wildcard include/config/LRU_GEN) \
    $(wildcard include/config/COMPAT_BRK) \
    $(wildcard include/config/CGROUPS) \
    $(wildcard include/config/BLK_CGROUP) \
    $(wildcard include/config/PSI) \
    $(wildcard include/config/PAGE_OWNER) \
    $(wildcard include/config/EVENTFD) \
    $(wildcard include/config/ARCH_HAS_CPU_PASID) \
    $(wildcard include/config/CPU_SUP_INTEL) \
    $(wildcard include/config/TASK_DELAY_ACCT) \
    $(wildcard include/config/STACKPROTECTOR) \
    $(wildcard include/config/ARCH_HAS_SCALED_CPUTIME) \
    $(wildcard include/config/VIRT_CPU_ACCOUNTING_GEN) \
    $(wildcard include/config/NO_HZ_FULL) \
    $(wildcard include/config/POSIX_CPUTIMERS) \
    $(wildcard include/config/POSIX_CPU_TIMERS_TASK_WORK) \
    $(wildcard include/config/KEYS) \
    $(wildcard include/config/SYSVIPC) \
    $(wildcard include/config/DETECT_HUNG_TASK) \
    $(wildcard include/config/IO_URING) \
    $(wildcard include/config/AUDIT) \
    $(wildcard include/config/AUDITSYSCALL) \
    $(wildcard include/config/DEBUG_MUTEXES) \
    $(wildcard include/config/UBSAN) \
    $(wildcard include/config/UBSAN_TRAP) \
    $(wildcard include/config/COMPACTION) \
    $(wildcard include/config/TASK_XACCT) \
    $(wildcard include/config/CPUSETS) \
    $(wildcard include/config/X86_CPU_RESCTRL) \
    $(wildcard include/config/FUTEX) \
    $(wildcard include/config/PERF_EVENTS) \
    $(wildcard include/config/NUMA_BALANCING) \
    $(wildcard include/config/RSEQ) \
    $(wildcard include/config/SCHED_MM_CID) \
    $(wildcard include/config/FAULT_INJECTION) \
    $(wildcard include/config/LATENCYTOP) \
    $(wildcard include/config/KUNIT) \
    $(wildcard include/config/FUNCTION_GRAPH_TRACER) \
    $(wildcard include/config/MEMCG) \
    $(wildcard include/config/UPROBES) \
    $(wildcard include/config/BCACHE) \
    $(wildcard include/config/LIVEPATCH) \
    $(wildcard include/config/SECURITY) \
    $(wildcard include/config/BPF_SYSCALL) \
    $(wildcard include/config/GCC_PLUGIN_STACKLEAK) \
    $(wildcard include/config/RANDOMIZE_KSTACK_OFFSET) \
    $(wildcard include/config/X86_MCE) \
    $(wildcard include/config/KRETPROBES) \
    $(wildcard include/config/RETHOOK) \
    $(wildcard include/config/ARCH_HAS_PARANOID_L1D_FLUSH) \
    $(wildcard include/config/RV) \
    $(wildcard include/config/USER_EVENTS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/sched.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/processor.h \
    $(wildcard include/config/KUSER_HELPERS) \
    $(wildcard include/config/ARM64_FORCE_52BIT) \
    $(wildcard include/config/HAVE_HW_BREAKPOINT) \
    $(wildcard include/config/ARM64_TAGGED_ADDR_ABI) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/processor.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/vdso/processor.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/hw_breakpoint.h \
    $(wildcard include/config/CPU_PM) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/virt.h \
    $(wildcard include/config/KVM) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/kasan.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/mte-kasan.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/pointer_auth.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/prctl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/random.h \
    $(wildcard include/config/VMGENID) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/random.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/ioctl.h \
  arch/arm64/include/generated/uapi/asm/ioctl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/ioctl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/ioctl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/irqnr.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/irqnr.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/prandom.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/once.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/spectre.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/fpsimd.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/sigcontext.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pid_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sem_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/shm.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/page.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/personality.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/personality.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/getorder.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/shmparam.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/shmparam.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kmsan_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mutex_types.h \
    $(wildcard include/config/MUTEX_SPIN_ON_OWNER) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/osq_lock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/spinlock_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rwlock_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/plist_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/hrtimer_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/timerqueue_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rbtree_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/timer_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/seccomp_types.h \
    $(wildcard include/config/SECCOMP) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/nodemask_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/refcount_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/resource.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/resource.h \
  arch/arm64/include/generated/uapi/asm/resource.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/resource.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/resource.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/latencytop.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/prio.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/signal_types.h \
    $(wildcard include/config/OLD_SIGACTION) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/signal.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/signal.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/signal.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/signal.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/signal.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/signal-defs.h \
  arch/arm64/include/generated/uapi/asm/siginfo.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/siginfo.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/syscall_user_dispatch_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mm_types_task.h \
    $(wildcard include/config/ARCH_WANT_BATCHED_UNMAP_TLB_FLUSH) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/tlbbatch.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netdevice_xmit.h \
    $(wildcard include/config/NET_ACT_MIRRED) \
    $(wildcard include/config/NET_EGRESS) \
    $(wildcard include/config/NETFILTER) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/task_io_accounting.h \
    $(wildcard include/config/TASK_IO_ACCOUNTING) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/posix-timers_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/rseq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/seqlock_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kcsan.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rv.h \
    $(wildcard include/config/RV_REACTORS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/livepatch_sched.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/uidgid_types.h \
  arch/arm64/include/generated/asm/kmap_size.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/kmap_size.h \
    $(wildcard include/config/DEBUG_KMAP_LOCAL) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/ext.h \
    $(wildcard include/config/EXT_GROUP_SCHED) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/spinlock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bottom_half.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/lockdep.h \
    $(wildcard include/config/DEBUG_LOCKING_API_SELFTESTS) \
  arch/arm64/include/generated/asm/mmiowb.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/mmiowb.h \
    $(wildcard include/config/MMIOWB) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/spinlock.h \
  arch/arm64/include/generated/asm/qspinlock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/qspinlock.h \
  arch/arm64/include/generated/asm/qrwlock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/qrwlock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rwlock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/spinlock_api_smp.h \
    $(wildcard include/config/INLINE_SPIN_LOCK) \
    $(wildcard include/config/INLINE_SPIN_LOCK_BH) \
    $(wildcard include/config/INLINE_SPIN_LOCK_IRQ) \
    $(wildcard include/config/INLINE_SPIN_LOCK_IRQSAVE) \
    $(wildcard include/config/INLINE_SPIN_TRYLOCK) \
    $(wildcard include/config/INLINE_SPIN_TRYLOCK_BH) \
    $(wildcard include/config/UNINLINE_SPIN_UNLOCK) \
    $(wildcard include/config/INLINE_SPIN_UNLOCK_BH) \
    $(wildcard include/config/INLINE_SPIN_UNLOCK_IRQ) \
    $(wildcard include/config/INLINE_SPIN_UNLOCK_IRQRESTORE) \
    $(wildcard include/config/GENERIC_LOCKBREAK) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rwlock_api_smp.h \
    $(wildcard include/config/INLINE_READ_LOCK) \
    $(wildcard include/config/INLINE_WRITE_LOCK) \
    $(wildcard include/config/INLINE_READ_LOCK_BH) \
    $(wildcard include/config/INLINE_WRITE_LOCK_BH) \
    $(wildcard include/config/INLINE_READ_LOCK_IRQ) \
    $(wildcard include/config/INLINE_WRITE_LOCK_IRQ) \
    $(wildcard include/config/INLINE_READ_LOCK_IRQSAVE) \
    $(wildcard include/config/INLINE_WRITE_LOCK_IRQSAVE) \
    $(wildcard include/config/INLINE_READ_TRYLOCK) \
    $(wildcard include/config/INLINE_WRITE_TRYLOCK) \
    $(wildcard include/config/INLINE_READ_UNLOCK) \
    $(wildcard include/config/INLINE_WRITE_UNLOCK) \
    $(wildcard include/config/INLINE_READ_UNLOCK_BH) \
    $(wildcard include/config/INLINE_WRITE_UNLOCK_BH) \
    $(wildcard include/config/INLINE_READ_UNLOCK_IRQ) \
    $(wildcard include/config/INLINE_WRITE_UNLOCK_IRQ) \
    $(wildcard include/config/INLINE_READ_UNLOCK_IRQRESTORE) \
    $(wildcard include/config/INLINE_WRITE_UNLOCK_IRQRESTORE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/clocksource/arm_arch_timer.h \
    $(wildcard include/config/ARM_ARCH_TIMER) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/timecounter.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/timex.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/time32.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/time.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/stat.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/stat.h \
  arch/arm64/include/generated/uapi/asm/stat.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/stat.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/compat.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/compat.h \
    $(wildcard include/config/COMPAT_FOR_U64_ALIGNMENT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/task_stack.h \
    $(wildcard include/config/STACK_GROWSUP) \
    $(wildcard include/config/DEBUG_STACK_USAGE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/magic.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/refcount.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kasan.h \
    $(wildcard include/config/KASAN_STACK) \
    $(wildcard include/config/KASAN_VMALLOC) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/stat.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/uidgid.h \
    $(wildcard include/config/MULTIUSER) \
    $(wildcard include/config/USER_NS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/highuid.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sem.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/sem.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ipc.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rhashtable-types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mutex.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/debug_locks.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/workqueue_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/ipc.h \
  arch/arm64/include/generated/uapi/asm/ipcbuf.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/ipcbuf.h \
  arch/arm64/include/generated/uapi/asm/sembuf.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/sembuf.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/socket.h \
    $(wildcard include/config/PROC_FS) \
  arch/arm64/include/generated/uapi/asm/socket.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/socket.h \
  arch/arm64/include/generated/uapi/asm/sockios.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/sockios.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/sockios.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/uio.h \
    $(wildcard include/config/ARCH_HAS_COPY_MC) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mm_types.h \
    $(wildcard include/config/HAVE_ALIGNED_STRUCT_PAGE) \
    $(wildcard include/config/HUGETLB_PMD_PAGE_TABLE_SHARING) \
    $(wildcard include/config/USERFAULTFD) \
    $(wildcard include/config/ANON_VMA_NAME) \
    $(wildcard include/config/PER_VMA_LOCK) \
    $(wildcard include/config/SWAP) \
    $(wildcard include/config/HAVE_ARCH_COMPAT_MMAP_BASES) \
    $(wildcard include/config/MEMBARRIER) \
    $(wildcard include/config/AIO) \
    $(wildcard include/config/MMU_NOTIFIER) \
    $(wildcard include/config/TRANSPARENT_HUGEPAGE) \
    $(wildcard include/config/SPLIT_PMD_PTLOCKS) \
    $(wildcard include/config/HUGETLB_PAGE) \
    $(wildcard include/config/IOMMU_MM_DATA) \
    $(wildcard include/config/KSM) \
    $(wildcard include/config/LRU_GEN_WALKS_MMU) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/auxvec.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/auxvec.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/auxvec.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kref.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rbtree.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rcupdate.h \
    $(wildcard include/config/TINY_RCU) \
    $(wildcard include/config/RCU_STRICT_GRACE_PERIOD) \
    $(wildcard include/config/RCU_LAZY) \
    $(wildcard include/config/TASKS_RCU_GENERIC) \
    $(wildcard include/config/RCU_STALL_COMMON) \
    $(wildcard include/config/KVM_XFER_TO_GUEST_WORK) \
    $(wildcard include/config/RCU_NOCB_CPU) \
    $(wildcard include/config/TASKS_RUDE_RCU) \
    $(wildcard include/config/TREE_RCU) \
    $(wildcard include/config/DEBUG_OBJECTS_RCU_HEAD) \
    $(wildcard include/config/PROVE_RCU) \
    $(wildcard include/config/ARCH_WEAK_RELEASE_ACQUIRE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/context_tracking_irq.h \
    $(wildcard include/config/CONTEXT_TRACKING_IDLE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rcutree.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/maple_tree.h \
    $(wildcard include/config/MAPLE_RCU_DISABLED) \
    $(wildcard include/config/DEBUG_MAPLE_TREE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rwsem.h \
    $(wildcard include/config/RWSEM_SPIN_ON_OWNER) \
    $(wildcard include/config/DEBUG_RWSEMS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/completion.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/swait.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/wait.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/uprobes.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/uprobes.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/debug-monitors.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/esr.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/probes.h \
    $(wildcard include/config/KPROBES) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/page-flags-layout.h \
  include/generated/bounds.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/workqueue.h \
    $(wildcard include/config/DEBUG_OBJECTS_WORK) \
    $(wildcard include/config/FREEZER) \
    $(wildcard include/config/SYSFS) \
    $(wildcard include/config/WQ_WATCHDOG) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/timer.h \
    $(wildcard include/config/DEBUG_OBJECTS_TIMERS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ktime.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/jiffies.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/jiffies.h \
  include/generated/timeconst.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/ktime.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/timekeeping.h \
    $(wildcard include/config/GENERIC_CMOS_UPDATE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/clocksource_ids.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/debugobjects.h \
    $(wildcard include/config/DEBUG_OBJECTS) \
    $(wildcard include/config/DEBUG_OBJECTS_FREE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/seqlock.h \
    $(wildcard include/config/CC_IS_GCC) \
    $(wildcard include/config/GCC_VERSION) \
    $(wildcard include/config/UBSAN_ALIGNMENT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/percpu_counter.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/mmu.h \
    $(wildcard include/config/ARM64_E0PD) \
    $(wildcard include/config/CAVIUM_ERRATUM_27456) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/uio.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/socket.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/if.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/libc-compat.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/hdlc/ioctl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/fs.h \
    $(wildcard include/config/FANOTIFY_ACCESS_PERMISSIONS) \
    $(wildcard include/config/READ_ONLY_THP_FOR_FS) \
    $(wildcard include/config/FS_POSIX_ACL) \
    $(wildcard include/config/CGROUP_WRITEBACK) \
    $(wildcard include/config/IMA) \
    $(wildcard include/config/FILE_LOCKING) \
    $(wildcard include/config/FSNOTIFY) \
    $(wildcard include/config/FS_ENCRYPTION) \
    $(wildcard include/config/FS_VERITY) \
    $(wildcard include/config/EPOLL) \
    $(wildcard include/config/UNICODE) \
    $(wildcard include/config/QUOTA) \
    $(wildcard include/config/FS_DAX) \
    $(wildcard include/config/BLOCK) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/wait_bit.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kdev_t.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/kdev_t.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dcache.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rculist.h \
    $(wildcard include/config/PROVE_RCU_LIST) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rculist_bl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/list_bl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bit_spinlock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/lockref.h \
    $(wildcard include/config/ARCH_USE_CMPXCHG_LOCKREF) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/stringhash.h \
    $(wildcard include/config/DCACHE_WORD_ACCESS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/hash.h \
    $(wildcard include/config/HAVE_ARCH_HASH) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/path.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/list_lru.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/nodemask.h \
    $(wildcard include/config/HIGHMEM) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/shrinker.h \
    $(wildcard include/config/SHRINKER_DEBUG) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/xarray.h \
    $(wildcard include/config/XARRAY_MULTI) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/gfp.h \
    $(wildcard include/config/ZONE_DMA) \
    $(wildcard include/config/ZONE_DMA32) \
    $(wildcard include/config/ZONE_DEVICE) \
    $(wildcard include/config/CONTIG_ALLOC) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mmzone.h \
    $(wildcard include/config/ARCH_FORCE_MAX_ORDER) \
    $(wildcard include/config/CMA) \
    $(wildcard include/config/MEMORY_ISOLATION) \
    $(wildcard include/config/ZSMALLOC) \
    $(wildcard include/config/UNACCEPTED_MEMORY) \
    $(wildcard include/config/IOMMU_SUPPORT) \
    $(wildcard include/config/LRU_GEN_STATS) \
    $(wildcard include/config/MEMORY_FAILURE) \
    $(wildcard include/config/PAGE_EXTENSION) \
    $(wildcard include/config/DEFERRED_STRUCT_PAGE_INIT) \
    $(wildcard include/config/HAVE_MEMORYLESS_NODES) \
    $(wildcard include/config/SPARSEMEM_EXTREME) \
    $(wildcard include/config/HAVE_ARCH_PFN_VALID) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/list_nulls.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pageblock-flags.h \
    $(wildcard include/config/HUGETLB_PAGE_SIZE_VARIABLE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/page-flags.h \
    $(wildcard include/config/PAGE_IDLE_FLAG) \
    $(wildcard include/config/ARCH_USES_PG_ARCH_2) \
    $(wildcard include/config/ARCH_USES_PG_ARCH_3) \
    $(wildcard include/config/HUGETLB_PAGE_OPTIMIZE_VMEMMAP) \
    $(wildcard include/config/DEBUG_KMAP_LOCAL_FORCE_MAP) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/local_lock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/local_lock_internal.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/zswap.h \
    $(wildcard include/config/ZSWAP) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/memory_hotplug.h \
    $(wildcard include/config/ARCH_HAS_ADD_PAGES) \
    $(wildcard include/config/MEMORY_HOTREMOVE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/notifier.h \
    $(wildcard include/config/TREE_SRCU) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/srcu.h \
    $(wildcard include/config/TINY_SRCU) \
    $(wildcard include/config/NEED_SRCU_NMI_SAFE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rcu_segcblist.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/srcutree.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rcu_node_tree.h \
    $(wildcard include/config/RCU_FANOUT) \
    $(wildcard include/config/RCU_FANOUT_LEAF) \
  arch/arm64/include/generated/asm/mmzone.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/mmzone.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/topology.h \
    $(wildcard include/config/USE_PERCPU_NUMA_NODE_ID) \
    $(wildcard include/config/SCHED_SMT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/arch_topology.h \
    $(wildcard include/config/GENERIC_ARCH_TOPOLOGY) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/topology.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/numa.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/numa.h \
    $(wildcard include/config/NUMA_EMU) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/topology.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/mm.h \
    $(wildcard include/config/MMU_LAZY_TLB_REFCOUNT) \
    $(wildcard include/config/ARCH_HAS_MEMBARRIER_CALLBACKS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sync_core.h \
    $(wildcard include/config/ARCH_HAS_SYNC_CORE_BEFORE_USERMODE) \
    $(wildcard include/config/ARCH_HAS_PREPARE_SYNC_CORE_CMD) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/coredump.h \
    $(wildcard include/config/CORE_DUMP_DEFAULT_ELF_HEADERS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/radix-tree.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pid.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/capability.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/capability.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/semaphore.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/fcntl.h \
    $(wildcard include/config/ARCH_32BIT_OFF_T) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/fcntl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi/asm/fcntl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/asm-generic/fcntl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/openat2.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/migrate_mode.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/percpu-rwsem.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rcuwait.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/signal.h \
    $(wildcard include/config/SCHED_AUTOGROUP) \
    $(wildcard include/config/BSD_PROCESS_ACCT) \
    $(wildcard include/config/TASKSTATS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/signal.h \
    $(wildcard include/config/DYNAMIC_SIGFRAME) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/jobctl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/task.h \
    $(wildcard include/config/HAVE_EXIT_THREAD) \
    $(wildcard include/config/ARCH_WANTS_DYNAMIC_TASK_STRUCT) \
    $(wildcard include/config/HAVE_ARCH_THREAD_STRUCT_WHITELIST) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/uaccess.h \
    $(wildcard include/config/ARCH_HAS_SUBPAGE_FAULTS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/fault-inject-usercopy.h \
    $(wildcard include/config/FAULT_INJECTION_USERCOPY) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/nospec.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/uaccess.h \
    $(wildcard include/config/CC_HAS_ASM_GOTO_OUTPUT) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/kernel-pgtable.h \
    $(wildcard include/config/RELOCATABLE) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/asm-extable.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/mte.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/extable.h \
    $(wildcard include/config/BPF_JIT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/access_ok.h \
    $(wildcard include/config/ALTERNATE_USER_ADDRESS_SPACE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cred.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/key.h \
    $(wildcard include/config/KEY_NOTIFICATIONS) \
    $(wildcard include/config/NET) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sysctl.h \
    $(wildcard include/config/SYSCTL) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/sysctl.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/assoc_array.h \
    $(wildcard include/config/ASSOCIATIVE_ARRAY) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/user.h \
    $(wildcard include/config/VFIO_PCI_ZDEV_KVM) \
    $(wildcard include/config/IOMMUFD) \
    $(wildcard include/config/SECRETMEM) \
    $(wildcard include/config/WATCH_QUEUE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ratelimit.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/posix-timers.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/alarmtimer.h \
    $(wildcard include/config/RTC_CLASS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/hrtimer.h \
    $(wildcard include/config/HIGH_RES_TIMERS) \
    $(wildcard include/config/TIME_LOW_RES) \
    $(wildcard include/config/TIMERFD) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/hrtimer_defs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/timerqueue.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rcu_sync.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/delayed_call.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/uuid.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/errseq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ioprio.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/rt.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/iocontext.h \
    $(wildcard include/config/BLK_ICQ) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/ioprio.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/fs_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mount.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mnt_idmapping.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/slab.h \
    $(wildcard include/config/FAILSLAB) \
    $(wildcard include/config/KFENCE) \
    $(wildcard include/config/SLUB_TINY) \
    $(wildcard include/config/SLUB_DEBUG) \
    $(wildcard include/config/SLAB_FREELIST_HARDENED) \
    $(wildcard include/config/SLAB_BUCKETS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/percpu-refcount.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rw_hint.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/fs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/quota.h \
    $(wildcard include/config/QUOTA_NETLINK_INTERFACE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/dqblk_xfs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dqblk_v1.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dqblk_v2.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dqblk_qtree.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/projid.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/quota.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/aio_abi.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/unistd.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/unistd.h \
  arch/arm64/include/generated/uapi/asm/unistd_64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/syscall_wrapper.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/if_ether.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/skbuff.h \
    $(wildcard include/config/NF_CONNTRACK) \
    $(wildcard include/config/BRIDGE_NETFILTER) \
    $(wildcard include/config/NET_TC_SKB_EXT) \
    $(wildcard include/config/MAX_SKB_FRAGS) \
    $(wildcard include/config/NET_SOCK_MSG) \
    $(wildcard include/config/SKB_EXTENSIONS) \
    $(wildcard include/config/NET_XGRESS) \
    $(wildcard include/config/WIRELESS) \
    $(wildcard include/config/IPV6_NDISC_NODETYPE) \
    $(wildcard include/config/IP_VS) \
    $(wildcard include/config/NETFILTER_XT_TARGET_TRACE) \
    $(wildcard include/config/NF_TABLES) \
    $(wildcard include/config/NET_SWITCHDEV) \
    $(wildcard include/config/NET_REDIRECT) \
    $(wildcard include/config/SKB_DECRYPTED) \
    $(wildcard include/config/IP_SCTP) \
    $(wildcard include/config/NET_SCHED) \
    $(wildcard include/config/NET_RX_BUSY_POLL) \
    $(wildcard include/config/XPS) \
    $(wildcard include/config/NETWORK_SECMARK) \
    $(wildcard include/config/DEBUG_NET) \
    $(wildcard include/config/TRACEPOINTS) \
    $(wildcard include/config/HAVE_EFFICIENT_UNALIGNED_ACCESS) \
    $(wildcard include/config/NETWORK_PHY_TIMESTAMPING) \
    $(wildcard include/config/XFRM) \
    $(wildcard include/config/MPTCP) \
    $(wildcard include/config/MCTP_FLOWS) \
    $(wildcard include/config/PAGE_POOL) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bvec.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/highmem.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cacheflush.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/cacheflush.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kgdb.h \
    $(wildcard include/config/HAVE_ARCH_KGDB) \
    $(wildcard include/config/KGDB) \
    $(wildcard include/config/SERIAL_KGDB_NMI) \
    $(wildcard include/config/KGDB_HONOUR_BLOCKLIST) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kprobes.h \
    $(wildcard include/config/KRETPROBE_ON_RETHOOK) \
    $(wildcard include/config/OPTPROBES) \
    $(wildcard include/config/KPROBES_ON_FTRACE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ftrace.h \
    $(wildcard include/config/HAVE_FUNCTION_GRAPH_FREGS) \
    $(wildcard include/config/FUNCTION_TRACER) \
    $(wildcard include/config/DYNAMIC_FTRACE) \
    $(wildcard include/config/HAVE_DYNAMIC_FTRACE_WITH_ARGS) \
    $(wildcard include/config/HAVE_FTRACE_REGS_HAVING_PT_REGS) \
    $(wildcard include/config/DYNAMIC_FTRACE_WITH_REGS) \
    $(wildcard include/config/DYNAMIC_FTRACE_WITH_ARGS) \
    $(wildcard include/config/DYNAMIC_FTRACE_WITH_DIRECT_CALLS) \
    $(wildcard include/config/STACK_TRACER) \
    $(wildcard include/config/DYNAMIC_FTRACE_WITH_CALL_OPS) \
    $(wildcard include/config/FRAME_POINTER) \
    $(wildcard include/config/FUNCTION_GRAPH_RETVAL) \
    $(wildcard include/config/FUNCTION_PROFILER) \
    $(wildcard include/config/FTRACE_SYSCALLS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/trace_recursion.h \
    $(wildcard include/config/FTRACE_RECORD_RECURSION) \
    $(wildcard include/config/FTRACE_VALIDATE_RCU_IS_WATCHING) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/interrupt.h \
    $(wildcard include/config/IRQ_FORCED_THREADING) \
    $(wildcard include/config/GENERIC_IRQ_PROBE) \
    $(wildcard include/config/IRQ_TIMINGS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/irqreturn.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/hardirq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/context_tracking_state.h \
    $(wildcard include/config/CONTEXT_TRACKING_USER) \
    $(wildcard include/config/CONTEXT_TRACKING) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ftrace_irq.h \
    $(wildcard include/config/HWLAT_TRACER) \
    $(wildcard include/config/OSNOISE_TRACER) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/vtime.h \
    $(wildcard include/config/VIRT_CPU_ACCOUNTING) \
    $(wildcard include/config/IRQ_TIME_ACCOUNTING) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/hardirq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/irq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/irq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/kvm_arm.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/hardirq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/irq.h \
    $(wildcard include/config/GENERIC_IRQ_EFFECTIVE_AFF_MASK) \
    $(wildcard include/config/GENERIC_IRQ_IPI) \
    $(wildcard include/config/IRQ_DOMAIN_HIERARCHY) \
    $(wildcard include/config/DEPRECATED_IRQ_CPU_ONOFFLINE) \
    $(wildcard include/config/GENERIC_IRQ_MIGRATION) \
    $(wildcard include/config/GENERIC_PENDING_IRQ) \
    $(wildcard include/config/HARDIRQS_SW_RESEND) \
    $(wildcard include/config/GENERIC_IRQ_LEGACY) \
    $(wildcard include/config/GENERIC_IRQ_CHIP) \
    $(wildcard include/config/GENERIC_IRQ_MULTI_HANDLER) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/irqhandler.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/io.h \
    $(wildcard include/config/HAS_IOPORT_MAP) \
    $(wildcard include/config/PCI) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/io.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pgtable.h \
    $(wildcard include/config/HIGHPTE) \
    $(wildcard include/config/ARCH_HAS_NONLEAF_PMD_YOUNG) \
    $(wildcard include/config/ARCH_HAS_HW_PTE_YOUNG) \
    $(wildcard include/config/GUP_GET_PXX_LOW_HIGH) \
    $(wildcard include/config/ARCH_WANT_PMD_MKWRITE) \
    $(wildcard include/config/HAVE_ARCH_TRANSPARENT_HUGEPAGE_PUD) \
    $(wildcard include/config/HAVE_ARCH_SOFT_DIRTY) \
    $(wildcard include/config/ARCH_ENABLE_THP_MIGRATION) \
    $(wildcard include/config/ARCH_HAS_PTE_DEVMAP) \
    $(wildcard include/config/HAVE_ARCH_HUGE_VMAP) \
    $(wildcard include/config/X86_ESPFIX64) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/pgtable.h \
    $(wildcard include/config/ARCH_SUPPORTS_PMD_PFNMAP) \
    $(wildcard include/config/ARCH_SUPPORTS_PUD_PFNMAP) \
    $(wildcard include/config/PAGE_TABLE_CHECK) \
    $(wildcard include/config/ARM64_CONTPTE) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/proc-fns.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/tlbflush.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mmu_notifier.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mmap_lock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/tracepoint-defs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/interval_tree.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/fixmap.h \
    $(wildcard include/config/ACPI_APEI_GHES) \
    $(wildcard include/config/ARM_SDE_INTERFACE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/fixmap.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/por.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/page_table_check.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/pgtable_uffd.h \
  arch/arm64/include/generated/asm/early_ioremap.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/early_ioremap.h \
    $(wildcard include/config/GENERIC_EARLY_IOREMAP) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/io.h \
    $(wildcard include/config/GENERIC_IOMAP) \
    $(wildcard include/config/TRACE_MMIO_ACCESS) \
    $(wildcard include/config/GENERIC_IOREMAP) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/pci_iomap.h \
    $(wildcard include/config/NO_GENERIC_PCI_IOPORT_MAP) \
    $(wildcard include/config/GENERIC_PCI_IOMAP) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/logic_pio.h \
    $(wildcard include/config/INDIRECT_PIO) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/fwnode.h \
  arch/arm64/include/generated/asm/irq_regs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/irq_regs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/irqdesc.h \
    $(wildcard include/config/GENERIC_IRQ_STAT_SNAPSHOT) \
    $(wildcard include/config/PM_SLEEP) \
    $(wildcard include/config/GENERIC_IRQ_DEBUGFS) \
    $(wildcard include/config/SPARSE_IRQ) \
    $(wildcard include/config/IRQ_DOMAIN) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kobject.h \
    $(wildcard include/config/UEVENT_HELPER) \
    $(wildcard include/config/DEBUG_KOBJECT_RELEASE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sysfs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kernfs.h \
    $(wildcard include/config/KERNFS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/idr.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kobject_ns.h \
  arch/arm64/include/generated/asm/hw_irq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/hw_irq.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/trace_clock.h \
  arch/arm64/include/generated/asm/trace_clock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/trace_clock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kallsyms.h \
    $(wildcard include/config/KALLSYMS_ALL) \
    $(wildcard include/config/KALLSYMS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/buildid.h \
    $(wildcard include/config/STACKTRACE_BUILD_ID) \
    $(wildcard include/config/VMCORE_INFO) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mm.h \
    $(wildcard include/config/HAVE_ARCH_MMAP_RND_BITS) \
    $(wildcard include/config/HAVE_ARCH_MMAP_RND_COMPAT_BITS) \
    $(wildcard include/config/MEM_SOFT_DIRTY) \
    $(wildcard include/config/ARCH_USES_HIGH_VMA_FLAGS) \
    $(wildcard include/config/ARCH_HAS_PKEYS) \
    $(wildcard include/config/ARCH_PKEY_BITS) \
    $(wildcard include/config/X86_USER_SHADOW_STACK) \
    $(wildcard include/config/X86) \
    $(wildcard include/config/PPC64) \
    $(wildcard include/config/PARISC) \
    $(wildcard include/config/SPARC64) \
    $(wildcard include/config/HAVE_ARCH_USERFAULTFD_MINOR) \
    $(wildcard include/config/PPC32) \
    $(wildcard include/config/SHMEM) \
    $(wildcard include/config/MIGRATION) \
    $(wildcard include/config/ARCH_HAS_GIGANTIC_PAGE) \
    $(wildcard include/config/ARCH_HAS_PTE_SPECIAL) \
    $(wildcard include/config/SPLIT_PTE_PTLOCKS) \
    $(wildcard include/config/DEBUG_VM_RB) \
    $(wildcard include/config/PAGE_POISONING) \
    $(wildcard include/config/INIT_ON_ALLOC_DEFAULT_ON) \
    $(wildcard include/config/INIT_ON_FREE_DEFAULT_ON) \
    $(wildcard include/config/DEBUG_PAGEALLOC) \
    $(wildcard include/config/ARCH_WANT_OPTIMIZE_DAX_VMEMMAP) \
    $(wildcard include/config/HUGETLBFS) \
    $(wildcard include/config/MAPPING_DIRTY_HELPERS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pgalloc_tag.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/range.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/page_ext.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/stacktrace.h \
    $(wildcard include/config/ARCH_STACKWALK) \
    $(wildcard include/config/STACKTRACE) \
    $(wildcard include/config/HAVE_RELIABLE_STACKTRACE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/page_ref.h \
    $(wildcard include/config/DEBUG_PAGE_REF) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/memremap.h \
    $(wildcard include/config/DEVICE_PRIVATE) \
    $(wildcard include/config/PCI_P2PDMA) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ioport.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/huge_mm.h \
    $(wildcard include/config/PGTABLE_HAS_HUGE_LEAVES) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/secretmem.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/vmstat.h \
    $(wildcard include/config/VM_EVENT_COUNTERS) \
    $(wildcard include/config/DEBUG_TLBFLUSH) \
    $(wildcard include/config/PER_VMA_LOCK_STATS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/vm_event_item.h \
    $(wildcard include/config/MEMORY_BALLOON) \
    $(wildcard include/config/BALLOON_COMPACTION) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/module.h \
    $(wildcard include/config/MODULES_TREE_LOOKUP) \
    $(wildcard include/config/ARCH_USES_CFI_TRAPS) \
    $(wildcard include/config/MODULE_SIG) \
    $(wildcard include/config/BPF_EVENTS) \
    $(wildcard include/config/DEBUG_INFO_BTF_MODULES) \
    $(wildcard include/config/EVENT_TRACING) \
    $(wildcard include/config/MODULE_UNLOAD) \
    $(wildcard include/config/MITIGATION_ITS) \
    $(wildcard include/config/CONSTRUCTORS) \
    $(wildcard include/config/FUNCTION_ERROR_INJECTION) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kmod.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/umh.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/elf.h \
    $(wildcard include/config/ARCH_HAVE_EXTRA_ELF_NOTES) \
    $(wildcard include/config/ARCH_USE_GNU_PROPERTY) \
    $(wildcard include/config/ARCH_HAVE_ELF_PROT) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/elf.h \
    $(wildcard include/config/COMPAT_VDSO) \
  arch/arm64/include/generated/asm/user.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/user.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/elf.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/elf-em.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/moduleparam.h \
    $(wildcard include/config/ALPHA) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rbtree_latch.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/error-injection.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/error-injection.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dynamic_debug.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/module.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/module.h \
    $(wildcard include/config/HAVE_MOD_ARCH_SPECIFIC) \
    $(wildcard include/config/MODULES_USE_ELF_REL) \
    $(wildcard include/config/MODULES_USE_ELF_RELA) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ptrace.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pid_namespace.h \
    $(wildcard include/config/MEMFD_CREATE) \
    $(wildcard include/config/PID_NS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/nsproxy.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ns_common.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/ptrace.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/seccomp.h \
    $(wildcard include/config/HAVE_ARCH_SECCOMP_FILTER) \
    $(wildcard include/config/SECCOMP_FILTER) \
    $(wildcard include/config/CHECKPOINT_RESTORE) \
    $(wildcard include/config/SECCOMP_CACHE_DEBUG) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/seccomp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/seccomp.h \
  arch/arm64/include/generated/asm/unistd_compat_32.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/seccomp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/ftrace.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ftrace_regs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/objpool.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rethook.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/kprobes.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/kprobes.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/kgdb.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/cacheflush.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kmsan.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dma-direction.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/highmem-internal.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/checksum.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/checksum.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/in6.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/in6.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/checksum.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dma-mapping.h \
    $(wildcard include/config/DMA_API_DEBUG) \
    $(wildcard include/config/HAS_DMA) \
    $(wildcard include/config/DMA_NEED_SYNC) \
    $(wildcard include/config/NEED_DMA_MAP_STATE) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/device.h \
    $(wildcard include/config/GENERIC_MSI_IRQ) \
    $(wildcard include/config/ENERGY_MODEL) \
    $(wildcard include/config/PINCTRL) \
    $(wildcard include/config/ARCH_HAS_DMA_OPS) \
    $(wildcard include/config/DMA_DECLARE_COHERENT) \
    $(wildcard include/config/DMA_CMA) \
    $(wildcard include/config/SWIOTLB) \
    $(wildcard include/config/SWIOTLB_DYNAMIC) \
    $(wildcard include/config/ARCH_HAS_SYNC_DMA_FOR_DEVICE) \
    $(wildcard include/config/ARCH_HAS_SYNC_DMA_FOR_CPU) \
    $(wildcard include/config/ARCH_HAS_SYNC_DMA_FOR_CPU_ALL) \
    $(wildcard include/config/DMA_OPS_BYPASS) \
    $(wildcard include/config/IOMMU_DMA) \
    $(wildcard include/config/DEVTMPFS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dev_printk.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/energy_model.h \
    $(wildcard include/config/SCHED_DEBUG) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/cpufreq.h \
    $(wildcard include/config/CPU_FREQ) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/topology.h \
    $(wildcard include/config/SCHED_CLUSTER) \
    $(wildcard include/config/SCHED_MC) \
    $(wildcard include/config/CPU_FREQ_GOV_SCHEDUTIL) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/idle.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sched/sd_flags.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/klist.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pm.h \
    $(wildcard include/config/VT_CONSOLE_SLEEP) \
    $(wildcard include/config/CXL_SUSPEND) \
    $(wildcard include/config/PM_CLK) \
    $(wildcard include/config/PM_GENERIC_DOMAINS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/device/bus.h \
    $(wildcard include/config/ACPI) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/device/class.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/device/devres.h \
    $(wildcard include/config/HAS_IOMEM) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/device/driver.h \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/device.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pm_wakeup.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/scatterlist.h \
    $(wildcard include/config/NEED_SG_DMA_LENGTH) \
    $(wildcard include/config/NEED_SG_DMA_FLAGS) \
    $(wildcard include/config/DEBUG_SG) \
    $(wildcard include/config/SGL_ALLOC) \
    $(wildcard include/config/ARCH_NO_SG_CHAIN) \
    $(wildcard include/config/SG_POOL) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netdev_features.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/flow_dissector.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/siphash.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/if_ether.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/pkt_cls.h \
    $(wildcard include/config/NET_CLS_ACT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/pkt_sched.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/if_packet.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/flow.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netfilter/nf_conntrack_common.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/netfilter/nf_conntrack_common.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/net_debug.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/dropreason-core.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netmem.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netlink.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/scm.h \
    $(wildcard include/config/UNIX) \
    $(wildcard include/config/SECURITY_NETWORK) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/net.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/sockptr.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/net.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/file.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/security.h \
    $(wildcard include/config/SECURITY_INFINIBAND) \
    $(wildcard include/config/SECURITY_NETWORK_XFRM) \
    $(wildcard include/config/SECURITY_PATH) \
    $(wildcard include/config/SECURITYFS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kernel_read_file.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bpf.h \
    $(wildcard include/config/CGROUP_BPF) \
    $(wildcard include/config/FINEIBT) \
    $(wildcard include/config/BPF_LSM) \
    $(wildcard include/config/BPF_JIT_ALWAYS_ON) \
    $(wildcard include/config/INET) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/bpf.h \
    $(wildcard include/config/BPF_LIRC_MODE2) \
    $(wildcard include/config/EFFICIENT_UNALIGNED_ACCESS) \
    $(wildcard include/config/CGROUP_NET_CLASSID) \
    $(wildcard include/config/IP_ROUTE_CLASSID) \
    $(wildcard include/config/BPF_KPROBE_OVERRIDE) \
    $(wildcard include/config/SOCK_CGROUP_DATA) \
    $(wildcard include/config/IPV6) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/bpf_common.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/filter.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bpfptr.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/btf.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bsearch.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/btf_ids.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/btf.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rcupdate_trace.h \
    $(wildcard include/config/TASKS_TRACE_RCU_READ_MB) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/static_call.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cpu.h \
    $(wildcard include/config/GENERIC_CPU_DEVICES) \
    $(wildcard include/config/PM_SLEEP_SMP) \
    $(wildcard include/config/PM_SLEEP_SMP_NONZERO_CPU) \
    $(wildcard include/config/ARCH_HAS_CPU_FINALIZE_INIT) \
    $(wildcard include/config/CPU_MITIGATIONS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/node.h \
    $(wildcard include/config/HMEM_REPORTING) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cpuhotplug.h \
    $(wildcard include/config/HOTPLUG_CORE_SYNC_DEAD) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cpuhplock.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cpu_smt.h \
    $(wildcard include/config/HOTPLUG_SMT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/memcontrol.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cgroup.h \
    $(wildcard include/config/DEBUG_CGROUP_REF) \
    $(wildcard include/config/CGROUP_CPUACCT) \
    $(wildcard include/config/CGROUP_DATA) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/cgroupstats.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/taskstats.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/seq_file.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/string_helpers.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ctype.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/string_choices.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/user_namespace.h \
    $(wildcard include/config/INOTIFY_USER) \
    $(wildcard include/config/FANOTIFY) \
    $(wildcard include/config/BINFMT_MISC) \
    $(wildcard include/config/PERSISTENT_KEYRINGS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kernel_stat.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cgroup-defs.h \
    $(wildcard include/config/CGROUP_NET_PRIO) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/u64_stats_sync.h \
  arch/arm64/include/generated/asm/local64.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/local64.h \
  arch/arm64/include/generated/asm/local.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/local.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bpf-cgroup-defs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/psi_types.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kthread.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cgroup_subsys.h \
    $(wildcard include/config/CGROUP_DEVICE) \
    $(wildcard include/config/CGROUP_FREEZER) \
    $(wildcard include/config/CGROUP_PERF) \
    $(wildcard include/config/CGROUP_HUGETLB) \
    $(wildcard include/config/CGROUP_PIDS) \
    $(wildcard include/config/CGROUP_RDMA) \
    $(wildcard include/config/CGROUP_MISC) \
    $(wildcard include/config/CGROUP_DEBUG) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cgroup_refcnt.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/page_counter.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/vmpressure.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/eventfd.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/eventfd.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/writeback.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/flex_proportions.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/backing-dev-defs.h \
    $(wildcard include/config/DEBUG_FS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/blk_types.h \
    $(wildcard include/config/FAIL_MAKE_REQUEST) \
    $(wildcard include/config/BLK_CGROUP_IOCOST) \
    $(wildcard include/config/BLK_INLINE_ENCRYPTION) \
    $(wildcard include/config/BLK_DEV_INTEGRITY) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/pagevec.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bio.h \
    $(wildcard include/config/BLK_DEV_ZONED) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/mempool.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/cfi.h \
    $(wildcard include/config/CFI_CLANG) \
  arch/arm64/include/generated/asm/cfi.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/cfi.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bpf_types.h \
    $(wildcard include/config/NETFILTER_BPF_LINK) \
    $(wildcard include/config/XDP_SOCKETS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/lsm.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/compat.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/netlink.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/ethtool.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/net_tstamp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/rfkill.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netdevice.h \
    $(wildcard include/config/DCB) \
    $(wildcard include/config/HYPERV_NET) \
    $(wildcard include/config/WLAN) \
    $(wildcard include/config/AX25) \
    $(wildcard include/config/MAC80211_MESH) \
    $(wildcard include/config/NET_IPIP) \
    $(wildcard include/config/NET_IPGRE) \
    $(wildcard include/config/IPV6_SIT) \
    $(wildcard include/config/IPV6_TUNNEL) \
    $(wildcard include/config/NETPOLL) \
    $(wildcard include/config/BQL) \
    $(wildcard include/config/RFS_ACCEL) \
    $(wildcard include/config/FCOE) \
    $(wildcard include/config/XFRM_OFFLOAD) \
    $(wildcard include/config/NET_POLL_CONTROLLER) \
    $(wildcard include/config/LIBFCOE) \
    $(wildcard include/config/NETFILTER_EGRESS) \
    $(wildcard include/config/WIRELESS_EXT) \
    $(wildcard include/config/NET_L3_MASTER_DEV) \
    $(wildcard include/config/TLS_DEVICE) \
    $(wildcard include/config/VLAN_8021Q) \
    $(wildcard include/config/NET_DSA) \
    $(wildcard include/config/TIPC) \
    $(wildcard include/config/ATALK) \
    $(wildcard include/config/IEEE802154) \
    $(wildcard include/config/6LOWPAN) \
    $(wildcard include/config/MPLS_ROUTING) \
    $(wildcard include/config/MCTP) \
    $(wildcard include/config/NETFILTER_INGRESS) \
    $(wildcard include/config/PCPU_DEV_REFCNT) \
    $(wildcard include/config/GARP) \
    $(wildcard include/config/MRP) \
    $(wildcard include/config/NET_DROP_MONITOR) \
    $(wildcard include/config/MACSEC) \
    $(wildcard include/config/DPLL) \
    $(wildcard include/config/DIMLIB) \
    $(wildcard include/config/RPS) \
    $(wildcard include/config/NET_FLOW_LIMIT) \
    $(wildcard include/config/NET_DEV_REFCNT_TRACKER) \
    $(wildcard include/config/ETHTOOL_NETLINK) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/delay.h \
  arch/arm64/include/generated/asm/delay.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/asm-generic/delay.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/prefetch.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/dynamic_queue_limits.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/net_namespace.h \
    $(wildcard include/config/NF_FLOW_TABLE) \
    $(wildcard include/config/IEEE802154_6LOWPAN) \
    $(wildcard include/config/WEXT_CORE) \
    $(wildcard include/config/MPLS) \
    $(wildcard include/config/CAN) \
    $(wildcard include/config/CRYPTO_USER) \
    $(wildcard include/config/SMC) \
    $(wildcard include/config/DEBUG_NET_SMALL_RTNL) \
    $(wildcard include/config/NET_NS) \
    $(wildcard include/config/NET_NS_REFCNT_TRACKER) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/core.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/mib.h \
    $(wildcard include/config/XFRM_STATISTICS) \
    $(wildcard include/config/TLS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/snmp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/snmp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/unix.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/packet.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/ipv4.h \
    $(wildcard include/config/IP_ROUTE_MULTIPATH) \
    $(wildcard include/config/IP_MULTIPLE_TABLES) \
    $(wildcard include/config/IP_MROUTE) \
    $(wildcard include/config/IP_MROUTE_MULTIPLE_TABLES) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/inet_frag.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/ipv6.h \
    $(wildcard include/config/IPV6_MULTIPLE_TABLES) \
    $(wildcard include/config/IPV6_SUBTREES) \
    $(wildcard include/config/IPV6_MROUTE) \
    $(wildcard include/config/IPV6_MROUTE_MULTIPLE_TABLES) \
    $(wildcard include/config/NF_DEFRAG_IPV6) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/dst_ops.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/icmpv6.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/nexthop.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/ieee802154_6lowpan.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/sctp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/netfilter.h \
    $(wildcard include/config/LWTUNNEL) \
    $(wildcard include/config/NETFILTER_FAMILY_ARP) \
    $(wildcard include/config/NETFILTER_FAMILY_BRIDGE) \
    $(wildcard include/config/NF_DEFRAG_IPV4) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netfilter_defs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/netfilter.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/in.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/in.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/conntrack.h \
    $(wildcard include/config/NF_CT_PROTO_DCCP) \
    $(wildcard include/config/NF_CT_PROTO_SCTP) \
    $(wildcard include/config/NF_CT_PROTO_GRE) \
    $(wildcard include/config/NF_CONNTRACK_EVENTS) \
    $(wildcard include/config/NF_CONNTRACK_LABELS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netfilter/nf_conntrack_tcp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/netfilter/nf_conntrack_tcp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netfilter/nf_conntrack_dccp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/netfilter/nf_conntrack_tuple_common.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/netfilter/nf_conntrack_sctp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/netfilter/nf_conntrack_sctp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/nftables.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/xfrm.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/xfrm.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/mpls.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/can.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/xdp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/smc.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/bpf.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netns/mctp.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/net_trackers.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ref_tracker.h \
    $(wildcard include/config/REF_TRACKER) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/stackdepot.h \
    $(wildcard include/config/STACKDEPOT) \
    $(wildcard include/config/STACKDEPOT_MAX_FRAMES) \
    $(wildcard include/config/STACKDEPOT_ALWAYS_INIT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/seq_file_net.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/netprio_cgroup.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/neighbour.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/netdevice.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/if_link.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/if_link.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/if_bonding.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/netdev.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/hashtable.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/debugfs.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/uapi/linux/nl80211.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/ieee80211.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/etherdevice.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/crc32.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/bitrev.h \
    $(wildcard include/config/HAVE_ARCH_BITREVERSE) \
  /workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/asm/bitrev.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/unaligned.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/unaligned/packed_struct.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/vdso/unaligned.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/rfkill.h \
    $(wildcard include/config/RFKILL) \
    $(wildcard include/config/RFKILL_LEDS) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/leds.h \
    $(wildcard include/config/LEDS_TRIGGERS) \
    $(wildcard include/config/LEDS_BRIGHTNESS_HW_CHANGED) \
    $(wildcard include/config/LEDS_TRIGGER_DISK) \
    $(wildcard include/config/LEDS_TRIGGER_MTD) \
    $(wildcard include/config/LEDS_TRIGGER_CAMERA) \
    $(wildcard include/config/LEDS_GPIO_REGISTER) \
    $(wildcard include/config/LEDS_TRIGGER_CPU) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/dt-bindings/leds/common.h \
  /workspace/scratch/kernel-system/linux-6.12.123/include/net/regulatory.h \

net/wireless/shipped-certs.o: $(deps_net/wireless/shipped-certs.o)

$(deps_net/wireless/shipped-certs.o):
