// Developers: SIECO, Gemini, ChatGPT
// Copyright © 2026 SIECO
// 개발자 및 저작권 표기 수정 불가
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <commdlg.h>
#include <wchar.h>
#include <stdio.h>
#include <stdlib.h>
#include "layout.h"
#define CAP 4096
#define LIMIT 900000
#define READMAX (LIMIT+256)
enum { NEWDOC=100,OPEN,SAVE,AS,PRINT,QUIT,UNDO,CUT,COPY,PASTE,ALL,FIND,NEXT,HELP,LIST,EDIT,QUERY };
static const WCHAR stamp[]=L"Developers: SIECO, Gemini, ChatGPT\r\nCopyright © 2026 SIECO\r\n개발자 및 저작권 표기 수정 불가\r\n\r\n";
static BOOL branded=TRUE;
static HWND notice;
static HWND mainw,ed,ls,findbox,status,bar[6],title;
static HFONT plain,body,bold;
static WCHAR folder[CAP],file[CAP],paths[64][CAP];
static int count,sel=-1;
static BOOL locked,changed;
static const WCHAR *leaf(const WCHAR *p){const WCHAR *q=wcsrchr(p,L'\\');return q?q+1:p;}
static int alert(const WCHAR *m){MessageBox(mainw,m,L"사용설명서",MB_ICONWARNING);return 0;}
static HFONT font(int px,int weight){return CreateFont(-px,0,0,0,weight,0,0,0,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Malgun Gothic");}
static void caption(void){
    WCHAR buf[CAP+128];
    swprintf(buf,CAP+128,L"%ls%ls    |    쿠글 사용설명서",changed?L"* ":L"",file[0]?leaf(file):L"새 문서");SetWindowText(mainw,buf);
    swprintf(buf,CAP+128,L"  %ls    ·    %d자    ·    %ls",changed?L"수정 중":L"텍스트 문서",GetWindowTextLength(ed),sel>=0?L"배포 원본은 사본으로 저장됩니다":L"저장 형식 UTF-8    |    Ctrl+P 인쇄");
    SetWindowText(status,buf);
}
static WCHAR* getdoc(void){
    int n=GetWindowTextLength(ed);
    WCHAR *s=calloc(n+2,sizeof(WCHAR));
    if(s&&GetWindowText(ed,s,n+1)!=n){free(s);return NULL;}return s;
}
static WCHAR *outputdoc(void){
    WCHAR *s=getdoc();
    if(!s||!*s||!branded)return s;
    size_t n=wcslen(stamp),m=wcslen(s);
    WCHAR *out=calloc(n+m+1,sizeof(WCHAR));
    if(out){wcscpy(out,stamp);wcscat(out,s);}
    free(s);return out;
}
static WCHAR *readtxt(const WCHAR *p){
    HANDLE f=CreateFile(p,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if(f==INVALID_HANDLE_VALUE)return NULL;
    LARGE_INTEGER sz;BYTE *b=NULL;DWORD got;
    if(!GetFileSizeEx(f,&sz)||sz.QuadPart>READMAX*4||!(b=calloc(sz.LowPart+4,1))||
       !ReadFile(f,b,sz.LowPart,&got,NULL)||got!=sz.LowPart){CloseHandle(f);free(b);return NULL;}
    CloseHandle(f);
    int off=(got>=3&&b[0]==239&&b[1]==187&&b[2]==191)?3:0;
    int n=(int)got-off;
    int w=n?MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,(char*)b+off,n,NULL,0):0;
    if((n&&!w)||w>READMAX||memchr(b+off,0,n)){free(b);return NULL;}
    WCHAR *s=calloc(w+2,sizeof(WCHAR)),*out=calloc(w*2+2,sizeof(WCHAR));
    if(!s||!out||(w&&!MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,(char*)b+off,n,s,w))){free(b);free(s);free(out);return NULL;}
    free(b);int j=0;
    for(int i=0;i<w;i++){
        if(s[i]==13||s[i]==10){
            if(s[i]==13&&s[i+1]==10)i++;
            out[j++]=13;out[j++]=10;
        }else out[j++]=s[i];
    }
    free(s);if(j>READMAX){free(out);return NULL;}return out;
}
static BOOL writetxt(const WCHAR *p,const WCHAR *s){
    int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,NULL,0,NULL,NULL);
    if(!n||wcslen(p)>CAP-55)return FALSE;
    char *buf=malloc(n+3);if(!buf)return FALSE;
    memcpy(buf,"\xef\xbb\xbf",3);
    if(!WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s,-1,buf+3,n,NULL,NULL)){free(buf);return FALSE;}
    WCHAR tmp[CAP];swprintf(tmp,CAP,L"%ls.%lu_%lu.tmp",p,GetCurrentProcessId(),GetTickCount());
    HANDLE h=CreateFile(tmp,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if(h==INVALID_HANDLE_VALUE){free(buf);return FALSE;}
    DWORD out=0;BOOL ok=WriteFile(h,buf,n+2,&out,NULL)&&out==(DWORD)n+2&&FlushFileBuffers(h);
    CloseHandle(h);free(buf);
    if(ok)ok=MoveFileEx(tmp,p,MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH);
    if(!ok)DeleteFile(tmp);
    return ok;
}
static BOOL picker(WCHAR *p,BOOL save){
    OPENFILENAME of={0};of.lStructSize=sizeof(of);of.hwndOwner=mainw;of.lpstrFilter=L"UTF-8 텍스트 (*.txt)\0*.txt\0";of.lpstrFile=p;of.nMaxFile=CAP;
    of.lpstrDefExt=L"txt";of.Flags=OFN_EXPLORER|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST|OFN_HIDEREADONLY|(save?OFN_OVERWRITEPROMPT:OFN_FILEMUSTEXIST);
    BOOL ok=save?GetSaveFileName(&of):GetOpenFileName(&of);
    if(!ok&&CommDlgExtendedError())alert(L"파일 대화창을 열지 못했습니다. 경로와 파일명을 확인하세요.");
    if(ok){const WCHAR *ext=wcsrchr(leaf(p),L'.');if(!ext||_wcsicmp(ext,L".txt"))return alert(L".txt 파일만 선택하세요.");}
    return ok;
}
static int original(const WCHAR *p){
    for(int i=0;i<count;i++)if(!_wcsicmp(paths[i],p))return i;
    return -1;
}
static BOOL savefile(BOOL ask){
    WCHAR p[CAP]={0};
    if(ask||!file[0]||sel>=0){
        swprintf(p,CAP,L"%ls",file[0]?leaf(file):L"새 보고서.txt");
        if(sel>=0){WCHAR *x=wcsrchr(p,L'.');if(x)*x=0;wcscat(p,L"_사본.txt");}
        if(!picker(p,TRUE))return FALSE;
        if(original(p)>=0)return alert(L"배포 원본입니다. 다른 이름이나 폴더를 지정하세요.");
    }else wcscpy(p,file);
    WCHAR *s=outputdoc();BOOL ok=s&&writetxt(p,s);free(s);
    if(!ok)return alert(L"저장하지 못했습니다. 쓰기 가능한 폴더에서 다른 이름으로 저장해 주세요.");
    wcscpy(file,p);sel=-1;SendMessage(ls,LB_SETCURSEL,-1,0);changed=FALSE;caption();return TRUE;
}
static BOOL confirm(void){
    if(!changed)return TRUE;
    int c=MessageBox(mainw,L"편집한 내용을 저장할까요?\n‘아니요’를 누르면 저장하지 않은 수정 내용이 사라집니다.",L"사용설명서",MB_YESNOCANCEL|MB_ICONQUESTION);
    return c==IDNO||(c==IDYES&&savefile(FALSE));
}
static BOOL loadfile(const WCHAR *path){
    WCHAR *s=*path?readtxt(path):calloc(1,sizeof(WCHAR));
    if(!s)return alert(L"UTF-8 TXT 파일인지, 경로와 크기가 올바른지 확인하세요. 최대 90만 자까지 열 수 있습니다.");
    BOOL has=wcsncmp(s,stamp,wcslen(stamp))==0;
    if(wcslen(s)-(has?wcslen(stamp):0)>LIMIT){free(s);return alert(L"본문은 90만 자까지 열 수 있습니다.");}
    BOOL own=has||!*path||original(path)>=0;
    locked=TRUE;BOOL ok=SetWindowText(ed,has?s+wcslen(stamp):s);
    if(ok)branded=own;
    locked=FALSE;free(s);
    if(!ok)return alert(L"편집기에 파일을 표시하지 못했습니다.");
    wcscpy(file,path);sel=original(path);changed=FALSE;
    SendMessage(ls,LB_SETCURSEL,sel,0);SendMessage(ed,EM_EMPTYUNDOBUFFER,0,0);SendMessage(ed,EM_SETSEL,0,0);SendMessage(ed,EM_SCROLLCARET,0,0);caption();SetFocus(ed);return TRUE;
}
typedef struct {HDC dc;int x,y,width,height,step,page;} Paper;
static int fit(void *ptr,const WCHAR *s,int n){
    Paper *p=ptr;SIZE size;int num=0;
    if(!GetTextExtentExPointW(p->dc,s,n>4096?4096:n,p->width,&num,NULL,&size))return -1;
    return num;
}
static int draw(void *ptr,int page,int line,const WCHAR *s,int n){
    Paper *p=ptr;
    if(page!=p->page){
        if(p->page&&EndPage(p->dc)<=0)return 0;
        if(StartPage(p->dc)<=0)return 0;
        p->page=page;
        WCHAR bottom[64];swprintf(bottom,64,L"KOOGLE    /    %d",page);
        if(!TextOut(p->dc,p->x,p->y+p->height-p->step,bottom,(int)wcslen(bottom)))return 0;
        RECT top={p->x,p->y,p->x+p->width,p->y+p->step};
        DrawText(p->dc,file[0]?leaf(file):L"새 문서",-1,&top,DT_SINGLELINE|DT_END_ELLIPSIS|DT_NOPREFIX);
    }
    return !n||TextOut(p->dc,p->x,p->y+(line+2)*p->step,s,n);
}
static void printdoc(void){
    WCHAR *s=outputdoc();if(!s||!*s){free(s);alert(L"인쇄할 내용을 먼저 입력하세요.");return;}
    for(WCHAR *t=s;*t;t++)if(*t==9)*t=L' ';
    PRINTDLG pd={0};pd.lStructSize=sizeof(pd);pd.hwndOwner=mainw;
    pd.Flags=PD_RETURNDC|PD_NOPAGENUMS|PD_NOSELECTION|PD_USEDEVMODECOPIESANDCOLLATE|PD_HIDEPRINTTOFILE;pd.nCopies=1;
    if(PrintDlg(&pd)){
        HDC dc=pd.hDC;
        Paper a={0};a.dc=dc;a.x=GetDeviceCaps(dc,LOGPIXELSX)/2;a.y=GetDeviceCaps(dc,LOGPIXELSY)/2;
        a.width=GetDeviceCaps(dc,HORZRES)-2*a.x;a.height=GetDeviceCaps(dc,VERTRES)-2*a.y;
        HFONT f=font(MulDiv(11,GetDeviceCaps(dc,LOGPIXELSY),72),FW_NORMAL);
        HGDIOBJ prev=SelectObject(dc,f);TEXTMETRIC tm={0};GetTextMetrics(dc,&tm);
        a.step=(tm.tmHeight+tm.tmExternalLeading)*14/10;
        DOCINFO doc={0};doc.cbSize=sizeof(doc);doc.lpszDocName=L"쿠글 사용설명서";
        BOOL ok=FALSE;
        if(a.step>0&&a.width>0&&a.height>5*a.step&&StartDoc(dc,&doc)>0){
            EnableWindow(mainw,FALSE);
            int pages=paginate(s,a.height/a.step-4,&a,fit,draw);
            if(pages>0&&EndPage(dc)>0)ok=EndDoc(dc)>0;else AbortDoc(dc);
            EnableWindow(mainw,TRUE);SetForegroundWindow(mainw);
        }
        SelectObject(dc,prev);DeleteObject(f);DeleteDC(dc);
        if(!ok)alert(L"인쇄가 완료되지 않았습니다. 프린터 상태와 용지 크기를 확인하세요.");
    }else if(CommDlgExtendedError())alert(L"사용할 수 있는 프린터와 드라이버를 확인하세요.");
    if(pd.hDevMode)GlobalFree(pd.hDevMode);if(pd.hDevNames)GlobalFree(pd.hDevNames);free(s);
}
static void search(void){
    WCHAR term[256];GetWindowText(findbox,term,256);
    if(!term[0]){SetFocus(findbox);return;}
    WCHAR *s=getdoc();if(!s)return;
    DWORD end=0;SendMessage(ed,EM_GETSEL,0,(LPARAM)&end);
    WCHAR *pos=wcsstr(s+min(end,wcslen(s)),term);if(!pos)pos=wcsstr(s,term);
    if(pos){SetFocus(ed);SendMessage(ed,EM_SETSEL,pos-s,pos-s+wcslen(term));SendMessage(ed,EM_SCROLLCARET,0,0);}
    else alert(L"이 문서에 해당 문구가 없습니다.");free(s);
}
static HWND ctrl(const WCHAR *type,const WCHAR *text,DWORD style,int id,HFONT fontHandle){
    HWND h=CreateWindowEx(0,type,text,WS_CHILD|WS_VISIBLE|style,0,0,0,0,mainw,(HMENU)(INT_PTR)id,GetModuleHandle(NULL),0);
    SendMessage(h,WM_SETFONT,(WPARAM)fontHandle,TRUE);return h;
}
static void menus(void){
    HMENU m=CreateMenu(),f=CreatePopupMenu(),e=CreatePopupMenu();
    AppendMenu(f,0,NEWDOC,L"새 문서\tCtrl+N");AppendMenu(f,0,OPEN,L"열기...\tCtrl+O");
    AppendMenu(f,0,SAVE,L"저장\tCtrl+S");AppendMenu(f,0,AS,L"다른 이름으로 저장...\tCtrl+Shift+S");
    AppendMenu(f,MF_SEPARATOR,0,NULL);AppendMenu(f,0,PRINT,L"인쇄...\tCtrl+P");AppendMenu(f,0,QUIT,L"끝내기");
    AppendMenu(e,0,UNDO,L"실행 취소\tCtrl+Z");AppendMenu(e,0,CUT,L"잘라내기\tCtrl+X");AppendMenu(e,0,COPY,L"복사\tCtrl+C");AppendMenu(e,0,PASTE,L"붙여넣기\tCtrl+V");AppendMenu(e,0,ALL,L"전체 선택\tCtrl+A");AppendMenu(e,0,FIND,L"찾기\tCtrl+F");AppendMenu(e,0,NEXT,L"다음 찾기\tF3");
    AppendMenu(m,MF_POPUP,(UINT_PTR)f,L"파일(&F)");AppendMenu(m,MF_POPUP,(UINT_PTR)e,L"편집(&E)");AppendMenu(m,0,HELP,L"사용 안내 F1");SetMenu(mainw,m);
}
static int w[6]={68,68,68,153,76,88};
static LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){
    switch(msg){
    case WM_CREATE:{
        mainw=h;plain=font(15,400);body=font(18,400);bold=font(16,700);
        static const WCHAR *names[]={L"새 문서",L"열기",L"저장",L"다른 이름으로 저장",L"인쇄",L"다음 찾기"};
        static const int ids[]={NEWDOC,OPEN,SAVE,AS,PRINT,NEXT};
        for(int i=0;i<6;i++)bar[i]=ctrl(L"BUTTON",names[i],BS_PUSHBUTTON|WS_TABSTOP,ids[i],plain);
        findbox=ctrl(L"EDIT",L"",ES_AUTOHSCROLL|WS_BORDER|WS_TABSTOP,QUERY,plain);
        SendMessage(findbox,EM_SETLIMITTEXT,255,0);SendMessage(findbox,0x1501,TRUE,(LPARAM)L"본문 찾기  Ctrl+F");
        title=ctrl(L"STATIC",L"  KOOGLE   /   설명서 목록",SS_CENTERIMAGE,0,bold);
        ls=ctrl(L"LISTBOX",L"",LBS_NOTIFY|LBS_NOINTEGRALHEIGHT|WS_VSCROLL|WS_BORDER|WS_TABSTOP,LIST,plain);
        ed=ctrl(L"EDIT",L"",ES_MULTILINE|ES_WANTRETURN|ES_NOHIDESEL|ES_AUTOVSCROLL|WS_VSCROLL|WS_BORDER|WS_TABSTOP,EDIT,body);
        if(!ls||!ed)return -1;
        SendMessage(ed,EM_SETLIMITTEXT,LIMIT,0);SendMessage(ed,EM_SETMARGINS,EC_LEFTMARGIN|EC_RIGHTMARGIN,MAKELPARAM(18,18));
        notice=ctrl(L"STATIC",L"  Developers: SIECO, Gemini, ChatGPT   |   Copyright © 2026 SIECO   |   개발자 및 저작권 표기 수정 불가",SS_CENTERIMAGE,0,plain);
        status=ctrl(L"STATIC",L"",SS_CENTERIMAGE,0,plain);
        menus();return 0;
    }
    case WM_GETMINMAXINFO:((MINMAXINFO*)lp)->ptMinTrackSize=(POINT){820,500};return 0;
    case WM_SIZE:{
        int x=12,a=LOWORD(lp),b=HIWORD(lp);if(!ed||wp==SIZE_MINIMIZED)return 0;
        for(int i=0;i<5;i++){MoveWindow(bar[i],x,12,w[i],34,TRUE);x+=w[i]+6;}
        MoveWindow(findbox,x+10,13,a-x-128,32,TRUE);MoveWindow(bar[5],a-103,12,91,34,TRUE);
        MoveWindow(title,12,56,242,35,TRUE);MoveWindow(ls,12,93,242,b-140,TRUE);
        MoveWindow(ed,265,58,a-278,b-105,TRUE);MoveWindow(status,12,b-44,a-24,20,TRUE);MoveWindow(notice,12,b-24,a-24,20,TRUE);return 0;
    }
    case WM_CTLCOLORSTATIC:
        if((HWND)lp==title){SetTextColor((HDC)wp,RGB(14,89,62));SetBkMode((HDC)wp,TRANSPARENT);return (LRESULT)GetSysColorBrush(COLOR_BTNFACE);}break;
    case WM_COMMAND:{
        int id=LOWORD(wp);
        if(id==EDIT&&HIWORD(wp)==EN_CHANGE&&!locked){changed=TRUE;caption();return 0;}
        if(id==EDIT&&HIWORD(wp)==EN_MAXTEXT){alert(L"문서 길이 한도에 도달했습니다. 붙여넣은 내용을 확인하세요.");return 0;}
        if(id==LIST&&HIWORD(wp)==LBN_SELCHANGE){
            int i=SendMessage(ls,LB_GETCURSEL,0,0);
            if(i>=0&&i<count&&i!=sel&&(!confirm()||!loadfile(paths[i])))SendMessage(ls,LB_SETCURSEL,sel,0);
            return 0;
        }
        switch(id){
            case NEWDOC:if(confirm())loadfile(L"");break;
            case OPEN:{WCHAR p[CAP]={0};if(picker(p,FALSE)&&confirm())loadfile(p);break;}
            case SAVE:case AS:savefile(id==AS);break;
            case PRINT:printdoc();break;
            case QUIT:SendMessage(h,WM_CLOSE,0,0);break;
            case UNDO:SendMessage(ed,WM_UNDO,0,0);break;
            case CUT:SendMessage(ed,WM_CUT,0,0);break;
            case COPY:SendMessage(ed,WM_COPY,0,0);break;
            case PASTE:SendMessage(ed,WM_PASTE,0,0);break;
            case ALL:SendMessage(ed,EM_SETSEL,0,-1);break;
            case FIND:SetFocus(findbox);SendMessage(findbox,EM_SETSEL,0,-1);break;
            case NEXT:search();break;
            case HELP:MessageBox(h,L"왼쪽에서 문서를 선택하고 오른쪽에서 편집하세요.\n\n원본에서 Ctrl+S를 누르면 파일명과 위치를 묻습니다. 사본은 Ctrl+S로 갱신하거나 Ctrl+Shift+S로 새 이름에 저장하세요.\n\nCtrl+F로 본문을 찾고 F3으로 다음 항목을 찾습니다. Ctrl+P는 현재 편집 내용 전체를 인쇄합니다.\n\nUTF-8 텍스트 전용입니다. 쿠글 실행 여부와 관계없이 동작합니다.",L"사용설명서 · 도움말",MB_OK);break;
        }return 0;
    }
    case WM_CLOSE:if(confirm())DestroyWindow(h);return 0;
    case WM_DESTROY:PostQuitMessage(0);return 0;
    }return DefWindowProc(h,msg,wp,lp);
}
static void enumerate(void){
    WCHAR mask[CAP];swprintf(mask,CAP,L"%ls*.txt",folder);
    WIN32_FIND_DATA data;HANDLE h=FindFirstFile(mask,&data);
    if(h!=INVALID_HANDLE_VALUE){
        do{
            if(data.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))continue;
            int i=count++;
            while(i>0&&wcscmp(leaf(paths[i-1]),data.cFileName)>0){wcscpy(paths[i],paths[i-1]);--i;}
            swprintf(paths[i],CAP,L"%ls%ls",folder,data.cFileName);
        }while(count<64&&FindNextFile(h,&data));
        FindClose(h);
    }
    for(int i=0;i<count;i++){WCHAR label[300];wcscpy(label,leaf(paths[i]));*wcsrchr(label,L'.')=0;SendMessage(ls,LB_ADDSTRING,0,(LPARAM)label);}
}
int WINAPI wWinMain(HINSTANCE hi,HINSTANCE prev,PWSTR cmd,int show){
    DWORD n=GetModuleFileName(NULL,folder,CAP);
    if(!n||n>CAP-350)return 1;
    wcscpy(wcsrchr(folder,L'\\')+1,L"TXT\\");
    SetProcessDPIAware();
    WNDCLASS wc={0};wc.hInstance=hi;wc.lpfnWndProc=proc;wc.lpszClassName=L"KoogleTextManual";wc.hCursor=LoadCursor(NULL,IDC_ARROW);wc.hIcon=LoadIcon(NULL,IDI_APPLICATION);wc.hbrBackground=GetSysColorBrush(COLOR_BTNFACE);
    if(!RegisterClass(&wc))return 1;
    HWND h=CreateWindow(wc.lpszClassName,L"사용설명서",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,min(1150,GetSystemMetrics(SM_CXSCREEN)-24),min(830,GetSystemMetrics(SM_CYSCREEN)-60),0,0,hi,0);
    if(!h)return 2;
    enumerate();ShowWindow(h,show);UpdateWindow(h);
    if(count)loadfile(paths[0]);else{caption();alert(L"설명서가 없습니다. TXT 폴더와 실행 파일을 함께 풀거나 파일 메뉴에서 문서를 여세요.");}
    ACCEL keys[]={{FVIRTKEY|FCONTROL,'N',NEWDOC},{FVIRTKEY|FCONTROL,'O',OPEN},{FVIRTKEY|FCONTROL,'S',SAVE},{FVIRTKEY|FCONTROL|FSHIFT,'S',AS},{FVIRTKEY|FCONTROL,'P',PRINT},{FVIRTKEY|FCONTROL,'F',FIND},{FVIRTKEY,VK_F3,NEXT},{FVIRTKEY,VK_F1,HELP}};
    HACCEL acc=CreateAcceleratorTable(keys,ARRAYSIZE(keys));MSG m;
    while(GetMessage(&m,NULL,0,0)>0){
        if(m.message==WM_KEYDOWN&&m.wParam=='A'&&GetKeyState(VK_CONTROL)<0){SendMessage(GetFocus()==findbox?findbox:ed,EM_SETSEL,0,-1);continue;}
        if(m.message==WM_KEYDOWN&&m.wParam==VK_RETURN&&GetFocus()==findbox){search();continue;}
        if(m.message==WM_KEYDOWN&&m.wParam==VK_TAB){SetFocus(GetNextDlgTabItem(h,GetFocus(),GetKeyState(VK_SHIFT)<0));continue;}
        if(!TranslateAccelerator(h,acc,&m)){TranslateMessage(&m);DispatchMessage(&m);}
    }
    DestroyAcceleratorTable(acc);DeleteObject(plain);DeleteObject(body);DeleteObject(bold);return 0;
}
