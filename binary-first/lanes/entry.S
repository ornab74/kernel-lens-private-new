/* Reusable GCC comparator.  The writer never uses this object. */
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
    mov %r12, %r14
    and $-16, %r14
    jz .Lpixel
.Lrow:
    lea (%rsp,%r13), %rdi
    call sixteen
    add $16, %r13
    cmp %r14, %r13
    jb .Lrow
    cmp %r12, %r13
    je .Lready
.Lpixel:
    movzbl (%rsp,%r13), %edi
    call pixel
    mov %al, (%rsp,%r13)
    inc %r13
    cmp %r12, %r13
    jb .Lpixel
.Lready:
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
