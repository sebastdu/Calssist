/*
  Envio dos treinos para a API (upload retomável, ver backend/app/routers/uploads.py).

  Por cada sessão /sessions/NNNNNN que ainda não tem o ficheiro "synced":
    1. POST  /api/devices/{id}/sessions/{n}                 com o meta.json -> a API diz quantos bytes já tem de cada ficheiro
    2. PUT   /api/devices/{id}/sessions/{n}/files/gps.csv   blocos de 16 KB a partir daí (header X-Offset)
       PUT   .../files/imu.csv                              idem
    3. POST  /api/devices/{id}/sessions/{n}/complete        tamanho + SHA-256 de cada ficheiro
    4. a API confirma -> cria /sessions/NNNNNN/synced (os ficheiros NÃO se apagam: ficam até haver falta de espaço)

  Se a ligação cair a meio, da próxima vez continua de onde ficou (passo 1 devolve os bytes que já chegaram).
  Se o SHA-256 não bater certo, a API apaga esses ficheiros e o tracker envia-os outra vez do início (1 nova tentativa).
*/
#pragma once
#include <Arduino.h>

namespace Uploader {

// Envia uma sessão (dir = "/sessions/000001"). true = a API confirmou e ficou marcada como enviada.
bool uploadSession(const String &dir);

// SHA-256 de um ficheiro do LittleFS em hex (64 caracteres). size devolve o tamanho.
String fileSha256(const String &path, size_t &size);

}  // namespace Uploader
