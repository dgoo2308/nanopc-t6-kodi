// Kodi-like pattern: rotate NBUF LUMINANCE textures, each frame upload (row-length stride) then draw a quad
// sampling it into an RGBA FBO, read back the last rows and verify. Detects missing/garbage bottom rows.
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef EGL_PLATFORM_SURFACELESS_MESA
#define EGL_PLATFORM_SURFACELESS_MESA 0x31DD
#endif
static void die(const char*m){fprintf(stderr,"FAIL: %s (egl 0x%x gl 0x%x)\n",m,eglGetError(),glGetError());exit(2);}
static GLuint sh(GLenum t,const char*s){GLuint h=glCreateShader(t);glShaderSource(h,1,&s,0);glCompileShader(h);GLint ok;glGetShaderiv(h,GL_COMPILE_STATUS,&ok);if(!ok){char l[512];glGetShaderInfoLog(h,512,0,l);fprintf(stderr,"%s\n",l);die("shader");}return h;}
int main(int argc,char**argv){
  int W=argc>1?atoi(argv[1]):720, H=argc>2?atoi(argv[2]):302, STRIDE=argc>3?atoi(argv[3]):768, PADH=argc>4?atoi(argv[4]):H;
  int red=(argc>5&&!strcmp(argv[5],"red")); int rg=(argc>5&&!strcmp(argv[5],"rg")); int bpp=rg?2:1; int NBUF=argc>6?atoi(argv[6]):4; int FRAMES=argc>7?atoi(argv[7]):120; int OW=argc>8?atoi(argv[8]):W, OH=argc>9?atoi(argv[9]):H;
  GLenum fmt=rg?GL_RG:(red?GL_RED:GL_LUMINANCE); GLint internal=rg?GL_RG8:(red?GL_R8:GL_LUMINANCE);
  PFNEGLGETPLATFORMDISPLAYEXTPROC gpd=(PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
  EGLDisplay d=gpd?gpd(EGL_PLATFORM_SURFACELESS_MESA,EGL_DEFAULT_DISPLAY,NULL):EGL_NO_DISPLAY; if(d==EGL_NO_DISPLAY) d=eglGetDisplay(EGL_DEFAULT_DISPLAY);
  if(!eglInitialize(d,NULL,NULL)) die("eglInitialize"); eglBindAPI(EGL_OPENGL_ES_API);
  EGLint cx[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE}; EGLContext ctx=eglCreateContext(d,EGL_NO_CONFIG_KHR,EGL_NO_CONTEXT,cx); if(ctx==EGL_NO_CONTEXT) die("ctx");
  if(!eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,ctx)) die("makecurrent");
  GLuint p=glCreateProgram(); glAttachShader(p,sh(GL_VERTEX_SHADER,"#version 300 es\nin vec2 p; out vec2 t; void main(){t=p*0.5+0.5; gl_Position=vec4(p,0.0,1.0);}"));
  glAttachShader(p,sh(GL_FRAGMENT_SHADER,"#version 300 es\nprecision mediump float; uniform sampler2D s; in vec2 t; out vec4 o; void main(){o=vec4(texture(s,t).rrr,1.0);}")); glLinkProgram(p); glUseProgram(p);
  float q[8]={-1,-1, 1,-1, -1,1, 1,1}; GLuint vbo; glGenBuffers(1,&vbo); glBindBuffer(GL_ARRAY_BUFFER,vbo); glBufferData(GL_ARRAY_BUFFER,sizeof q,q,GL_STATIC_DRAW);
  GLint pl=glGetAttribLocation(p,"p"); glEnableVertexAttribArray(pl); glVertexAttribPointer(pl,2,GL_FLOAT,0,0,0);
  GLuint tex[8]; glGenTextures(NBUF,tex);
  for(int i=0;i<NBUF;i++){ glBindTexture(GL_TEXTURE_2D,tex[i]); glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR); glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE); glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D,0,internal,W,PADH,0,fmt,GL_UNSIGNED_BYTE,NULL); if(glGetError()) die("teximage"); }
  GLuint fbt,fbo; glGenTextures(1,&fbt); glBindTexture(GL_TEXTURE_2D,fbt); glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,OW,OH,0,GL_RGBA,GL_UNSIGNED_BYTE,NULL);
  glGenFramebuffers(1,&fbo); glBindFramebuffer(GL_FRAMEBUFFER,fbo); glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,fbt,0);
  if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE) die("fbo"); glViewport(0,0,OW,OH);
  unsigned char* src=malloc((size_t)H*STRIDE); unsigned char* rb=malloc((size_t)OW*4*8);
  glPixelStorei(GL_UNPACK_ALIGNMENT,1); if(STRIDE!=W*bpp) glPixelStorei(GL_UNPACK_ROW_LENGTH,STRIDE/bpp);
  int badframes=0, firstbad=-1; int checkrows=6;
  for(int f=0;f<FRAMES;f++){
    int v=40+(f%150); for(int y=0;y<H;y++) memset(src+(size_t)y*STRIDE,(y>=H-2)?v:(v/2),W*bpp);
    glBindTexture(GL_TEXTURE_2D,tex[f%NBUF]); glTexSubImage2D(GL_TEXTURE_2D,0,0,0,W,H,fmt,GL_UNSIGNED_BYTE,src);
    glDrawArrays(GL_TRIANGLE_STRIP,0,4);
    // check the last `checkrows` output rows (bottom of frame == texture rows near H-1)
    glReadPixels(0,OH-checkrows,OW,checkrows,GL_RGBA,GL_UNSIGNED_BYTE,rb); int bad=0;
    for(int r=0;r<checkrows;r++){ int oy=OH-checkrows+r; int ty=(int)(((oy+0.5)*H)/OH); int exp=(ty>=H-2)?v:(v/2);
      for(int x=0;x<OW;x+=7){ int got=rb[((size_t)r*OW+x)*4]; if(abs(got-exp)>2){bad++;break;} } }
    if(bad){ badframes++; if(firstbad<0){ firstbad=f; printf("frame %d: %d bad rows; last output rows @x=100:",f,bad); for(int r=0;r<checkrows;r++) printf(" %d",rb[((size_t)r*OW+100)*4]); printf(" (expect ~%d/%d)\n",v/2,v);} }
  }
  glFinish(); printf("%s | %dx%d stride %d tex %dx%d %s NBUF=%d out %dx%d: %d/%d frames with wrong bottom rows (first %d)\n",glGetString(GL_RENDERER),W,H,STRIDE,W,PADH,rg?"RG8":(red?"R8":"LUM"),NBUF,OW,OH,badframes,FRAMES,firstbad);
  return badframes?1:0; }
