// Standalone reproducer: does glTexSubImage2D on panfrost/Mesa 25 overflow the texture BO?
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#ifndef EGL_PLATFORM_SURFACELESS_MESA
#define EGL_PLATFORM_SURFACELESS_MESA 0x31DD
#endif
static void die(const char*m){fprintf(stderr,"FAIL: %s (egl 0x%x gl 0x%x)\n",m,eglGetError(),glGetError());exit(2);}
int main(int argc,char**argv){
  int W=argc>1?atoi(argv[1]):720, H=argc>2?atoi(argv[2]):302, STRIDE=argc>3?atoi(argv[3]):768, PADH=argc>4?atoi(argv[4]):H;
  int red = (argc>5 && !strcmp(argv[5],"red"));
  GLenum fmt = red? GL_RED : GL_LUMINANCE; GLint internal = red? GL_R8 : GL_LUMINANCE;
  PFNEGLGETPLATFORMDISPLAYEXTPROC gpd=(PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
  EGLDisplay d = gpd? gpd(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL) : EGL_NO_DISPLAY;
  if(d==EGL_NO_DISPLAY) d=eglGetDisplay(EGL_DEFAULT_DISPLAY);
  if(!eglInitialize(d,NULL,NULL)) die("eglInitialize");
  eglBindAPI(EGL_OPENGL_ES_API);
  EGLint ca[]={EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_SURFACE_TYPE,0,EGL_NONE}; EGLConfig c=EGL_NO_CONFIG_KHR; EGLint n=0;
  if(!eglChooseConfig(d,ca,&c,1,&n)||n<1){ c=EGL_NO_CONFIG_KHR; fprintf(stderr,"(no config; using EGL_NO_CONFIG_KHR)\n"); }
  EGLint cx[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE}; EGLContext ctx=eglCreateContext(d,c,EGL_NO_CONTEXT,cx); if(ctx==EGL_NO_CONTEXT) die("ctx");
  if(!eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,ctx)) die("makecurrent");
  printf("%s | %s\n",glGetString(GL_RENDERER),glGetString(GL_VERSION));
  size_t need=(size_t)H*STRIDE, pages=(need+4095)/4096, maplen=(pages+1)*4096;
  unsigned char* base=mmap(NULL,maplen,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0); if(base==MAP_FAILED) die("mmap");
  mprotect(base+pages*4096,4096,PROT_NONE);
  unsigned char* src=base+pages*4096-need;           /* source ends exactly at a guard page */
  for(int y=0;y<H;y++) memset(src+(size_t)y*STRIDE, (y==H-1)?200:((y==H-2)?150:100), W);
  GLuint tex; glGenTextures(1,&tex); glBindTexture(GL_TEXTURE_2D,tex);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR); glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE); glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  glTexImage2D(GL_TEXTURE_2D,0,internal,W,PADH,0,fmt,GL_UNSIGNED_BYTE,NULL); if(glGetError()) die("teximage");
  glPixelStorei(GL_UNPACK_ALIGNMENT,1); if(STRIDE!=W) glPixelStorei(GL_UNPACK_ROW_LENGTH,STRIDE);
  printf("upload %dx%d rowlen %d -> tex %dx%d %s: ",W,H,STRIDE,W,PADH,red?"R8":"LUM"); fflush(stdout);
  for(int i=0;i<3;i++){ glTexSubImage2D(GL_TEXTURE_2D,0,0,0,W,H,fmt,GL_UNSIGNED_BYTE,src); glFinish(); }
  printf("done glErr=0x%x",glGetError());
  if(red){ GLuint fbo; glGenFramebuffers(1,&fbo); glBindFramebuffer(GL_FRAMEBUFFER,fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,tex,0);
    if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE) printf(" [fbo incomplete]"); else {
      unsigned char* rb=malloc((size_t)W*4*H); glReadPixels(0,0,W,H,GL_RGBA,GL_UNSIGNED_BYTE,rb); int bad=0;
      for(int y=0;y<H;y++){ int exp=(y==H-1)?200:((y==H-2)?150:100); for(int x=0;x<W;x++) if(rb[((size_t)y*W+x)*4]!=exp){bad++;break;} }
      printf(" | readback: %d rows wrong",bad);
      for(int y=H-4;y<H;y++){ int mn=255,mx=0; for(int x=0;x<W;x++){int v=rb[((size_t)y*W+x)*4]; if(v<mn)mn=v; if(v>mx)mx=v;} printf(" r%d[%d..%d]",y,mn,mx);} } }
  printf("\n"); return 0; }
