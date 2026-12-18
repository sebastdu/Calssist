// Calssist - GPS L76K simulado para o Wokwi
// Envia frases NMEA ($GNRMC + $GNGGA) a 5 Hz, como o módulo real configurado.
// Simula um jogador a mexer-se num campo de 105 x 68 m:
//   - primeiros 8 s sem fix (para testar o estado "à espera de GPS")
//   - depois anda, trota, corre e faz sprints para alvos aleatórios no campo.

#include "wokwi-api.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

#define HZ          5
#define BAUD        115200
#define NO_FIX_SECS 8

// Centro do campo (fictício) e orientação, iguais aos da demo do mapa de calor
#define FIELD_LAT   39.6045
#define FIELD_LON   -8.4128
#define FIELD_ROT   28.0        // graus a partir de Este
#define PI_D        3.14159265358979323846

typedef struct {
  uart_dev_t uart;
  timer_t    timer;
  bool       busy;
  uint32_t   tick;
  uint32_t   seed;
  double x, y;          // posição real no campo (m)
  double tx, ty;        // alvo
  double target_v;      // velocidade pretendida (m/s)
  double v;             // velocidade atual (m/s)
  double course;        // rumo (graus, 0 = Norte)
  double nx, ny;        // ruído do GPS (m)
  double hold;          // segundos parado antes do próximo movimento
  char   buf[300];
} chip_state_t;

static double rnd(chip_state_t *c) {             // 0..1 (LCG, determinístico)
  c->seed = c->seed * 1664525u + 1013904223u;
  return (double)(c->seed >> 8) / 16777216.0;
}

static void pick_target(chip_state_t *c) {
  c->tx = 3 + rnd(c) * 99;
  c->ty = 3 + rnd(c) * 62;
  double r = rnd(c);
  if      (r < 0.20) c->target_v = 1.0 + rnd(c) * 0.7;   // andar   3.6-6 km/h
  else if (r < 0.65) c->target_v = 2.3 + rnd(c) * 1.2;   // trote   8-12.5 km/h
  else if (r < 0.90) c->target_v = 4.0 + rnd(c) * 1.3;   // corrida 14-19 km/h
  else               c->target_v = 6.0 + rnd(c) * 2.0;   // sprint  21-29 km/h
  c->hold = (rnd(c) < 0.4) ? rnd(c) * 5.0 : 0.0;
}

static uint8_t nmea_checksum(const char *s) {     // XOR entre '$' e '*'
  uint8_t cs = 0;
  for (const char *p = s + 1; *p && *p != '*'; p++) cs ^= (uint8_t)*p;
  return cs;
}

static void fmt_coord(char *out, size_t n, double v, bool is_lat) {
  double a = fabs(v);
  int deg = (int)a;
  double min = (a - deg) * 60.0;
  if (is_lat) snprintf(out, n, "%02d%07.4f,%c", deg, min, v >= 0 ? 'N' : 'S');
  else        snprintf(out, n, "%03d%07.4f,%c", deg, min, v >= 0 ? 'E' : 'W');
}

static void on_write_done(void *user_data) {
  chip_state_t *c = (chip_state_t *)user_data;
  c->busy = false;
}

static void on_rx(void *user_data, uint8_t byte) {
  // Comandos $PCAS do firmware (baud / taxa) são ignorados na simulação.
  (void)user_data; (void)byte;
}

static void step_motion(chip_state_t *c, double dt) {
  if (c->hold > 0) { c->hold -= dt; c->v *= 0.6; return; }
  double dx = c->tx - c->x, dy = c->ty - c->y, d = sqrt(dx * dx + dy * dy);
  if (d < 1.0) { pick_target(c); return; }
  // aceleração/travagem realista (~3 m/s²)
  double dv = c->target_v - c->v, maxdv = 3.0 * dt;
  c->v += dv > maxdv ? maxdv : (dv < -maxdv ? -maxdv : dv);
  double s = c->v * dt;
  if (s > d) s = d;
  c->x += dx / d * s;
  c->y += dy / d * s;
  // rumo em coordenadas geográficas
  double t = FIELD_ROT * PI_D / 180.0;
  double e = (dx / d) * cos(t) - (-dy / d) * sin(t);
  double nn = (dx / d) * sin(t) + (-dy / d) * cos(t);
  c->course = fmod(atan2(e, nn) * 180.0 / PI_D + 360.0, 360.0);
}

static void to_latlon(double x, double y, double *lat, double *lon) {
  double t = FIELD_ROT * PI_D / 180.0, dx = x - 52.5, dy = 34.0 - y;
  double e = dx * cos(t) - dy * sin(t), n = dx * sin(t) + dy * cos(t);
  *lat = FIELD_LAT + n / 111320.0;
  *lon = FIELD_LON + e / (111320.0 * cos(FIELD_LAT * PI_D / 180.0));
}

static void on_timer(void *user_data) {
  chip_state_t *c = (chip_state_t *)user_data;
  const double dt = 1.0 / HZ;
  c->tick++;
  double secs = c->tick * dt;
  bool fix = secs > NO_FIX_SECS;
  if (fix) step_motion(c, dt);

  // ruído do GPS: passeio aleatório limitado a ~1,5 m
  c->nx = c->nx * 0.95 + (rnd(c) - 0.5) * 0.5;
  c->ny = c->ny * 0.95 + (rnd(c) - 0.5) * 0.5;

  if (c->busy) return;                       // UART ainda a enviar o anterior

  // hora UTC simulada: começa às 18:30:00 de 11/11/2026
  uint32_t total_cs = (uint32_t)(secs * 100.0 + 0.5) + 18u * 360000u + 30u * 6000u;
  uint32_t hh = (total_cs / 360000u) % 24u, mm = (total_cs / 6000u) % 60u;
  uint32_t ss = (total_cs / 100u) % 60u, cs = total_cs % 100u;
  char tbuf[16];
  snprintf(tbuf, sizeof tbuf, "%02u%02u%02u.%02u", (unsigned)hh, (unsigned)mm, (unsigned)ss, (unsigned)cs);

  double lat, lon;
  to_latlon(c->x + c->nx, c->y + c->ny, &lat, &lon);
  char la[24], lo[24];
  fmt_coord(la, sizeof la, lat, true);
  fmt_coord(lo, sizeof lo, lon, false);
  double knots = c->v * 1.943844;

  char rmc[128], gga[128];
  if (fix) {
    snprintf(rmc, sizeof rmc, "$GNRMC,%s,A,%s,%s,%.2f,%.1f,111126,,,A*", tbuf, la, lo, knots, c->course);
    snprintf(gga, sizeof gga, "$GNGGA,%s,%s,%s,1,10,0.9,120.0,M,50.0,M,,*", tbuf, la, lo);
  } else {
    snprintf(rmc, sizeof rmc, "$GNRMC,%s,V,,,,,,,111126,,,N*", tbuf);
    snprintf(gga, sizeof gga, "$GNGGA,%s,,,,,0,00,99.9,,,,,,*", tbuf);
  }
  snprintf(c->buf, sizeof c->buf, "%s%02X\r\n%s%02X\r\n",
           rmc, nmea_checksum(rmc), gga, nmea_checksum(gga));

  c->busy = uart_write(c->uart, (uint8_t *)c->buf, (uint32_t)strlen(c->buf));
}

void chip_init(void) {
  chip_state_t *c = calloc(1, sizeof(chip_state_t));
  c->seed = 23027;
  c->x = 52.5; c->y = 66.0;          // começa junto à linha lateral
  pick_target(c);

  const uart_config_t uart_cfg = {
    .tx = pin_init("TX", INPUT_PULLUP),
    .rx = pin_init("RX", INPUT),
    .baud_rate = BAUD,
    .rx_data = on_rx,
    .write_done = on_write_done,
    .user_data = c,
  };
  c->uart = uart_init(&uart_cfg);

  timer_config_t tcfg = { .callback = on_timer, .user_data = c };
  c->timer = timer_init(&tcfg);
  timer_start(c->timer, 1000000 / HZ, true);

  printf("GPS L76K simulado: %d Hz, %d baud, fix ao fim de %d s\n", HZ, BAUD, NO_FIX_SECS);
}
