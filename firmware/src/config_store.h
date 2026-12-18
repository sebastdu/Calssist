/*
  Configuração do tracker guardada na NVS (zona da flash separada do LittleFS).
  Mudar a configuração NUNCA apaga os treinos (esses estão no LittleFS).

  O que fica guardado:
    wifi1_ssid / wifi1_pass   rede 1 (ex.: hotspot do telemóvel)
    wifi2_ssid / wifi2_pass   rede 2 (ex.: casa)
    api_url                   ex.: http://192.168.1.50:9002  ou  https://calssist.duckdns.org
    device_id                 dado pela API no emparelhamento (ex.: trk-7QXM3PAZ)
    key                       32 bytes, gerados aqui no emparelhamento (nunca saem do tracker, exceto nesse pedido)
*/
#pragma once
#include <Arduino.h>
#include <Preferences.h>

struct WifiNet {
  String ssid;
  String pass;
};

struct TrackerConfig {
  WifiNet wifi[2];
  String apiUrl;
  String deviceId;
  uint8_t key[32];
  bool hasKey = false;

  bool hasWifi() const { return wifi[0].ssid.length() || wifi[1].ssid.length(); }
  bool paired() const { return deviceId.length() && hasKey; }
};

extern TrackerConfig cfg;

namespace ConfigStore {
  void load();
  void saveWifi(int slot, const String &ssid, const String &pass);
  void saveApiUrl(const String &url);
  void savePairing(const String &deviceId, const uint8_t key[32]);
  void clearPairing();
  void clearAll();
  void print();   // mostra a configuração no Serial (passwords e chave escondidas)
}
