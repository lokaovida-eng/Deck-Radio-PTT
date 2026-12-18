# Deck Radio PTT

Cliente Linux/Steam Deck para o rádio PTT **Rádio PTT Nextel Pro**.

Ele usa o mesmo servidor WebSocket Render e os mesmos canais do aplicativo Android:

- CH-01 MILITAR
- CH-02 TÁTICO
- CH-03 OPERAÇÕES
- CH-04 COMANDO
- CH-05 VIP

## Download

Baixe o arquivo `Deck-Radio-PTT.tar.gz` na seção Releases.

## Instalação no Steam Deck

No modo Desktop:

```bash
tar -xzf Deck-Radio-PTT.tar.gz
cd Deck-Radio-PTT
chmod +x install.sh run.sh
./install.sh
```

Depois procure **Deck Radio PTT** no menu de aplicativos.

## Executar sem instalar

```bash
python3 -m pip install --user -r requirements.txt
./run.sh
```

## Controles

- Segure o botão PTT na tela.
- Pressione e segure `Espaço`.
- Pressione e segure `X`.
- Selecione os canais na parte inferior.

## Desenvolvido a partir do projeto Android

Compatível com o protocolo PCM 16 kHz mono usado por `RadioPTTZFlip`.
