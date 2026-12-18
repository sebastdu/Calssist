/*
  Página do portal de configuração (servida pelo próprio tracker em http://192.168.4.1).
  Três passos, cada um testado na hora: Wi-Fi -> API -> código de emparelhamento.
  Os nomes das redes vizinhas são texto de terceiros: entram sempre por textContent, nunca como HTML.
*/
#pragma once

static const char PORTAL_PAGE[] PROGMEM = R"HTML(<!doctype html>
<html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Calssist · configurar tracker</title>
<style>
:root{--bg:#06100c;--panel:#0d1b15;--ink:#eaf6f0;--mute:#9db7ab;--g:#1EE89D;--amb:#ffc83d;--hot:#ff5a4e;--line:rgba(234,246,240,.14)}
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:520px;margin:0 auto;padding:18px 16px 40px}
header{display:flex;align-items:center;gap:10px;margin-bottom:4px}header b{font-size:22px}header i{width:12px;height:12px;border-radius:50%;background:var(--g)}
.sub{color:var(--mute);font-size:14px;margin:0 0 16px}
.step{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;margin:12px 0}
.step.done{border-color:rgba(30,232,157,.5)}.step.off{opacity:.55}
.hd{display:flex;align-items:center;gap:10px;margin-bottom:10px}.n{width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-weight:800;background:rgba(234,246,240,.1)}
.done .n{background:var(--g);color:#04130c}.hd h2{font-size:18px;margin:0;flex:1}
label{display:grid;gap:4px;font-size:14px;color:var(--mute);margin:8px 0}
input,select{font:inherit;color:var(--ink);background:#06100c;border:1px solid rgba(234,246,240,.2);border-radius:8px;min-height:44px;padding:0 12px;width:100%}
input:focus,select:focus{outline:2px solid var(--g);outline-offset:1px}
.code{font:800 28px/1 ui-monospace,monospace;letter-spacing:.4em;text-align:center}
button{font:600 16px inherit;min-height:44px;padding:0 16px;border-radius:10px;border:1px solid var(--line);background:transparent;color:var(--ink);cursor:pointer}
button.go{background:var(--g);color:#04130c;border-color:var(--g)}button:disabled{opacity:.5}
.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.row button{flex:1 1 auto}
.msg{margin:10px 0 0;padding:10px 12px;border-radius:8px;font-size:14px;display:none}.msg.show{display:block}
.msg.ok{background:rgba(30,232,157,.12);color:var(--g)}.msg.err{background:rgba(255,90,78,.12);color:#ffb3ab}.msg.wait{background:rgba(255,200,61,.1);color:var(--amb)}
.saved{font-size:14px;color:var(--mute);margin:0 0 6px}.saved b{color:var(--ink)}
.seg{display:flex;border:1px solid var(--line);border-radius:10px;overflow:hidden;margin-bottom:6px}.seg button{flex:1;border:0;border-radius:0}.seg button[aria-pressed=true]{background:var(--g);color:#04130c}
.link{background:none;border:0;color:var(--mute);text-decoration:underline;min-height:36px;padding:0;font-size:14px}
#conn{position:sticky;top:0;display:none;background:var(--amb);color:#1a1300;padding:8px 12px;border-radius:0 0 10px 10px;font-size:14px;margin:-18px -16px 10px}
footer{color:var(--mute);font-size:13px;text-align:center;margin-top:18px}
</style></head><body><main>
<div id="conn">A religar ao tracker… se demorar, volta a ligar o telemóvel à rede <b>Calssist-Setup</b>.</div>
<header><i></i><b>Calssist</b></header>
<p class="sub">Configurar o tracker <b id="dev">…</b> · fecha sozinho em <span id="left">–</span></p>

<section class="step" id="s1"><div class="hd"><span class="n">1</span><h2>Wi-Fi</h2></div>
<p class="saved" id="nets"></p>
<div class="seg" role="group" aria-label="Rede"><button type="button" data-slot="1" aria-pressed="true">Rede 1 · hotspot</button><button type="button" data-slot="2" aria-pressed="false">Rede 2 · casa</button></div>
<label>Rede<select id="ssidSel"><option value="">A procurar redes…</option></select></label>
<label id="ssidOther" hidden>Nome da rede<input id="ssid" autocomplete="off" autocapitalize="none"></label>
<label>Password<input id="pass" type="password" autocomplete="off" placeholder="vazio = manter a guardada"></label>
<div class="row"><button class="go" id="wifiGo">Ligar e guardar</button><button id="scan">Procurar outra vez</button></div>
<button class="link" id="wifiSave">Guardar sem testar (ex.: hotspot que não está ligado agora)</button>
<p class="msg" id="m1"></p></section>

<section class="step" id="s2"><div class="hd"><span class="n">2</span><h2>Endereço da API</h2></div>
<label>URL<input id="url" inputmode="url" autocomplete="off" autocapitalize="none" placeholder="http://192.168.1.50:9002"></label>
<div class="row"><button class="go" id="apiGo">Testar e guardar</button></div>
<button class="link" id="apiSave">Guardar sem testar</button>
<p class="msg" id="m2"></p></section>

<section class="step" id="s3"><div class="hd"><span class="n">3</span><h2>Emparelhar</h2></div>
<div id="pairBox"><label>Código de 6 dígitos (no site: Conta → Tracker → Emparelhar)<input id="code" class="code" inputmode="numeric" maxlength="6" autocomplete="one-time-code"></label>
<div class="row"><button class="go" id="pairGo">Emparelhar</button></div></div>
<div id="pairedBox" hidden><p class="saved">Emparelhado como <b id="pid"></b></p>
<div class="row"><button id="pingGo">Testar envio assinado</button></div><button class="link" id="unpair">Esquecer e emparelhar outra vez</button></div>
<p class="msg" id="m3"></p></section>

<div class="row"><button class="go" id="finish">Terminar e fechar o portal</button></div>
<footer>Mudar a configuração nunca apaga os treinos guardados.</footer>
</main><script>
const $=s=>document.querySelector(s);let slot=1,st=null,fails=0,busy=false;
function msg(i,cls,t){const m=$('#m'+i);m.className='msg show '+cls;m.textContent=t}
async function post(u,d){const r=await fetch(u,{method:'POST',body:new URLSearchParams(d||{})});return r.json()}
async function get(u){const r=await fetch(u,{cache:'no-store'});return r.json()}
function opt(v,t){const o=document.createElement('option');o.value=v;o.textContent=t;return o}
async function scan(){const s=$('#ssidSel');s.replaceChildren(opt('','A procurar redes…'));
 try{const l=await get('/scan');s.replaceChildren(opt('','Escolhe a rede'));
  l.forEach(n=>s.append(opt(n.ssid,n.ssid+'  ('+n.rssi+' dBm'+(n.open?', aberta':'')+')'+(n.ch? ' · canal '+n.ch:''))));
  s.append(opt('__other','Outra (escrever o nome)…'));pre()}catch(e){s.replaceChildren(opt('__other','Escrever o nome da rede…'));pre()}}
function ssid(){const v=$('#ssidSel').value;return v==='__other'?$('#ssid').value.trim():v}
function pre(){if(!st)return;const cur=st.wifi[slot-1].ssid;const s=$('#ssidSel');if(cur&&[...s.options].some(o=>o.value===cur))s.value=cur;
 $('#ssidOther').hidden=s.value!=='__other'}
$('#ssidSel').onchange=()=>{$('#ssidOther').hidden=$('#ssidSel').value!=='__other'};
document.querySelectorAll('[data-slot]').forEach(b=>b.onclick=()=>{slot=+b.dataset.slot;document.querySelectorAll('[data-slot]').forEach(x=>x.setAttribute('aria-pressed',x===b));$('#pass').value='';pre()});
$('#scan').onclick=scan;
async function wifi(test){const s=ssid();if(!s){msg(1,'err','Escolhe ou escreve o nome da rede.');return}
 msg(1,'wait',test?'A ligar a '+s+'… (o telemóvel pode desligar-se uns segundos da Calssist-Setup)':'A guardar…');
 try{const r=await post('/wifi',{slot,ssid:s,pass:$('#pass').value,test:test?1:0});msg(1,r.ok?(test?'wait':'ok'):'err',r.message);$('#pass').value=''}catch(e){}}
$('#wifiGo').onclick=()=>wifi(true);$('#wifiSave').onclick=()=>wifi(false);
async function api(test){const u=$('#url').value.trim();if(!u){msg(2,'err','Escreve o endereço.');return}
 msg(2,'wait',test?'A falar com a API…':'A guardar…');busy=true;
 try{const r=await post('/api',{url:u,test:test?1:0});msg(2,r.ok?'ok':'err',r.message)}catch(e){msg(2,'err','Sem resposta do tracker. Tenta outra vez.')}busy=false}
$('#apiGo').onclick=()=>api(true);$('#apiSave').onclick=()=>api(false);
$('#code').oninput=e=>{e.target.value=e.target.value.replace(/\D/g,'').slice(0,6)};
$('#pairGo').onclick=async()=>{const c=$('#code').value;if(c.length!==6){msg(3,'err','O código tem 6 dígitos.');return}
 msg(3,'wait','A emparelhar…');busy=true;try{const r=await post('/pair',{code:c});msg(3,r.ok?'ok':'err',r.message);if(r.ok)$('#code').value=''}catch(e){msg(3,'err','Sem resposta do tracker. Tenta outra vez.')}busy=false;poll()};
$('#pingGo').onclick=async()=>{msg(3,'wait','A enviar um pedido assinado…');busy=true;try{const r=await post('/ping');msg(3,r.ok?'ok':'err',r.message)}catch(e){msg(3,'err','Sem resposta do tracker.')}busy=false};
$('#unpair').onclick=async()=>{if(!confirm('Esquecer o emparelhamento? Vais precisar de um código novo do site.'))return;await post('/unpair');msg(3,'ok','Esquecido. Gera um código novo no site.');poll()};
$('#finish').onclick=async()=>{try{await post('/finish')}catch(e){}document.body.innerHTML='<main><h2>Portal fechado</h2><p class="sub">O tracker guardou tudo. Já podes voltar à tua rede normal.</p></main>'};
function render(){const w=st.wifi;$('#dev').textContent=st.device_id||'(novo)';
 const t=Math.max(0,st.left_s);$('#left').textContent=Math.floor(t/60)+':'+String(t%60).padStart(2,'0');
 const n=$('#nets');n.replaceChildren();w.forEach((x,i)=>{const s=document.createElement('span');s.textContent=(i?' · ':'')+'Rede '+(i+1)+': ';const b=document.createElement('b');b.textContent=x.ssid||'—';n.append(s,b)});
 $('#s1').classList.toggle('done',!!st.sta.connected||!!(w[0].ssid||w[1].ssid));
 const ts=st.test;if(ts.state==='ok')msg(1,'ok',ts.message);else if(ts.state==='fail')msg(1,'err',ts.message);else if(ts.state==='connecting')msg(1,'wait',ts.message);
 if(!$('#url').value&&st.api_url)$('#url').value=st.api_url;$('#s2').classList.toggle('done',!!st.api_url);
 $('#s3').classList.toggle('done',st.paired);$('#pairBox').hidden=st.paired;$('#pairedBox').hidden=!st.paired;$('#pid').textContent=st.device_id||''}
async function poll(){if(busy)return;try{st=await get('/state');fails=0;$('#conn').style.display='none';render()}catch(e){if(++fails>1)$('#conn').style.display='block'}}
poll().then(scan);setInterval(poll,1500);
</script></body></html>)HTML";
