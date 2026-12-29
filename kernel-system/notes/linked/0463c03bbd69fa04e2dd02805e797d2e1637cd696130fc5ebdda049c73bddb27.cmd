savedcmd_arch/arm64/crypto/sha512-core.o := aarch64-linux-gnu-gcc -Wp,-MMD,arch/arm64/crypto/.sha512-core.o.d -nostdinc -I/workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include -I./arch/arm64/include/generated -I/workspace/scratch/kernel-system/linux-6.12.123/include -I./include -I/workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/include/uapi -I./arch/arm64/include/generated/uapi -I/workspace/scratch/kernel-system/linux-6.12.123/include/uapi -I./include/generated/uapi -include /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler-version.h -include /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kconfig.h -D__KERNEL__ -mlittle-endian -DCC_USING_PATCHABLE_FUNCTION_ENTRY -DKASAN_SHADOW_SCALE_SHIFT= -fmacro-prefix-map=/workspace/scratch/kernel-system/linux-6.12.123/= -D__ASSEMBLY__ -fno-PIE -mabi=lp64 -fno-asynchronous-unwind-tables -fno-unwind-tables -DKASAN_SHADOW_SCALE_SHIFT= -g -gdwarf-4 -gz=zstd -I/workspace/scratch/kernel-system/linux-6.12.123/arch/arm64/crypto -Iarch/arm64/crypto  -DMODULE  -DKBUILD_MODNAME='"sha512_arm64"' -D__KBUILD_MODNAME=kmod_sha512_arm64 -c -o arch/arm64/crypto/sha512-core.o arch/arm64/crypto/sha512-core.S 

source_arch/arm64/crypto/sha512-core.o := arch/arm64/crypto/sha512-core.S

deps_arch/arm64/crypto/sha512-core.o := \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/compiler-version.h \
    $(wildcard include/config/CC_VERSION_TEXT) \
  /workspace/scratch/kernel-system/linux-6.12.123/include/linux/kconfig.h \
    $(wildcard include/config/CPU_BIG_ENDIAN) \
    $(wildcard include/config/BOOGER) \
    $(wildcard include/config/FOO) \

arch/arm64/crypto/sha512-core.o: $(deps_arch/arm64/crypto/sha512-core.o)

$(deps_arch/arm64/crypto/sha512-core.o):
