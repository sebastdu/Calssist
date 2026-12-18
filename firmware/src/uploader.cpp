#include "uploader.h"

#include <ArduinoJson.h>
#include <LittleFS.h>
#include <memory>
#include <new>

#include "api_client.h"
#include "config_store.h"
#include "mbedtls/md.h"

namespace Uploader {

static const size_t CHUNK = 32 * 1024;     // o máximo que a API aceita por bloco (menos pedidos)
static const int    RETRIES = 3;           // tentativas por bloco quando a rede falha
static const char  *FILES[] = {"gps.csv", "imu.csv"};

String fileSha256(const String &path, size_t &size) {
  size = 0;
  // API genérica do mbedtls (igual em todas as versões do core do ESP32, ao contrário do mbedtls_sha256_*)
  mbedtls_md_context_t ctx;
  mbedtls_md_init(&ctx);
  mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), 0);
  mbedtls_md_starts(&ctx);
  File f = LittleFS.open(path, "r");
  if (f) {
    uint8_t buf[1024];
    int n;
    while ((n = f.read(buf, sizeof buf)) > 0) { mbedtls_md_update(&ctx, buf, n); size += n; }
    f.close();
  }
  uint8_t h[32];
  mbedtls_md_finish(&ctx, h);
  mbedtls_md_free(&ctx);
  char hex[65];
  for (int i = 0; i < 32; i++) sprintf(hex + 2 * i, "%02x", h[i]);
  return String(hex);
}

static String readAll(const String &path) {
  File f = LittleFS.open(path, "r");
  if (!f) return String();
  String s = f.readString();
  f.close();
  return s;
}

// offset que a API diz ter, a partir da resposta (sucesso: {"offset": N}; 409: {"detail": {"offset": N}})
static long offsetFrom(const Api::Result &r) {
  JsonDocument doc;
  if (deserializeJson(doc, r.body)) return -1;
  if (doc["offset"].is<long>()) return doc["offset"].as<long>();
  if (doc["detail"]["offset"].is<long>()) return doc["detail"]["offset"].as<long>();
  return -1;
}

// Envia um ficheiro a partir de `offset`. Devolve false se desistiu (rede, erro da API).
static bool sendFile(const String &base, const String &dir, const char *name, size_t offset) {
  String path = dir + "/" + name;
  File f = LittleFS.open(path, "r");
  if (!f) return true;                       // não existe: nada a enviar
  size_t size = f.size();
  if (offset >= size) { f.close(); return true; }

  std::unique_ptr<uint8_t[]> buf(new (std::nothrow) uint8_t[CHUNK]);
  if (!buf) { Serial.println("[sync] sem memória para o bloco"); f.close(); return false; }

  String url = base + "/files/" + name;
  int fails = 0;
  uint32_t t0 = millis();
  while (offset < size) {
    f.seek(offset);
    size_t n = f.read(buf.get(), min(CHUNK, size - offset));
    if (!n) { Serial.printf("[sync] erro a ler %s\n", path.c_str()); f.close(); return false; }

    Api::Result r = Api::signedRequest("PUT", url, buf.get(), n, "application/octet-stream", false,
                                       "X-Offset", String((unsigned long)offset));
    if (r.ok) {
      long got = offsetFrom(r);
      offset = got >= 0 ? (size_t)got : offset + n;
      fails = 0;
      Serial.printf("[sync]     %s %u / %u B (%u%%)\n", name, (unsigned)offset, (unsigned)size,
                    (unsigned)(offset * 100 / size));
      continue;
    }
    if (r.error == "offset_mismatch") {     // a API tem outro valor (resposta perdida): continua daí
      long got = offsetFrom(r);
      if (got < 0 || (size_t)got > size) { Serial.println("[sync]     a API tem mais bytes do que o ficheiro"); f.close(); return false; }
      Serial.printf("[sync]     %s: a API já tem %ld B, continuo daí\n", name, got);
      offset = got;
      continue;
    }
    if (r.http == 0 && ++fails < RETRIES) {  // sem resposta (rede): espera e tenta outra vez
      Serial.printf("[sync]     %s: %s, nova tentativa (%d/%d)\n", name, r.message.c_str(), fails + 1, RETRIES);
      delay(1000 * fails);
      continue;
    }
    Serial.printf("[sync]     %s: falhou (%s: %s)\n", name, r.error.c_str(), r.message.c_str());
    f.close();
    return false;
  }
  f.close();
  Serial.printf("[sync]     %s enviado em %.1f s\n", name, (millis() - t0) / 1000.0f);
  return true;
}

bool uploadSession(const String &dir) {
  String num = dir.substring(dir.lastIndexOf('/') + 1);     // "000001"
  long number = num.toInt();
  if (number <= 0) { Serial.printf("[sync] pasta estranha: %s\n", dir.c_str()); return false; }
  String base = "/api/devices/" + cfg.deviceId + "/sessions/" + String(number);

  for (int round = 0; round < 2; round++) {
    // 1. criar (ou retomar) a sessão: a resposta traz os bytes que a API já tem
    String meta = readAll(dir + "/meta.json");
    if (!meta.length()) meta = "{\"session\":" + String(number) + "}";
    Api::Result r = Api::signedRequest("POST", base, (const uint8_t *)meta.c_str(), meta.length());
    if (!r.ok) { Serial.printf("[sync]   criar sessão: %s: %s\n", r.error.c_str(), r.message.c_str()); return false; }
    JsonDocument doc;
    deserializeJson(doc, r.body);
    String state = doc["state"] | "";
    if (state != "complete") {
      // 2. enviar o que falta de cada ficheiro
      for (const char *name : FILES) {
        size_t have = doc["offsets"][name] | 0;
        if (!sendFile(base, dir, name, have)) return false;
      }
    }

    // 3. fechar: tamanho + SHA-256 (também quando a API já a tinha fechada: confirma que é a mesma)
    JsonDocument done;
    for (const char *name : FILES) {
      String path = dir + "/" + name;
      if (!LittleFS.exists(path)) continue;
      size_t size;
      String sha = fileSha256(path, size);
      done["files"][name]["size"] = size;
      done["files"][name]["sha256"] = sha;
    }
    String body;
    serializeJson(done, body);
    r = Api::signedRequest("POST", base + "/complete", (const uint8_t *)body.c_str(), body.length());
    if (r.ok) {
      File m = LittleFS.open(dir + "/synced", "w");
      if (m) { m.print(body); m.close(); }
      return true;
    }
    if (r.error == "mismatch" && round == 0) {     // a API apagou os ficheiros estragados: envia outra vez
      Serial.println("[sync]   o SHA-256 não bateu certo: a enviar outra vez do início");
      continue;
    }
    Serial.printf("[sync]   fechar: %s: %s\n", r.error.c_str(), r.message.c_str());
    return false;
  }
  return false;
}

}  // namespace Uploader
