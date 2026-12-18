#include "config_store.h"

TrackerConfig cfg;

static const char *NS = "calssist";

namespace ConfigStore {

void load() {
  Preferences p;
  p.begin(NS, true);   // só leitura
  cfg.wifi[0] = {p.getString("wifi1_ssid", ""), p.getString("wifi1_pass", "")};
  cfg.wifi[1] = {p.getString("wifi2_ssid", ""), p.getString("wifi2_pass", "")};
  cfg.apiUrl = p.getString("api_url", "");
  cfg.deviceId = p.getString("device_id", "");
  cfg.hasKey = p.getBytes("key", cfg.key, sizeof cfg.key) == sizeof cfg.key;
  p.end();
}

void saveWifi(int slot, const String &ssid, const String &pass) {
  if (slot < 1 || slot > 2) return;
  Preferences p;
  p.begin(NS, false);
  p.putString(slot == 1 ? "wifi1_ssid" : "wifi2_ssid", ssid);
  p.putString(slot == 1 ? "wifi1_pass" : "wifi2_pass", pass);
  p.end();
  cfg.wifi[slot - 1] = {ssid, pass};
}

void saveApiUrl(const String &url) {
  String u = url;
  u.trim();
  while (u.length() && (u.endsWith("/") || isspace((unsigned char)u[u.length() - 1]))) u.remove(u.length() - 1);
  Preferences p;
  p.begin(NS, false);
  p.putString("api_url", u);
  p.end();
  cfg.apiUrl = u;
}

void savePairing(const String &deviceId, const uint8_t key[32]) {
  Preferences p;
  p.begin(NS, false);
  p.putString("device_id", deviceId);
  p.putBytes("key", key, 32);
  p.end();
  cfg.deviceId = deviceId;
  memcpy(cfg.key, key, 32);
  cfg.hasKey = true;
}

void clearPairing() {
  Preferences p;
  p.begin(NS, false);
  p.remove("device_id");
  p.remove("key");
  p.end();
  cfg.deviceId = "";
  memset(cfg.key, 0, sizeof cfg.key);
  cfg.hasKey = false;
}

void clearAll() {
  Preferences p;
  p.begin(NS, false);
  p.clear();
  p.end();
  load();
}

void print() {
  Serial.println("--- configuração ---");
  for (int i = 0; i < 2; i++) {
    Serial.printf("  rede %d: %s%s\n", i + 1, cfg.wifi[i].ssid.length() ? cfg.wifi[i].ssid.c_str() : "(vazia)",
                  cfg.wifi[i].pass.length() ? "  (com password)" : "");
  }
  Serial.printf("  API:    %s\n", cfg.apiUrl.length() ? cfg.apiUrl.c_str() : "(vazia)");
  Serial.printf("  id:     %s\n", cfg.deviceId.length() ? cfg.deviceId.c_str() : "(não emparelhado)");
  Serial.printf("  chave:  %s\n", cfg.hasKey ? "guardada (32 bytes)" : "nenhuma");
}

}  // namespace ConfigStore
