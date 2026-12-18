import asyncio
import threading
import uuid

import numpy as np
import websockets

try:
    import sounddevice as sd
except (ImportError, OSError):
    sd = None


SAMPLE_RATE = 16000
CHANNEL_ROUTES = {
    "CH-01 MILITAR": "/ch1",
    "CH-02 TÁTICO": "/ch2",
    "CH-03 OPERAÇÕES": "/ch3",
    "CH-04 COMANDO": "/ch4",
    "CH-05 VIP 🔒": "/ch5",
}
DEFAULT_HOST = "radio-ptt-relay-server.onrender.com"


class RadioClient:
    def __init__(self, status_callback, receiving_callback, level_callback, error_callback):
        self.status_callback = status_callback
        self.receiving_callback = receiving_callback
        self.level_callback = level_callback
        self.error_callback = error_callback
        self.host = DEFAULT_HOST
        self.channel = "CH-01 MILITAR"
        self.transmitting = False
        self.running = True
        self.sender_id = uuid.uuid4().hex[:8].encode("ascii")
        self.loop = None
        self.websocket = None
        self.capture_stream = None
        self.playback_stream = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()

    def set_host(self, host):
        self.host = host.strip().replace("wss://", "").replace("ws://", "")
        self._schedule_reconnect()

    def set_channel(self, channel):
        self.channel = channel
        self._schedule_reconnect()

    def start_transmission(self):
        if self.transmitting:
            return
        if sd is None:
            self.error_callback("PortAudio não disponível • instale portaudio")
            self.status_callback("SEM ÁUDIO")
            return
        self.transmitting = True
        self.status_callback("TRANSMITINDO VOZ")
        self.capture_stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=1024,
            callback=self._capture_callback,
        )
        self.capture_stream.start()

    def stop_transmission(self):
        if not self.transmitting:
            return
        self.transmitting = False
        if self.capture_stream:
            self.capture_stream.stop()
            self.capture_stream.close()
            self.capture_stream = None
        self.status_callback("CONECTADO")

    def close(self):
        self.running = False
        self.stop_transmission()
        if self.loop:
            asyncio.run_coroutine_threadsafe(self._close_websocket(), self.loop)

    def _capture_callback(self, indata, frames, time_info, status):
        if status:
            return
        if not self.transmitting or not self.websocket:
            return
        samples = np.clip(indata[:, 0].astype(np.float32) * 2.8, -32768, 32767).astype(np.int16)
        rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
        level = min(1.0, rms / 9000.0)
        self.level_callback(level)
        packet = self.sender_id + samples.tobytes()
        try:
            asyncio.run_coroutine_threadsafe(self.websocket.send(packet), self.loop)
        except Exception:
            pass

    def _schedule_reconnect(self):
        if self.loop:
            asyncio.run_coroutine_threadsafe(self._reconnect(), self.loop)

    async def _reconnect(self):
        await self._close_websocket()
        await self._connect()

    async def _close_websocket(self):
        if self.websocket:
            await self.websocket.close()
            self.websocket = None

    async def _connect(self):
        route = CHANNEL_ROUTES[self.channel]
        url = f"wss://{self.host}{route}"
        self.status_callback("CONECTANDO...")
        try:
            self.websocket = await websockets.connect(
                url,
                ping_interval=15,
                ping_timeout=10,
                max_size=1024 * 1024,
            )
            self.status_callback(f"CONECTADO • {self.channel}")
            async for message in self.websocket:
                if isinstance(message, bytes) and len(message) > 8:
                    if message[:8] == self.sender_id or self.transmitting:
                        continue
                    audio = np.frombuffer(message[8:], dtype=np.int16)
                    if len(audio):
                        rms = float(np.sqrt(np.mean(audio.astype(np.float32) ** 2)))
                        self.level_callback(min(1.0, rms / 9000.0))
                        self.receiving_callback(True)
                        await self._play_audio(audio)
                        self.receiving_callback(False)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            self.error_callback(str(exc))
            self.status_callback("ERRO • RECONEXÃO EM 4S")
            await asyncio.sleep(4)
            if self.running:
                await self._connect()

    async def _play_audio(self, audio):
        if sd is None:
            return
        with sd.OutputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=1024,
        ) as stream:
            stream.write(audio)

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._connect())
