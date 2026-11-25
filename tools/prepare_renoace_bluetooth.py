#!/usr/bin/env python3
"""Prepare the pinned QcaBluetooth protocol core for PCLM10's WCN3990."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from prepare_renoace_gpu import replace

QBT_SHA = "22ff97f93416452335bb61badb14c762da653487"


def prepare(source, output):
    actual = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if actual != QBT_SHA:
        raise ValueError("QcaBluetooth source pin mismatch")
    lock = json.loads((source / "tools/source-lock.json").read_text(encoding="utf-8"))
    linux = source / "out/linux"
    for name, digest in lock["files"].items():
        path = linux / Path(name).name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("locked Linux Bluetooth source mismatch: " + name)
    output.mkdir(parents=True, exist_ok=False)
    for directory in ("include", "src", "shim"):
        shutil.copytree(source / directory, output / directory)
    shutil.copytree(linux, output / "linux")
    shutil.copy(source / "NOTICE.md", output / "NOTICE.md")
    shutil.copy(source / "LICENSE", output / "LICENSE")
    shutil.copytree(source / "LICENSES", output / "LICENSES")
    adapter = output / "src/qbt_linux.c"
    replace(adapter, "qca_read_soc_version(&h,&version,QCA_WCN7850)",
            "qca_read_soc_version(&h,&version,QCA_WCN3990)")
    replace(adapter, "qca_uart_setup(&h,baud,QCA_WCN7850,version,NULL,NULL)",
            "qca_uart_setup(&h,baud,QCA_WCN3990,version,NULL,NULL)")
    # The locked Linux routine logs a legacy TLV error but does not return it.
    replace(adapter,
            "    if(e){kfree_skb(s);return ERR_PTR(e);}s->len=length;return s;",
            "    if(!e && event==HCI_EV_VENDOR && op==0xfc00 && n && "
            "((const u8 *)p)[0]==0x1e && length==3 && !s->data[0] && "
            "s->data[1]==4 && s->data[2])e=-EIO;\n"
            "    if(e){kfree_skb(s);return ERR_PTR(e);}s->len=length;return s;")
    # WCN3990 powers off with its UART pulse; the newer pre-shutdown opcode is not used.
    replace(adapter,
            "    struct hci_dev h={.q=q,.dev={.q=q}};\n"
            "    int e=q->info.state==2?qca_send_pre_shutdown_cmd(&h):0;",
            "    int e=0;")
    manifest = {
        "component_commit": actual,
        "linux_repository": lock["repository"], "linux_commit": lock["commit"],
        "linux_files": lock["files"], "controller": "QCA_WCN3990",
        "hardware_verified": False, "native_stack_connected": False,
        "shutdown_requires_board_power_off": True,
        "adapter_sha256": hashlib.sha256(adapter.read_bytes()).hexdigest(),
    }
    (output / "pclm10.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "out"):
        parser.add_argument("--" + name, type=lambda p: Path(p).resolve(), required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.out), indent=2))
