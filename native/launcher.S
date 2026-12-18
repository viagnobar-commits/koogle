/* SPDX-License-Identifier: MPL-2.0
   Windows x64 native launcher. It extracts the embedded, readable KOOGLE Node.js
   server to a unique user temporary file, runs installed Node.js, waits, cleans up.
   No elevated permissions, installation, autostart, or network download. */
.intel_syntax noprefix
.section .text,"ax"
.global entry
entry:
    sub rsp, 104
    lea rcx, [rip+path_name]
    lea rdx, [rip+path_buf]
    mov r8d, 32768
    call [rip+iat_GetEnvironmentVariableW]
    test eax, eax
    jz missing
    cmp eax, 32768
    jae missing
    lea rcx, [rip+path_buf]
    lea rdx, [rip+node_name]
    xor r8d, r8d
    mov r9d, 32768
    lea rax, [rip+node_path]
    mov [rsp+32], rax
    mov QWORD PTR [rsp+40], 0
    call [rip+iat_SearchPathW]
    test eax, eax
    jz missing
    cmp eax, 32768
    jae missing
    mov ecx, 32768
    lea rdx, [rip+temp_dir]
    call [rip+iat_GetTempPathW]
    test eax, eax
    jz create_fail
    cmp eax, 32768
    jae create_fail
    lea rcx, [rip+temp_dir]
    lea rdx, [rip+prefix]
    xor r8d, r8d
    lea r9, [rip+temp_file]
    call [rip+iat_GetTempFileNameW]
    test eax, eax
    jz create_fail
    lea rcx, [rip+temp_file]
    mov edx, 0x40000000
    xor r8d, r8d
    xor r9d, r9d
    mov QWORD PTR [rsp+32], 2
    mov QWORD PTR [rsp+40], 0x100
    mov QWORD PTR [rsp+48], 0
    call [rip+iat_CreateFileW]
    cmp rax,-1
    je clean_fail
    mov [rip+file_handle], rax
    mov rcx, rax
    lea rdx, [rip+payload]
    mov r8d, payload_end-payload
    lea r9, [rip+bytes_written]
    mov QWORD PTR [rsp+32], 0
    call [rip+iat_WriteFile]
    mov [rip+write_ok], eax
    mov rcx, [rip+file_handle]
    call [rip+iat_CloseHandle]
    cmp DWORD PTR [rip+write_ok], 0
    je clean_fail
    cmp DWORD PTR [rip+bytes_written], payload_end-payload
    jne clean_fail
    lea rcx, [rip+command]
    lea rdx, [rip+cmd_prefix]
    call [rip+iat_lstrcpyW]
    lea rcx, [rip+command]
    lea rdx, [rip+temp_file]
    call [rip+iat_lstrcatW]
    lea rcx, [rip+command]
    lea rdx, [rip+quote]
    call [rip+iat_lstrcatW]
    mov DWORD PTR [rip+startup], 104
    lea rcx, [rip+node_path]
    lea rdx, [rip+command]
    xor r8d, r8d
    xor r9d, r9d
    mov QWORD PTR [rsp+32], 0
    mov QWORD PTR [rsp+40], 0x10
    mov QWORD PTR [rsp+48], 0
    mov QWORD PTR [rsp+56], 0
    lea rax, [rip+startup]
    mov [rsp+64], rax
    lea rax, [rip+procinfo]
    mov [rsp+72], rax
    call [rip+iat_CreateProcessW]
    test eax,eax
    jz clean_fail
    mov rcx, [rip+procinfo+8]
    call [rip+iat_CloseHandle]
    mov rcx, [rip+procinfo]
    mov edx, -1
    call [rip+iat_WaitForSingleObject]
    mov rcx, [rip+procinfo]
    call [rip+iat_CloseHandle]
    lea rcx,[rip+temp_file]
    call [rip+iat_DeleteFileW]
    xor ecx, ecx
    call [rip+iat_ExitProcess]
clean_fail:
    lea rcx,[rip+temp_file]
    call [rip+iat_DeleteFileW]
create_fail:
    lea rdx,[rip+error_create]
    jmp show_error
missing:
    lea rdx,[rip+error_node]
show_error:
    xor ecx,ecx
    lea r8,[rip+title]
    mov r9d,0x10
    call [rip+iat_MessageBoxW]
    mov ecx,1
    call [rip+iat_ExitProcess]
.section .rdata,"a"
.include "strings.inc"
.balign 16
payload:
.incbin "payload.cjs"
payload_end:
.section .data,"aw"
.balign 8
file_handle: .quad 0
bytes_written: .long 0
write_ok: .long 0
startup: .zero 104
procinfo: .zero 24
path_buf: .zero 65536
node_path: .zero 65536
temp_dir: .zero 65536
temp_file: .zero 65536
command: .zero 65536
.include "imports.inc"
