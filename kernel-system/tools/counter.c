// SPDX-License-Identifier: GPL-2.0-or-later
/* Linux/amd64 full-system guest. No memory reads or guest data collection.
 * Each execution of the supervisor's own marker toggles a counting interval.
 * High-half virtual instructions are charged to Linux; low half to userspace.
 */
#include "qemu-plugin.h"
#include <stdio.h>
#include <string.h>
#ifndef LENS_TARGET
#define LENS_TARGET "x86_64"
#endif
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

struct counts { uint64_t high, low; };
static qemu_plugin_u64 high, low;
static FILE *out;
static unsigned int serial;

static void mark(unsigned int cpu, void *unused)
{
        (void)unused;
        serial++;
        if (!(serial & 1)) {
                fprintf(out, "%u,%" PRIu64 ",%" PRIu64 "\n", serial / 2,
                        qemu_plugin_u64_get(high, cpu), qemu_plugin_u64_get(low, cpu));
                fflush(out);
        }
        qemu_plugin_u64_set(high, cpu, 0);
        qemu_plugin_u64_set(low, cpu, 0);
}

static void attach(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
        size_t n = qemu_plugin_tb_n_insns(tb);
        uint64_t pc = qemu_plugin_tb_vaddr(tb);
        (void)id;
        if (pc == UINT64_C(0x26000000))
                qemu_plugin_register_vcpu_tb_exec_cb(tb, mark, QEMU_PLUGIN_CB_NO_REGS, NULL);
        /* Per instruction, so an exception can't charge the rest of its block. */
        for (size_t i = 0; i < n; i++)
                qemu_plugin_register_vcpu_insn_exec_inline_per_vcpu(
                        qemu_plugin_tb_get_insn(tb, i), QEMU_PLUGIN_INLINE_ADD_U64,
                        pc >> 63 ? high : low, 1);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,
                                          const qemu_info_t *info, int argc, char **argv)
{
        if (!info->system_emulation || strcmp(info->target_name, LENS_TARGET) ||
            info->system.smp_vcpus != 1 || argc != 1 || strncmp(argv[0], "log=", 4))
                return 1;
        out = fopen(argv[0] + 4, "w");
        if (!out)
                return 1;
        struct qemu_plugin_scoreboard *s = qemu_plugin_scoreboard_new(sizeof(struct counts));
        high = qemu_plugin_scoreboard_u64_in_struct(s, struct counts, high);
        low = qemu_plugin_scoreboard_u64_in_struct(s, struct counts, low);
        qemu_plugin_register_vcpu_tb_trans_cb(id, attach);
        return 0;
}
