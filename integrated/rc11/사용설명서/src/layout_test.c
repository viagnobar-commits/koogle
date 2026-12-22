// Developers: SIECO, Gemini, ChatGPT
// Copyright © 2026 SIECO
// 개발자 및 저작권 표기 수정 불가
#include "layout.h"
#include <assert.h>
#include <stdio.h>
#include <locale.h>
#include <stdlib.h>
typedef struct{int width,rows,seen,page,y;} T;
static int fit(void *ptr,const wchar_t *s,int n){
 T *t=ptr;int x=0,k=0;
 while(k<n){int w=s[k]>=128?2:1;if(x+w>t->width)break;x+=w;k++;}
 return k;
}
static int draw(void *ptr,int p,int y,const wchar_t *s,int n){
 T *t=ptr;
 assert(y<t->rows&&y>=0);
 if(p!=t->page){assert(p==t->page+1&&y==0);t->page=p;t->y=0;}
 assert(t->y++==y);
 assert(fit(ptr,s,n)==n);t->seen+=n;return 1;
}
int main(int argc,char **argv){
 setlocale(LC_ALL,"");
 for(int a=1;a<argc;a++){
  FILE *f=fopen(argv[a],"rb");assert(f);
  char raw[65536]={0};wchar_t data[65536]={0};
  size_t size=fread(raw,1,sizeof(raw)-1,f);assert(size>3&&feof(f));fclose(f);
  size_t n=mbstowcs(data,raw+3,65535);assert(n!=(size_t)-1&&n>0);
  int chars=0;for(size_t k=0;k<n;k++)if(data[k]!=10&&data[k]!=13)chars++;
  for(int mode=0;mode<4;mode++){
   T t={.width=50+mode*12,.rows=28+mode*5};
   int pages=paginate(data,t.rows,&t,fit,draw);
   assert(pages>0&&pages==t.page&&chars==t.seen);
  }
 }
 printf("Pagination OK %d files x 4 widths\n",argc-1);
}
