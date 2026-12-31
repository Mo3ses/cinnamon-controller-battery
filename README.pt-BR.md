# Controller Battery

Um applet pequeno do painel do Cinnamon que mostra a porcentagem da bateria do seu controle 8BitDo — ali no canto, junto com o Wi-Fi, o som, a bateria do notebook e o relógio. Ele lê o nível direto do `/dev/hidraw`, sem daemon e sem configuração.

![Controller Battery no painel do Cinnamon](docs/panel.png)

*English: [README.md](README.md)*

## Recursos

- Ícone de controle + porcentagem no painel (a porcentagem pode ser desligada).
- Passe o mouse ou clique: nome do controle, porcentagem e se está carregando.
- **Se esconde sozinho quando nenhum controle está conectado** (configurável).
- Detecta conexão/desconexão automaticamente.
- Lê o hidraw de forma passiva — não atrapalha jogos, Steam nem SDL.
- Interface em inglês e português, seguindo o idioma do sistema.

## Requisitos

- Cinnamon (testado no Cinnamon 6.8 / CachyOS; deve funcionar no Cinnamon 5+).
- `python3` (já vem em sistemas com Cinnamon).

## Controles suportados

Confirmado no **8BitDo Ultimate 2 Wireless** ligado pelo receptor 2.4 GHz, nos dois modos:

- **DInput** (`2dc8:6012`): o controle manda um relatório de entrada `0x01` de 34 bytes em que o byte 14 traz o nível — bits 0–6 = porcentagem (1–100), bit 7 = carregando.
- **XInput** (`2dc8:310b`): a coleção vendor (usage page `0xFF7A`) responde à consulta `81 04 21 01 00 00 06` com um relatório que começa em `02 04 04 00 21 01`, byte 18 = porcentagem (1–100). O firmware só responde enquanto os relatórios XInput estão sendo drenados, então o leitor mantém o nó `/dev/input/js*` (ou `event*`) do controle aberto durante a consulta. O XInput não informa se está carregando.

Outros controles 8BitDo em DInput (Pro 2, Pro 3, Ultimate 2C, SN30 Pro, …) usam o mesmo relatório de 34 bytes segundo relatos, mas não foram testados aqui.

Não suportado: Bluetooth e o **modo Switch** (`057e:2009`, em que o kernel só dá um nível grosso — vazia/baixa/média/alta/cheia — e não a porcentagem). Nesses modos o applet fica escondido (ou mostra "Nenhum controle encontrado", se o esconder estiver desligado).

## Instalar

```bash
git clone https://github.com/Mo3ses/cinnamon-controller-battery.git
cd cinnamon-controller-battery
./install.sh
```

O script copia o applet para `~/.local/share/cinnamon/applets/controller-battery@mo3ses` e o adiciona ao `panel1`, logo antes do applet de energia. Se não aparecer, abra **Configurações do Sistema → Applets** (ou recarregue o Cinnamon com `Alt+F2`, `r`, `Enter`).

Instalação manual: copie a pasta `controller-battery@mo3ses` para `~/.local/share/cinnamon/applets/` e adicione **Controller Battery** em Configurações do Sistema → Applets.

## Desinstalar

```bash
./uninstall.sh
```

## Configurações

Clique com o botão direito no applet → *Configurar* (ou Configurações do Sistema → Applets → Controller Battery):

| Opção | Padrão | O que faz |
| --- | --- | --- |
| Mostrar a porcentagem ao lado do ícone | ligado | Desligue para mostrar só o ícone do controle. |
| Esconder o applet quando nenhum controle estiver conectado | ligado | Desligado, o ícone fica no painel indicando que nenhum controle foi encontrado. |
| Ícone | `input-gaming-symbolic` | Nome do ícone no tema atual. |

## Como funciona

- O `reader.py` olha todos os nós `/sys/class/hidraw/*` do vendor `2dc8`:
  - **DInput**: abre o `/dev/hidraw*` do gamepad somente para leitura. O controle fala a ~1000 relatórios/s, então o leitor dorme 0,25 s e drena o buffer do kernel, guardando o último relatório válido.
  - **XInput**: acha a coleção vendor (`0xFF7A`) e envia a consulta fixa de bateria a cada 30 s, mantendo o nó de joystick/evento aberto durante a troca.
  Ele imprime uma linha JSON a cada mudança de estado (`{"connected": true, "device": "...", "percent": 78, "charging": false}`).
- O applet (`applet.js`) inicia o leitor como processo filho, lê o stdout e atualiza o painel. Se o leitor morrer, ele reinicia depois de 3 segundos.
- Trocar o controle entre DInput e XInput é detectado automaticamente (os nós hidraw somem e o leitor varre de novo).

## Solução de problemas

Veja se o receptor expõe um nó de gamepad:

```bash
grep -H HID_ID /sys/class/hidraw/hidraw*/device/uevent
# 00006012 → gamepad DInput (suportado)
# 0000310b → receptor XInput (suportado; a coleção vendor é o hidraw cujo descritor começa com 06 7a ff)
# 00006013 → receptor ocioso (controle desligado)
```

Rode o leitor na mão para ver as linhas JSON ao vivo:

```bash
python3 ~/.local/share/cinnamon/applets/controller-battery@mo3ses/reader.py
```

Erros do applet aparecem em `~/.xsession-errors` (`grep controller-battery ~/.xsession-errors`).

Permissões: o nó precisa ser legível pelo seu usuário. As regras `uaccess` padrão do systemd-logind já dão esse acesso ao usuário da sessão ativa; se você usa udev customizado, adicione uma regra para `SUBSYSTEM=="hidraw", ATTRS{idVendor}=="2dc8", TAG+="uaccess"`.

## Testes

```bash
python3 -m unittest discover -s tests -v
```

## Licença

[MIT](LICENSE)
