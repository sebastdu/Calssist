"""Campos calibrados: os 4 cantos medidos no Google Maps (botão direito em cada canto → coordenadas).

Um treino usa o campo se o centro do percurso estiver dentro dele (com uma margem). Os pontos passam
para o referencial desse campo e são normalizados para 105 × 68, que é o referencial do site (desenho,
zonas do cartão, momentos). Assim a posição relativa às linhas fica certa; as distâncias e velocidades
continuam a vir do GPS em bruto, por isso não mudam.

Para já os campos estão aqui no código; mais tarde passam para a tabela `fields` com edição no site.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

LatLon = tuple[float, float]


@dataclass(frozen=True)
class FieldDef:
    id: str
    name: str
    # cantos por ordem à volta do campo: a e b são os cantos de uma linha de fundo, c e d os da outra
    # (a-d e b-c são as linhas laterais)
    a: LatLon   # superior esquerdo
    b: LatLon   # superior direito
    c: LatLon   # inferior direito
    d: LatLon   # inferior esquerdo


FIELDS: list[FieldDef] = [
    FieldDef(
        id="ipt-rugby", name="Campo de Rugby do IPT",
        a=(39.599826, -8.388127), b=(39.599660, -8.387424),
        c=(39.598892, -8.387736), d=(39.599053, -8.388435),
    ),
]

MARGIN_M = 30.0   # um treino conta como "neste campo" se o centro do percurso estiver até 30 m fora das linhas


@dataclass(frozen=True)
class FieldFrame:
    """Referencial de um campo: origem no meio da linha de fundo a-b, eixo u ao longo do campo, v à largura."""
    field: FieldDef
    lat0: float
    lon0: float
    ox: float
    oy: float
    ux: float
    uy: float
    vx: float
    vy: float
    length_m: float
    width_m: float

    def to_field(self, x: float, y: float) -> tuple[float, float]:
        """Metros locais (este, norte) → (ao longo, à largura) em metros, a partir do canto a."""
        dx, dy = x - self.ox, y - self.oy
        along = dx * self.ux + dy * self.uy
        across = dx * self.vx + dy * self.vy + self.width_m / 2
        return along, across

    def inside(self, x: float, y: float, margin: float = MARGIN_M) -> bool:
        u, v = self.to_field(x, y)
        return -margin <= u <= self.length_m + margin and -margin <= v <= self.width_m + margin


def frame(f: FieldDef, local_xy) -> FieldFrame:
    lat0 = (f.a[0] + f.b[0] + f.c[0] + f.d[0]) / 4
    lon0 = (f.a[1] + f.b[1] + f.c[1] + f.d[1]) / 4
    A, B, C, D = (local_xy(p[0], p[1], lat0, lon0) for p in (f.a, f.b, f.c, f.d))
    top = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)        # meio da linha de fundo a-b
    bot = ((C[0] + D[0]) / 2, (C[1] + D[1]) / 2)        # meio da outra linha de fundo
    L = math.dist(top, bot)
    ux, uy = (bot[0] - top[0]) / L, (bot[1] - top[1]) / L
    # v perpendicular a u, virado para o lado b-c
    vx, vy = -uy, ux
    if (B[0] - A[0]) * vx + (B[1] - A[1]) * vy < 0:
        vx, vy = -vx, -vy
    length = (math.dist(A, D) + math.dist(B, C)) / 2
    width = (math.dist(A, B) + math.dist(D, C)) / 2
    return FieldFrame(f, lat0, lon0, top[0], top[1], ux, uy, vx, vy, length, width)


def find_field(lat: float, lon: float, local_xy) -> FieldFrame | None:
    """O campo calibrado onde está este ponto (normalmente o centro do percurso), ou None."""
    for f in FIELDS:
        fr = frame(f, local_xy)
        if fr.inside(*local_xy(lat, lon, fr.lat0, fr.lon0)):
            return fr
    return None


MAX_SHIFT_M = 5.0      # o GPS destes trackers erra 2–5 m; nunca se desloca mais do que isto
CLAMP_M = 1.0          # no desenho, quem passa a linha mais do que isto é posto a 1 m da linha (erro do GPS)
MOVING_KMH = 3.0       # só os pontos em movimento contam para o encaixe (parado o GPS "passeia")


def _pct(xs: list[float], p: float) -> float:
    ys = sorted(xs)
    return ys[int(p * (len(ys) - 1))]


def _axis_shift(vals: list[float], size: float) -> float:
    """Deslocamento num eixo para o percurso caber nas linhas (percentis 2–98, para ignorar saltos).
    Se o percurso é maior do que o campo, centra-o; se cabe, mexe só o necessário para entrar."""
    lo, hi = _pct(vals, 0.02), _pct(vals, 0.98)
    if hi - lo >= size:
        d = (size - lo - hi) / 2
    elif lo < 0:
        d = -lo
    elif hi > size:
        d = size - hi
    else:
        d = 0.0
    return max(-MAX_SHIFT_M, min(MAX_SHIFT_M, d))


def fit_shift(uv: list[tuple[float, float]], speeds_kmh: list[float], fr: FieldFrame) -> tuple[float, float]:
    """Corrige o desvio do GPS na sessão: o erro destes recetores muda devagar (minutos), por isso numa
    sessão é quase um deslocamento constante. Assume-se que o jogador está dentro do campo (com uma margem)
    e desloca-se o percurso o mínimo para isso, no máximo 5 m. Não estica nem encolhe: as distâncias ficam iguais."""
    mov = [p for p, v in zip(uv, speeds_kmh) if v > MOVING_KMH]
    if len(mov) < 50:
        return 0.0, 0.0
    return (_axis_shift([u for u, _ in mov], fr.length_m),
            _axis_shift([v for _, v in mov], fr.width_m))


def clamp_to_field(u: float, v: float, fr: FieldFrame) -> tuple[float, float]:
    """Só para o desenho (rasto, calor, posição): um lateral corre em cima da linha e o erro de 2–4 m do GPS
    punha-o fora do campo. Encosta à linha (com 1 m de folga) o que sai. As distâncias não usam isto."""
    return (min(max(u, -CLAMP_M), fr.length_m + CLAMP_M),
            min(max(v, -CLAMP_M), fr.width_m + CLAMP_M))
