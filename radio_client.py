import asyncio
import ipaddress
import os
import queue
import shutil
import socket
import struct
import subprocess
import threading
import uuid
from urllib.parse import urlsplit

import numpy as np
import websockets

try:
    import sounddevice as sd
except (ImportError, OSError):
    sd = None


SAMPLE_RATE = 16000
MULTICAST_IP = "239.255.255.250"
MULTICAST_PORT = 9999
CHANNEL_ROUTES = {
    "CH-01 MILITAR": "/ch1",
    "CH-02 TÁTICO": "/ch2",
    "CH-03 OPERAÇÕES": "/ch3",
    "CH-04 COMANDO": "/ch4",
    "CH-05 VIP 🔒": "/ch5",
}
DEFAULT_HOST = "radio-ptt-relay-server.onrender.com"


def make_local_packet(sender_id, channel, pcm):
    channel_bytes = channel.encode("utf-8")
    if len(sender_id) != 8 or not 0 < len(channel_bytes) < 256:
        raise ValueError("Invalid local radio packet header")
    return sender_id + bytes((len(channel_bytes),)) + channel_bytes + pcm


def parse_local_packet(packet):
    if len(packet) <= 9:
        return None
    header_length = packet[8]
    audio_start = 9 + header_length
    if header_length == 0 or audio_start >= len(packet):
        return None
    try:
        channel = packet[9:audio_start].decode("utf-8")
    except UnicodeDecodeError:
        return None
    return channel, packet[audio_start:]


def global_websocket_url(host, route):
    host = host.strip().rstrip("/")
    if not host:
        raise ValueError("O host do servidor não pode ficar vazio")
    explicit_scheme = "://" in host
    parsed = urlsplit(host if explicit_scheme else f"//{host}")
    authority = parsed.netloc
    if not authority:
        raise ValueError("Host do servidor inválido")

    scheme = parsed.scheme.lower()
    if scheme in ("https", "wss"):
        websocket_scheme = "wss"
    elif scheme in ("http", "ws"):
        websocket_scheme = "ws"
    elif explicit_scheme:
        raise ValueError("Use ws://, wss://, http:// ou https://")
    else:
        hostname = parsed.hostname or ""
        is_local = hostname.lower() == "localhost" or hostname.endswith(".local")
        try:
            address = ipaddress.ip_address(hostname)
            is_local = is_local or address.is_private or address.is_loopback or address.is_link_local
        except ValueError:
            pass
        websocket_scheme = "ws" if is_local else "wss"

    base_path = parsed.path.rstrip("/")
    if base_path.endswith(route):
        base_path = base_path[: -len(route)]
    return f"{websocket_scheme}://{authority}{base_path}{route}"


class RadioClient:
    def __init__(self, status_callback, receiving_callback, level_callback, error_callback):
        self.status_callback = status_callback
        self.receiving_callback = receiving_callback
        self.level_callback = level_callback
        self.error_callback = error_callback
        self.host = DEFAULT_HOST
        self.channel = "CH-01 MILITAR"
        self.mode = "INTERNET_GLOBAL"
        self.transmitting = False
        self.running = True
        self.sender_id = uuid.uuid4().hex[:8].encode("ascii")
        self.audio_backend = (
            "pulse"
            if shutil.which("parec") and shutil.which("pacat")
            else "sounddevice"
            if sd is not None
            else "pipewire"
            if shutil.which("pw-record") and shutil.which("pw-play")
            else None
        )
        self.loop = None
        self.websocket = None
        self.capture_stream = None
        self.capture_process = None
        self.capture_thread = None
        self.playback_queue = queue.Queue(maxsize=12)
        self.receiver_socket = None
        self.receiver_thread = None
        self.receiver_stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.playback_thread = threading.Thread(target=self._playback_loop, daemon=True)

    def start(self):
        self.thread.start()
        self.playback_thread.start()
        if self.mode == "WIFI_LOCAL":
            self._start_local_receiver()

    def set_host(self, host):
        self.host = host.strip().rstrip("/")
        self._schedule_reconnect()

    def set_channel(self, channel):
        self.channel = channel
        self._schedule_reconnect()

    def set_mode(self, mode):
        if mode not in ("WIFI_LOCAL", "INTERNET_GLOBAL") or mode == self.mode:
            return
        self.stop_transmission()
        self.mode = mode
        if mode == "WIFI_LOCAL":
            self._start_local_receiver()
            self.status_callback("REDE WI-FI LOCAL • CANAL LIVRE")
        else:
            self._stop_local_receiver()
            self.status_callback("CONECTANDO AO SERVIDOR GLOBAL...")
        self._schedule_reconnect()

    def start_transmission(self):
        if self.transmitting:
            return
        if self.audio_backend is None:
            self.error_callback("Áudio indisponível • requer PulseAudio, PipeWire ou PortAudio")
            self.status_callback("SEM ÁUDIO")
            return
        try:
            self._queue_beep(((1400, 0.018), (1950, 0.022)), 7500)
            self.transmitting = True
            self.status_callback("TRANSMITINDO VOZ")
            if self.audio_backend == "sounddevice":
                self.capture_stream = sd.InputStream(
                    samplerate=SAMPLE_RATE,
                    channels=1,
                    dtype="int16",
                    blocksize=512,
                    callback=self._capture_callback,
                )
                self.capture_stream.start()
            elif self.audio_backend == "pulse":
                self.capture_process = subprocess.Popen(
                    [
                        "parec", "--raw", "--format=s16le",
                        "--rate=16000", "--channels=1",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=0,
                    env=self._audio_environment(),
                )
                self.capture_thread = threading.Thread(target=self._capture_pipewire, daemon=True)
                self.capture_thread.start()
            else:
                self.capture_process = subprocess.Popen(
                    [
                        "pw-record", "--raw", "--rate", str(SAMPLE_RATE),
                        "--channels", "1", "--format", "s16", "-",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=0,
                )
                self.capture_thread = threading.Thread(target=self._capture_pipewire, daemon=True)
                self.capture_thread.start()
        except Exception as exc:
            self.transmitting = False
            self.error_callback(f"Microfone indisponível: {exc}")
            self.status_callback("MICROFONE INDISPONÍVEL")

    def stop_transmission(self):
        if not self.transmitting:
            return
        self.transmitting = False
        if self.capture_stream:
            try:
                self.capture_stream.stop()
                self.capture_stream.close()
            finally:
                self.capture_stream = None
        if self.capture_process:
            process, self.capture_process = self.capture_process, None
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self._queue_beep(((1950, 0.015), (1400, 0.018), (950, 0.020)), 6000)
        if self.mode == "WIFI_LOCAL":
            self.status_callback("REDE WI-FI LOCAL • CANAL LIVRE")
        else:
            self.status_callback(f"CONECTADO • {self.channel}")

    def close(self):
        self.running = False
        self.stop_transmission()
        self._stop_local_receiver()
        if self.loop:
            asyncio.run_coroutine_threadsafe(self._close_websocket(), self.loop)
        try:
            self.playback_queue.put_nowait(None)
        except queue.Full:
            pass

    def _capture_callback(self, indata, frames, time_info, status):
        if status:
            self.error_callback(str(status))
        if not self.transmitting:
            return
        self._send_pcm(indata[:, 0].tobytes())

    def _capture_pipewire(self):
        while self.transmitting:
            process = self.capture_process
            if not process or not process.stdout:
                return
            pcm = process.stdout.read(1024)
            if not pcm:
                if self.transmitting:
                    error = ""
                    if process.stderr:
                        error = process.stderr.read().decode("utf-8", errors="replace").strip()
                    self.error_callback(error or "O PipeWire encerrou a captura do microfone.")
                    self.status_callback("MICROFONE INDISPONÍVEL")
                    self.transmitting = False
                return
            self._send_pcm(pcm)

    def _send_pcm(self, pcm):
        samples = np.frombuffer(pcm[: len(pcm) - len(pcm) % 2], dtype="<i2")
        if not len(samples):
            return
        samples = np.clip(samples.astype(np.float32) * 2.8, -32768, 32767).astype("<i2")
        level = min(1.0, float(np.sqrt(np.mean(samples.astype(np.float32) ** 2))) / 12000.0)
        self.level_callback(level)
        pcm = samples.tobytes()
        if self.mode == "WIFI_LOCAL":
            if self.receiver_socket:
                packet = make_local_packet(self.sender_id, self.channel, pcm)
                try:
                    self.receiver_socket.sendto(packet, (MULTICAST_IP, MULTICAST_PORT))
                except OSError as exc:
                    self.error_callback(f"Falha na rede local: {exc}")
        elif self.websocket and self.loop:
            packet = self.sender_id + pcm
            try:
                asyncio.run_coroutine_threadsafe(self.websocket.send(packet), self.loop)
            except RuntimeError as exc:
                self.error_callback(f"Falha ao enviar áudio: {exc}")

    def _start_local_receiver(self):
        if self.receiver_thread and self.receiver_thread.is_alive():
            return
        self.receiver_stop.clear()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", MULTICAST_PORT))
            membership = struct.pack(
                "4s4s",
                socket.inet_aton(MULTICAST_IP),
                socket.inet_aton("0.0.0.0"),
            )
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
            sock.settimeout(0.5)
            self.receiver_socket = sock
            self.receiver_thread = threading.Thread(target=self._receive_local, daemon=True)
            self.receiver_thread.start()
        except OSError as exc:
            self.error_callback(f"Falha ao abrir rádio Wi-Fi local: {exc}")

    def _stop_local_receiver(self):
        self.receiver_stop.set()
        if self.receiver_socket:
            try:
                self.receiver_socket.close()
            except OSError:
                pass
            self.receiver_socket = None
        self.receiver_thread = None

    def _receive_local(self):
        while not self.receiver_stop.is_set():
            sock = self.receiver_socket
            if not sock:
                return
            try:
                packet, _address = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                return
            if len(packet) <= 9 or self.transmitting or packet[:8] == self.sender_id:
                continue
            parsed = parse_local_packet(packet)
            if not parsed:
                continue
            packet_channel, audio = parsed
            if packet_channel != self.channel:
                continue
            self._handle_audio(audio)

    def _handle_audio(self, pcm):
        if len(pcm) < 2:
            return
        pcm = pcm[: len(pcm) - (len(pcm) % 2)]
        samples = np.frombuffer(pcm, dtype="<i2")
        level = min(1.0, float(np.sqrt(np.mean(samples.astype(np.float32) ** 2))) / 12000.0)
        self.level_callback(level)
        self.receiving_callback(True)
        try:
            self.playback_queue.put_nowait(pcm)
        except queue.Full:
            try:
                self.playback_queue.get_nowait()
                self.playback_queue.put_nowait(pcm)
            except queue.Empty:
                pass

    def _playback_loop(self):
        if self.audio_backend is None:
            while self.running:
                try:
                    if self.playback_queue.get(timeout=0.25) is None:
                        break
                except queue.Empty:
                    self.receiving_callback(False)
            return
        output = None
        playback_process = None
        while self.running:
            try:
                pcm = self.playback_queue.get(timeout=0.25)
            except queue.Empty:
                self.receiving_callback(False)
                self.level_callback(0.0)
                continue
            if pcm is None:
                break
            try:
                if self.audio_backend == "sounddevice":
                    if output is None:
                        output = sd.OutputStream(
                            samplerate=SAMPLE_RATE,
                            channels=1,
                            dtype="int16",
                            blocksize=512,
                        )
                        output.start()
                    output.write(np.frombuffer(pcm, dtype="<i2"))
                else:
                    if playback_process is None or playback_process.poll() is not None:
                        playback_process = subprocess.Popen(
                            [
                                *(
                                    [
                                        "pacat", "--playback", "--raw", "--format=s16le",
                                        "--rate=16000", "--channels=1",
                                    ]
                                    if self.audio_backend == "pulse"
                                    else [
                                        "pw-play", "--raw", "--rate", str(SAMPLE_RATE),
                                        "--channels", "1", "--format", "s16", "-",
                                    ]
                                ),
                            ],
                            stdin=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            bufsize=0,
                            env=self._audio_environment(),
                        )
                    if playback_process.stdin is None:
                        raise RuntimeError("pw-play não abriu a entrada de áudio")
                    playback_process.stdin.write(pcm)
            except Exception as exc:
                self.error_callback(f"Falha ao reproduzir áudio: {exc}")
                if output:
                    try:
                        output.stop()
                        output.close()
                    except Exception:
                        pass
                    output = None
                if playback_process:
                    self._stop_process(playback_process)
                    playback_process = None
            if self.playback_queue.empty():
                self.receiving_callback(False)
                self.level_callback(0.0)
        if output:
            output.stop()
            output.close()
        if playback_process:
            self._stop_process(playback_process)

    @staticmethod
    def _stop_process(process):
        if process.stdin:
            try:
                process.stdin.close()
            except OSError:
                pass
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    @staticmethod
    def _audio_environment():
        environment = os.environ.copy()
        runtime_dir = environment.get("XDG_RUNTIME_DIR")
        pulse_socket = f"{runtime_dir}/pulse/native" if runtime_dir else ""
        if not environment.get("PULSE_SERVER") and pulse_socket and os.path.exists(pulse_socket):
            environment["PULSE_SERVER"] = f"unix:{pulse_socket}"
        return environment

    def _queue_beep(self, tones, amplitude):
        if self.audio_backend is None:
            return
        parts = []
        for frequency, duration in tones:
            count = int(SAMPLE_RATE * duration)
            timeline = np.arange(count, dtype=np.float64) / SAMPLE_RATE
            samples = (np.sin(2 * np.pi * frequency * timeline) * amplitude).astype("<i2")
            parts.append(samples)
        if parts:
            try:
                self.playback_queue.put_nowait(np.concatenate(parts).tobytes())
            except queue.Full:
                pass

    def _schedule_reconnect(self):
        if self.loop and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self._close_websocket(), self.loop)

    async def _close_websocket(self):
        websocket, self.websocket = self.websocket, None
        if websocket:
            await websocket.close()

    async def _connection_manager(self):
        while self.running:
            if self.mode != "INTERNET_GLOBAL":
                await asyncio.sleep(0.25)
                continue
            route = CHANNEL_ROUTES[self.channel]
            try:
                url = global_websocket_url(self.host, route)
            except ValueError as exc:
                self.error_callback(str(exc))
                self.status_callback("HOST INVÁLIDO")
                await asyncio.sleep(1)
                continue
            self.status_callback("CONECTANDO AO SERVIDOR GLOBAL...")
            try:
                async with websockets.connect(
                    url,
                    ping_interval=15,
                    ping_timeout=10,
                    max_size=1024 * 1024,
                ) as websocket:
                    self.websocket = websocket
                    self.status_callback(f"CONECTADO • {self.channel}")
                    async for message in websocket:
                        if (
                            isinstance(message, bytes)
                            and len(message) > 8
                            and message[:8] != self.sender_id
                            and not self.transmitting
                        ):
                            self._handle_audio(message[8:])
            except asyncio.CancelledError:
                return
            except Exception as exc:
                self.error_callback(str(exc))
                self.status_callback("ERRO • RECONEXÃO EM 4S")
                self.websocket = None
                await asyncio.sleep(4)

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._connection_manager())
        self.loop.close()
