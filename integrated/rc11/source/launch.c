// Developers: SIECO, Gemini, ChatGPT
// Copyright © 2026 SIECO
// 개발자 및 저작권 표기 수정 불가
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

static int fail(const wchar_t *msg, DWORD number) {
    wchar_t text[600];
    swprintf(text,600,L"%ls\n\nKOOGLE RC11  ·  %lu\n압축을 모두 풀었는지 확인하세요.\n도움말은 README.txt에 있습니다.",msg,(unsigned long)number);
    MessageBoxW(NULL,text,L"KOOGLE",MB_ICONWARNING|MB_OK);
    return 1;
}
static BOOL WINAPI ctrl(DWORD kind) {
    return kind == CTRL_C_EVENT || kind == CTRL_BREAK_EVENT;
}
int wmain(int argc, wchar_t **argv) {
    static wchar_t root[32768], py[32768], cmd[32768];
    DWORD len=GetModuleFileNameW(NULL,root,32768);
    if (!len || len>=32768) return fail(L"실행 경로를 확인하세요.",GetLastError());
    wchar_t *last=wcsrchr(root,L'\\');
    if (!last) return fail(L"실행 폴더를 확인하세요.",0);
    *last=0;
    if (!SetCurrentDirectoryW(root)) return fail(L"폴더를 열 수 없습니다.",GetLastError());
    if (wcslen(root)>230) return fail(L"경로가 너무 깁니다. 더 짧은 경로로 폴더를 옮기세요.",206);
    const wchar_t *args=L"app\\koogle_main.py";
    int utility=argc>1;
    if(utility){
        if(!wcscmp(argv[1],L"--check")) args=L"app\\koogle_main.py --check";
        else if(!wcscmp(argv[1],L"--tests")) args=L"-m unittest -v test_errors test_stock test_hub test_release test_external";
        else if(!wcscmp(argv[1],L"--backup")) args=L"app\\koogle_main.py --backup";
        else return 2;
    }
    SetConsoleTitleW(L"KOOGLE RC11 R6");
    SetConsoleOutputCP(CP_UTF8);
    if (GetFileAttributesW(L"app\\koogle_external.py")==INVALID_FILE_ATTRIBUTES) return fail(L"KOOGLE R6 API 파일 누락",2);
    if (GetFileAttributesW(L"app\\koogle_main.py")==INVALID_FILE_ATTRIBUTES ||
        GetFileAttributesW(L"app\\koogle_errors.py")==INVALID_FILE_ATTRIBUTES ||
        GetFileAttributesW(L"runtime\\python314._pth")==INVALID_FILE_ATTRIBUTES)
        return fail(L"필수 파일을 찾을 수 없습니다.",GetLastError());
    swprintf(py,32768,L"%ls\\runtime\\python.exe",root);
    swprintf(cmd,32768,L"\"%ls\" -X utf8 -B -u %ls",py,args);
    STARTUPINFOW si={0}; si.cb=sizeof(si);
    PROCESS_INFORMATION pi={0};
    SetConsoleCtrlHandler(ctrl,TRUE);
    if(!CreateProcessW(py,cmd,NULL,NULL,FALSE,CREATE_SUSPENDED,NULL,root,&si,&pi))
        return fail(L"실행 환경을 시작하지 못했습니다.",GetLastError());
    HANDLE job=CreateJobObjectW(NULL,NULL);
    if(job){
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION info={0};
        info.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if(!SetInformationJobObject(job,JobObjectExtendedLimitInformation,&info,sizeof(info)) ||
           !AssignProcessToJobObject(job,pi.hProcess)){
            CloseHandle(job); job=NULL;
        }
    }
    if(ResumeThread(pi.hThread)==(DWORD)-1){
        DWORD e=GetLastError(); TerminateProcess(pi.hProcess,1);
        return fail(L"쿠글을 시작할 수 없습니다.",e);
    }
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess,INFINITE);
    DWORD code=1;
    GetExitCodeProcess(pi.hProcess,&code);
    CloseHandle(pi.hProcess);
    if(job) CloseHandle(job);
    if(code && !utility) return fail(L"기존 쿠글 콘솔이 열려 있으면 작업을 저장하고 이전 허브를 종료하세요.\n이미 실행 중인지 확인하고 KOOGLE_CHECK.bat를 실행하세요.",code);
    return (int)code;
}
