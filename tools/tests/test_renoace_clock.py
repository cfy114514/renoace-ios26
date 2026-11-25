from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
class ClockTests(unittest.TestCase):
    def test_bootstrap_uses_matching_synchronized_ntp_without_changing_a_valid_clock(self):
        production = (ROOT / "device/renoace/wifi/bootstrap-clock.c").read_text()
        fixture = r'''
#define _DEFAULT_SOURCE
#include <assert.h>
#include <arpa/inet.h>
#include <errno.h>
#include <netdb.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static const char *mode;
static unsigned queries, frees, sets, time_calls;
static struct sockaddr_in endpoint;
static struct addrinfo resolved;
static time_t fake_time(time_t *out) {
    (void)out; time_calls++;
    return !strcmp(mode,"existing") || (!strcmp(mode,"raced") && time_calls>1)
        ? 1794615000 : 98;
}
static int fake_set(const struct timeval *utc,const struct timezone *zone) {
    assert(!zone && utc->tv_sec==1794615000 && utc->tv_usec==500000);
    sets++;
    if(!strcmp(mode,"denied")) {errno=EPERM;return -1;}
    return 0;
}
static void fake_random(void *bytes,size_t size) {
    assert(size==8);memset(bytes,0xa5,size);
}
static int fake_resolve(const char *host,const char *service,
    const struct addrinfo *hints,struct addrinfo **out) {
    assert(!strcmp(host,"time.apple.com") || !strcmp(host,"ntp.aliyun.com") ||
           !strcmp(host,"time.windows.com"));
    assert(!strcmp(service,"123") && hints->ai_family==AF_INET &&
           hints->ai_socktype==SOCK_DGRAM);
    queries++;
    if(!strcmp(mode,"dns"))return EAI_NONAME;
    resolved.ai_family=AF_INET;resolved.ai_socktype=SOCK_DGRAM;
    resolved.ai_addr=(void *)&endpoint;resolved.ai_addrlen=sizeof(endpoint);
    *out=&resolved;return 0;
}
static void fake_free(struct addrinfo *value) {assert(value==&resolved);frees++;}
#define time fake_time
#define settimeofday fake_set
#define arc4random_buf fake_random
#define getaddrinfo fake_resolve
#define freeaddrinfo fake_free
''' + production + r'''
int main(int argc,char **argv) {
    assert(argc==2);mode=argv[1];
    int valid=!strcmp(mode,"valid") || !strcmp(mode,"v3") ||
              !strcmp(mode,"existing") || !strcmp(mode,"raced");
    int no_network=!strcmp(mode,"existing") || !strcmp(mode,"dns");
    pid_t server=-1;int listener=-1;
    if(!no_network) {
        listener=socket(AF_INET,SOCK_DGRAM,0);assert(listener>=0);
        endpoint.sin_family=AF_INET;endpoint.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        assert(bind(listener,(void *)&endpoint,sizeof(endpoint))==0);
        socklen_t size=sizeof(endpoint);
        assert(getsockname(listener,(void *)&endpoint,&size)==0);
        struct timeval timeout={.tv_sec=5};
        assert(setsockopt(listener,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout))==0);
        server=fork();assert(server>=0);
        if(!server) {
            unsigned requests=valid || !strcmp(mode,"denied") ? 1 : 3;
            for(unsigned i=0;i<requests;i++) {
                unsigned char request[48],reply[48]={0};
                struct sockaddr_in peer;socklen_t length=sizeof(peer);
                assert(recvfrom(listener,request,sizeof(request),0,(void *)&peer,&length)==48);
                assert(request[0]==0x23);
                reply[0]=!strcmp(mode,"v3")?0x1c:0x24;reply[1]=2;
                memcpy(reply+24,request+40,8);
                uint32_t seconds=htonl(2208988800U+1794615000U),fraction=htonl(0x80000000);
                memcpy(reply+40,&seconds,4);memcpy(reply+44,&fraction,4);
                if(!strcmp(mode,"nonce"))reply[24]^=1;
                if(!strcmp(mode,"unsynced"))reply[0]|=0xc0;
                if(!strcmp(mode,"mode"))reply[0]=0x23;
                if(!strcmp(mode,"version"))reply[0]=0x14;
                if(!strcmp(mode,"stratum"))reply[1]=0;
                if(!strcmp(mode,"old")) {seconds=htonl(2208988800U+1000U);memcpy(reply+40,&seconds,4);}
                if(!strcmp(mode,"era")) {seconds=htonl(1);memcpy(reply+40,&seconds,4);}
                size_t count=!strcmp(mode,"short")?47:48;
                assert(sendto(listener,reply,count,0,(void *)&peer,length)==(ssize_t)count);
            }
            close(listener);_exit(0);
        }
    }
    int result=pclm10_wifi_bootstrap_clock();
    assert(result==(valid?0:1));
    assert(sets==(!strcmp(mode,"valid") || !strcmp(mode,"v3") || !strcmp(mode,"denied")?1U:0U));
    assert(queries==(!strcmp(mode,"existing")?0U:valid || !strcmp(mode,"denied")?1U:3U));
    assert(frees==(!strcmp(mode,"dns")?0U:queries));
    if(server>0) {
        int status;assert(waitpid(server,&status,0)==server);
        assert(WIFEXITED(status) && WEXITSTATUS(status)==0);close(listener);
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "clock.c"
            executable = Path(directory) / "clock"
            source.write_text(fixture)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-no-pie",
                            str(source), "-o", str(executable)], check=True)
            for case in ("valid", "v3", "existing", "raced", "denied", "dns", "nonce",
                         "unsynced", "mode", "version", "stratum", "old", "era", "short"):
                with self.subTest(case=case):
                    subprocess.run([str(executable), case], check=True, timeout=20)
