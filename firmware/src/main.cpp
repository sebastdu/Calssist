/*
  Calssist (Sport Tracking) - firmware (PlatformIO, versão em version.h)
  Placa: Seeed XIAO ESP32C3

  Dois ambientes (ver platformio.ini):
    - env:wokwi -> simulador (Wokwi no VS Code), acelerómetro MPU-6050
    - env:xiao  -> hardware real, acelerómetro LSM6DS3 (Grove)

  Funciona no Wokwi e no hardware real:
    - GPS L76K na porta série (D7 = RX, D6 = TX), 5 Hz
    - Acelerómetro por I2C (D4 = SDA, D5 = SCL), lido a 100 Hz, guardado como resumo por segundo
    - Botão em D1 (para GND), LED em D3 (com resistência de 330 ohm)
    - Sessões guardadas no LittleFS: /sessions/000001/{meta.json, gps.csv, imu.csv}
    - Configuração (Wi-Fi, API, emparelhamento) pelo portal "Calssist-Setup", guardada na NVS
    - Pedidos à API assinados com HMAC-SHA256 (ver api_client.cpp)

  Botão:
    - A dormir:  1 clique           -> espera pelo GPS e começa a gravar
    - A gravar:  manter 3 segundos  -> termina a sessão e sincroniza
    - Cliques curtos durante a gravação são ignorados (proteção contra pancadas)

  Botão BOOT da placa (o "B"), carregado 3 s: abre/fecha o portal de configuração.

  Comandos no Serial Monitor (115200, escreve e carrega Enter): 'h' mostra todos.
*/

/* =====================================================================
   VISÃO GERAL (como o programa funciona)
   =====================================================================
   O tracker é uma "máquina de estados" com 4 estados:

     A DORMIR ──clique──► À ESPERA DE GPS ──fix──► A GRAVAR ──3 s──► A SINCRONIZAR ──► A DORMIR

   - setup()  corre 1 vez ao ligar: monta a memória (LittleFS), configura o GPS,
              liga o acelerómetro e desliga o Wi-Fi.
   - loop()   corre sem parar: lê o GPS, o botão e os comandos do Serial,
              muda de estado quando é preciso e, a gravar, lê o acelerómetro
              e grava os dados na memória a cada 10 s.

   Onde ficam os dados de cada sessão (na memória flash do tracker):
     /sessions/000001/meta.json  -> informação da sessão (início, fim, hardware...)
     /sessions/000001/gps.csv    -> 5 linhas por segundo (posição e velocidade)
     /sessions/000001/imu.csv    -> 1 linha por segundo (pico e média da força em g, PlayerLoad)
     /sessions/000001/synced     -> só existe depois de enviada para a API

   Mapa do ficheiro (por ordem):
     1. Configuração       -> pinos, tempos, redes Wi-Fi, endereço da API
     2. Estado global      -> variáveis partilhadas (estado, sessão atual...)
     3. Acelerómetro       -> 2 versões (LSM6DS3 real / MPU-6050 simulador)
     4. Utilidades         -> hora do GPS, comandos ao GPS, LED
     5. Ficheiros          -> criar/fechar sessões e gravar na flash
     6. Sensores           -> ler GPS e acelerómetro
     7. Sincronização      -> Wi-Fi + envio HTTP para a API
     8. Botão e comandos   -> clique curto, pressão longa, comandos do Serial
     9. Poupança de energia-> dormir quando está parado
    10. setup() e loop()
   ===================================================================== */

#include <Arduino.h>
#include <Wire.h>
#include <LittleFS.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <TinyGPSPlus.h>
#if defined(IMU_LSM6DS3)
  #include <LSM6DS3.h>
#else
  #include <Adafruit_MPU6050.h>
  #include <Adafruit_Sensor.h>
#endif
#include <algorithm>
#include <vector>
#include "esp_sleep.h"
#include "driver/gpio.h"

#include "version.h"
#include "config_store.h"
#include "api_client.h"
#include "portal.h"
#include "uploader.h"

// ---------------------------------------------------------------------
// 1. CONFIGURAÇÃO — o que normalmente se muda está aqui
// ---------------------------------------------------------------------
// ======================= CONFIGURAÇÃO =======================
// FW_VERSION e HW_NAME estão em version.h. Redes, API e id do tracker vêm da NVS (portal).
#define HW_VERSION   "recomendada"

const int PIN_BTN    = D1;     // GPIO3 (pode acordar do deep sleep)
const int PIN_LED    = D3;
const int PIN_GPS_RX = D7;     // recebe do TX do GPS
const int PIN_GPS_TX = D6;     // envia para o RX do GPS
// O módulo GPS da Seeed também está ligado ao D0 e ao D2 (reset/standby do L76K). A Seeed diz para os pôr
// a HIGH: soltos, o GPS pode ficar num estado anormal (luz verde sempre acesa). Não usar estes pinos para mais nada.
const int PIN_GPS_D0 = D0;
const int PIN_GPS_D2 = D2;
const int PIN_BOOT   = 9;      // botão BOOT da placa (GPIO9): 3 s = portal. Só se lê depois do arranque.

const uint32_t GPS_BAUD_DEFAULT = 9600;    // L76K de fábrica
const uint32_t GPS_BAUD         = 115200;  // depois de configurado
const bool     CONFIGURE_GPS    = true;    // envia $PCAS para 115200 baud e 5 Hz

const uint32_t IMU_PERIOD_US = 10000;      // 100 Hz
const uint32_t FLUSH_MS      = 10000;      // grava na flash a cada 10 s
const uint32_t LONG_PRESS_MS = 3000;
// As redes Wi-Fi, o endereço da API e o emparelhamento já não estão aqui:
// configuram-se no portal (ou no Serial) e ficam na NVS. Ver config_store.h.

// No fim de cada sessão o tracker procura a rede guardada e envia sozinho. Se não houver rede (ou a API
// não responder), os ficheiros ficam guardados e vão no próximo envio ('s' ou o fim da sessão seguinte).
const bool SYNC_AFTER_SESSION = true;
#if defined(WOKWI_SIM)
const uint32_t SYNC_TIMEOUT_MS = 30000;    // simulador: só 30 s à procura de rede, para não prender a consola
#else
const uint32_t SYNC_TIMEOUT_MS = 180000;   // tracker (xiao e xiao_bancada): 3 min, tempo de ligar o hotspot do telemóvel
#endif

#if defined(WOKWI_SIM) || defined(BANCADA)
const bool ENABLE_DEEP_SLEEP = false;      // Wokwi: não simula bem o sleep. Bancada: sem botão soldado não acordava
#else
const bool ENABLE_DEEP_SLEEP = true;       // hardware real: dorme (light sleep) após 1 min parado
#endif
// ============================================================

// ---------------------------------------------------------------------
// 2. ESTADO GLOBAL — variáveis usadas por várias funções
// ---------------------------------------------------------------------
// Os 4 estados possíveis do tracker (ver o diagrama no topo)
enum State { IDLE, WAIT_FIX, RECORDING, SYNCING };
const char *STATE_NAMES[] = {"A DORMIR", "A ESPERA DE GPS", "A GRAVAR", "A SINCRONIZAR"};
State state = IDLE;

TinyGPSPlus gps;
HardwareSerial GPSSerial(1);
bool imuOk = false;
uint32_t gpsBaudNow = 0;      // a que velocidade o XIAO está a ouvir o GPS (para o diagnóstico)

// 3. ACELERÓMETRO
// O mesmo código funciona com 2 sensores. Qual é usado decide-se no platformio.ini:
//   env:xiao  -> -DIMU_LSM6DS3 (Grove, no tracker real)
//   env:wokwi -> -DIMU_MPU6050 (o Wokwi não tem LSM6DS3)
// As duas versões têm as mesmas 2 funções: imuBegin() e imuRead(x, y, z) (aceleração em g em cada eixo),
// por isso o resto do programa não precisa de saber qual é o sensor.
// ----------------------------------------------------------------- acelerómetro (2 versões)
#if defined(IMU_LSM6DS3)
  #define IMU_NAME "LSM6DS3"
  LSM6DS3 imu6a(I2C_MODE, 0x6A);
  LSM6DS3 imu6b(I2C_MODE, 0x6B);
  LSM6DS3 *imu = nullptr;

  bool imuBegin() {
    for (LSM6DS3 *cand : {&imu6a, &imu6b}) {
      cand->settings.accelRange      = 16;    // ±16 g
      cand->settings.accelSampleRate = 208;   // Hz (lemos a 100 Hz)
      cand->settings.gyroEnabled     = 0;     // giroscópio não é usado no MVP
      if (cand->begin() == 0) { imu = cand; return true; }
    }
    return false;
  }
  // aceleração em g em cada eixo
  void imuRead(float &x, float &y, float &z) {
    x = imu->readFloatAccelX(); y = imu->readFloatAccelY(); z = imu->readFloatAccelZ();
  }
#else
  #define IMU_NAME "MPU-6050"
  Adafruit_MPU6050 mpu;

  bool imuBegin() {
    if (!mpu.begin(0x68, &Wire)) return false;
    mpu.setAccelerometerRange(MPU6050_RANGE_16_G);
    mpu.setGyroRange(MPU6050_RANGE_2000_DEG);
    mpu.setFilterBandwidth(MPU6050_BAND_94_HZ);
    return true;
  }
  // aceleração em g em cada eixo (a biblioteca dá m/s²)
  void imuRead(float &x, float &y, float &z) {
    sensors_event_t a, g, temp;
    mpu.getEvent(&a, &g, &temp);
    x = a.acceleration.x / 9.80665f; y = a.acceleration.y / 9.80665f; z = a.acceleration.z / 9.80665f;
  }
#endif
bool fsOk = false;

// Dados da sessão que está a ser gravada.
// Os dados vão primeiro para gpsBuf/imuBuf (RAM) e só a cada 10 s são
// escritos na flash: escrever pouco de cada vez gasta menos bateria e flash.
// Sessão atual
uint32_t sessionId = 0;
String   sessionDir;
uint32_t sessionStartMs = 0;
String   startUtc;
String   gpsBuf, imuBuf;
uint32_t lastFlushMs = 0;
uint32_t gpsLines = 0, imuLines = 0;

// O acelerómetro é lido 100x por segundo, mas só guardamos 1 linha por segundo
// com o pico (força máxima, ex. um impacto), a média desse segundo e o PlayerLoad do segundo.
// Agregação do IMU (por segundo)
uint32_t lastImuUs = 0, imuSecondStart = 0;
float imuPeak = 0, imuSum = 0;
uint32_t imuCount = 0;
// PlayerLoad (Catapult / AIS): soma, leitura a leitura, de sqrt(Δx² + Δy² + Δz²) ÷ 100.
// Precisa da variação entre leituras seguidas nos 3 eixos, por isso tem de ser feito aqui:
// depois de guardar só o pico e a média, já não se consegue calcular.
float imuPl = 0, imuPrevX = 0, imuPrevY = 0, imuPrevZ = 0;
bool imuHavePrev = false;

// Estado do botão (para distinguir clique curto de pressão longa)
// Botão
bool     btnDown = false, longFired = false;
uint32_t btnDownMs = 0, btnLastChange = 0;

// 4. UTILIDADES
// ----------------------------------------------------------------- utilidades
// Número da sessão com 6 dígitos: 1 -> "000001" (nome da pasta)
String pad6(uint32_t n) { char b[8]; snprintf(b, sizeof b, "%06lu", (unsigned long)n); return String(b); }

// Hora UTC do GPS em formato ISO (ex. 2026-11-11T18:30:08.20Z).
// Usamos a hora do GPS porque o ESP32 não tem relógio fiável.
String gpsUtcIso() {
  if (!gps.date.isValid() || !gps.time.isValid()) return "";
  char b[32];
  snprintf(b, sizeof b, "%04d-%02d-%02dT%02d:%02d:%02d.%02dZ",
           gps.date.year(), gps.date.month(), gps.date.day(),
           gps.time.hour(), gps.time.minute(), gps.time.second(), gps.time.centisecond());
  return String(b);
}

// Envia um comando de configuração ao GPS L76K (protocolo CASIC).
// Ex.: sendPCAS("PCAS02,200") -> "$PCAS02,200*1D\r\n" (o *1D é o checksum).
void sendPCAS(const char *body) {          // comando CASIC com checksum calculado
  uint8_t cs = 0;
  for (const char *p = body; *p; p++) cs ^= (uint8_t)*p;
  char line[48];
  snprintf(line, sizeof line, "$%s*%02X\r\n", body, cs);
  GPSSerial.print(line);
  GPSSerial.flush();
}

// Muda de estado e escreve no Serial (ajuda a perceber o que está a acontecer)
void updateLed();
void setState(State s) {
  state = s;
  Serial.printf("[estado] %s\n", STATE_NAMES[s]);
  updateLed();   // aplica já: o envio bloqueia o loop() e o LED ficava no estado anterior (apagado)
}

// O LED mostra o estado sem precisar de ecrã.
// LED: dormir = apagado, espera GPS = pisca rápido, a gravar = flash a cada 2 s, sync = aceso fixo.
// No fim do envio: 3 piscas lentos = enviado e confirmado; 10 piscas muito rápidos = falhou (fica para a próxima);
// 1 pisca curto = não havia nada para enviar.
void ledSignal(int times, int ms) {
  for (int i = 0; i < times; i++) {
    digitalWrite(PIN_LED, HIGH); delay(ms);
    digitalWrite(PIN_LED, LOW);  delay(ms);
  }
}
const int LED_SYNC_OK[2]    = {3, 500};
const int LED_SYNC_FAIL[2]  = {10, 80};
const int LED_SYNC_EMPTY[2] = {1, 150};

void updateLed() {
  uint32_t t = millis();
  bool on = false;
  switch (state) {
    case IDLE:      on = false; break;
    case WAIT_FIX:  on = (t / 200) % 2; break;
    case RECORDING: on = (t % 2000) < 80; break;
    case SYNCING:   on = true; break;
  }
  digitalWrite(PIN_LED, on);
}

// 5. FICHEIROS (LittleFS = sistema de ficheiros na memória flash do ESP32)
// ----------------------------------------------------------------- ficheiros
// Próximo número de sessão: procura a pasta com o número mais alto e soma 1.
uint32_t nextSessionId() {
  uint32_t maxId = 0;
  File root = LittleFS.open("/sessions");
  if (!root) return 1;
  for (File f = root.openNextFile(); f; f = root.openNextFile()) {
    if (f.isDirectory()) maxId = max(maxId, (uint32_t)String(f.name()).toInt());
  }
  return maxId + 1;
}

// Escreve texto num ficheiro. mode: FILE_WRITE (substitui) ou FILE_APPEND (acrescenta no fim).
void writeFile(const String &path, const String &content, const char *mode = FILE_WRITE) {
  File f = LittleFS.open(path, mode);
  if (!f) { Serial.printf("[erro] não abriu %s\n", path.c_str()); return; }
  f.print(content);
  f.close();
}

// Passa o que está em RAM (gpsBuf/imuBuf) para os ficheiros na flash.
// Se a bateria acabar, só se perdem os dados desde o último flush (máx. 10 s).
void flushBuffers() {
  if (gpsBuf.length()) { writeFile(sessionDir + "/gps.csv", gpsBuf, FILE_APPEND); gpsBuf = ""; }
  if (imuBuf.length()) { writeFile(sessionDir + "/imu.csv", imuBuf, FILE_APPEND); imuBuf = ""; }
  lastFlushMs = millis();
}

// Cria o meta.json da sessão. Com closed=true junta o fim, a duração e o nº de linhas.
// O campo imu/hw diz à API que hardware gravou estes dados.
String metaJson(bool closed) {
  String j = "{";
  j += "\"device\":\"" + (cfg.deviceId.length() ? cfg.deviceId : String("por-emparelhar")) + "\",";
  j += "\"session\":" + String(sessionId) + ",";
  j += "\"start_utc\":\"" + startUtc + "\",";
  if (closed) {
    j += "\"end_utc\":\"" + gpsUtcIso() + "\",";
    j += "\"duration_s\":" + String((millis() - sessionStartMs) / 1000) + ",";
    j += "\"gps_rows\":" + String(gpsLines) + ",\"imu_rows\":" + String(imuLines) + ",";
  }
  j += "\"fw\":\"" FW_VERSION "\",\"hw\":\"" HW_NAME "-" HW_VERSION "\",";
  j += "\"gps_hz\":5,\"imu\":\"" IMU_NAME "\",\"imu_hz\":100,\"imu_range_g\":16,\"hr\":false}";
  return j;
}

// Começa uma sessão: cria a pasta, escreve os cabeçalhos dos CSV e o meta.json inicial.
void startSession() {
  sessionId = nextSessionId();
  sessionDir = "/sessions/" + pad6(sessionId);
  LittleFS.mkdir("/sessions");
  LittleFS.mkdir(sessionDir);
  sessionStartMs = millis();
  startUtc = gpsUtcIso();
  gpsLines = imuLines = 0;
  gpsBuf = "t_ms,utc,lat,lon,speed_kmh,sats,hdop\n";
  imuBuf = "t_s,g_peak,g_mean,pl\n";
  writeFile(sessionDir + "/meta.json", metaJson(false));
  imuSecondStart = millis(); imuPeak = imuSum = 0; imuCount = 0;
  imuPl = 0; imuHavePrev = false;
  lastFlushMs = millis();
  Serial.printf("[sessão] %06lu iniciada (%s)\n", (unsigned long)sessionId, startUtc.c_str());
  setState(RECORDING);
}

// Termina a sessão: grava o que falta e atualiza o meta.json com o resumo.
void stopSession() {
  flushBuffers();
  writeFile(sessionDir + "/meta.json", metaJson(true));
  Serial.printf("[sessão] %06lu terminada: %lu linhas GPS, %lu linhas IMU, %lu s\n",
                (unsigned long)sessionId, (unsigned long)gpsLines, (unsigned long)imuLines,
                (unsigned long)((millis() - sessionStartMs) / 1000));
}

// 6. SENSORES
// ----------------------------------------------------------------- sensores
// Lê os caracteres que o GPS enviou (frases NMEA) e entrega-os à biblioteca TinyGPS++.
// Sempre que há uma posição nova e estamos a gravar, acrescenta uma linha ao gps.csv.
// Colunas: t_ms (ms desde o início), utc, lat, lon, speed_kmh, sats (satélites), hdop (precisão).
void readGps() {
  while (GPSSerial.available()) gps.encode(GPSSerial.read());

  // Uma linha por época do GPS. Em cada época chega primeiro a GGA (posição, satélites, HDOP) e depois a
  // RMC (posição e velocidade). A posição é "nova" nas duas, por isso grava-se só na RMC (a velocidade só
  // muda aí), quando já está tudo atualizado, e nunca 2 vezes a mesma hora.
  static uint32_t lastEpoch = 0xFFFFFFFF;
  if (state == RECORDING && gps.speed.isUpdated() && gps.location.isValid()
      && gps.time.isValid() && gps.time.value() != lastEpoch) {
    lastEpoch = gps.time.value();
    char line[128];
    snprintf(line, sizeof line, "%lu,%s,%.7f,%.7f,%.2f,%lu,%.1f\n",
             (unsigned long)(millis() - sessionStartMs), gpsUtcIso().c_str(),
             gps.location.lat(), gps.location.lng(), gps.speed.kmph(),
             (unsigned long)gps.satellites.value(), gps.hdop.hdop());
    gpsBuf += line;
    gpsLines++;
  }
}

// Lê o acelerómetro a cada 10 ms (100 Hz). Calcula a força total em g
// (sqrt(x² + y² + z²)), que não depende de como o tracker está virado.
// Parado dá ~1 g (a gravidade); impactos e passadas dão picos maiores.
// Soma também o PlayerLoad: o quanto a aceleração mudou desde a leitura anterior, nos 3 eixos.
void readImu() {
  if (!imuOk || state != RECORDING) return;
  uint32_t now = micros();
  if (now - lastImuUs < IMU_PERIOD_US) return;
  lastImuUs = now;

  float x, y, z;
  imuRead(x, y, z);
  float mag = sqrtf(x * x + y * y + z * z);   // força total em g (não depende da orientação do tracker)
  imuPeak = max(imuPeak, mag);
  imuSum += mag;
  imuCount++;
  if (imuHavePrev) {
    float dx = x - imuPrevX, dy = y - imuPrevY, dz = z - imuPrevZ;
    imuPl += sqrtf(dx * dx + dy * dy + dz * dz) / 100.0f;
  }
  imuPrevX = x; imuPrevY = y; imuPrevZ = z; imuHavePrev = true;

  if (millis() - imuSecondStart >= 1000) {
    char line[64];
    snprintf(line, sizeof line, "%lu,%.2f,%.2f,%.3f\n",
             (unsigned long)((millis() - sessionStartMs) / 1000), imuPeak, imuSum / (imuCount ? imuCount : 1), imuPl);
    imuBuf += line;
    imuLines++;
    imuSecondStart = millis(); imuPeak = imuSum = 0; imuCount = 0; imuPl = 0;
  }
}

// 7. SINCRONIZAÇÃO (só acontece no fim da sessão ou com 's'; a gravar, o Wi-Fi está desligado)
// ----------------------------------------------------------------- sincronização
// Liga ao Wi-Fi guardado e envia, por ordem, as sessões que ainda não têm o ficheiro "synced".
// O envio é retomável (ver uploader.cpp): se a rede cair, da próxima vez continua de onde ficou.
void syncAll() {
  setState(SYNCING);
  File root = LittleFS.open("/sessions");
  std::vector<String> pending;
  if (root) for (File d = root.openNextFile(); d; d = root.openNextFile()) {
    if (!d.isDirectory()) continue;
    String dir = String("/sessions/") + d.name();
    if (!LittleFS.exists(dir + "/synced")) pending.push_back(dir);
  }
  std::sort(pending.begin(), pending.end());
  Serial.printf("[sync] %u sessão(ões) por enviar\n", (unsigned)pending.size());
  if (pending.empty()) { ledSignal(LED_SYNC_EMPTY[0], LED_SYNC_EMPTY[1]); setState(IDLE); return; }

  if (!cfg.apiUrl.length() || !cfg.paired()) {
    Serial.println("[sync] sem API configurada ou por emparelhar ('api URL' e 'p CÓDIGO', ou o portal 'w'). Os ficheiros ficam guardados.");
    ledSignal(LED_SYNC_FAIL[0], LED_SYNC_FAIL[1]);
    setState(IDLE);
    return;
  }
  if (!Api::connectSavedWifi(SYNC_TIMEOUT_MS)) {
    Serial.println("[sync] sem rede: fica para a próxima.");
    WiFi.mode(WIFI_OFF);
    ledSignal(LED_SYNC_FAIL[0], LED_SYNC_FAIL[1]);
    setState(IDLE);
    return;
  }

  unsigned ok = 0;
  uint32_t t0 = millis();
  Api::keepAlive(true);            // todos os pedidos do envio pela mesma ligação HTTPS
  for (auto &dir : pending) {
    Serial.printf("[sync]   %s\n", dir.c_str());
    if (Uploader::uploadSession(dir)) { ok++; Serial.printf("[sync]   %s enviada e confirmada pela API\n", dir.c_str()); }
    else { Serial.println("[sync]   parei aqui; o resto fica para a próxima (continua de onde ficou)"); break; }
  }
  Api::keepAlive(false);
  Serial.printf("[sync] fim: %u de %u enviadas em %.1f s\n", ok, (unsigned)pending.size(), (millis() - t0) / 1000.0f);
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  if (ok == pending.size()) ledSignal(LED_SYNC_OK[0], LED_SYNC_OK[1]);
  else ledSignal(LED_SYNC_FAIL[0], LED_SYNC_FAIL[1]);
  setState(IDLE);
}

// 8. BOTÃO E COMANDOS
// ----------------------------------------------------------------- botão e comandos
// Clique curto: a dormir -> começa (espera pelo GPS). A gravar é ignorado (proteção contra pancadas).
void onShortClick() {
  if (state == IDLE) {
    if (!fsOk) { Serial.println("[erro] sem LittleFS: não dá para gravar (ver partitions.csv)"); return; }
    // com o portal aberto o loop() só configura e nunca começava a gravar: fecha-o primeiro
    if (Portal::isOpen()) { Serial.println("[portal] a fechar para poder gravar"); Portal::close(); }
    setState(WAIT_FIX);
  }
  // a gravar: ignorado de propósito
}

// Pressão longa (3 s): a gravar -> termina e sincroniza. À espera de GPS -> cancela.
void onLongPress() {
  if (state == RECORDING) {
    stopSession();
    if (SYNC_AFTER_SESSION) syncAll();
    else setState(IDLE);
  }
  else if (state == WAIT_FIX) setState(IDLE);            // cancelar
}

// Lê o botão com debounce (ignora tremidelas de 30 ms) e distingue:
//   clique curto (< 0,8 s, ao largar) e pressão longa (>= 3 s, enquanto carregado).
void readButton() {
  bool down = digitalRead(PIN_BTN) == LOW;
  uint32_t now = millis();
  if (down != btnDown && now - btnLastChange > 30) {      // debounce 30 ms
    btnLastChange = now;
    btnDown = down;
    if (down) { btnDownMs = now; longFired = false; }
    else if (!longFired && now - btnDownMs < 800) onShortClick();
  }
  if (btnDown && !longFired && now - btnDownMs >= LONG_PRESS_MS) { longFired = true; onLongPress(); }
}

// Comando 'l': lista as sessões guardadas e o espaço usado na flash.
void listSessions() {
  File root = LittleFS.open("/sessions");
  Serial.println("Sessões:");
  if (root) for (File d = root.openNextFile(); d; d = root.openNextFile()) {
    String dir = String("/sessions/") + d.name();
    File g = LittleFS.open(dir + "/gps.csv");
    Serial.printf("  %s  gps.csv=%u B %s\n", d.name(), g ? (unsigned)g.size() : 0,
                  LittleFS.exists(dir + "/synced") ? "(enviada)" : "(por enviar)");
  }
  Serial.printf("Flash: %u / %u KB usados\n", (unsigned)(LittleFS.usedBytes() / 1024), (unsigned)(LittleFS.totalBytes() / 1024));
}

// Comando 'd': mostra no Serial os 3 ficheiros da última sessão.
void dumpLast() {
  uint32_t id = nextSessionId() - 1;
  if (!id) { Serial.println("Sem sessões."); return; }
  String dir = "/sessions/" + pad6(id);
  for (const char *name : {"meta.json", "gps.csv", "imu.csv"}) {
    File f = LittleFS.open(dir + "/" + name);
    if (!f) continue;
    Serial.printf("----- %s/%s -----\n", dir.c_str(), name);
    while (f.available()) Serial.write(f.read());
    f.close();
    Serial.println();
  }
}

// Comandos do Serial: uma linha de cada vez (escreve e carrega Enter).
void printHelp() {
  Serial.println(
    "--- treino ---\n"
    "  g             começar / terminar sessão (o mesmo que o botão)\n"
    "  l | d | s     listar sessões | despejar a última | sincronizar\n"
    "--- configuração (fica na NVS, não apaga treinos) ---\n"
    "  w             abrir / fechar o portal Calssist-Setup\n"
    "  c             mostrar a configuração\n"
    "  wifi1 NOME;PASSWORD   rede 1 (hotspot)   |   wifi2 NOME;PASSWORD   rede 2 (casa)\n"
    "  api URL       ex.: api http://192.168.1.50:9002\n"
    "  p 123456      emparelhar com o código do site\n"
    "--- testes ---\n"
    "  gps           estado do GPS: caracteres recebidos, satélites, fix, posição\n"
    "  nmea          mostra 3 s das frases NMEA em bruto (ver se o GPS fala)\n"
    "  imu           uma leitura do acelerómetro (x, y, z em g)\n"
    "  baud 9600     muda a velocidade a que o XIAO ouve o GPS (9600 = fábrica, 115200 = configurado)\n"
    "  gpscfg        configura outra vez o GPS (115200 baud, 5 Hz) e confirma\n"
    "  n             ligar ao Wi-Fi guardado\n"
    "  a             testar a API (e acertar o relógio)\n"
    "  i | i v       ping assinado | com o texto canónico e a assinatura\n"
    "  t             vetor de teste da assinatura (não precisa de rede)\n"
    "  esquecer      apaga o emparelhamento  |  apagar-tudo sim   apaga toda a configuração");
}

// Diagnóstico do GPS na bancada. Sem caracteres = fios/encaixe; com erros de checksum = baud errado.
void printGpsStatus() {
  Serial.printf("[gps] caracteres recebidos: %lu  frases ok: %lu  com erro: %lu  com fix: %lu\n",
                (unsigned long)gps.charsProcessed(), (unsigned long)gps.passedChecksum(),
                (unsigned long)gps.failedChecksum(), (unsigned long)gps.sentencesWithFix());
  Serial.printf("[gps] o XIAO está a ouvir a %lu baud\n", (unsigned long)gpsBaudNow);
  Serial.printf("[gps] satélites: %lu  HDOP: %.1f  hora UTC: %s\n",
                (unsigned long)(gps.satellites.isValid() ? gps.satellites.value() : 0),
                gps.hdop.isValid() ? gps.hdop.hdop() : 99.9, gps.time.isValid() ? gpsUtcIso().c_str() : "(ainda não)");
  if (gps.location.isValid())
    Serial.printf("[gps] posição: %.6f, %.6f (há %lu ms)  velocidade: %.1f km/h\n",
                  gps.location.lat(), gps.location.lng(), (unsigned long)gps.location.age(), gps.speed.kmph());
  else
    Serial.println("[gps] ainda sem posição (junto à janela ou na rua; a 1.ª vez pode demorar alguns minutos)");
  if (gps.charsProcessed() == 0) Serial.println("[gps] não chega nada: confirma o encaixe do módulo e a antena");
  else if (gps.passedChecksum() == 0 && gps.failedChecksum() > 0) Serial.println("[gps] só chega lixo: o baud não bate certo (reinicia o XIAO)");
}

void setGpsBaud(uint32_t b, bool verbose = false) {
  gpsBaudNow = b;
  GPSSerial.updateBaudRate(b);
  if (verbose) Serial.printf("[gps] a ouvir o GPS a %lu baud\n", (unsigned long)b);
}

// Lê o GPS durante até `ms` e diz se chegaram frases NMEA válidas (com checksum certo).
bool gpsSeesSentences(uint32_t ms) {
  uint32_t ok0 = gps.passedChecksum(), t0 = millis();
  while (millis() - t0 < ms) {
    while (GPSSerial.available()) gps.encode(GPSSerial.read());
    if (gps.passedChecksum() >= ok0 + 2) return true;
    delay(2);
  }
  return false;
}

// Põe o GPS a 115200 baud e 5 Hz, confirmando que ficou.
// O L76K volta aos 9600 de fábrica sempre que fica sem energia, e logo a seguir a ligar ainda não ouve
// ordens: por isso espera que ele fale, descobre a velocidade e só então manda as ordens.
bool configureGps() {
  for (int attempt = 1; attempt <= 3; attempt++) {
    setGpsBaud(GPS_BAUD);
    if (gpsSeesSentences(1200)) {                 // já está a 115200 (ex.: o XIAO reiniciou, o GPS não)
      sendPCAS("PCAS02,200");                     // 5 Hz (não fica guardado no GPS)
      Serial.println("[gps] ok: 115200 baud, 5 Hz");
      return true;
    }
    setGpsBaud(GPS_BAUD_DEFAULT);
    if (gpsSeesSentences(3000)) {                 // está de fábrica (9600) e já arrancou
      sendPCAS("PCAS01,5");                       // 115200 baud
      delay(150);
      setGpsBaud(GPS_BAUD);
      delay(100);
      sendPCAS("PCAS02,200");
      if (gpsSeesSentences(1500)) {
        Serial.println("[gps] configurado: 115200 baud, 5 Hz");
        return true;
      }
    }
    Serial.printf("[gps] sem resposta (tentativa %d de 3)\n", attempt);
  }
  Serial.println("[erro] o GPS não responde: ver os fios D6/D7, 3V3/5V e GND (comando gps para diagnóstico)");
  return false;
}

// Vigia: se o GPS deixar de mandar frases válidas durante 5 s (ex.: perdeu energia e voltou a 9600),
// volta a configurá-lo. Não corre com o portal aberto.
void watchGps() {
  static uint32_t lastOk = 0, lastCount = 0, lastCheck = 0;
  if (millis() - lastCheck < 1000) return;
  lastCheck = millis();
  if (gps.passedChecksum() != lastCount) { lastCount = gps.passedChecksum(); lastOk = millis(); return; }
  if (millis() - lastOk > 5000) {
    Serial.println("[gps] sem frases há 5 s: a configurar outra vez");
    configureGps();
    lastOk = millis();
    lastCount = gps.passedChecksum();
  }
}

void echoNmea(uint32_t ms) {
  uint32_t t0 = millis();
  while (millis() - t0 < ms) {
    while (GPSSerial.available()) { char c = GPSSerial.read(); gps.encode(c); Serial.write(c); }
    delay(1);
  }
  Serial.println();
}

void printImuOnce() {
  if (!imuOk) { Serial.println("[imu] " IMU_NAME " não encontrado no arranque (ver fios SDA/SCL e reinicia)"); return; }
  float x, y, z;
  imuRead(x, y, z);
  Serial.printf("[imu] x=%.2f y=%.2f z=%.2f g  (parado: |a| = %.2f, deve dar ~1,00)\n", x, y, z, sqrtf(x * x + y * y + z * z));
}

static bool ensureWifi() {
  if (WiFi.status() == WL_CONNECTED) return true;
  return Api::connectSavedWifi(30000);
}

void runCommand(String line) {
  line.trim();
  if (!line.length()) return;
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  String arg = sp < 0 ? String("") : line.substring(sp + 1);
  arg.trim();

  if (cmd == "h" || cmd == "?") printHelp();
  else if (cmd == "g") { if (state == IDLE) onShortClick(); else onLongPress(); }
  else if (cmd == "l") listSessions();
  else if (cmd == "d") dumpLast();
  else if (cmd == "s") { if (state == IDLE) syncAll(); }
  else if (cmd == "w") { if (Portal::isOpen()) Portal::close(); else if (state == IDLE) Portal::open(); else Serial.println("Só com o tracker parado."); }
  else if (cmd == "c") ConfigStore::print();
  else if (cmd == "gps") printGpsStatus();
  else if (cmd == "nmea") echoNmea(3000);
  else if (cmd == "imu") printImuOnce();
  else if (cmd == "baud") { long b = arg.toInt(); if (b == 9600 || b == 115200) setGpsBaud(b, true); else Serial.println("Uso: baud 9600  ou  baud 115200"); }
  else if (cmd == "gpscfg") configureGps();
  else if (cmd == "t") Api::selfTest(true);
  else if (cmd == "wifi1" || cmd == "wifi2") {
    int semi = arg.indexOf(';');
    String ssid = semi < 0 ? arg : arg.substring(0, semi), pass = semi < 0 ? String("") : arg.substring(semi + 1);
    if (!ssid.length()) { Serial.println("Uso: wifi1 NOME;PASSWORD"); return; }
    ConfigStore::saveWifi(cmd == "wifi1" ? 1 : 2, ssid, pass);
    Serial.printf("Rede %c guardada: %s\n", cmd[4], ssid.c_str());
  }
  else if (cmd == "api") {
    if (!arg.startsWith("http://") && !arg.startsWith("https://")) { Serial.println("Uso: api http://192.168.1.50:9002"); return; }
    ConfigStore::saveApiUrl(arg);
    Serial.printf("API guardada: %s\n", cfg.apiUrl.c_str());
  }
  else if (cmd == "n") { if (ensureWifi()) Serial.printf("[wifi] ok, IP %s\n", WiFi.localIP().toString().c_str()); }
  else if (cmd == "a") { if (ensureWifi()) { Api::Result r = Api::testApi(cfg.apiUrl); Serial.println(r.message); } }
  else if (cmd == "p") { if (ensureWifi()) { Api::Result r = Api::pair(arg); Serial.println(r.message); if (r.ok) Api::ping(); } }
  else if (cmd == "i") { if (ensureWifi()) { Api::Result r = Api::ping(arg == "v"); Serial.println(r.message); } }
  else if (cmd == "esquecer") { ConfigStore::clearPairing(); Serial.println("Emparelhamento apagado."); }
  else if (cmd == "apagar-tudo") {
    if (arg == "sim") { ConfigStore::clearAll(); Serial.println("Configuração apagada (os treinos ficam)."); }
    else Serial.println("Para confirmar: apagar-tudo sim");
  }
  else Serial.printf("Comando desconhecido: %s ('h' para ajuda)\n", cmd.c_str());
}

void readSerialCommands() {
  static String buf;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') { if (buf.length()) { String l = buf; buf = ""; runCommand(l); } }
    else if (buf.length() < 200) buf += c;
  }
}

// Botão BOOT (GPIO9): carregado 3 s abre/fecha o portal. Útil enquanto o botão D1 não está soldado.
void readBootButton() {
  static bool down = false, fired = false;
  static uint32_t since = 0;
  bool now = digitalRead(PIN_BOOT) == LOW;
  if (now && !down) { since = millis(); fired = false; }
  down = now;
  if (down && !fired && millis() - since >= LONG_PRESS_MS) {
    fired = true;
    if (Portal::isOpen()) Portal::close();
    else if (state == IDLE) Portal::open();
  }
}

// 9. POUPANÇA DE ENERGIA
// ----------------------------------------------------------------- deep sleep
// Se estiver 1 minuto parado (estado A DORMIR), adormece o ESP32 (light sleep)
// e só acorda quando o botão (D1) for carregado. Desligado no simulador.
void maybeSleep() {
  static uint32_t idleSince = 0;
  if (!ENABLE_DEEP_SLEEP || state != IDLE || Portal::isOpen()) { idleSince = millis(); return; }
  if (millis() - idleSince < 60000) return;               // 1 min parado -> dormir
  Serial.println("[energia] a dormir (acorda com o botão ou o BOOT)");
  Serial.flush();
  sendPCAS("PCAS12,0");                                   // TODO confirmar comando de standby do L76K
  // Light sleep com acordar pelo botão (D1 = GPIO3). API estável em todas as versões do core.
  gpio_wakeup_enable(GPIO_NUM_3, GPIO_INTR_LOW_LEVEL);
  gpio_wakeup_enable(GPIO_NUM_9, GPIO_INTR_LOW_LEVEL);   // BOOT também acorda (enquanto não há botão soldado)
  esp_sleep_enable_gpio_wakeup();
  esp_light_sleep_start();
  // ... acordou aqui (um dos botões foi carregado)
  gpio_wakeup_disable(GPIO_NUM_3);
  gpio_wakeup_disable(GPIO_NUM_9);
  idleSince = millis();
  Serial.println("[energia] acordou");
}

// 10. SETUP E LOOP
// ================================================================= setup / loop
// Corre 1 vez ao ligar: Serial, pinos, memória, GPS, acelerómetro e Wi-Fi desligado.
void setup() {
  Serial.begin(115200);
  delay(300);
  pinMode(PIN_BTN, INPUT_PULLUP);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_BOOT, INPUT_PULLUP);
#if !defined(WOKWI_SIM)
  pinMode(PIN_GPS_D0, OUTPUT); digitalWrite(PIN_GPS_D0, HIGH);
  pinMode(PIN_GPS_D2, OUTPUT); digitalWrite(PIN_GPS_D2, HIGH);
#endif
  Serial.println("\n=== Calssist Sport Tracking " FW_VERSION " ===");

  ConfigStore::load();
#if defined(WOKWI_SIM)
  if (!cfg.hasWifi()) cfg.wifi[0] = {"Wokwi-GUEST", ""};   // rede do simulador (não fica guardada)
#endif
  ConfigStore::print();
  Api::selfTest(true);

  fsOk = LittleFS.begin(true);
  if (!fsOk) Serial.println("[erro] LittleFS não montou (falta a partição spiffs: ver partitions.csv)");
  else LittleFS.mkdir("/sessions");

  // GPS: espera que responda, descobre a velocidade (9600 de fábrica ou 115200) e põe-no a 115200 e 5 Hz
  // 4 KB de memória para o GPS (o normal são 256 B): a 5 Hz chegam ~3000 B/s e, enquanto se escreve na
  // flash (de 10 em 10 s), 256 B enchiam e perdia-se uma posição. Tem de ser antes do begin().
  GPSSerial.setRxBufferSize(4096);
  if (CONFIGURE_GPS) {
    GPSSerial.begin(GPS_BAUD_DEFAULT, SERIAL_8N1, PIN_GPS_RX, PIN_GPS_TX);
    configureGps();
  } else {
    GPSSerial.begin(GPS_BAUD, SERIAL_8N1, PIN_GPS_RX, PIN_GPS_TX);
    gpsBaudNow = GPS_BAUD;
  }

  Wire.begin(SDA, SCL);
  Wire.setClock(400000);
  imuOk = imuBegin();
  if (imuOk) Serial.println("[imu] " IMU_NAME " ok (±16 g)");
  else       Serial.println("[erro] " IMU_NAME " não encontrado (ver fios SDA/SCL)");

  WiFi.mode(WIFI_OFF);           // Wi-Fi desligado durante o uso normal
  gpsBuf.reserve(8192);
  imuBuf.reserve(1024);
  listSessions();
  Serial.println("Clica no botão (ou escreve 'g' + Enter) para começar. 'h' para ajuda.");
  setState(IDLE);

  // primeira vez (sem Wi-Fi guardado): abre logo o portal
  if (!cfg.hasWifi()) {
    Serial.println("[config] ainda não há Wi-Fi guardado: a abrir o portal");
    Portal::open();
  }
}

// Corre sem parar (milhares de vezes por segundo). Cada função faz um bocadinho
// e devolve logo, para nada ficar bloqueado (o GPS nunca pode perder caracteres).
void loop() {
  readSerialCommands();
  readBootButton();
  if (Portal::isOpen()) {        // com o portal aberto o tracker não grava (só configura)
    Portal::loop();
    readGps();
    return;
  }
  readGps();
  if (CONFIGURE_GPS) watchGps();
  readButton();

  if (state == WAIT_FIX && gps.location.isValid() && gps.location.age() < 2000 && gps.satellites.value() >= 4) {
    startSession();
  }

  if (state == RECORDING) {
    readImu();
    if (millis() - lastFlushMs >= FLUSH_MS || gpsBuf.length() > 6000) flushBuffers();
  }

  updateLed();
  maybeSleep();
}
