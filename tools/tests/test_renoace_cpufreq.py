"""Exercise the actual OSM policy against hardware-table fixtures, without MMIO."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "out/community-pclm10/xnu-gpu/bsd/dev/sweet_cpufreq.c"


class CpuFrequencyTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc") and SOURCE.is_file(), "requires native C and prepared OSM source")
    def test_stock_table_cap_no_boost_and_disabled_policy(self):
        text = SOURCE.read_text()
        text = text[text.index("#define OSM_FREQ_REG"):text.index("#endif /* ARM64")]
        text = re.sub(r'__asm__ volatile\("[^"]*" ::: "memory"\);', "(void)0;", text)
        source = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
typedef uintptr_t vm_offset_t;
static uint32_t registers[3][1024];
static unsigned want=1800;
static int mapFailure=-1;
static vm_offset_t ml_io_map(uint32_t pa,unsigned size) {
    assert(size==4096);
    int i=pa==0x18323000?0:pa==0x18325800?1:pa==0x18327800?2:-1;
    assert(i>=0);return i==mapFailure?0:(vm_offset_t)registers[i];
}
static bool PE_parse_boot_argn(const char *name,void *value,unsigned size) {
    assert(!strcmp(name,"pclm10cpufreq") && size==sizeof(want));
    memcpy(value,&want,size);return true;
}
''' + text + r'''
static void fixture(void) {
    memset(registers,0,sizeof(registers));
    for(unsigned c=0;c<3;c++) {
        unsigned multiples[]={0,60,80,93,100,120,120};
        for(unsigned i=0;i<7;i++)
            registers[c][(OSM_FREQ_REG+i*OSM_ROW)/4]=(i?1u<<30:0)|(4u<<16)|multiples[i];
        registers[c][(OSM_FREQ_REG+3*OSM_ROW)/4]=(1u<<30)|(1u<<16)|93; /* single-core boost */
        registers[c][OSM_DESIRED/4]=1;
    }
}
int main(void) {
    fixture();sweet_cpufreq_init();
    for(unsigned c=0;c<3;c++) assert(registers[c][OSM_DESIRED/4]==2); /* 1536, skip boost */
    fixture();want=0;sweet_cpufreq_init();
    for(unsigned c=0;c<3;c++) assert(registers[c][OSM_DESIRED/4]==1);
    fixture();want=1;sweet_cpufreq_init();
    for(unsigned c=0;c<3;c++) assert(registers[c][OSM_DESIRED/4]==5);
    fixture();want=100;sweet_cpufreq_init();
    for(unsigned c=0;c<3;c++) assert(registers[c][OSM_DESIRED/4]==1); /* no eligible row */
    fixture();want=1800;mapFailure=1;sweet_cpufreq_init();
    assert(registers[0][OSM_DESIRED/4]==2 && registers[1][OSM_DESIRED/4]==1);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "policy.c").write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "policy.c"),
                            "-o", str(path / "policy")], check=True)
            subprocess.run([str(path / "policy")], check=True)


if __name__ == "__main__":
    unittest.main()
