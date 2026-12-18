# Deck Radio PTT

Cliente Linux/Steam Deck inspirado na interface e nos recursos do **Rádio PTT Nextel Pro** para Android.

## Recursos

- Tema AMOLED preto e crimson neon, status colorido e brilho pulsante PTT.
- Visualizador animado de áudio.
- Rádio Wi-Fi local via multicast (`239.255.255.250:9999`).
- Rádio Internet Global via WebSocket nos mesmos canais e servidor do app Android.
- Cinco canais; CH-05 VIP solicita a senha `xxt`, como no APK.
- Beep Nextel ao começar e encerrar a transmissão.
- Captura e reprodução de áudio via PulseAudio/PipeWire no SteamOS.
- Botão PayPal e link para baixar o APK original.
- PTT por toque/clique, `Espaço` ou `X`.

## Download e instalação no Steam Deck

Baixe `Deck-Radio-PTT.tar.gz` na página [Releases](https://github.com/lokaovida-eng/Deck-Radio-PTT/releases).
No modo Desktop, abra o Konsole na pasta extraída e execute:

```bash
chmod +x install.sh run.sh
./install.sh
```

Depois abra **Deck Radio PTT** pelo menu Aplicativos.

## Executar sem instalar

```bash
python3 -m pip install --user -r requirements.txt
./run.sh
```

## Protocolo local

O modo Wi-Fi reproduz a estrutura UDP do APK:
`[8 bytes SenderID][1 byte tamanho do canal][canal UTF-8][PCM 16 kHz mono]`.
O modo Internet envia `[8 bytes SenderID][PCM]` pelo mesmo caminho WebSocket por canal.

## Conexão

Para conversar pela rede local, deixe os dois aplicativos em **WI-FI LOCAL**,
na mesma rede e canal. Para usar a internet, selecione **INTERNET GLOBAL** nos
dois aplicativos. O modo global depende do servidor WebSocket configurado no
APK.
