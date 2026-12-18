#include "portal.h"

#include <Arduino.h>
#include <ArduinoJson.h>
#include <DNSServer.h>
#include <WebServer.h>
#include <WiFi.h>

#include "api_client.h"
#include "config_store.h"
#include "portal_page.h"
#include "version.h"

namespace Portal {

static const char *AP_SSID = "Calssist-Setup";
static const uint32_t IDLE_CLOSE_MS = 5 * 60 * 1000UL;   // 5 min sem pedidos
static const uint32_t MAX_OPEN_MS = 15 * 60 * 1000UL;    // 15 min no máximo
static const uint32_t WIFI_TEST_MS = 20000;

static WebServer server(80);
static DNSServer dns;
static bool opened = false;
static uint32_t openedMs = 0, lastActivityMs = 0, closeAtMs = 0;

// teste de Wi-Fi em curso (não bloqueia: o loop vai vendo o estado)
enum TestState { T_IDLE, T_CONNECTING, T_OK, T_FAIL };
static const char *TEST_NAMES[] = {"idle", "connecting", "ok", "fail"};
struct WifiTest {
  TestState state = T_IDLE;
  int slot = 1;
  String ssid, pass, message;
  uint32_t startMs = 0;
  bool begun = false;   // WiFi.begin() já foi chamado
};
static WifiTest test;

// ---------------------------------------------------------------- ajudas
static void sendJson(JsonDocument &doc, int code = 200) {
  String out;
  serializeJson(doc, out);
  server.sendHeader("Cache-Control", "no-store");
  server.send(code, "application/json", out);
}

static void reply(bool ok, const String &message) {
  JsonDocument d;
  d["ok"] = ok;
  d["message"] = message;
  sendJson(d);
}

static void touch() { lastActivityMs = millis(); }

static String reasonFor(wl_status_t s) {
  switch (s) {
    case WL_NO_SSID_AVAIL: return "Rede não encontrada (está ligada e perto? O ESP32-C3 só vê redes de 2,4 GHz).";
    case WL_CONNECT_FAILED: return "A rede recusou a ligação: password errada?";
    default: return "Não ligou em 20 s: password errada ou rede longe.";
  }
}

// ---------------------------------------------------------------- rotas
static void handleRoot() {
  touch();
  server.sendHeader("Cache-Control", "no-store");
  server.send_P(200, "text/html", PORTAL_PAGE);
}

static void handleState() {
  touch();
  JsonDocument d;
  d["fw"] = FW_VERSION;
  d["device_id"] = cfg.deviceId;
  d["paired"] = cfg.paired();
  d["api_url"] = cfg.apiUrl;
  JsonArray w = d["wifi"].to<JsonArray>();
  for (auto &net : cfg.wifi) {   // nunca devolve as passwords
    JsonObject o = w.add<JsonObject>();
    o["ssid"] = net.ssid;
    o["has_pass"] = net.pass.length() > 0;
  }
  JsonObject sta = d["sta"].to<JsonObject>();
  sta["connected"] = WiFi.status() == WL_CONNECTED;
  if (WiFi.status() == WL_CONNECTED) { sta["ssid"] = WiFi.SSID(); sta["ip"] = WiFi.localIP().toString(); sta["rssi"] = WiFi.RSSI(); }
  JsonObject t = d["test"].to<JsonObject>();
  t["state"] = TEST_NAMES[test.state];
  t["message"] = test.message;
  d["time_ok"] = Api::timeValid();
  uint32_t now = millis();
  long left = min((long)(IDLE_CLOSE_MS - (now - lastActivityMs)), (long)(MAX_OPEN_MS - (now - openedMs))) / 1000;
  d["left_s"] = max(0L, left);
  sendJson(d);
}

static void handleScan() {
  touch();
  int n = WiFi.scanNetworks(false, false);
  JsonDocument d;
  JsonArray arr = d.to<JsonArray>();
  // sem repetidos (a mesma rede em vários pontos de acesso), mais fortes primeiro
  for (int i = 0; i < n && arr.size() < 20; i++) {
    int best = -1;
    for (int j = 0; j < n; j++) {
      String s = WiFi.SSID(j);
      if (!s.length()) continue;
      bool used = false;
      for (JsonObject o : arr) if (s == o["ssid"].as<const char *>()) { used = true; break; }
      if (used) continue;
      if (best < 0 || WiFi.RSSI(j) > WiFi.RSSI(best)) best = j;
    }
    if (best < 0) break;
    JsonObject o = arr.add<JsonObject>();
    o["ssid"] = WiFi.SSID(best);
    o["rssi"] = WiFi.RSSI(best);
    o["ch"] = WiFi.channel(best);
    o["open"] = WiFi.encryptionType(best) == WIFI_AUTH_OPEN;
  }
  WiFi.scanDelete();
  sendJson(d);
}

static void handleWifi() {
  touch();
  int slot = server.arg("slot").toInt();
  String ssid = server.arg("ssid"), pass = server.arg("pass");
  bool doTest = server.arg("test") == "1";
  ssid.trim();
  if (slot < 1 || slot > 2 || !ssid.length() || ssid.length() > 32 || pass.length() > 64) {
    reply(false, "Dados inválidos (nome até 32 caracteres, password até 64)."); return;
  }
  // password vazia com a mesma rede = manter a que já estava guardada
  if (!pass.length() && cfg.wifi[slot - 1].ssid == ssid) pass = cfg.wifi[slot - 1].pass;
  if (!doTest) {
    ConfigStore::saveWifi(slot, ssid, pass);
    Serial.printf("[portal] rede %d guardada sem testar: %s\n", slot, ssid.c_str());
    reply(true, "Rede " + String(slot) + " guardada (sem testar).");
    return;
  }
  test.state = T_CONNECTING;
  test.slot = slot; test.ssid = ssid; test.pass = pass;
  test.message = "A ligar a " + ssid + "…";
  test.startMs = millis();
  test.begun = false;
  reply(true, test.message);
  // a ligação começa depois de responder (no loop), para a resposta chegar ao telemóvel antes de o canal mudar
}

static void handleApi() {
  touch();
  String url = server.arg("url");
  url.trim();
  while (url.endsWith("/")) url.remove(url.length() - 1);
  if (url.endsWith("/api")) url.remove(url.length() - 4);   // erro comum: escrever .../api
  if (!url.startsWith("http://") && !url.startsWith("https://")) { reply(false, "Tem de começar por http:// ou https://"); return; }
  if (server.arg("test") != "1") {
    ConfigStore::saveApiUrl(url);
    reply(true, "Endereço guardado (sem testar): " + url);
    return;
  }
  if (WiFi.status() != WL_CONNECTED) { reply(false, "Primeiro liga ao Wi-Fi (passo 1)."); return; }
  Serial.printf("[portal] a testar a API %s\n", url.c_str());
  Api::Result r = Api::testApi(url);
  if (r.ok) ConfigStore::saveApiUrl(url);
  String m = r.message;
  if (r.ok) m += " Guardado.";
  reply(r.ok, m);
  touch();
}

static void handlePair() {
  touch();
  if (WiFi.status() != WL_CONNECTED) { reply(false, "Primeiro liga ao Wi-Fi (passo 1)."); return; }
  if (!cfg.apiUrl.length()) { reply(false, "Primeiro guarda o endereço da API (passo 2)."); return; }
  String code = server.arg("code");
  code.trim();
  Api::Result r = Api::pair(code);
  if (!r.ok) { reply(false, r.message.length() ? r.message : "Não foi possível emparelhar."); touch(); return; }
  Api::Result p = Api::ping();
  String m = r.message;
  if (p.ok) m += " Envio assinado testado: OK.";
  else m += " Mas o envio assinado falhou: " + p.message;
  reply(true, m);
  touch();
}

static void handlePing() {
  touch();
  if (WiFi.status() != WL_CONNECTED) { reply(false, "Sem Wi-Fi (passo 1)."); return; }
  Api::Result r = Api::ping();
  reply(r.ok, r.message);
  touch();
}

static void handleUnpair() {
  touch();
  ConfigStore::clearPairing();
  Serial.println("[portal] emparelhamento esquecido");
  reply(true, "Esquecido.");
}

static void handleFinish() {
  reply(true, "A fechar.");
  closeAtMs = millis() + 1500;   // dá tempo à resposta de chegar ao telemóvel
}

// qualquer outro endereço (testes de "captive portal" do Android/iOS/Windows) -> página do portal
static void handleNotFound() {
  server.sendHeader("Location", "http://192.168.4.1/", true);
  server.send(302, "text/plain", "");
}

// ---------------------------------------------------------------- abrir / fechar
void open() {
  if (opened) return;
  WiFi.disconnect(true);
  WiFi.mode(WIFI_AP_STA);
  WiFi.softAP(AP_SSID);   // rede aberta: só existe enquanto alguém a abriu no tracker, e fecha sozinha
  delay(100);
  dns.setErrorReplyCode(DNSReplyCode::NoError);
  dns.start(53, "*", WiFi.softAPIP());

  static bool routes = false;   // as rotas registam-se uma vez só (o portal pode abrir várias vezes)
  if (!routes) {
  routes = true;
  server.on("/", HTTP_GET, handleRoot);
  server.on("/state", HTTP_GET, handleState);
  server.on("/scan", HTTP_GET, handleScan);
  server.on("/wifi", HTTP_POST, handleWifi);
  server.on("/api", HTTP_POST, handleApi);
  server.on("/pair", HTTP_POST, handlePair);
  server.on("/ping", HTTP_POST, handlePing);
  server.on("/unpair", HTTP_POST, handleUnpair);
  server.on("/finish", HTTP_POST, handleFinish);
  server.onNotFound(handleNotFound);
  }
  server.begin();

  opened = true;
  openedMs = lastActivityMs = millis();
  closeAtMs = 0;
  test = WifiTest();
  Serial.printf("[portal] aberto: liga o telemóvel à rede \"%s\" e abre http://%s\n", AP_SSID, WiFi.softAPIP().toString().c_str());

  // se já há redes guardadas, tenta ligar logo (assim os passos 2 e 3 ficam disponíveis)
  for (int i = 0; i < 2; i++) {
    if (!cfg.wifi[i].ssid.length()) continue;
    test.state = T_CONNECTING; test.slot = i + 1; test.ssid = cfg.wifi[i].ssid; test.pass = cfg.wifi[i].pass;
    test.message = "A ligar à rede guardada " + test.ssid + "…"; test.startMs = millis();
    break;
  }
}

void close() {
  if (!opened) return;
  server.stop();
  dns.stop();
  WiFi.softAPdisconnect(true);
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  opened = false;
  Serial.println("[portal] fechado");
  ConfigStore::print();
}

bool isOpen() { return opened; }

void loop() {
  if (!opened) return;
  dns.processNextRequest();
  server.handleClient();
  uint32_t now = millis();

  if (test.state == T_CONNECTING) {
    // começa 300 ms depois de responder, para a resposta chegar ao telemóvel antes de o canal do AP mudar
    if (!test.begun && now - test.startMs > 300) {
      WiFi.disconnect(false);
      WiFi.begin(test.ssid.c_str(), test.pass.c_str());
      Serial.printf("[portal] a ligar a %s...\n", test.ssid.c_str());
      test.begun = true;
    }
    if (test.begun && WiFi.status() == WL_CONNECTED) {
      ConfigStore::saveWifi(test.slot, test.ssid, test.pass);
      test.state = T_OK;
      test.message = "Ligado a " + test.ssid + " (" + WiFi.localIP().toString() + ", " + String(WiFi.RSSI()) + " dBm). Rede " +
                     String(test.slot) + " guardada.";
      Serial.printf("[portal] %s\n", test.message.c_str());
      String how;
      if (!Api::timeValid() && Api::syncTime(cfg.apiUrl, how)) Serial.printf("[portal] relógio acertado por %s\n", how.c_str());
    } else if (test.begun && now - test.startMs > WIFI_TEST_MS) {
      test.state = T_FAIL;
      test.message = reasonFor(WiFi.status());
      Serial.printf("[portal] falhou %s: %s\n", test.ssid.c_str(), test.message.c_str());
      WiFi.disconnect(false);
    }
  }

  bool idle = now - lastActivityMs > IDLE_CLOSE_MS;
  if ((closeAtMs && (long)(now - closeAtMs) >= 0) || idle || now - openedMs > MAX_OPEN_MS) {
    if (idle) Serial.println("[portal] 5 min sem uso: a fechar");
    close();
  }
}

}  // namespace Portal
