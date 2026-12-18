/*
  Cliente da API do Calssist: hora, assinatura HMAC-SHA256, emparelhamento e ping.
  O protocolo está descrito em backend/README.md ("Trackers: emparelhar e pedidos assinados").

  Texto canónico (7 linhas separadas por \n, sem \n no fim):
    CALSSIST-HMAC-SHA256
    <MÉTODO>
    <caminho, ex.: /api/devices/trk-XXXXXXXX/ping>
    <device_id>
    <timestamp: segundos Unix>
    <nonce: 32 hex aleatórios>
    <SHA-256 do corpo em hex>
*/
#pragma once
#include <Arduino.h>

namespace Api {

struct Result {
  int http = 0;          // código HTTP (0 = nem chegou a responder)
  bool ok = false;
  String error;          // código fixo da API (bad_signature, bad_timestamp, ...) ou um nosso (no_wifi, tls, ...)
  String message;        // texto para mostrar (português)
  String body;           // resposta completa (para o Serial)
  long serverTime = 0;   // header X-Server-Time
};

// vetor de teste fixo: tem de dar 16771c80...d3cc (igual ao backend e ao fake_tracker.py)
bool selfTest(bool verbose = true);

// true se o relógio do ESP já tem uma hora plausível (depois de 2024)
bool timeValid();
// acerta o relógio: NTP e, se falhar, GET /api/devices/time. `how` diz qual funcionou.
bool syncTime(const String &apiUrl, String &how);

// passo 2 do portal: testa a API (e acerta o relógio com a hora dela)
Result testApi(const String &apiUrl);
// passo 3: gera a chave, emparelha com o código de 6 dígitos e guarda id + chave na NVS
Result pair(const String &code);
// pedido assinado de teste
Result ping(bool verbose = false);

// pedido assinado genérico (envio dos treinos: ver uploader.cpp). extraName/extraValue: um header a mais
// (ex.: X-Offset no envio por blocos; não entra na assinatura, o servidor confirma-o pelo tamanho que tem)
Result signedRequest(const char *method, const String &path, const uint8_t *body, size_t len,
                     const char *contentType = "application/json", bool verbose = false,
                     const char *extraName = nullptr, const String &extraValue = String());

// ligação mantida: com on=true os pedidos seguintes usam a mesma ligação HTTP(S) (um só aperto de mão TLS).
// Usar à volta de um envio (syncAll) e desligar no fim (fecha a ligação).
void keepAlive(bool on);

// liga às redes guardadas (rede 1, depois rede 2). Devolve true se ligou.
bool connectSavedWifi(uint32_t timeoutMs);

}  // namespace Api
