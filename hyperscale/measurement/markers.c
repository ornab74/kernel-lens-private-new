// SPDX-License-Identifier: GPL-2.0-or-later
/* Independent cumulative counts for the project's x86-64 QEMU supervisor. */
#include "qemu-plugin.h"
#include <stdio.h>
#include <string.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
struct counts { uint64_t kernel, user; };
static qemu_plugin_u64 kernel, user;
static FILE *stream;
static unsigned int events;
static const uint64_t marker = UINT64_C(0x26000000);
static int good = 1, unknown;

static void observe(unsigned int cpu, void *status)
{
        fprintf(stream, "%u,%d,%" PRIu64 ",%" PRIu64 "\n", ++events,
                *(int *)status, qemu_plugin_u64_get(kernel, cpu),
                qemu_plugin_u64_get(user, cpu));
        fflush(stream);
}

static bool matches(struct qemu_plugin_tb *tb, size_t index, uint8_t byte)
{
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, index);
        uint8_t actual;
        return qemu_plugin_insn_vaddr(insn) == marker + index &&
               qemu_plugin_insn_size(insn) == 1 &&
               qemu_plugin_insn_data(insn, &actual, 1) == 1 && actual == byte;
}

static void translated(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
        size_t n = qemu_plugin_tb_n_insns(tb);
        (void)id;
        if (qemu_plugin_tb_vaddr(tb) == marker) {
                bool ok = n == 2 && matches(tb, 0, 0x90) && matches(tb, 1, 0xc3);
                qemu_plugin_register_vcpu_tb_exec_cb(tb, observe, QEMU_PLUGIN_CB_NO_REGS,
                                                     ok ? &good : &unknown);
        }
        for (size_t i = 0; i < n; i++) {
                struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
                uint64_t pc = qemu_plugin_insn_vaddr(insn);
                qemu_plugin_register_vcpu_insn_exec_inline_per_vcpu(
                        insn, QEMU_PLUGIN_INLINE_ADD_U64, pc >> 63 ? kernel : user, 1);
        }
}

static void finish(qemu_plugin_id_t id, void *unused)
{
        (void)id;
        (void)unused;
        fprintf(stream, "end,%u\n", events);
        fclose(stream);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,
                                          const qemu_info_t *info, int argc, char **argv)
{
        if (!info->system_emulation || strcmp(info->target_name, "x86_64") ||
            info->system.smp_vcpus != 1 || argc != 1 || strncmp(argv[0], "log=", 4))
                return 1;
        stream = fopen(argv[0]+4, "wx");
        if (!stream)
                return 1;
        struct qemu_plugin_scoreboard *s = qemu_plugin_scoreboard_new(sizeof(struct counts));
        kernel = qemu_plugin_scoreboard_u64_in_struct(s, struct counts, kernel);
        user = qemu_plugin_scoreboard_u64_in_struct(s, struct counts, user);
        qemu_plugin_register_vcpu_tb_trans_cb(id, translated);
        qemu_plugin_register_atexit_cb(id, finish, NULL);
        return 0;
}
