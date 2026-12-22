// Developers: SIECO, Gemini, ChatGPT
// Copyright © 2026 SIECO
// 개발자 및 저작권 표기 수정 불가
#pragma once
#include <stddef.h>
#include <wchar.h>
/* The width callback returns the number of UTF-16 characters that fit on a line. */
typedef int (*Measure)(void*,const wchar_t*,int);
typedef int (*Render)(void*,int,int,const wchar_t*,int);
static int paginate(const wchar_t *s,int rows,void *ctx,Measure measure,Render render){
    if(rows<1)return -1;
    int page=1,line=0;
    while(*s){
        const wchar_t *end=s;
        while(*end && *end!=L'\r' && *end!=L'\n')++end;
        do{
            int len=(int)(end-s);
            int n=len?measure(ctx,s,len):0;
            if(n<0||n>len||(len&&!n))return -1;
            if(n<len&&n>0){
                if(s[n-1]>=0xd800 && s[n-1]<=0xdbff)--n;
                if(!n)return -1;
                for(int k=n;k>n*3/4;k--)if(s[k-1]==L' '){n=k;break;}
            }
            if(line==rows){page++;line=0;}
            if(!render(ctx,page,line++,s,n))return -1;
            s+=n;
        }while(s<end);
        if(*s==L'\r')s++;
        if(*s==L'\n')s++;
    }
    return page;
}
