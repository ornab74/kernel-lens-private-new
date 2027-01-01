/* Conventional build comparator only. The native writer never assembles this file. */
.text
.globl _start
.type _start,@function
_start:
    sub $4096, %rsp
.Lread:
    xor %edi, %edi
    xor %eax, %eax
    mov %rsp, %rsi
    mov $4096, %edx
    syscall
    test %rax, %rax
    je .Ldone
    js .Lerror
    mov %rax, %r12
    xor %r13d, %r13d
.Lpixel:
    movzbl (%rsp,%r13), %edi
    call pixel
    mov %al, (%rsp,%r13)
    inc %r13
    cmp %r12, %r13
    jb .Lpixel
    mov %r12, %rdx
    mov %rsp, %rsi
.Lwrite:
    mov $1, %eax
    mov $1, %edi
    syscall
    test %rax, %rax
    jle .Lerror
    add %rax, %rsi
    sub %rax, %rdx
    jnz .Lwrite
    jmp .Lread
.Ldone:
    xor %edi, %edi
    jmp .Lexit
.Lerror:
    mov $1, %edi
.Lexit:
    mov $60, %eax
    syscall
.size _start, .-_start
.section .note.GNU-stack,"",@progbits
