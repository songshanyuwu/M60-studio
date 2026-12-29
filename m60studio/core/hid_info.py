# -*- coding: utf-8 -*-
"""HID 设备能力解析(参照 zFrontier 键盘测试器「HID 设备能力解析」)。

macOS 上通过 IOKit 读取 M60 的 HID 报告描述符,在纯 Python 里解析成
集合 / 报告 / 用途(usage),再判定设备声明了哪些能力:

    keyboard / consumer / system / media / volume /
    application_controls / application_launch

说明:检出仅代表报告描述符中声明了对应集合、用途或用途范围,
不等同于逐项功能实测通过。
"""
import ctypes
import ctypes.util
from dataclasses import dataclass, field
from typing import Dict, List, Optional

M60_VENDOR_ID = 0x2886
M60_PRODUCT_ID = 0xF002

# 参考页 rn: 385..459 去掉 443 与 430
_APP_LAUNCH_USAGES = tuple(u for u in range(385, 460) if u not in (443, 430))
_MEDIA_USAGES = (176, 177, 181, 182, 183, 184, 205)
_VOLUME_USAGES = (224, 226, 229, 231, 233, 234, 338, 339, 340, 341)
_APP_CONTROL_USAGES = (545, 547, 548, 549, 550, 551, 554)

COLLECTION_TYPES = {
    0x00: "Physical",
    0x01: "Application",
    0x02: "Logical",
    0x03: "Report",
    0x04: "Named",
    0x05: "Usage Switch",
    0x06: "Usage Modifier",
}

CAPABILITY_ORDER = (
    "consumer",
    "system",
    "media",
    "volume",
    "application_controls",
    "application_launch",
)

CAPABILITY_TITLES = {
    "keyboard": "Keyboard",
    "consumer": "Consumer Control",
    "system": "System Control",
    "media": "Transport Controls",
    "volume": "Audio Controls",
    "application_controls": "Generic GUI Application Controls",
    "application_launch": "Application Launch",
}


def _enc(page: int, usage: int) -> int:
    return (page << 16) | usage


@dataclass
class HidReport:
    kind: str                 # input / output / feature
    report_id: int
    bits: int
    usages: List[int]         # 已编码为 (usage_page << 16 | usage)
    usage_min: Optional[int] = None
    usage_max: Optional[int] = None
    constant: bool = False

    @property
    def bytes(self) -> int:
        return (self.bits + 7) // 8


@dataclass
class HidCollection:
    type: int
    usage_page: int
    usage: int
    reports: List[HidReport] = field(default_factory=list)
    children: List["HidCollection"] = field(default_factory=list)


def parse_report_descriptor(data: bytes) -> List[HidCollection]:
    """解析 HID 报告描述符,返回顶层集合列表。

    只覆盖能力解析需要的部分:Usage Page / Report Size / Report Count /
    Report ID / Push / Pop、Usage / Usage Minimum / Usage Maximum、
    Collection / End Collection / Input / Output / Feature。
    """
    roots: List[HidCollection] = []
    stack: List[HidCollection] = []
    global_state = {"usage_page": 0, "report_size": 0, "report_count": 0, "report_id": 0}
    global_stack: List[dict] = []
    usages: List[int] = []
    usage_min: Optional[int] = None
    usage_max: Optional[int] = None

    def resolve(v: int) -> int:
        if v >= 0x10000:
            return v
        return _enc(global_state["usage_page"], v)

    i = 0
    n = len(data)
    while i < n:
        prefix = data[i]
        i += 1
        if prefix == 0xFE:  # long item: 跳过
            if i + 2 > n:
                break
            size = data[i]
            i += 2 + size
            continue
        size = (0, 1, 2, 4)[prefix & 0x03]
        type_code = (prefix >> 2) & 0x03
        tag = (prefix >> 4) & 0x0F
        if i + size > n:
            break
        raw = data[i:i + size]
        i += size
        val = int.from_bytes(raw, "little", signed=False) if size else 0

        if type_code == 0x01:  # Global
            if tag == 0x0:
                global_state["usage_page"] = val
            elif tag == 0x7:
                global_state["report_size"] = val
            elif tag == 0x8:
                global_state["report_id"] = val
            elif tag == 0x9:
                global_state["report_count"] = val
            elif tag == 0xA:
                global_stack.append(dict(global_state))
            elif tag == 0xB and global_stack:
                global_state = global_stack.pop()
        elif type_code == 0x02:  # Local
            if tag == 0x0:
                usages.append(resolve(val))
            elif tag == 0x1:
                usage_min = resolve(val)
            elif tag == 0x2:
                usage_max = resolve(val)
        elif type_code == 0x00:  # Main
            if tag == 0xA:  # Collection
                first = usages[0] if usages else (usage_min if usage_min is not None else 0)
                col = HidCollection(
                    type=val,
                    usage_page=(first >> 16) & 0xFFFF,
                    usage=first & 0xFFFF,
                )
                if stack:
                    stack[-1].children.append(col)
                else:
                    roots.append(col)
                stack.append(col)
            elif tag == 0xC:  # End Collection
                if stack:
                    stack.pop()
            elif tag in (0x8, 0x9, 0xB):  # Input / Output / Feature
                kind = {0x8: "input", 0x9: "output", 0xB: "feature"}[tag]
                report = HidReport(
                    kind=kind,
                    report_id=global_state["report_id"],
                    bits=global_state["report_size"] * global_state["report_count"],
                    usages=list(usages),
                    usage_min=usage_min,
                    usage_max=usage_max,
                    constant=bool(val & 0x01),
                )
                if stack:
                    stack[-1].reports.append(report)
            # 任意 Main item 之后清空局部状态
            usages = []
            usage_min = None
            usage_max = None

    return roots


def flatten_collections(roots: List[HidCollection]) -> List[HidCollection]:
    result: List[HidCollection] = []

    def walk(cols: List[HidCollection]) -> None:
        for c in cols:
            result.append(c)
            walk(c.children)

    walk(roots)
    return result


def _input_has_usage(inputs: List[HidReport], page: int, usage: int) -> bool:
    key = _enc(page, usage)
    for item in inputs:
        if item.constant:
            continue
        if key in item.usages:
            return True
        if (item.usage_min is not None and item.usage_max is not None
                and item.usage_min <= key <= item.usage_max):
            return True
    return False


def analyze_capabilities(roots: List[HidCollection]) -> Dict[str, bool]:
    cols = flatten_collections(roots)
    inputs = [r for c in cols for r in c.reports if r.kind == "input"]

    def has_collection(page: int, usage: int) -> bool:
        return any(c.usage_page == page and c.usage == usage for c in cols)

    return {
        "keyboard": has_collection(0x01, 0x06),
        "consumer": has_collection(0x0C, 0x01),
        "system": has_collection(0x01, 0x80),
        "media": any(_input_has_usage(inputs, 0x0C, u) for u in _MEDIA_USAGES),
        "volume": any(_input_has_usage(inputs, 0x0C, u) for u in _VOLUME_USAGES),
        "application_controls": any(
            _input_has_usage(inputs, 0x0C, u) for u in _APP_CONTROL_USAGES),
        "application_launch": any(
            _input_has_usage(inputs, 0x0C, u) for u in _APP_LAUNCH_USAGES),
    }


def _report_dict(r: HidReport) -> dict:
    d = {
        "type": r.kind,
        "reportId": r.report_id,
        "bytes": r.bytes,
    }
    if r.usages:
        d["usages"] = [f"0x{u:08X}" for u in r.usages]
    if r.usage_min is not None and r.usage_max is not None:
        d["usageRange"] = [f"0x{r.usage_min:08X}", f"0x{r.usage_max:08X}"]
    return d


def _collection_dict(c: HidCollection) -> dict:
    return {
        "type": COLLECTION_TYPES.get(c.type, f"0x{c.type:02X}"),
        "usage": f"0x{c.usage_page:04X}:0x{c.usage:04X}",
        "reports": [_report_dict(r) for r in c.reports],
        "children": [_collection_dict(ch) for ch in c.children],
    }


@dataclass
class HidDeviceInfo:
    vendor_id: int
    product_id: int
    product_name: str
    manufacturer: str
    serial_number: str
    version_bcd: int
    primary_usage_page: int
    primary_usage: int
    descriptor: bytes
    collections: List[HidCollection]
    capabilities: Dict[str, bool]

    @property
    def version_string(self) -> str:
        return f"{self.version_bcd >> 8}.{self.version_bcd & 0xFF:02d}"

    @property
    def descriptor_hex(self) -> str:
        return self.descriptor.hex()

    def collections_json_data(self) -> list:
        return [_collection_dict(c) for c in self.collections]


# ---------------------------------------------------------------------------
# IOKit 绑定(ctypes)。注意:CopyDevices 可能返回 NULL,调用 CFSet* 前必须判空。
# ---------------------------------------------------------------------------

class _CF:
    _lib = None
    _io = None
    _ready = False

    @classmethod
    def load(cls) -> bool:
        if cls._ready:
            return True
        try:
            cf_path = ctypes.util.find_library("CoreFoundation")
            io_path = ctypes.util.find_library("IOKit")
            if not cf_path or not io_path:
                return False
            cf = ctypes.cdll.LoadLibrary(cf_path)
            io = ctypes.cdll.LoadLibrary(io_path)
            vp = ctypes.c_void_p

            cf.CFStringCreateWithCString.restype = vp
            cf.CFStringCreateWithCString.argtypes = [vp, ctypes.c_char_p, ctypes.c_uint32]
            cf.CFNumberCreate.restype = vp
            cf.CFNumberCreate.argtypes = [vp, ctypes.c_int, vp]
            cf.CFDictionaryCreate.restype = vp
            cf.CFDictionaryCreate.argtypes = [vp, ctypes.POINTER(vp), ctypes.POINTER(vp),
                                              ctypes.c_long, vp, vp]
            cf.CFSetGetCount.restype = ctypes.c_long
            cf.CFSetGetCount.argtypes = [vp]
            cf.CFSetGetValues.argtypes = [vp, ctypes.POINTER(vp)]
            cf.CFDataGetLength.restype = ctypes.c_long
            cf.CFDataGetLength.argtypes = [vp]
            cf.CFDataGetBytePtr.restype = ctypes.POINTER(ctypes.c_ubyte)
            cf.CFDataGetBytePtr.argtypes = [vp]
            cf.CFGetTypeID.restype = ctypes.c_ulong
            cf.CFGetTypeID.argtypes = [vp]
            cf.CFStringGetTypeID.restype = ctypes.c_ulong
            cf.CFNumberGetTypeID.restype = ctypes.c_ulong
            cf.CFDataGetTypeID.restype = ctypes.c_ulong
            cf.CFStringGetCString.argtypes = [vp, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
            cf.CFStringGetCString.restype = ctypes.c_bool
            cf.CFNumberGetValue.argtypes = [vp, ctypes.c_int, vp]
            cf.CFNumberGetValue.restype = ctypes.c_bool
            cf.CFRelease.argtypes = [vp]

            io.IOHIDManagerCreate.restype = vp
            io.IOHIDManagerCreate.argtypes = [vp, ctypes.c_uint32]
            io.IOHIDManagerSetDeviceMatching.argtypes = [vp, vp]
            io.IOHIDManagerCopyDevices.restype = vp
            io.IOHIDManagerCopyDevices.argtypes = [vp]
            io.IOHIDDeviceGetProperty.restype = vp
            io.IOHIDDeviceGetProperty.argtypes = [vp, vp]

            cls._lib = cf
            cls._io = io
            cls._ready = True
            return True
        except Exception:
            return False

    @classmethod
    def cfstr(cls, text: str):
        return cls._lib.CFStringCreateWithCString(None, text.encode("utf-8"), 0x08000100)

    @classmethod
    def cfint(cls, value: int):
        v = ctypes.c_int(value)
        return cls._lib.CFNumberCreate(None, 3, ctypes.byref(v))  # kCFNumberSInt32Type

    @classmethod
    def property(cls, device, name: str):
        key = cls.cfstr(name)
        try:
            ref = cls._io.IOHIDDeviceGetProperty(device, key)
            if not ref:
                return None
            tid = cls._lib.CFGetTypeID(ref)
            if tid == cls._lib.CFStringGetTypeID():
                buf = ctypes.create_string_buffer(512)
                ok = cls._lib.CFStringGetCString(ref, buf, 512, 0x08000100)
                return buf.value.decode("utf-8", "replace") if ok else None
            if tid == cls._lib.CFNumberGetTypeID():
                out = ctypes.c_int64()
                ok = cls._lib.CFNumberGetValue(ref, 4, ctypes.byref(out))
                return out.value if ok else None
            if tid == cls._lib.CFDataGetTypeID():
                length = cls._lib.CFDataGetLength(ref)
                ptr = cls._lib.CFDataGetBytePtr(ref)
                if not ptr or length <= 0:
                    return b""
                return bytes(ptr[i] for i in range(length))
            return None
        finally:
            cls._lib.CFRelease(key)


def query_hid_device(vendor_id: int = M60_VENDOR_ID,
                     product_id: int = M60_PRODUCT_ID) -> Optional[HidDeviceInfo]:
    """读取指定 VID/PID 的 HID 设备信息与能力;失败返回 None。"""
    if not _CF.load():
        return None
    cf = _CF._lib
    io = _CF._io
    keys = [_CF.cfstr("VendorID"), _CF.cfstr("ProductID")]
    vals = [_CF.cfint(vendor_id), _CF.cfint(product_id)]
    matching = None
    mgr = None
    devices = None
    try:
        karr = (ctypes.c_void_p * 2)(*keys)
        varr = (ctypes.c_void_p * 2)(*vals)
        matching = cf.CFDictionaryCreate(None, karr, varr, 2, None, None)
        mgr = io.IOHIDManagerCreate(None, 0)
        if not matching or not mgr:
            return None
        io.IOHIDManagerSetDeviceMatching(mgr, matching)
        devices = io.IOHIDManagerCopyDevices(mgr)
        if not devices:
            return None
        count = cf.CFSetGetCount(devices)
        if count <= 0:
            return None
        arr = (ctypes.c_void_p * count)()
        cf.CFSetGetValues(devices, arr)

        chosen = None
        for dev in arr:
            if _CF.property(dev, "PrimaryUsagePage") == 0x01 and \
                    _CF.property(dev, "PrimaryUsage") == 0x06:
                chosen = dev
                break
        if chosen is None:
            chosen = arr[0]

        descriptor = _CF.property(chosen, "ReportDescriptor")
        if not isinstance(descriptor, (bytes, bytearray)):
            descriptor = b""
        descriptor = bytes(descriptor)
        collections = parse_report_descriptor(descriptor)
        version = _CF.property(chosen, "VersionNumber")
        return HidDeviceInfo(
            vendor_id=vendor_id,
            product_id=product_id,
            product_name=str(_CF.property(chosen, "Product") or ""),
            manufacturer=str(_CF.property(chosen, "Manufacturer") or ""),
            serial_number=str(_CF.property(chosen, "SerialNumber") or ""),
            version_bcd=int(version) if isinstance(version, int) else 0,
            primary_usage_page=int(_CF.property(chosen, "PrimaryUsagePage") or 0),
            primary_usage=int(_CF.property(chosen, "PrimaryUsage") or 0),
            descriptor=descriptor,
            collections=collections,
            capabilities=analyze_capabilities(collections),
        )
    except Exception:
        return None
    finally:
        for ref in (devices, mgr, matching, *keys, *vals):
            if ref:
                try:
                    cf.CFRelease(ref)
                except Exception:
                    pass


def query_m60_hid() -> Optional[HidDeviceInfo]:
    return query_hid_device(M60_VENDOR_ID, M60_PRODUCT_ID)
