# coding=utf-8
import gzip
import json

PROTOCOL_VERSION = 0b0001
DEFAULT_HEADER_SIZE = 0b0001

CLIENT_FULL_REQUEST = 0b0001
CLIENT_AUDIO_ONLY_REQUEST = 0b0010
SERVER_FULL_RESPONSE = 0b1001
SERVER_ACK = 0b1011
SERVER_ERROR_RESPONSE = 0b1111

NO_SEQUENCE = 0b0000
POS_SEQUENCE = 0b0001
NEG_SEQUENCE = 0b0010
NEG_SEQUENCE_1 = 0b0011

NO_SERIALIZATION = 0b0000
JSON = 0b0001
NO_COMPRESSION = 0b0000
GZIP = 0b0001


def generate_header(
    version=PROTOCOL_VERSION,
    message_type=CLIENT_FULL_REQUEST,
    message_type_specific_flags=NO_SEQUENCE,
    serial_method=JSON,
    compression_type=GZIP,
    reserved_data=0x00,
):
    return bytes(
        [
            (version << 4) | DEFAULT_HEADER_SIZE,
            (message_type << 4) | message_type_specific_flags,
            (serial_method << 4) | compression_type,
            reserved_data,
        ]
    )


def parse_response(data: bytes) -> dict:
    if len(data) < 4:
        raise ValueError("Invalid Volcano ASR response: missing header")

    header_size = (data[0] & 0x0F) * 4
    if len(data) < header_size:
        raise ValueError("Invalid Volcano ASR response: incomplete header")

    message_type = data[1] >> 4
    flags = data[1] & 0x0F
    serialization = data[2] >> 4
    compression = data[2] & 0x0F
    payload = data[header_size:]
    offset = 0
    result = {}

    if flags & POS_SEQUENCE:
        if len(payload) < 4:
            raise ValueError("Invalid Volcano ASR response: missing sequence")
        result["seq"] = int.from_bytes(payload[:4], "big", signed=True)
        offset = 4

    if flags & 0b0100:
        if len(payload) < offset + 4:
            raise ValueError("Invalid Volcano ASR response: missing event")
        result["event"] = int.from_bytes(payload[offset : offset + 4], "big", signed=False)
        offset += 4

    if message_type == SERVER_ERROR_RESPONSE:
        if len(payload) < offset + 8:
            raise ValueError("Invalid Volcano ASR response: incomplete error response")
        result["code"] = int.from_bytes(payload[offset : offset + 4], "big", signed=False)
        offset += 4

    if message_type in (SERVER_FULL_RESPONSE, SERVER_ERROR_RESPONSE):
        if len(payload) < offset + 4:
            raise ValueError("Invalid Volcano ASR response: missing payload size")
        payload_size = int.from_bytes(payload[offset : offset + 4], "big", signed=False)
        offset += 4
        payload_msg = payload[offset : offset + payload_size]
    elif message_type == SERVER_ACK:
        payload_msg = payload[offset:]
    else:
        payload_msg = payload[offset:]

    result["is_last_package"] = bool(flags & NEG_SEQUENCE)
    if payload_msg:
        if compression == GZIP:
            payload_msg = gzip.decompress(payload_msg)
        if serialization == JSON:
            payload_msg = json.loads(payload_msg.decode("utf-8"))
        else:
            payload_msg = payload_msg.decode("utf-8", errors="replace")
        result["payload_msg"] = payload_msg
    return result
