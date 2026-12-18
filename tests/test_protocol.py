import unittest

from radio_client import make_local_packet, parse_local_packet


class LocalPacketTests(unittest.TestCase):
    def test_round_trip_matches_android_header(self):
        sender = b"12345678"
        channel = "CH-03 OPERAÇÕES"
        audio = b"\x01\x02\x03\x04"

        packet = make_local_packet(sender, channel, audio)

        self.assertEqual(packet[:8], sender)
        self.assertEqual(packet[8], len(channel.encode("utf-8")))
        self.assertEqual(parse_local_packet(packet), (channel, audio))

    def test_truncated_and_invalid_headers_are_ignored(self):
        self.assertIsNone(parse_local_packet(b"short"))
        self.assertIsNone(parse_local_packet(b"12345678\x00audio"))
        self.assertIsNone(parse_local_packet(b"12345678\x02\xff\xffaudio"))

    def test_sender_id_must_match_eight_byte_protocol(self):
        with self.assertRaises(ValueError):
            make_local_packet(b"short", "CH-01 MILITAR", b"\x00\x00")


if __name__ == "__main__":
    unittest.main()
