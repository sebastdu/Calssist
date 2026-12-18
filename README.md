<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/calssist_logo_escuro.svg">
    <img src="docs/logo/calssist_logo_claro.svg" alt="Calssist" width="180">
  </picture>
</p>

<h1 align="center">Calssist · Sport Tracking</h1>

<p align="center">
  <b>Um tracker de futebol sem mensalidades: o hardware, o código e os dados são teus.</b><br>
  GPS + acelerómetro num wearable de ~44€. Grava o treino sem rede, envia-o pelo hotspot do telemóvel
  no fim e, segundos depois, o site mostra o que fizeste e como estás a evoluir.
</p>

<p align="center">
  <img alt="ESP32-C3" src="https://img.shields.io/badge/ESP32--C3-PlatformIO-1EE89D?style=flat-square">
  <img alt="C++" src="https://img.shields.io/badge/firmware-C%2B%2B-0F1512?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/API-Python%20·%20FastAPI-0F1512?style=flat-square">
  <img alt="React" src="https://img.shields.io/badge/site-React%20·%20TypeScript-0F1512?style=flat-square">
  <img alt="Docker" src="https://img.shields.io/badge/deploy-Docker%20·%20Caddy-0F1512?style=flat-square">
  <img alt="Estado" src="https://img.shields.io/badge/estado-protótipo%20v0.5-ffc83d?style=flat-square">
</p>

<p align="center"><a href="https://calssist.duckdns.org"><b>calssist.duckdns.org</b></a></p>

---

## Porque existe

Os trackers profissionais de futebol custam centenas de euros e funcionam com subscrição: os dados ficam na
plataforma do fabricante. O Calssist é um projeto pessoal que faz o mesmo percurso com peças de hobby, de
ponta a ponta, para aprender e mostrar um ecossistema completo:

| Área | O que tem |
| :--- | :--- |
| **IoT / firmware** | XIAO ESP32-C3, GPS a 5 Hz, acelerómetro a 100 Hz, gravação offline, portal de configuração, envio retomável |
| **Backend** | API em FastAPI, métricas calculadas no servidor, SQLite, contas com convites |
| **Frontend** | Landing e dashboard em React: vista do dia, cartão de jogador, estatísticas, mapa de calor, replay |
| **DevOps** | Uma imagem Docker (site + API), registry no GitHub, VM na Google Cloud atrás do Caddy com HTTPS |
| **Segurança** | Emparelhamento de trackers, pedidos assinados com HMAC, sessões no servidor, contentor sem root |

## Como funciona

```mermaid
flowchart LR
    T["Tracker<br/>XIAO ESP32-C3<br/>GPS L76K + LSM6DS3"] -- "grava na flash<br/>(sem rede)" --> F[("LittleFS")]
    F -- "fim do treino:<br/>Wi-Fi do hotspot" --> C["Caddy<br/>HTTPS"]
    C --> A["API FastAPI<br/>métricas + SQLite"]
    A --> S["Site React<br/>Dia · Evolução · Stats"]
```

1. **Carregas no botão** e o tracker espera pelo GPS (LED a piscar rápido).
2. **Treinas.** O Wi-Fi fica desligado, e o GPS e o acelerómetro vão para a memória flash.
3. **Pressão longa no fim.** O tracker liga-se ao hotspot do telemóvel e envia a sessão (LED aceso; 3 piscas lentos = confirmado).
4. **Abres o site.** Distância, velocidade, sprints, zonas de intensidade, mapa de calor e a comparação com os treinos anteriores.

<p align="center">
  <img src="docs/img/dia.png" alt="Vista do dia: o percurso do treino no campo" height="320">
  &nbsp;
  <img src="docs/img/evolucao.png" alt="Cartão de jogador da vista Evolução" height="320">
</p>

## O site

- **Dia:** placar do treino, campo com camadas (rasto, sprints, calor, "fantasma" do treino anterior), os momentos do treino e a comparação com a semana anterior.
- **Evolução:** um cartão de jogador ao estilo FIFA, com atributos de 0 a 99 calculados a partir dos treinos e um hexágono de estatísticas.
- **Stats:** totais, zonas de intensidade, distância por semana, recordes e exportação em CSV.
- **Peladinha:** marca-se o jogo do fim do treino e o site compara a 1.ª com a 2.ª metade.

## Hardware

<p align="center">
  <img src="docs/img/bancada.jpg" alt="Primeiro protótipo: XIAO ESP32-C3, GPS L76K e acelerómetro numa breadboard, alimentados por powerbank" width="60%"><br>
  <sub>O primeiro protótipo, usado nos testes de campo: breadboard, powerbank e uma caixa de plástico por causa da chuva.</sub>
</p>

| Peça | Para quê | Preço |
| :--- | :--- | ---: |
| Seeed XIAO ESP32-C3 | Microcontrolador com Wi-Fi e carregador de bateria | 7,50€ |
| Seeed GNSS L76K para XIAO | GPS a 5 Hz, encaixa por cima do XIAO | 17,31€ |
| Seeed Grove LSM6DS3 | Acelerómetro + giroscópio (±16 g), I²C | 10,80€ |
| LiPo 3,7 V 800 mAh | ~10 h de gravação | 6,49€ |
| Botão, LED, pinos, manga termorretrátil | Ligar/terminar, estado | ~2,50€ |
| **Total** | | **~44€** |

**Ligações**

<p align="center"><img src="docs/img/ligacoes.svg" alt="Esquema de ligações do tracker" width="100%"></p>

| Pino do XIAO | Liga a |
| :--- | :--- |
| D6 / D7 | GPS (UART), pelo encaixe |
| D4 / D5 | Acelerómetro (SDA / SCL) |
| D1 | Botão (acorda do *deep sleep*) |
| D3 | LED, com resistência de 330 Ω |
| 3V3 / GND | Acelerómetro, botão e LED |
| BAT+ / BAT− | Bateria (pads por baixo do XIAO) |

## Envio retomável e seguro

O tracker envia por blocos de 32 KB numa só ligação HTTPS. Se a rede cair a meio, continua de onde ficou na vez seguinte: nunca há dados duplicados nem buracos.

```mermaid
sequenceDiagram
    participant T as Tracker
    participant A as API
    T->>A: HEAD .../files/gps.csv
    A-->>T: X-Offset: 16384 (já tenho 16 KB)
    loop até ao fim do ficheiro
        T->>A: PUT bloco de 32 KB (X-Offset)
        A-->>T: novo X-Offset (ou 409 com o offset certo)
    end
    T->>A: POST .../complete (tamanho + SHA-256)
    A-->>T: 200 · métricas calculadas
```

- **Sem segredos no código:** cada tracker gera a sua chave quando é emparelhado com um código de 6 dígitos do site. A chave fica cifrada (AES-GCM) na base de dados e pode ser revogada.
- **Pedidos assinados:** HMAC-SHA256 com hora e *nonce*, por isso um pedido copiado não serve para nada.
- **Site:** registo só por convite, palavras-passe com Argon2id, sessões no servidor (cookie `__Host-`, HttpOnly, SameSite=Strict), proteção CSRF, CSP sem scripts *inline* e limites de tentativas por conta e por IP.
- **Contentor:** corre sem root, sistema de ficheiros só de leitura, sem *capabilities*, e só o proxy lhe chega.

## Testado no campo

<p align="center"><img src="docs/img/teste_campo.png" alt="3 voltas ao campo de rugby do IPT" width="90%"></p>

| Teste | Resultado | Observação |
| :--- | :--- | :--- |
| Precisão do GPS | Variação de 2–5 m | Normal num GPS que usa apenas a banda L1 |
| Distância | 3 voltas: 858 m, num perímetro de 305 m | Bate certo, com os cantos cortados |
| Envio pelo hotspot | 3 tentativas, 2 com sucesso | Sinal fraco (telemóvel no bolso); os dados ficaram no tracker e foram enviados depois, sem perdas |

O campo foi calibrado com os 4 cantos medidos no mapa. Como o erro do GPS muda devagar, o servidor corrige o desvio de cada sessão (até 5 m) e encosta às linhas os pontos que saem do campo. As distâncias continuam a vir do GPS em bruto.

## Correr localmente

**API** (Python 3.13)

```bash
cd backend
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m app.cli create-admin --email tu@exemplo.pt --name "O teu nome"
uvicorn app.main:app --reload --port 9002
python -m pytest -q                                  # testes
```

**Site** (Node 22)

```bash
cd web
npm install
npm run dev        # http://localhost:5173 (landing) · /app/ (dashboard)
```

**Firmware** (VS Code + PlatformIO): abrir a pasta `firmware/` e fazer *Upload* no ambiente

| Ambiente | Para quê |
| :--- | :--- |
| `xiao` | Tracker com bateria e botão (dorme quando está parado) |
| `xiao_bancada` | Tracker sem botão soldado, alimentado por powerbank (não dorme) |
| `wokwi` | Simulador no VS Code, com um GPS simulado |

**Produção**

```bash
docker build --platform linux/amd64 -t ghcr.io/<user>/calssist:<versão> .
docker push ghcr.io/<user>/calssist:<versão>
# na VM, com o docker-compose.yml e o .env (ver .env.example):
docker compose pull && docker compose up -d
```

## Estrutura

```
firmware/    C++ (Arduino + PlatformIO): estados, sensores, portal, assinatura, envio
backend/     FastAPI: contas, trackers, upload, métricas, calibração do campo, testes
web/         React + Vite: landing (pré-renderizada) e dashboard (/app/)
docs/        logótipos e imagens
Dockerfile   uma imagem com o site e a API
```

---

<p align="center">Projeto pessoal de Sebas · 2026</p>
