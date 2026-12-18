/*
  Portal de configuração: o tracker cria a rede Wi-Fi "Calssist-Setup" e serve uma página em http://192.168.4.1
  (o telemóvel abre-a sozinho como "iniciar sessão na rede").

  Abre com: 'w' no Serial, botão BOOT da placa carregado 3 s, ou sozinho no arranque se não houver Wi-Fi guardado.
  Fecha sozinho: 5 min sem nenhum pedido da página, ou 15 min no máximo. Ou no botão "Terminar".
*/
#pragma once

namespace Portal {
void open();
void close();
bool isOpen();
void loop();   // chamar no loop() enquanto está aberto
}
