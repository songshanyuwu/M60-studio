# -*- coding: utf-8 -*-
import unittest

from m60studio.core.hid_info import (
    CAPABILITY_ORDER,
    analyze_capabilities,
    flatten_collections,
    parse_report_descriptor,
    query_m60_hid,
)

# 实机读取的 M60 HID 报告描述符(195 字节):
# 键盘(6KRO, report ID 1) + 鼠标(report ID 2) + Consumer Control(report ID 3)
# + Game Pad(report ID 4)
M60_DESCRIPTOR_HEX = (
    "05010906a1018501050719e029e7150025017501950881028101190029dd150025dd750895068100"
    "0508190129051500250175019505910295039101c0"
    "05010902a1010901a1008502050919012905150025019505750181029501750381010501093009"
    "311581257f75089502810609381581257f750895018106c0c0"
    "050c0901a1018503751095011501268c0219012a8c028100c0"
    "05010905a101850405091901291015002501750195108102"
    "05011581257f0930093109320935750895048102c0"
)


class ReportDescriptorTest(unittest.TestCase):
    def setUp(self):
        self.roots = parse_report_descriptor(bytes.fromhex(M60_DESCRIPTOR_HEX))
        self.caps = analyze_capabilities(self.roots)

    def test_top_level_collections(self):
        usages = [(c.usage_page, c.usage) for c in self.roots]
        self.assertEqual(usages, [
            (0x01, 0x06),  # 键盘
            (0x01, 0x02),  # 鼠标
            (0x0C, 0x01),  # Consumer Control
            (0x01, 0x05),  # Game Pad
        ])

    def test_m60_capabilities(self):
        self.assertTrue(self.caps["keyboard"])
        self.assertTrue(self.caps["consumer"])
        self.assertFalse(self.caps["system"])
        self.assertTrue(self.caps["media"])
        self.assertTrue(self.caps["volume"])
        self.assertTrue(self.caps["application_controls"])
        self.assertTrue(self.caps["application_launch"])
        self.assertEqual(set(CAPABILITY_ORDER) | {"keyboard"}, set(self.caps))

    def test_keyboard_report_is_6kro_boot_layout(self):
        kb = self.roots[0]
        inputs = [r for r in kb.reports if r.kind == "input"]
        self.assertEqual(len(inputs), 3)
        self.assertEqual(inputs[0].report_id, 1)
        self.assertEqual(inputs[0].bytes, 1)       # 修饰键
        self.assertTrue(inputs[1].constant)        # 保留字节
        self.assertEqual(inputs[2].report_id, 1)
        self.assertEqual(inputs[2].bytes, 6)       # 6 个键码
        # 6 键数组覆盖 0x00-0xDD
        self.assertEqual(inputs[2].usage_min, (0x07 << 16) | 0x00)
        self.assertEqual(inputs[2].usage_max, (0x07 << 16) | 0xDD)

    def test_consumer_array_declares_range(self):
        consumer = self.roots[2]
        report = [r for r in consumer.reports if r.kind == "input"][0]
        self.assertEqual(report.report_id, 3)
        self.assertEqual(report.bytes, 2)
        self.assertEqual(report.usage_min, (0x0C << 16) | 0x01)
        self.assertEqual(report.usage_max, (0x0C << 16) | 0x28C)

    def test_flatten_collections(self):
        flat = flatten_collections(self.roots)
        # 键盘 + 鼠标 各有一个子集合(Application → 内层)
        self.assertGreaterEqual(len(flat), len(self.roots))
        self.assertTrue(any(c.type == 0x00 for c in flat))

    def test_empty_descriptor(self):
        self.assertEqual(parse_report_descriptor(b""), [])
        caps = analyze_capabilities([])
        self.assertFalse(any(caps.values()))


if __name__ == "__main__":
    unittest.main()
