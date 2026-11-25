"""Read the USB 2 configuration power budget from the Windows hub driver."""
import ctypes as c
from ctypes import wintypes as w
import json
import struct
import uuid


def probe():
    cm = c.WinDLL("cfgmgr32")
    kernel = c.WinDLL("kernel32", use_last_error=True)
    hub_guid = c.create_string_buffer(uuid.UUID("f18a0e88-c30c-11d0-8815-00a0c906bed8").bytes_le)
    size = w.ULONG()
    if cm.CM_Get_Device_Interface_List_SizeW(c.byref(size), hub_guid, None, 0):
        raise RuntimeError("Hub list size unavailable")
    paths = c.create_unicode_buffer(size.value)
    if cm.CM_Get_Device_Interface_ListW(hub_guid, None, paths, size, 0):
        raise RuntimeError("Hub list unavailable")
    kernel.CreateFileW.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, c.c_void_p, w.DWORD,
                                       c.c_void_p, w.DWORD, c.POINTER(w.DWORD), c.c_void_p]

    def query(handle, function, payload, length):
        buf = c.create_string_buffer(length)
        buf[:len(payload)] = payload
        used = w.DWORD()
        if kernel.DeviceIoControl(handle, 0x220000 | function << 2, buf, length,
                                  buf, length, c.byref(used), None):
            return buf.raw[:used.value]
        return b""

    records = []
    for path in paths[:].split("\0"):
        if not path:
            continue
        h = kernel.CreateFileW(path, 0x40000000, 3, None, 3, 0, None)
        if h == w.HANDLE(-1).value:
            continue
        try:
            info = query(h, 258, b"", 1024)
            for port in range(1, 1 + (info[6] if len(info) >= 7 else 0)):
                device = query(h, 274, struct.pack("<I", port), 1024)
                if len(device) < 24 or device[4:6] != b"\x12\x01":
                    continue
                ident = struct.unpack_from("<HH", device, 12)
                if ident not in ((0x1209, 0x316d), (0x18d1, 0x4ee7)):
                    continue
                setup = struct.pack("<IBBHHH", port, 0x80, 6, 0x0200, 0, 4096)
                config = query(h, 260, setup, 4108)[12:]
                if len(config) < 9 or config[:2] != b"\x09\x02" or device[23] > 2:
                    continue
                records.append(dict(vid_pid="%04x:%04x" % ident, port=port,
                                    configured=device[22] == config[5] != 0,
                                    bMaxPower=config[8], usb2_budget_ma=config[8] * 2))
        finally:
            kernel.CloseHandle(h)
    return records


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2))
