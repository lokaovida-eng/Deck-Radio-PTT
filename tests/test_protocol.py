import unittest

import numpy as np

from radio_client import (
    RadioClient,
    global_websocket_url,
    make_local_packet,
    parse_local_packet,
)


class DatagramSink:
    def __init__(self):
        self.packets = []

    def sendto(self, packet, address):
        self.packets.append((packet, address))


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

    def test_local_transmission_sends_android_compatible_datagram(self):
        client = RadioClient(lambda *_: None, lambda *_: None, lambda *_: None, lambda *_: None)
        client.mode = "WIFI_LOCAL"
        sink = DatagramSink()
        client.receiver_socket = sink
        client._send_pcm(np.array([1000, -1000], dtype="<i2").tobytes())

        packet, address = sink.packets[0]
        channel, audio = parse_local_packet(packet)
        self.assertEqual(address, ("239.255.255.250", 9999))
        self.assertEqual(packet[:8], client.sender_id)
        self.assertEqual(channel, "CH-01 MILITAR")
        self.assertEqual(np.frombuffer(audio, dtype="<i2").tolist(), [2800, -2800])

    def test_received_audio_is_queued_for_playback(self):
        receiving = []
        client = RadioClient(
            lambda *_: None,
            receiving.append,
            lambda *_: None,
            lambda *_: None,
        )
        pcm = np.array([10, -10], dtype="<i2").tobytes()

        client._handle_audio(pcm)

        self.assertTrue(receiving[-1])
        self.assertEqual(client.playback_queue.get_nowait(), pcm)

    def test_radio_starts_in_internet_mode(self):
        client = RadioClient(lambda *_: None, lambda *_: None, lambda *_: None, lambda *_: None)
        self.assertEqual(client.mode, "INTERNET_GLOBAL")

    def test_global_url_matches_android_transport_selection(self):
        self.assertEqual(
            global_websocket_url("192.168.1.20:10000", "/ch1"),
            "ws://192.168.1.20:10000/ch1",
        )
        self.assertEqual(
            global_websocket_url("radio.example.com", "/ch2"),
            "wss://radio.example.com/ch2",
        )
        self.assertEqual(
            global_websocket_url("https://radio.example.com", "/ch3"),
            "wss://radio.example.com/ch3",
        )
        self.assertEqual(
            global_websocket_url("ws://localhost:8765", "/ch4"),
            "ws://localhost:8765/ch4",
        )


if __name__ == "__main__":
    unittest.main()
