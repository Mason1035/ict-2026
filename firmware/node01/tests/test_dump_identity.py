"""Synthetic ELF note fixture; includes no captured RAM or device memory."""
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from check_dump_identity import inspect


def container(prefix):
    version = struct.pack('<I', 0x90002)
    name = b'ESP_CORE_DUMP_INFO\0'
    desc = version + prefix.encode().ljust(64,b'\0')
    note = struct.pack('<III',len(name),len(desc),8266) + name.ljust((len(name)+3)&~3,b'\0') + desc
    ident = b'\x7fELF\x01\x01\x01'+bytes(9)
    elf = ident + struct.pack('<HHIIIIIHHHHHH',4,94,1,0,52,0,0,52,32,1,0,0,0)
    elf += struct.pack('<IIIIIIII',4,84,0,0,len(note),len(note),0,4) + note
    data = struct.pack('<I',24+len(elf)+32) + version + bytes(16) + elf
    return data + hashlib.sha256(data).digest()


class DumpIdentity(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.raw = Path(temp.name)/'dump'; self.app = Path(temp.name)/'app.elf'
        self.app.write_bytes(b'synthetic identity fixture'); self.hash=hashlib.sha256(self.app.read_bytes()).hexdigest()
    def test_matching_prefix_and_sector_padding(self):
        self.raw.write_bytes(container(self.hash[:16])+b'\xff'*512)
        self.assertEqual(inspect(self.raw,self.app)['matched_hex_chars'],16)
    def test_bad_checksum(self):
        self.raw.write_bytes(container(self.hash)[:-1]+b'\x11')
        with self.assertRaisesRegex(ValueError,'checksum'): inspect(self.raw,self.app)
    def test_wrong_elf(self):
        self.raw.write_bytes(container('0'*16))
        with self.assertRaisesRegex(ValueError,'mismatch'): inspect(self.raw,self.app)
    def test_no_identity(self):
        self.raw.write_bytes(container(''))
        with self.assertRaises(ValueError): inspect(self.raw,self.app)
    def test_blank_card(self):
        self.raw.write_bytes(b'\xff'*512)
        with self.assertRaises(ValueError): inspect(self.raw,self.app)

if __name__=='__main__': unittest.main()
