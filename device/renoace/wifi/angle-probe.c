/* Exercise the shipped Metal EGL backend independently of Safari preferences. */
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static void angle_message(unsigned error, const char *command, int type,
                          void *thread, void *object, const char *message)
{
    (void)type; (void)thread; (void)object;
    printf("PCLM10 ANGLE: error=%#x command=%.64s message=%.240s\n",
           error, command ? command : "(none)", message ? message : "(none)");
}

int pclm10_wifi_angle_probe(void)
{
    /* Availability is cached by ANGLE, including during library initialization. */
    /* shortcut: use browser policy in this child until a dedicated GPU test binary is installed. */
    const char *previous_name = getprogname();
    setprogname("MobileSafari");
    void *library = dlopen("/System/Library/PrivateFrameworks/WebCore.framework/Frameworks/libANGLE-shared.dylib",
                           RTLD_NOW | RTLD_LOCAL);
    if (!library) {
        printf("PCLM10 ANGLE: library unavailable\n");
        setprogname(previous_name);
        return 1;
    }
    void *display = NULL, *context = NULL, *surface = NULL, *config = NULL;
    const char *stage = "symbols";
    int initialized = 0, ready = 0, result = 1, count = 0, major = 0, minor = 0;
    unsigned shader = 0;
#define LOAD(name, ret, args) \
    ret (*name) args = (void *)dlsym(library, #name); \
    if (!name) { printf("PCLM10 ANGLE: missing %s\n", #name); goto done; }
    LOAD(EGL_GetPlatformDisplayEXT, void *, (unsigned, void *, const int *));
    LOAD(EGL_Initialize, unsigned, (void *, int *, int *));
    LOAD(EGL_GetError, unsigned, (void));
    LOAD(EGL_ChooseConfig, unsigned, (void *, const int *, void **, int, int *));
    LOAD(EGL_BindAPI, unsigned, (unsigned));
    LOAD(EGL_CreateContext, void *, (void *, void *, void *, const int *));
    LOAD(EGL_CreatePbufferSurface, void *, (void *, void *, const int *));
    LOAD(EGL_MakeCurrent, unsigned, (void *, void *, void *, void *));
    LOAD(EGL_DestroySurface, unsigned, (void *, void *));
    LOAD(EGL_DestroyContext, unsigned, (void *, void *));
    LOAD(EGL_Terminate, unsigned, (void *));
    LOAD(GL_GetString, const unsigned char *, (unsigned));
    LOAD(GL_GetError, unsigned, (void));
    LOAD(GL_CreateShader, unsigned, (unsigned));
    LOAD(GL_DeleteShader, void, (unsigned));
    LOAD(GL_ClearColor, void, (float, float, float, float));
    LOAD(GL_Clear, void, (unsigned));
    LOAD(GL_ReadPixels, void, (int, int, int, int, unsigned, unsigned, void *));
#undef LOAD
    ready = 1;
    int (*debug)(void (*)(unsigned, const char *, int, void *, void *, const char *),
                 const intptr_t *) = dlsym(library, "EGL_DebugMessageControlKHR");
    if (debug)
        debug(angle_message, NULL);
    const int platform[] = {0x3203, 0x3489, 0x3038}; /* ANGLE type: Metal */
    stage = "display";
    display = EGL_GetPlatformDisplayEXT(0x3202, NULL, platform);
    if (!display)
        goto done;
    stage = "initialize";
    if (!EGL_Initialize(display, &major, &minor))
        goto done;
    initialized = 1;
    printf("PCLM10 ANGLE: Metal display initialized EGL=%d.%d\n", major, minor);
    const int attributes[] = {
        0x3040, 4, 0x3033, 1, /* OpenGL ES2, pbuffer */
        0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3021, 8, 0x3038
    };
    stage = "config";
    if (!EGL_ChooseConfig(display, attributes, &config, 1, &count) || count != 1)
        goto done;
    stage = "bind";
    if (!EGL_BindAPI(0x30a0))
        goto done;
    const int context_attributes[] = {0x3098, 2, 0x3038};
    stage = "context";
    context = EGL_CreateContext(display, config, NULL, context_attributes);
    if (!context)
        goto done;
    const int surface_attributes[] = {0x3057, 8, 0x3056, 8, 0x3038};
    stage = "surface";
    surface = EGL_CreatePbufferSurface(display, config, surface_attributes);
    if (!surface)
        goto done;
    stage = "make-current";
    if (!EGL_MakeCurrent(display, surface, surface, context))
        goto done;
    const unsigned char *renderer = GL_GetString(0x1f01);
    printf("PCLM10 ANGLE: renderer=%.160s\n", renderer ? (const char *)renderer : "(none)");
    stage = "readback";
    shader = GL_CreateShader(0x8b31);
    GL_ClearColor(0, 1, 0, 1);
    GL_Clear(0x4000);
    unsigned char pixel[4] = {0};
    GL_ReadPixels(3, 3, 1, 1, 0x1908, 0x1401, pixel);
    unsigned error = GL_GetError();
    result = !(shader && !error && pixel[0] == 0 && pixel[1] == 255 &&
               pixel[2] == 0 && pixel[3] == 255);
    printf("PCLM10 ANGLE: shader-created=%d clear-readback=%d gl-error=%#x\n",
           shader != 0, !result, error);
done:
    if (ready) {
        printf("PCLM10 ANGLE: stage=%s result=%d egl-error=%#x\n",
               stage, result, EGL_GetError());
        if (shader)
            GL_DeleteShader(shader);
        if (initialized) {
            EGL_MakeCurrent(display, NULL, NULL, NULL);
            if (surface) EGL_DestroySurface(display, surface);
            if (context) EGL_DestroyContext(display, context);
            EGL_Terminate(display);
        }
    }
    setprogname(previous_name);
    dlclose(library);
    return result;
}
