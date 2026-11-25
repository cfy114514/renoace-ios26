/* A fixed loopback page separates browser execution from external page loading. */
#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

extern int pclm10_wifi_open_safari(void);

static const char page[] =
    "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'>"
    "<title>PCLM10 browser probe</title>"
    "<style>body{margin:16px;background:white;color:black;font:18px sans-serif}"
    ".bars{display:flex;height:80px}.bars b{flex:1;color:white;padding:8px}"
    "canvas,img{display:block;border:2px solid black;margin:6px 0;width:240px;height:40px}"
    "#promoted{transform:translateZ(0);will-change:transform}"
    "#box{width:40px;height:40px;background:purple;will-change:transform}</style>"
    "<h2>PCLM10 browser probe</h2>"
    "<div class=bars><b style=background:red>RED</b><b style=background:green>GREEN</b>"
    "<b style=background:blue>BLUE</b></div>"
    "<svg width=240 height=80><defs><linearGradient id=g><stop stop-color='orange'/>"
    "<stop offset='1' stop-color='blue'/></linearGradient></defs>"
    "<path d='M0 70 Q120 -60 240 70Z' fill='url(#g)'/>"
    "<text x=80 y=65 fill=black>SVG</text></svg>"
    "<p id=status>JavaScript pending</p>"
    "<canvas id=c2 width=240 height=80></canvas>"
    "<canvas id=scaled width=480 height=160></canvas>"
    "<img id=mirror width=240 height=80 alt='Canvas PNG mirror'>"
    "<canvas id=promoted width=240 height=80></canvas>"
    "<canvas id=cg width=240 height=80></canvas><div id=box></div>"
    "<p id=raf>Animation pending</p><script>"
    "const note=x=>{document.getElementById('status').textContent=x;"
    "fetch('/step/'+x,{cache:'no-store'}).catch(()=>{});};"
    "const detail=x=>fetch('/detail/webgl?m='+encodeURIComponent(String(x).slice(0,160)),"
    "{cache:'no-store'}).catch(()=>{});"
    "window.onerror=()=>note('js-error');note('js-start');"
    "note('canvas2d-start');try{const c=document.getElementById('c2').getContext('2d');"
    "c.fillStyle='red';c.fillRect(0,0,240,80);c.fillStyle='white';"
    "c.font='24px sans-serif';c.fillText('Canvas 2D',40,50);"
    "const p=c.getImageData(2,2,1,1).data;"
    "note(p[0]===255&&p[1]===0&&p[2]===0&&p[3]===255?"
    "'canvas2d-ok':'canvas2d-bad');"
    "try{const img=document.getElementById('mirror');"
    "img.onload=()=>note('canvas-png-loaded');img.onerror=()=>note('canvas-png-error');"
    "img.src=document.getElementById('c2').toDataURL('image/png');}"
    "catch(e){note('canvas-png-error');}}catch(e){note('canvas2d-error');}"
    "note('canvas2d-copy-start');try{"
    "const c=document.getElementById('scaled').getContext('2d');"
    "c.fillStyle='lime';c.fillRect(0,0,480,160);"
    "c.drawImage(document.getElementById('c2'),0,0);"
    "const q=c.getImageData(2,2,1,1).data;"
    "const edge=c.getImageData(478,158,1,1).data;"
    "detail('copy2d pixel: '+q+' outside: '+edge);"
    "note(q[0]===255&&q[1]===0&&q[2]===0&&q[3]===255&&"
    "edge[0]===0&&edge[1]===255&&edge[2]===0&&edge[3]===255?"
    "'canvas2d-copy-ok':'canvas2d-copy-bad');"
    "}catch(e){note('canvas2d-copy-error');}"
    "note('canvas2d-scaled-start');try{"
    "const c=document.getElementById('scaled').getContext('2d');"
    "c.fillStyle='lime';c.fillRect(0,0,480,160);"
    "c.drawImage(document.getElementById('c2'),0,0,480,160);"
    "const q=c.getImageData(2,2,1,1).data;"
    "const edge=c.getImageData(478,158,1,1).data;"
    "detail('scaled2d pixel: '+q+' edge: '+edge);"
    "note(q[0]===255&&q[1]===0&&q[2]===0&&q[3]===255&&"
    "edge[0]===255&&edge[1]===0&&edge[2]===0&&edge[3]===255?"
    "'canvas2d-scaled-ok':'canvas2d-scaled-bad');"
    "}catch(e){note('canvas2d-scaled-error');}"
    /* Keep the original canvas: promotion tests a separate composition path. */
    "note('canvas2d-promoted-start');try{"
    "const c=document.getElementById('promoted').getContext('2d');"
    "c.fillStyle='cyan';c.fillRect(0,0,240,80);c.fillStyle='black';"
    "c.font='20px sans-serif';c.fillText('Promoted 2D',40,50);"
    "const p=c.getImageData(2,2,1,1).data;"
    "note(p[0]===0&&p[1]===255&&p[2]===255&&p[3]===255?"
    "'canvas2d-promoted-ok':'canvas2d-promoted-bad');"
    "}catch(e){note('canvas2d-promoted-error');}"
    "note('webgl-start');try{const canvas=document.getElementById('cg');"
    "canvas.addEventListener('webglcontextcreationerror',e=>detail('creation: '+e.statusMessage));"
    "canvas.addEventListener('webglcontextlost',e=>detail('lost: '+e.statusMessage));"
    "const gl=canvas.getContext('webgl');"
    "if(!gl){note('webgl-unavailable');}else{"
    "detail('renderer: '+gl.getParameter(gl.RENDERER));"
    "detail('contextLost: '+gl.isContextLost()+' error: '+gl.getError()"
    "+' attributes: '+!!gl.getContextAttributes());"
    "const shader=(type,src)=>{const s=gl.createShader(type);gl.shaderSource(s,src);"
    "gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))"
    "throw new Error((type===gl.VERTEX_SHADER?'vertex: ':'fragment: ')+gl.getShaderInfoLog(s));return s;};"
    "const p=gl.createProgram();"
    "gl.attachShader(p,shader(gl.VERTEX_SHADER,"
    "'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}'));"
    "gl.attachShader(p,shader(gl.FRAGMENT_SHADER,"
    "'precision mediump float;void main(){gl_FragColor=vec4(0.,1.,0.,1.);}'));"
    "gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))"
    "throw new Error('link: '+gl.getProgramInfoLog(p));"
    "gl.useProgram(p);gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());"
    "gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);"
    "const a=gl.getAttribLocation(p,'p');gl.enableVertexAttribArray(a);"
    "gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);gl.viewport(0,0,240,80);"
    "gl.clearColor(1,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT);gl.drawArrays(gl.TRIANGLES,0,3);"
    "const q=new Uint8Array(4);gl.readPixels(120,40,1,1,gl.RGBA,gl.UNSIGNED_BYTE,q);"
    "note(gl.getError()===gl.NO_ERROR&&q[0]===0&&q[1]===255&&q[2]===0&&q[3]===255?"
    "'webgl-ok':'webgl-bad');"
    "note('webgl-texture-start');try{const t=gl.createProgram();"
    "gl.attachShader(t,shader(gl.VERTEX_SHADER,"
    "'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}'));"
    "gl.attachShader(t,shader(gl.FRAGMENT_SHADER,"
    "'precision mediump float;uniform sampler2D tex;"
    "void main(){gl_FragColor=texture2D(tex,vec2(0.01));}'));"
    "gl.linkProgram(t);if(!gl.getProgramParameter(t,gl.LINK_STATUS))"
    "throw new Error('texture link: '+gl.getProgramInfoLog(t));"
    "gl.useProgram(t);const b=gl.getAttribLocation(t,'p');"
    "gl.enableVertexAttribArray(b);gl.vertexAttribPointer(b,2,gl.FLOAT,false,0,0);"
    "gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());"
    "gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);"
    "gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);"
    "gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);"
    "gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);"
    "gl.uniform1i(gl.getUniformLocation(t,'tex'),0);"
    "gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,"
    "new Uint8Array([0,0,255,255]));"
    "gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT);gl.drawArrays(gl.TRIANGLES,0,3);"
    "q.fill(90);gl.readPixels(120,40,1,1,gl.RGBA,gl.UNSIGNED_BYTE,q);"
    "let error=gl.getError();detail('texel: '+q+' error: '+error);"
    "note(error===gl.NO_ERROR&&q[0]===0&&q[1]===0&&q[2]===255&&q[3]===255?"
    "'webgl-texel-ok':'webgl-texel-bad');"
    /* Reuse the texture with two distinct canvas colors: a stale upload must fail. */
    "for(const [id,r,g,b,label] of [['c2',255,0,0,'canvas'],"
    "['promoted',0,255,255,'promoted']]){"
    "gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,"
    "document.getElementById(id));"
    "gl.clearColor(0,1,0,1);gl.clear(gl.COLOR_BUFFER_BIT);gl.drawArrays(gl.TRIANGLES,0,3);"
    "q.fill(90);gl.readPixels(120,40,1,1,gl.RGBA,gl.UNSIGNED_BYTE,q);"
    "error=gl.getError();detail(label+' texture: '+q+' error: '+error);"
    "note('webgl-'+label+(error===gl.NO_ERROR&&"
    "q[0]===r&&q[1]===g&&q[2]===b&&q[3]===255?'-ok':'-bad'));}"
    "}catch(e){note('webgl-texture-error');detail(e.message||String(e));}"
    "finally{gl.useProgram(p);gl.drawArrays(gl.TRIANGLES,0,3);}"
    "}}catch(e){note('webgl-error');detail(e.message||String(e));}"
    "let count=0,start;const tick=t=>{if(start===undefined)start=t;"
    "document.getElementById('box').style.transform='translateX('+(count%40)*4+'px)';"
    "if(++count<60){requestAnimationFrame(tick);}else{"
    "const ms=Math.max(1,Math.round(t-start));"
    "document.getElementById('raf').textContent='60 animation callbacks / '+ms+' ms';"
    "fetch('/step/raf-60?ms='+ms,{cache:'no-store'}).catch(()=>{})"
    ".finally(()=>fetch('/step/done',{cache:'no-store'}).catch(()=>{}));}};"
    "requestAnimationFrame(tick);</script>";

static double probe_now(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

static int probe_send(int fd, const char *data, size_t bytes)
{
    while (bytes) {
        ssize_t sent = send(fd, data, bytes, 0);
        if (sent < 0 && errno == EINTR)
            continue;
        if (sent <= 0)
            return -1;
        data += sent;
        bytes -= (size_t)sent;
    }
    return 0;
}

int pclm10_wifi_browser_probe(void)
{
    int listener = socket(AF_INET, SOCK_STREAM, 0), result = 1;
    if (listener < 0)
        return 1;
    signal(SIGPIPE, SIG_IGN);
    int reuse = 1;
    setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));
    struct sockaddr_in address = {0};
    address.sin_family = AF_INET;
#ifdef __APPLE__
    address.sin_len = sizeof(address);
#endif
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    address.sin_port = htons(47680);
    if (bind(listener, (struct sockaddr *)&address, sizeof(address)) || listen(listener, 8)) {
        printf("PCLM10 WEB PROBE: listener failed errno=%d\n", errno);
        goto done;
    }
    if (pclm10_wifi_open_safari())
        goto done;
    double deadline = probe_now() + 40;
    unsigned requests = 0;
    while (requests < 64 && probe_now() < deadline) {
        struct pollfd incoming = {.fd = listener, .events = POLLIN};
        int ready = poll(&incoming, 1, 500);
        if (ready < 0 && errno == EINTR)
            continue;
        if (ready < 0)
            break;
        if (!ready)
            continue;
        int client = accept(listener, NULL, NULL);
        if (client < 0)
            break;
        requests++;
        struct timeval timeout = {.tv_sec = 1};
        setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
        setsockopt(client, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));
        char request[2048] = {0}, target[768] = {0}, method[8], version[16];
        size_t used = 0;
        while (used < sizeof(request) - 1 && !strstr(request, "\r\n\r\n")) {
            ssize_t count = recv(client, request + used, sizeof(request) - 1 - used, 0);
            if (count < 0 && errno == EINTR)
                continue;
            if (count <= 0)
                break;
            used += (size_t)count;
            request[used] = 0;
        }
        int status = 404, finished = 0;
        const char *body = "";
        size_t bytes = 0;
        if (strstr(request, "\r\n\r\n") &&
            sscanf(request, "%7s %767s %15s", method, target, version) == 3 &&
            !strcmp(method, "GET") &&
            (!strcmp(version, "HTTP/1.1") || !strcmp(version, "HTTP/1.0"))) {
            if (!strcmp(target, "/")) {
                status = 200;
                body = page;
                bytes = sizeof(page) - 1;
                printf("PCLM10 WEB PROBE: HTML served\n");
            } else {
                static const char *const events[] = {
                    "js-start", "js-error", "canvas2d-start", "canvas2d-ok", "canvas2d-bad",
                    "canvas2d-error", "canvas-png-loaded", "canvas-png-error",
                    "canvas2d-copy-start", "canvas2d-copy-ok",
                    "canvas2d-copy-bad", "canvas2d-copy-error",
                    "canvas2d-scaled-start", "canvas2d-scaled-ok",
                    "canvas2d-scaled-bad", "canvas2d-scaled-error",
                    "canvas2d-promoted-start", "canvas2d-promoted-ok",
                    "canvas2d-promoted-bad", "canvas2d-promoted-error",
                    "webgl-start", "webgl-ok", "webgl-bad", "webgl-error",
                    "webgl-texture-start", "webgl-texel-ok", "webgl-texel-bad",
                    "webgl-canvas-ok", "webgl-canvas-bad",
                    "webgl-promoted-ok", "webgl-promoted-bad", "webgl-texture-error",
                    "webgl-unavailable", "done"
                };
                for (size_t i = 0; i < sizeof(events) / sizeof(events[0]); i++) {
                    if (!strncmp(target, "/step/", 6) && !strcmp(target + 6, events[i])) {
                        status = 204;
                        finished = !strcmp(events[i], "done");
                        printf("PCLM10 WEB PROBE: %s\n", events[i]);
                        break;
                    }
                }
                const char *prefix = "/step/raf-60?ms=";
                if (!strncmp(target, prefix, strlen(prefix))) {
                    char *end;
                    unsigned long ms = strtoul(target + strlen(prefix), &end, 10);
                    if (!*end && ms > 0 && ms <= 60000) {
                        status = 204;
                        printf("PCLM10 WEB PROBE: 60 animation callbacks ms=%lu\n", ms);
                    }
                }
                const char *detail_prefix = "/detail/webgl?m=";
                if (!strncmp(target, detail_prefix, strlen(detail_prefix))) {
                    const unsigned char *detail = (const void *)(target + strlen(detail_prefix));
                    int valid = *detail != 0;
                    for (const unsigned char *p = detail; *p && valid; p++) {
                        if (*p == '%') {
                            if (!isxdigit(p[1]) || !isxdigit(p[2]))
                                valid = 0;
                            else
                                p += 2;
                        } else if (!isalnum(*p) && !strchr("-_.!~*'()", *p)) {
                            valid = 0;
                        }
                    }
                    if (valid) {
                        status = 204;
                        printf("PCLM10 WEB PROBE: WebGL detail %s\n", detail);
                    }
                }
            }
        }
        char header[256];
        int length = snprintf(header, sizeof(header),
            "HTTP/1.1 %d %s\r\nContent-Type: text/html; charset=utf-8\r\n"
            "Content-Length: %zu\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n",
            status, status == 200 ? "OK" : status == 204 ? "No Content" : "Not Found", bytes);
        if (length > 0 && (size_t)length < sizeof(header) &&
            !probe_send(client, header, (size_t)length))
            probe_send(client, body, bytes);
        close(client);
        if (finished) {
            result = 0;
        }
    }
    printf("PCLM10 WEB PROBE: collection ended; inspect individual steps and pixels\n");
done:
    close(listener);
    return result;
}
