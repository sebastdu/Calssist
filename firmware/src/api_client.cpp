#include "api_client.h"

#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <esp_system.h>   // esp_fill_random
#include <memory>
#include <vector>
#include <sys/time.h>

#include "ca_roots.h"
#include "config_store.h"
#include "mbedtls/md.h"
#include "version.h"

namespace Api {

static const char *SCHEME = "CALSSIST-HMAC-SHA256";
static const time_t MIN_VALID_TIME = 1704067200;  // 2024-01-01: antes disto o relógio não está acertado

// ---------------------------------------------------------------- criptografia
static void toHex(const uint8_t *d, size_t n, char *out) {
  static const char *H = "0123456789abcdef";
  for (size_t i = 0; i < n; i++) { out[2 * i] = H[d[i] >> 4]; out[2 * i + 1] = H[d[i] & 15]; }
  out[2 * n] = 0;
}

static String sha256Hex(const uint8_t *data, size_t len) {
  uint8_t h[32];
  static const uint8_t empty[1] = {0};
  mbedtls_md(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), len ? data : empty, len, h);
  char hex[65];
  toHex(h, 32, hex);
  return String(hex);
}

// HMAC-SHA256 (RFC 2104) feito com o SHA-256: H((K ^ opad) || H((K ^ ipad) || msg)).
// Feito à mão porque o mbedtls_md_hmac não existe em todas as versões do core do ESP32.
// O vetor de teste (selfTest) confirma no arranque que dá o mesmo que o servidor.
static String hmacHex(const uint8_t *key, size_t keyLen, const String &msg) {
  const mbedtls_md_info_t *sha = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  uint8_t k[64] = {0};
  if (keyLen > 64) mbedtls_md(sha, key, keyLen, k);   // chaves maiores que o bloco: usa o hash (as nossas têm 32)
  else memcpy(k, key, keyLen);

  std::vector<uint8_t> inner(64 + msg.length());
  for (int i = 0; i < 64; i++) inner[i] = k[i] ^ 0x36;
  memcpy(inner.data() + 64, msg.c_str(), msg.length());
  uint8_t innerHash[32];
  mbedtls_md(sha, inner.data(), inner.size(), innerHash);

  uint8_t outer[64 + 32];
  for (int i = 0; i < 64; i++) outer[i] = k[i] ^ 0x5c;
  memcpy(outer + 64, innerHash, 32);
  uint8_t h[32];
  mbedtls_md(sha, outer, sizeof outer, h);

  memset(k, 0, sizeof k);
  char hex[65];
  toHex(h, 32, hex);
  return String(hex);
}

static String canonical(const char *method, const String &path, const String &deviceId,
                        const String &ts, const String &nonce, const String &bodyHash) {
  return String(SCHEME) + "\n" + method + "\n" + path + "\n" + deviceId + "\n" + ts + "\n" + nonce + "\n" + bodyHash;
}

bool selfTest(bool verbose) {
  uint8_t key[32];
  for (int i = 0; i < 32; i++) key[i] = i;
  const char *body = "{\"hello\":\"calssist\"}";
  String c = canonical("POST", "/api/devices/trk-TEST2345/ping", "trk-TEST2345", "1797206400", "0123456789abcdef",
                       sha256Hex((const uint8_t *)body, strlen(body)));
  String sig = hmacHex(key, 32, c);
  bool ok = sig == "16771c80a9e7f650746351e0099e15d65905e04377035cbe6550976d8b29d3cc";
  if (verbose) {
    Serial.printf("[auth] vetor de teste: %s\n", ok ? "OK" : "FALHOU");
    if (!ok) Serial.printf("[auth]   esperado 16771c80...d3cc, deu %s\n", sig.c_str());
  }
  return ok;
}

// ---------------------------------------------------------------- relógio
bool timeValid() { return time(nullptr) > MIN_VALID_TIME; }

static void setClock(long unix) {
  struct timeval tv = {(time_t)unix, 0};
  settimeofday(&tv, nullptr);
}

static bool ntp(uint32_t timeoutMs) {
  configTime(0, 0, "pool.ntp.org", "time.google.com", "time.cloudflare.com");
  uint32_t t0 = millis();
  while (!timeValid() && millis() - t0 < timeoutMs) delay(100);
  return timeValid();
}

// ---------------------------------------------------------------- HTTP
// endereço da API sem espaços nem barras no fim (evita pedidos com "//api/...", que o uvicorn recusa com 400)
static String cleanBase(String u) {
  u.trim();
  while (u.length() && (u.endsWith("/") || isspace((unsigned char)u[u.length() - 1]))) u.remove(u.length() - 1);
  return u;
}
// prefixo do caminho do api_url (normalmente vazio): https://host/x -> "/x"
static String urlPathPrefix(const String &apiUrl) {
  int s = apiUrl.indexOf("://");
  int p = apiUrl.indexOf('/', s < 0 ? 0 : s + 3);
  return p < 0 ? String("") : apiUrl.substring(p);
}

struct Header { const char *name; String value; };

// Preenche ok/error/message a partir do código HTTP e do corpo (erros da API: {"detail": {"error", "message"}}).
static void finishResult(Result &r) {
  int code = r.http;
  r.ok = code >= 200 && code < 300;
  if (!r.ok) {
    JsonDocument doc;
    if (!deserializeJson(doc, r.body)) {
      JsonVariant d = doc["detail"];
      if (d.is<JsonObject>()) {
        r.error = d["error"] | "";
        r.message = d["message"] | "";
        if (!r.serverTime) r.serverTime = d["server_time"] | 0L;
      } else if (d.is<const char *>()) {
        r.message = d.as<const char *>();
      }
    }
    if (!r.error.length()) r.error = "http_" + String(code);
    if (!r.message.length()) {
      // resposta que não é da nossa API (ou erro do próprio uvicorn): mostra o início do texto
      String snippet = r.body.substring(0, 120);
      snippet.replace("\n", " ");
      r.message = "HTTP " + String(code) + (snippet.length() ? ": " + snippet : String(""));
    }
  }
}

// ---------------------------------------------------------------- ligação mantida (keep-alive)
// Para o envio dos treinos: em vez de abrir uma ligação HTTPS por pedido (no ESP32-C3 o aperto de mão TLS
// custa vários segundos), abre uma vez e manda todos os pedidos por ela. HTTP/1.1 escrito à mão porque o
// HTTPClient fecha a ligação quando é destruído.
static bool keepOn = false;
static std::unique_ptr<WiFiClient> keepClient;
static WiFiClientSecure *keepSecure = nullptr;
static String keepHost;
static uint16_t keepPort = 0;
static bool keepHttps = false;

static void keepClose() {
  if (keepClient) keepClient->stop();
  keepClient.reset();
  keepSecure = nullptr;
}

void keepAlive(bool on) {
  keepOn = on;
  if (!on) keepClose();
}

static bool parseUrl(const String &url, bool &https, String &host, uint16_t &port, String &path) {
  https = url.startsWith("https://");
  if (!https && !url.startsWith("http://")) return false;
  int hs = https ? 8 : 7;
  int slash = url.indexOf('/', hs);
  String hostport = slash < 0 ? url.substring(hs) : url.substring(hs, slash);
  path = slash < 0 ? String("/") : url.substring(slash);
  int colon = hostport.indexOf(':');
  host = colon < 0 ? hostport : hostport.substring(0, colon);
  port = colon < 0 ? (https ? 443 : 80) : (uint16_t)hostport.substring(colon + 1).toInt();
  return host.length() && port;
}

// lê uma linha (até \n) com prazo; false se o prazo acabou ou a ligação fechou
static bool readLine(WiFiClient &c, String &line, uint32_t deadline) {
  line = "";
  while (millis() < deadline) {
    while (c.available()) {
      char ch = c.read();
      if (ch == '\n') { line.trim(); return true; }
      if (line.length() < 1024) line += ch;
    }
    if (!c.connected() && !c.available()) return false;
    delay(1);
  }
  return false;
}

static bool readBytes(WiFiClient &c, String &out, size_t n, uint32_t deadline) {
  while (n && millis() < deadline) {
    while (n && c.available()) { out += (char)c.read(); n--; }
    if (n && !c.connected() && !c.available()) return false;
    if (n) delay(1);
  }
  return n == 0;
}

// um pedido pela ligação mantida. stale = a ligação reutilizada já estava morta (pode repetir-se)
static Result keepRequest(const char *method, const String &url, const uint8_t *body, size_t len, const char *ctype,
                          const Header *headers, size_t nHeaders, bool &stale) {
  Result r;
  stale = false;
  bool https; String host, path; uint16_t port;
  if (!parseUrl(url, https, host, port, path)) { r.error = "bad_url"; r.message = "Endereço inválido."; return r; }

  if (keepClient && (host != keepHost || port != keepPort || https != keepHttps || !keepClient->connected())) keepClose();
  bool reused = (bool)keepClient;
  if (!keepClient) {
    if (https) {
      keepSecure = new WiFiClientSecure;
      keepSecure->setCACert(LETS_ENCRYPT_ROOTS);
      keepClient.reset(keepSecure);
    } else {
      keepClient.reset(new WiFiClient);
    }
    uint32_t t0 = millis();
    // connect() com prazo chamado no tipo concreto: pelo ponteiro da base fazia TCP simples, sem TLS
    bool ok = keepSecure ? keepSecure->connect(host.c_str(), port, 8000) : keepClient->connect(host.c_str(), port, 8000);
    if (!ok) {
      r.error = "connect";
      r.message = "Não ligou a " + host + ".";
      if (keepSecure) {
        char buf[120] = {0};
        if (keepSecure->lastError(buf, sizeof buf)) {
          r.error = "tls";
          r.message = String("Erro no HTTPS: ") + buf + ". Certificado válido (Let's Encrypt)? Relógio acertado?";
        }
      }
      keepClose();
      return r;
    }
    keepHost = host; keepPort = port; keepHttps = https;
    Serial.printf("[api] ligação %s aberta em %.1f s (fica aberta para os pedidos seguintes)\n",
                  https ? "HTTPS" : "HTTP", (millis() - t0) / 1000.0f);
  }
  WiFiClient &c = *keepClient;

  String head = String(method) + " " + path + " HTTP/1.1\r\nHost: " + host;
  if (port != (https ? 443 : 80)) head += ":" + String(port);
  head += "\r\nUser-Agent: Calssist/" FW_VERSION "\r\nConnection: keep-alive\r\nContent-Length: " + String((unsigned)len) + "\r\n";
  if (ctype && len) head += String("Content-Type: ") + ctype + "\r\n";
  for (size_t i = 0; i < nHeaders; i++) head += String(headers[i].name) + ": " + headers[i].value + "\r\n";
  head += "\r\n";

  bool sent = c.write((const uint8_t *)head.c_str(), head.length()) == head.length();
  size_t off = 0;
  while (sent && off < len) {
    size_t w = c.write(body + off, len - off);
    if (!w) sent = false;
    off += w;
  }
  uint32_t deadline = millis() + 15000;
  String line;
  if (!sent || !readLine(c, line, deadline) || !line.startsWith("HTTP/1.")) {
    stale = reused;                      // ligação antiga que o servidor já tinha fechado: pode repetir
    keepClose();
    r.error = "connect";
    r.message = "A ligação caiu a meio do pedido.";
    return r;
  }
  r.http = line.substring(9, 12).toInt();

  long contentLength = -1;
  bool chunked = false, closeAfter = false;
  while (readLine(c, line, deadline) && line.length()) {
    int colon = line.indexOf(':');
    if (colon < 0) continue;
    String k = line.substring(0, colon); k.toLowerCase();
    String v = line.substring(colon + 1); v.trim();
    if (k == "content-length") contentLength = v.toInt();
    else if (k == "transfer-encoding" && v.indexOf("chunked") >= 0) chunked = true;
    else if (k == "connection" && v.equalsIgnoreCase("close")) closeAfter = true;
    else if (k == "x-server-time") r.serverTime = v.toInt();
  }

  bool okBody = true;
  if (strcmp(method, "HEAD") == 0 || r.http == 204 || r.http == 304) {
    // sem corpo
  } else if (chunked) {
    while (true) {
      if (!readLine(c, line, deadline)) { okBody = false; break; }
      long n = strtol(line.c_str(), nullptr, 16);
      if (n <= 0) { readLine(c, line, deadline); break; }
      if (!readBytes(c, r.body, n, deadline) || !readLine(c, line, deadline)) { okBody = false; break; }
    }
  } else if (contentLength >= 0) {
    okBody = readBytes(c, r.body, contentLength, deadline);
  } else {
    while (millis() < deadline && (c.connected() || c.available())) {
      while (c.available()) r.body += (char)c.read();
      delay(1);
    }
    closeAfter = true;
  }
  if (!okBody || closeAfter) keepClose();
  finishResult(r);
  return r;
}

static Result doRequest(const char *method, const String &url, const uint8_t *body, size_t len, const char *ctype,
                        const Header *headers, size_t nHeaders, bool insecureTls = false) {
  Result r;
  if (WiFi.status() != WL_CONNECTED) { r.error = "no_wifi"; r.message = "Sem Wi-Fi."; return r; }
  if (!url.startsWith("http://") && !url.startsWith("https://")) {
    r.error = "bad_url"; r.message = "O endereço tem de começar por http:// ou https://"; return r;
  }
  if (keepOn && !insecureTls) {
    bool stale;
    r = keepRequest(method, url, body, len, ctype, headers, nHeaders, stale);
    if (stale) r = keepRequest(method, url, body, len, ctype, headers, nHeaders, stale);   // 1 nova tentativa
    return r;
  }
  bool https = url.startsWith("https://");
  std::unique_ptr<WiFiClient> client;
  WiFiClientSecure *sec = nullptr;
  if (https) {
    sec = new WiFiClientSecure;
    if (insecureTls) sec->setInsecure();
    else sec->setCACert(LETS_ENCRYPT_ROOTS);
    client.reset(sec);
  } else {
    client.reset(new WiFiClient);
  }

  HTTPClient http;
  http.setConnectTimeout(8000);
  http.setTimeout(10000);
  if (!http.begin(*client, url)) { r.error = "bad_url"; r.message = "Endereço inválido."; return r; }
  const char *collect[] = {"X-Server-Time"};
  http.collectHeaders(collect, 1);
  for (size_t i = 0; i < nHeaders; i++) http.addHeader(headers[i].name, headers[i].value);
  if (ctype && (len || strcmp(method, "GET") != 0)) http.addHeader("Content-Type", ctype);

  int code = http.sendRequest(method, (uint8_t *)body, len);
  if (code < 0) {
    r.error = "connect";
    r.message = String("Não respondeu (") + HTTPClient::errorToString(code) + ").";
    if (sec) {
      char buf[120] = {0};
      int e = sec->lastError(buf, sizeof buf);
      if (e) {
        r.error = "tls";
        r.message = String("Erro no HTTPS: ") + buf + ". Certificado válido (Let's Encrypt)? Relógio acertado?";
      }
    }
    http.end();
    return r;
  }
  r.http = code;
  r.body = http.getString();
  r.serverTime = http.header("X-Server-Time").toInt();
  http.end();

  finishResult(r);
  return r;
}

static void printResult(const char *what, const Result &r) {
  if (r.ok) Serial.printf("[api] %s -> HTTP %d\n", what, r.http);
  else Serial.printf("[api] %s -> %s%s: %s\n", what, r.http ? ("HTTP " + String(r.http) + " ").c_str() : "",
                     r.error.c_str(), r.message.c_str());
}

// ---------------------------------------------------------------- Wi-Fi
bool connectSavedWifi(uint32_t timeoutMs) {
  if (WiFi.status() == WL_CONNECTED) return true;
  if (!cfg.hasWifi()) { Serial.println("[wifi] não há redes guardadas (abre o portal: 'w')"); return false; }
  // com o portal aberto fica AP+STA; senão só STA
  WiFi.mode((WiFi.getMode() & WIFI_AP) ? WIFI_AP_STA : WIFI_STA);
  uint32_t deadline = millis() + timeoutMs;
  while (millis() < deadline) {
    for (auto &net : cfg.wifi) {
      if (!net.ssid.length()) continue;
      Serial.printf("[wifi] a tentar %s...\n", net.ssid.c_str());
      WiFi.begin(net.ssid.c_str(), net.pass.c_str());
      uint32_t t0 = millis();
      while (WiFi.status() != WL_CONNECTED && millis() - t0 < 10000) delay(100);
      if (WiFi.status() == WL_CONNECTED) {
        Serial.printf("[wifi] ligado a %s (%s, %d dBm)\n", net.ssid.c_str(), WiFi.localIP().toString().c_str(), WiFi.RSSI());
        return true;
      }
      WiFi.disconnect();
      if (millis() >= deadline) break;
    }
  }
  return false;
}

// ---------------------------------------------------------------- hora
static Result getServerTime(const String &apiUrl, bool insecureTls) {
  Result r = doRequest("GET", cleanBase(apiUrl) + "/api/devices/time", nullptr, 0, nullptr, nullptr, 0, insecureTls);
  if (r.ok) {
    JsonDocument doc;
    if (deserializeJson(doc, r.body) || !doc["unix"].is<long>()) {
      r.ok = false; r.error = "not_calssist";
      r.message = "Respondeu, mas não parece a API do Calssist (o endereço está certo? sem /api no fim).";
    } else {
      r.serverTime = doc["unix"].as<long>();
    }
  } else if (r.http == 404) {
    r.message = "HTTP 404: não encontrou /api/devices/time. O endereço está certo (sem /api no fim)?";
  }
  return r;
}

bool syncTime(const String &apiUrl, String &how) {
  if (ntp(5000)) { how = "NTP"; return true; }
  if (!apiUrl.length()) { how = "falhou (sem NTP e sem API)"; return false; }
  // sem NTP: pede a hora à API. Em HTTPS, este pedido não verifica o certificado (com o relógio em 1970
  // o certificado parece "do futuro"). Só serve para acertar o relógio; os pedidos seguintes verificam.
  Result r = getServerTime(apiUrl, true);
  if (r.ok && r.serverTime > MIN_VALID_TIME) { setClock(r.serverTime); how = "API"; return true; }
  how = "falhou (" + r.message + ")";
  return false;
}

Result testApi(const String &apiUrl) {
  Result r;
  String how = "já estava certo";
  if (!timeValid() && !syncTime(apiUrl, how)) {
    r.error = "no_time"; r.message = "Não consegui acertar o relógio: " + how; return r;
  }
  r = getServerTime(apiUrl, false);
  if (r.ok) {
    long skew = (long)time(nullptr) - r.serverTime;
    if (labs(skew) > 60) { setClock(r.serverTime); how += ", corrigido pela API"; skew = 0; }
    r.message = "API do Calssist a responder. Relógio: " + how + " (diferença " + String(skew) + " s).";
  }
  printResult("teste da API", r);
  return r;
}

// ---------------------------------------------------------------- emparelhar e pedidos assinados
Result pair(const String &code) {
  Result r;
  if (!cfg.apiUrl.length()) { r.error = "no_api"; r.message = "Falta o endereço da API (passo 2)."; return r; }
  if (code.length() != 6) { r.error = "bad_code"; r.message = "O código tem 6 dígitos."; return r; }
  for (char ch : code) if (!isDigit(ch)) { r.error = "bad_code"; r.message = "O código só tem números."; return r; }

  // 32 bytes do gerador aleatório do ESP32 (aleatório a sério com o rádio Wi-Fi ligado)
  uint8_t key[32];
  esp_fill_random(key, sizeof key);
  char keyHex[65];
  toHex(key, 32, keyHex);

  JsonDocument doc;
  doc["code"] = code;
  doc["key"] = keyHex;
  doc["hw"] = HW_NAME;
  doc["fw"] = FW_VERSION;
  String body;
  serializeJson(doc, body);
  r = doRequest("POST", cleanBase(cfg.apiUrl) + "/api/devices/pair", (const uint8_t *)body.c_str(), body.length(),
                "application/json", nullptr, 0);
  memset(keyHex, 0, sizeof keyHex);
  if (!r.ok) { printResult("emparelhar", r); memset(key, 0, sizeof key); return r; }

  JsonDocument resp;
  if (deserializeJson(resp, r.body) || !resp["device_id"].is<const char *>()) {
    r.ok = false; r.error = "bad_response"; r.message = "Resposta inesperada da API."; return r;
  }
  String id = resp["device_id"].as<const char *>();
  ConfigStore::savePairing(id, key);
  memset(key, 0, sizeof key);
  if (r.serverTime > MIN_VALID_TIME && !timeValid()) setClock(r.serverTime);
  Serial.printf("[api] emparelhado como %s (%s)\n", id.c_str(), resp["name"] | "");
  r.message = "Emparelhado como " + id + ".";
  return r;
}

Result signedRequest(const char *method, const String &path, const uint8_t *body, size_t len, const char *ctype, bool verbose,
                     const char *extraName, const String &extraValue) {
  Result r;
  if (!cfg.paired()) { r.error = "not_paired"; r.message = "O tracker ainda não está emparelhado."; return r; }
  if (!timeValid()) {
    String how;
    if (!syncTime(cfg.apiUrl, how)) { r.error = "no_time"; r.message = "Relógio por acertar: " + how; return r; }
  }

  for (int attempt = 0; attempt < 2; attempt++) {
    String ts = String((long)time(nullptr));
    uint8_t rnd[16];
    esp_fill_random(rnd, sizeof rnd);
    char nonce[33];
    toHex(rnd, 16, nonce);
    String base = cleanBase(cfg.apiUrl);
    String fullPath = urlPathPrefix(base) + path;
    String c = canonical(method, fullPath, cfg.deviceId, ts, nonce, sha256Hex(body, len));
    String sig = hmacHex(cfg.key, 32, c);
    if (verbose) {
      Serial.println("--- texto canónico ---");
      Serial.println(c);
      Serial.println("--- assinatura ---");
      Serial.println(sig);
    }
    Header h[] = {{"X-Device-Id", cfg.deviceId}, {"X-Timestamp", ts}, {"X-Nonce", String(nonce)}, {"X-Signature", sig},
                  {extraName ? extraName : "", extraValue}};
    r = doRequest(method, base + path, body, len, ctype, h, extraName ? 5 : 4);
    // relógio desfasado: acerta pela hora da API e tenta outra vez (uma vez só)
    if (!r.ok && r.error == "bad_timestamp" && r.serverTime > MIN_VALID_TIME && attempt == 0) {
      Serial.printf("[api] relógio desfasado %ld s: acertado pela API, a repetir\n", (long)time(nullptr) - r.serverTime);
      setClock(r.serverTime);
      continue;
    }
    break;
  }
  if (!r.ok && r.error == "bad_signature") {
    Serial.println("[api] assinatura recusada. Se o 'debug' abaixo tiver o texto canónico, compara-o com o do ping -v:");
    Serial.println(r.body);
  }
  // em produção a API junta tracker desconhecido/revogado e assinatura errada em "unauthorized" (não dá pistas)
  if (!r.ok && (r.error == "unknown_device" || r.error == "unauthorized")) {
    Serial.println("[api] a API recusou este tracker (revogado ou chave diferente?). Emparelha outra vez.");
    r.message += " Se continuar, emparelha outra vez.";
  }
  return r;
}

Result ping(bool verbose) {
  JsonDocument doc;
  doc["fw"] = FW_VERSION;
  doc["rssi"] = WiFi.RSSI();
  doc["uptime_s"] = millis() / 1000;
  String body;
  serializeJson(doc, body);
  Result r = signedRequest("POST", "/api/devices/" + cfg.deviceId + "/ping", (const uint8_t *)body.c_str(), body.length(),
                           "application/json", verbose);
  if (r.ok) {
    JsonDocument resp;
    deserializeJson(resp, r.body);
    String sent = sha256Hex((const uint8_t *)body.c_str(), body.length());
    bool same = sent == String(resp["body_sha256"] | "");
    r.message = String("Pedido assinado aceite (") + (resp["name"] | "") + ")." + (same ? "" : " Atenção: o corpo chegou diferente!");
  }
  printResult("ping assinado", r);
  if (verbose && r.body.length()) Serial.println(r.body);
  return r;
}

}  // namespace Api
