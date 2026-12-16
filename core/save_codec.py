import base64
import json
import zlib
from pathlib import Path

_KEY_STR_BASE64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
_BASE_REVERSE_DIC: dict[str, dict[str, int]] = {}


def _get_base_value(alphabet: str, character: str) -> int:
    table = _BASE_REVERSE_DIC.get(alphabet)
    if table is None:
        table = {ch: idx for idx, ch in enumerate(alphabet)}
        _BASE_REVERSE_DIC[alphabet] = table
    return table[character]


def _compress(uncompressed: str | None, bits_per_char: int, get_char_from_int) -> str:
    if uncompressed is None:
        return ""

    context_dictionary: dict[str, int] = {}
    context_dictionary_to_create: dict[str, bool] = {}
    context_c = ""
    context_wc = ""
    context_w = ""
    context_enlarge_in = 2
    context_dict_size = 3
    context_num_bits = 2
    context_data: list[str] = []
    context_data_val = 0
    context_data_position = 0

    def write_bit(bit: int) -> None:
        nonlocal context_data_val, context_data_position
        context_data_val = (context_data_val << 1) | bit
        if context_data_position == bits_per_char - 1:
            context_data_position = 0
            context_data.append(get_char_from_int(context_data_val))
            context_data_val = 0
        else:
            context_data_position += 1

    def write_bits(num_bits: int, value: int) -> None:
        for _ in range(num_bits):
            write_bit(value & 1)
            value >>= 1

    def write_char_code(code: int, num_bits: int) -> None:
        nonlocal context_enlarge_in, context_dict_size, context_num_bits
        if code < 256:
            write_bits(context_num_bits, 0)
            write_bits(8, code)
        else:
            write_bits(context_num_bits, 1)
            write_bits(16, code)
        context_enlarge_in -= 1
        if context_enlarge_in == 0:
            context_enlarge_in = 1 << context_num_bits
            context_num_bits += 1

    for context_c in uncompressed:
        if context_c not in context_dictionary:
            context_dictionary[context_c] = context_dict_size
            context_dict_size += 1
            context_dictionary_to_create[context_c] = True

        context_wc = context_w + context_c
        if context_wc in context_dictionary:
            context_w = context_wc
        else:
            if context_w in context_dictionary_to_create:
                write_char_code(ord(context_w[0]), context_num_bits)
                del context_dictionary_to_create[context_w]
            else:
                write_bits(context_num_bits, context_dictionary[context_w])
            context_enlarge_in -= 1
            if context_enlarge_in == 0:
                context_enlarge_in = 1 << context_num_bits
                context_num_bits += 1
            context_dictionary[context_wc] = context_dict_size
            context_dict_size += 1
            context_w = context_c

    if context_w != "":
        if context_w in context_dictionary_to_create:
            write_char_code(ord(context_w[0]), context_num_bits)
            del context_dictionary_to_create[context_w]
        else:
            write_bits(context_num_bits, context_dictionary[context_w])
        context_enlarge_in -= 1
        if context_enlarge_in == 0:
            context_enlarge_in = 1 << context_num_bits
            context_num_bits += 1

    write_bits(context_num_bits, 2)

    while True:
        context_data_val = context_data_val << 1
        if context_data_position == bits_per_char - 1:
            context_data.append(get_char_from_int(context_data_val))
            break
        context_data_position += 1

    return "".join(context_data)


def _decompress(length: int, reset_value: int, get_next_value) -> str | None:
    dictionary: dict[int, str] = {0: "", 1: "", 2: ""}
    enlarge_in = 4
    dict_size = 4
    num_bits = 3
    result: list[str] = []

    data_val = get_next_value(0)
    data_position = reset_value
    data_index = 1

    def read_bits(count: int) -> int:
        nonlocal data_val, data_position, data_index
        bits = 0
        maxpower = 1 << count
        power = 1
        while power != maxpower:
            resb = data_val & data_position
            data_position >>= 1
            if data_position == 0:
                data_position = reset_value
                data_val = get_next_value(data_index)
                data_index += 1
            if resb > 0:
                bits |= power
            power <<= 1
        return bits

    next_val = read_bits(2)
    if next_val == 0:
        c = chr(read_bits(8))
    elif next_val == 1:
        c = chr(read_bits(16))
    elif next_val == 2:
        return ""
    else:
        return None

    dictionary[3] = c
    w = c
    result.append(c)

    while True:
        if data_index > length:
            return ""

        c_code = read_bits(num_bits)
        if c_code == 0:
            dictionary[dict_size] = chr(read_bits(8))
            c_code = dict_size
            dict_size += 1
            enlarge_in -= 1
        elif c_code == 1:
            dictionary[dict_size] = chr(read_bits(16))
            c_code = dict_size
            dict_size += 1
            enlarge_in -= 1
        elif c_code == 2:
            return "".join(result)

        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1

        if c_code in dictionary:
            entry = dictionary[c_code]
        elif c_code == dict_size:
            entry = w + w[0]
        else:
            return None

        result.append(entry)
        dictionary[dict_size] = w + entry[0]
        dict_size += 1
        enlarge_in -= 1
        w = entry

        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1


def compress_to_base64(text: str) -> str:
    res = _compress(text, 6, lambda a: _KEY_STR_BASE64[a])
    mod = len(res) % 4
    if mod == 0:
        return res
    return res + ("=" * (4 - mod))


def decompress_from_base64(encoded: str) -> str:
    if not encoded:
        return ""
    cleaned = encoded.strip()
    out = _decompress(
        len(cleaned),
        32,
        lambda index: _get_base_value(_KEY_STR_BASE64, cleaned[index]),
    )
    if out is None:
        raise ValueError("Invalid LZString Base64 payload")
    return out


def _try_decompress_mz(raw_bytes: bytes) -> tuple[dict, str] | None:
    # 1. Standard RPG Maker MZ (NW.js): pako.deflate(..., {to:"string", level:1}) written via fs.writeFileSync UTF-8
    try:
        latin_bytes = raw_bytes.decode("utf-8").encode("latin-1")
        json_text = zlib.decompress(latin_bytes).decode("utf-8")
        return json.loads(json_text), "MZ_UTF8"
    except Exception:
        pass

    # 2. Raw binary zlib (custom StorageManager / web export)
    try:
        json_text = zlib.decompress(raw_bytes).decode("utf-8")
        return json.loads(json_text), "MZ"
    except Exception:
        pass

    # 3. Raw deflate without zlib header
    for candidate in (raw_bytes,):
        try:
            json_text = zlib.decompress(candidate, -zlib.MAX_WBITS).decode("utf-8")
            return json.loads(json_text), "MZ_RAW_DEFLATE"
        except Exception:
            pass
    try:
        latin_bytes = raw_bytes.decode("utf-8").encode("latin-1")
        json_text = zlib.decompress(latin_bytes, -zlib.MAX_WBITS).decode("utf-8")
        return json.loads(json_text), "MZ_UTF8"
    except Exception:
        pass

    return None


def load_save_file(path: Path) -> tuple[dict, str]:
    raw_bytes = path.read_bytes()
    suffix = path.suffix.lower()

    if suffix == ".rmmzsave":
        res = _try_decompress_mz(raw_bytes)
        if res is not None:
            return res

    if suffix == ".rpgsave":
        text = raw_bytes.decode("utf-8")
        json_text = decompress_from_base64(text)
        return json.loads(json_text), "MV"

    # Fallback: try raw JSON, MZ variants, then LZString base64
    try:
        return json.loads(raw_bytes.decode("utf-8")), "JSON"
    except Exception:
        pass
    res = _try_decompress_mz(raw_bytes)
    if res is not None:
        return res
    json_text = decompress_from_base64(raw_bytes.decode("utf-8"))
    return json.loads(json_text), "MV"


def save_save_file(path: Path, data: dict, format_hint: str | None = None, create_backup: bool = True) -> Path | None:
    backup_path: Path | None = None
    if create_backup and path.exists():
        backup_path = path.with_suffix(path.suffix + ".bak")
        if not backup_path.exists():
            backup_path.write_bytes(path.read_bytes())

    json_text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    fmt = (format_hint or "").upper()
    suffix = path.suffix.lower()

    if fmt == "MZ_UTF8" or (not fmt and suffix == ".rmmzsave"):
        compressed = zlib.compress(json_text.encode("utf-8"), level=1)
        path.write_bytes(compressed.decode("latin-1").encode("utf-8"))
    elif fmt == "MZ":
        compressed = zlib.compress(json_text.encode("utf-8"), level=6)
        path.write_bytes(compressed)
    elif fmt == "MZ_RAW_DEFLATE":
        comp = zlib.compressobj(level=6, wbits=-zlib.MAX_WBITS)
        path.write_bytes(comp.compress(json_text.encode("utf-8")) + comp.flush())
    elif fmt == "MV" or (not fmt and suffix == ".rpgsave"):
        encoded = compress_to_base64(json_text)
        path.write_text(encoded, encoding="utf-8")
    elif fmt == "JSON":
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        compressed = zlib.compress(json_text.encode("utf-8"), level=1)
        path.write_bytes(compressed.decode("latin-1").encode("utf-8"))

    return backup_path
