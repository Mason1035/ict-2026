"""Check the flash container SHA-256 and its ELF note before running offline GDB."""
import hashlib
import json
import re
import sys
from pathlib import Path
from elftools.elf.elffile import ELFFile
from io import BytesIO


def inspect(raw, elf):
    full = raw.read_bytes()
    length = int.from_bytes(full[:4], 'little')
    if not 64 < length <= len(full):
        raise ValueError('invalid dump length')
    dump = full[:length]
    if hashlib.sha256(dump[:-32]).digest() != dump[-32:]:
        raise ValueError('dump SHA-256 checksum mismatch')
    # In IDF 5.5 the versioned container header precedes the ELF payload.
    offset = next((n for n in (16, 20, 24) if dump[n:n+4] == b'\x7fELF'), None)
    if offset is None:
        raise ValueError('unknown container header')
    core = ELFFile(BytesIO(dump[offset:-32]))
    if core.header.e_type != 'ET_CORE' or core.header.e_machine != 'EM_XTENSA':
        raise ValueError('unexpected core target')
    notes = [note.n_desc for seg in core.iter_segments() if seg.header.p_type == 'PT_NOTE'
             for note in seg.iter_notes() if note.n_name == 'ESP_CORE_DUMP_INFO' and note.n_type == 8266]
    if len(notes) != 1 or not isinstance(notes[0], bytes) or len(notes[0]) < 68:
        raise ValueError('missing or invalid dump identity note')
    if notes[0][:4] != dump[4:8]:
        raise ValueError('version mismatch')
    prefix = notes[0][4:68].rstrip(b'\0').decode('ascii').lower()
    actual = hashlib.sha256(elf.read_bytes()).hexdigest()
    if not re.fullmatch('[0-9a-f]{16}|[0-9a-f]{64}', prefix) or not actual.startswith(prefix):
        raise ValueError('ELF identity mismatch')
    return dict(raw_sha256=hashlib.sha256(full).hexdigest(), elf_sha256=actual,
                dump_bytes=length, crash_elf_sha256=prefix, matched_hex_chars=len(prefix))

if __name__ == '__main__':
    print(json.dumps(inspect(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
