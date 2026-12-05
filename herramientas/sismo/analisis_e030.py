# -*- coding: utf-8 -*-
"""Analisis sismico PRELIMINAR (E.030, metodo estatico) - Vivienda San Jeronimo.
Lee la geometria del IFC (model_all.pkl de herramientas/planos/extract_all.py), arma porticos 2D por eje,
los acopla con diafragma rigido por piso (pseudo-3D: ux, uy, giro) y compara vigas de entrepiso 30x50 vs 25x40.
Salida: resultados.json + reporte en consola. Todos los supuestos estan en PARAM (revisar con el ingeniero)."""
import json, math, pickle, sys, collections
import numpy as np
from shapely.geometry import Polygon, LineString
from shapely.ops import unary_union

PARAM = dict(
    Z=0.25, U=1.0, S=1.20, Tp=0.6, TL=2.0, R0=8.0, Ia=1.0, Ip=1.0, Ct=35.0,   # Cusco zona 2, suelo S2, vivienda, porticos
    fc=210.0, gamma=2.4,                                   # kg/cm2, t/m3
    acab=0.10, tabiq=0.10, L=0.20, L_azotea=0.10,         # t/m2 (E.020)
    alig_t_m2=0.0875 * 2.4 + 0.01,                          # aligerado h=0.20 con EPS (concreto + casetones)
    base_z=0.0,                                            # empotramiento al nivel N1 (vigas de conexion + falso piso)
    ecc=0.05, deriva_max=0.007,
)
E = 15000 * math.sqrt(PARAM['fc']) * 10                   # t/m2  (15000 sqrt(f'c) kg/cm2)
G_ = E / 2.3

def footprint(el):
    V = np.asarray(el['v'], float); F = np.asarray(el['f'])
    ps = []
    for t in F:
        p = Polygon(V[t][:, :2])
        if p.area > 1e-8: ps.append(p.buffer(1e-5))
    u = unary_union(ps).buffer(-1e-5)
    if u.geom_type != 'Polygon': u = max(u.geoms, key=lambda g: g.area)
    return u

def sec_props(poly):
    """area, centroide, Ixx (respecto a eje x por el centroide: flexion en plano y-z), Iyy."""
    xs, ys = poly.exterior.coords.xy; xs = np.array(xs); ys = np.array(ys)
    A = poly.area; cx, cy = poly.centroid.x, poly.centroid.y
    x = xs - cx; y = ys - cy
    cr = x[:-1] * y[1:] - x[1:] * y[:-1]
    Ixx = abs(np.sum((y[:-1] ** 2 + y[:-1] * y[1:] + y[1:] ** 2) * cr) / 12)
    Iyy = abs(np.sum((x[:-1] ** 2 + x[:-1] * x[1:] + x[1:] ** 2) * cr) / 12)
    return A, (cx, cy), Ixx, Iyy

# ------------------------------------------------------------------ marco 2D
def k_frame(xa, za, xb, zb, EA, EI):
    L = math.hypot(xb - xa, zb - za); c = (xb - xa) / L; s = (zb - za) / L
    k = np.array([[EA / L, 0, 0, -EA / L, 0, 0],
                  [0, 12 * EI / L ** 3, 6 * EI / L ** 2, 0, -12 * EI / L ** 3, 6 * EI / L ** 2],
                  [0, 6 * EI / L ** 2, 4 * EI / L, 0, -6 * EI / L ** 2, 2 * EI / L],
                  [-EA / L, 0, 0, EA / L, 0, 0],
                  [0, -12 * EI / L ** 3, -6 * EI / L ** 2, 0, 12 * EI / L ** 3, -6 * EI / L ** 2],
                  [0, 6 * EI / L ** 2, 2 * EI / L, 0, -6 * EI / L ** 2, 4 * EI / L]])
    T = np.zeros((6, 6)); r = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]); T[:3, :3] = r; T[3:, 3:] = r
    return T.T @ k @ T, T, k, L

class Frame2D:
    """Portico plano. Nodos (x, z); GDL: [u, w, th]. Los nodos de un piso comparten u (diafragma)."""
    def __init__(self, name, xs, zs, cols, beams):
        self.name = name; self.xs = xs; self.zs = zs     # zs[0] = base
        self.nodes = [(i, j) for j in range(len(zs)) for i in range(len(xs))]
        self.idx = {n: k for k, n in enumerate(self.nodes)}
        self.cols = cols; self.beams = beams            # cols: (i, j, EA, EI) j->j+1 ; beams: (i0, i1, j, EA, EI, w)
        nf = len(zs) - 1
        # numeracion: GDL lateral de piso 0..nf-1, luego w, th de nodos no base
        self.dof = {}
        c = nf
        for (i, j) in self.nodes:
            if j == 0: self.dof[(i, j)] = (None, None, None); continue
            self.dof[(i, j)] = (j - 1, c, c + 1); c += 2
        self.n = c; self.nf = nf
    def elems(self):
        for (i, j, EA, EI) in self.cols:
            yield ('C', (i, j), (i, j + 1), EA, EI, 0.0)
        for (i0, i1, j, EA, EI, w) in self.beams:
            yield ('V', (i0, j), (i1, j), EA, EI, w)
    def assemble(self):
        K = np.zeros((self.n, self.n)); Fg = np.zeros(self.n)
        for typ, a, b, EA, EI, w in self.elems():
            xa, za = self.xs[a[0]], self.zs[a[1]]; xb, zb = self.xs[b[0]], self.zs[b[1]]
            ke, T, kl, L = k_frame(xa, za, xb, zb, EA, EI)
            d = list(self.dof[a]) + list(self.dof[b])
            fe_l = np.array([0, w * L / 2, w * L ** 2 / 12, 0, w * L / 2, -w * L ** 2 / 12]) if w else np.zeros(6)
            fe = T.T @ fe_l
            for p in range(6):
                if d[p] is None: continue
                Fg[d[p]] -= fe[p] * (1 if typ == 'V' else 0)   # carga hacia abajo (w>0 gravedad)
                for q in range(6):
                    if d[q] is None: continue
                    K[d[p], d[q]] += ke[p, q]
        self.K = K; self.Fg = Fg
        nf = self.nf
        Kll = K[:nf, :nf]; Klo = K[:nf, nf:]; Kol = K[nf:, :nf]; Koo = K[nf:, nf:]
        self.Koo_inv = np.linalg.inv(Koo)
        self.Kc = Kll - Klo @ self.Koo_inv @ Kol            # rigidez lateral condensada
        return self.Kc
    def solve(self, ulat, grav=False):
        nf = self.nf
        Fo = self.Fg[nf:] if grav else np.zeros(self.n - nf)
        uo = self.Koo_inv @ (Fo - self.K[nf:, :nf] @ ulat)
        return np.concatenate([ulat, uo])
    def gravity_ulat(self):
        """desplazamiento lateral por gravedad con el portico libre (pequeno, asimetria)."""
        nf = self.nf
        Fo = self.Fg[nf:]
        # lateral libre: Kc ulat = Fl - Klo Koo^-1 Fo  (Fl = 0)
        rhs = -(self.K[:nf, nf:] @ self.Koo_inv @ Fo)
        return np.linalg.solve(self.Kc, rhs)
    def member_forces(self, U):
        out = []
        for typ, a, b, EA, EI, w in self.elems():
            xa, za = self.xs[a[0]], self.zs[a[1]]; xb, zb = self.xs[b[0]], self.zs[b[1]]
            ke, T, kl, L = k_frame(xa, za, xb, zb, EA, EI)
            d = list(self.dof[a]) + list(self.dof[b])
            ue = np.array([U[q] if q is not None else 0.0 for q in d])
            fl = kl @ (T @ ue)
            if w:
                fl += np.array([0, w * L / 2, w * L ** 2 / 12, 0, w * L / 2, -w * L ** 2 / 12])
            out.append((typ, a, b, L, fl, w))
        return out

# ------------------------------------------------------------------ modelo desde el IFC
def build(model_pkl, beam_b, beam_h, verbose=True):
    M = pickle.load(open(model_pkl, 'rb'))
    Eel = M['elements']; P = PARAM
    lev = M['levels']
    floors = ['Nivel 2', 'Nivel 3', 'Nivel 4', 'Nivel 5']
    zf = [lev[f] for f in floors]
    zs = [P['base_z']] + zf
    # columnas: una pila por posicion (centroide), propiedades del tramo
    cols = collections.defaultdict(dict)
    for e in Eel.values():
        if e['cat'] != 'columna': continue
        top = (e['com'] or '').split('|')[-1].split('-')[-1]
        if top not in floors: continue
        poly = footprint(e); A, (cx, cy), Ixx, Iyy = sec_props(poly)
        key = (round(cx, 2), round(cy, 2))
        cols[key][floors.index(top)] = dict(A=A, Ixx=Ixx, Iyy=Iyy, poly=poly)
    # vigas de entrepiso: eje y tramo desde la huella
    beams = []
    for e in Eel.values():
        if e['cat'] != 'viga' or e['level'] not in floors: continue
        (x0, y0, z0), (x1, y1, z1) = e['bbox']
        along_x = (x1 - x0) >= (y1 - y0)
        beams.append(dict(f=floors.index(e['level']), along_x=along_x, c=((y0 + y1) / 2 if along_x else (x0 + x1) / 2),
                          a0=x0 if along_x else y0, a1=x1 if along_x else y1, com=e['com'], tipo=e['tipo']))
    # losas: area, centroide
    slabs = {}
    for e in Eel.values():
        if e['cat'] == 'losa' and e['level'] in floors:
            p = footprint(e); slabs[floors.index(e['level'])] = p
    # lineas de portico: agrupar vigas por coordenada
    lines = collections.defaultdict(list)
    for bm in beams:
        lines[(bm['along_x'], round(bm['c'], 1))].append(bm)
    colpos = list(cols)
    frames = []
    for (ax, c), bl in sorted(lines.items()):
        # columnas sobre la linea (centroide a <= 0.35 m de la linea)
        on = [k for k in colpos if abs((k[1] if ax else k[0]) - c) <= 0.35]
        if len(on) < 2: continue
        on.sort(key=lambda k: k[0] if ax else k[1])
        xs = [k[0] if ax else k[1] for k in on]
        fcols = []
        for i, k in enumerate(on):
            for j in range(4):
                p = cols[k].get(j)
                if p is None: continue
                I = p['Iyy'] if ax else p['Ixx']           # portico en x: flexion alrededor del eje y
                fcols.append((i, j, E * p['A'], E * I))
        fbeams = []
        bA = beam_b * beam_h; bI = beam_b * beam_h ** 3 / 12
        for bm in bl:
            for i in range(len(xs) - 1):
                m = (xs[i] + xs[i + 1]) / 2
                if bm['a0'] - 0.05 <= m <= bm['a1'] + 0.05:
                    fbeams.append((i, i + 1, bm['f'] + 1, E * bA, E * bI, bm))
        if not fbeams: continue
        # quitar duplicados de tramo
        seen = {}; fb2 = []
        for t in fbeams:
            key = (t[0], t[2])
            if key in seen: continue
            seen[key] = 1; fb2.append(t)
        frames.append(dict(ax=ax, c=c, xs=xs, cols=fcols, beams=fb2, name=('X' if ax else 'Y') + f'@{c:.2f}'))
    return M, floors, zs, cols, beams, slabs, frames

def pesos(M, floors, zs, cols, slabs, beam_b, beam_h, frames):
    """peso sismico por piso P = D + 0.25 L (categoria C) y centro de masa (aprox. en el centroide de losa)."""
    P = PARAM; Eel = M['elements']; out = []
    for j, f in enumerate(floors):
        A = slabs[j].area
        losa = A * P['alig_t_m2']
        vig_len = sum(abs(t[5]['a1'] - t[5]['a0']) for fr in frames for t in fr['beams'] if t[2] == j + 1) / 1.0
        vig = vig_len * beam_b * (beam_h - 0.20) * P['gamma']
        hcol_dn = zs[j + 1] - zs[j]; hcol_up = (zs[j + 2] - zs[j + 1]) if j + 2 < len(zs) else 0
        colw = sum(p.get(j, {}).get('A', 0) * hcol_dn / 2 + (p.get(j + 1, {}).get('A', 0) * hcol_up / 2) for p in cols.values()) * P['gamma']
        esc = sum(abs(_vol(e)) for e in Eel.values() if e['cat'] == 'escalera' and ('|N%d-N%d|' % (j + 1, j + 2)) in (e['com'] or '')) * P['gamma']
        azotea = (j == len(floors) - 1)
        D = losa + vig + colw + esc + A * (P['acab'] + (0 if azotea else P['tabiq']))
        L = A * (P['L_azotea'] if azotea else P['L'])
        c = slabs[j].centroid
        out.append(dict(nivel=f, area=A, D=D, L=L, P=D + 0.25 * L, cm=(c.x, c.y), dims=_dims(slabs[j])))
    return out

def _vol(e):
    V = np.asarray(e['v'], float); F = np.asarray(e['f'])
    return np.einsum('ij,ij->i', V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6

def _dims(p):
    x0, y0, x1, y1 = p.bounds; return (x1 - x0, y1 - y0)

def analizar(model_pkl, beam_b, beam_h, verbose=True):
    P = PARAM
    M, floors, zs, cols, beams, slabs, frames = build(model_pkl, beam_b, beam_h, verbose)
    W = pesos(M, floors, zs, cols, slabs, beam_b, beam_h, frames)
    # gravedad en vigas: ancho tributario por linea (viguetas en X apoyan en vigas en Y)
    # ancho tributario = semisuma de luces entre lineas Y vecinas (+ volado en bordes, dentro de la losa)
    ylines = sorted({fr['c'] for fr in frames if not fr['ax']})
    for fr in frames:
        for k, t in enumerate(fr['beams']):
            j = t[2] - 1; sl = slabs[j]
            if not fr['ax']:
                i = ylines.index(fr['c'])
                lo = (ylines[i - 1] + fr['c']) / 2 if i > 0 else sl.bounds[0]
                hi = (ylines[i + 1] + fr['c']) / 2 if i < len(ylines) - 1 else sl.bounds[2]
                trib = max(0.0, hi - lo)
            else:
                trib = 0.50                                   # vigas paralelas a las viguetas: franja de 0.50
            azotea = (j == len(floors) - 1)
            wD = trib * (P['alig_t_m2'] + P['acab'] + (0 if azotea else P['tabiq'])) + beam_b * (beam_h - 0.20) * P['gamma']
            wL = trib * (P['L_azotea'] if azotea else P['L'])
            fr['beams'][k] = t[:5] + (t[5], wD, wL)
    # rigidez lateral de cada portico
    F2 = []
    for fr in frames:
        bm = [(t[0], t[1], t[2], t[3], t[4], 0.0) for t in fr['beams']]
        f2 = Frame2D(fr['name'], fr['xs'], zs, fr['cols'], bm); f2.assemble(); F2.append(f2)
    nf = len(floors)
    # diafragma: GDL [ux(nf), uy(nf), rz(nf)] respecto al CM de cada piso
    cm = [w['cm'] for w in W]
    Kd = np.zeros((3 * nf, 3 * nf)); Tm = []
    for fr, f2 in zip(frames, F2):
        T = np.zeros((nf, 3 * nf))
        for j in range(nf):
            if fr['ax']:   # portico en X a y = c : u = ux - rz (c - ycm)
                T[j, j] = 1; T[j, 2 * nf + j] = -(fr['c'] - cm[j][1])
            else:          # portico en Y a x = c : u = uy + rz (c - xcm)
                T[j, nf + j] = 1; T[j, 2 * nf + j] = (fr['c'] - cm[j][0])
        Kd += T.T @ f2.Kc @ T; Tm.append(T)
    # cortante basal E.030
    hn = zs[-1] - zs[0]; Tper = hn / P['Ct']
    C = 2.5 if Tper < P['Tp'] else (2.5 * P['Tp'] / Tper if Tper < P['TL'] else 2.5 * P['Tp'] * P['TL'] / Tper ** 2)
    R = P['R0'] * P['Ia'] * P['Ip']; Ptot = sum(w['P'] for w in W)
    V = P['Z'] * P['U'] * C * P['S'] / R * Ptot
    k = 1.0 if Tper <= 0.5 else min(2.0, 0.75 + 0.5 * Tper)
    hi = [z - zs[0] for z in zs[1:]]
    sw = sum(w['P'] * h ** k for w, h in zip(W, hi))
    Fi = [V * w['P'] * h ** k / sw for w, h in zip(W, hi)]
    res = dict(T=Tper, C=C, R=R, P=Ptot, V=V, Fi=Fi, pisos=W, casos={})
    # casos: sismo X e Y con excentricidad +/- 5 %
    worst_beam = collections.defaultdict(lambda: dict(Mneg=0.0, Mpos=0.0, V=0.0))
    for dirn in ('X', 'Y'):
        for sg in (+1, -1):
            Fv = np.zeros(3 * nf)
            for j in range(nf):
                Lx, Ly = W[j]['dims']
                if dirn == 'X':
                    Fv[j] = Fi[j]; Fv[2 * nf + j] = -Fi[j] * sg * P['ecc'] * Ly
                else:
                    Fv[nf + j] = Fi[j]; Fv[2 * nf + j] = Fi[j] * sg * P['ecc'] * Lx
            D = np.linalg.solve(Kd, Fv)
            der = []
            for fr, f2, T in zip(frames, F2, Tm):
                u = T @ D
                h = np.diff([0.0] + list(u)); dz = np.diff(zs)
                drift = 0.75 * R * np.abs(h) / dz            # E.030 estructura regular
                der.append((fr['name'], drift.tolist()))
                # fuerzas en vigas por sismo
                Us = f2.solve(u)
                for (typ, a, b, L, fl, w), tb in zip(f2.member_forces(Us), [None] * len(f2.cols) + fr['beams']):
                    if typ != 'V': continue
                    key = (fr['name'], a[0], a[1])
                    worst_beam[key]['Ms'] = max(worst_beam[key].get('Ms', 0.0), abs(fl[2]), abs(fl[5]))
                    worst_beam[key]['Vs'] = max(worst_beam[key].get('Vs', 0.0), abs(fl[1]))
            res['casos'][f'{dirn}{"+" if sg > 0 else "-"}'] = dict(derivas=der, max=max(max(d) for _, d in der))
    # gravedad (D y L por separado) en cada portico
    for fr in frames:
        for case, idx in (('D', 6), ('L', 7)):
            bm = [(t[0], t[1], t[2], t[3], t[4], t[idx]) for t in fr['beams']]
            f2 = Frame2D(fr['name'], fr['xs'], zs, fr['cols'], bm); f2.assemble()
            U = f2.solve(f2.gravity_ulat(), grav=True)
            for (typ, a, b, L, fl, w) in f2.member_forces(U):
                if typ != 'V': continue
                key = (fr['name'], a[0], a[1])
                Mi, Mj = -fl[2], fl[5]                          # momentos de extremo (negativos = traccion arriba)
                Mmid = w * L ** 2 / 8 - (abs(fl[2]) + abs(fl[5])) / 2
                worst_beam[key][case] = dict(Mneg=max(abs(fl[2]), abs(fl[5])), Mpos=max(Mmid, 0.0), V=max(abs(fl[1]), abs(fl[4])), L=L)
    # combinaciones E.060 y acero requerido
    vig = []
    for key, d in worst_beam.items():
        if 'D' not in d: continue
        Dn, Ln, Ms = d['D']['Mneg'], d['L']['Mneg'], d.get('Ms', 0.0)
        Mneg = max(1.4 * Dn + 1.7 * Ln, 1.25 * (Dn + Ln) + Ms, 0.9 * Dn + Ms)
        Mpos = max(1.4 * d['D']['Mpos'] + 1.7 * d['L']['Mpos'], Ms - 0.9 * Dn, 1.25 * (d['D']['Mpos'] + d['L']['Mpos']))
        Vu = max(1.4 * d['D']['V'] + 1.7 * d['L']['V'], 1.25 * (d['D']['V'] + d['L']['V']) + d.get('Vs', 0.0))
        dd = beam_h - 0.06
        vig.append(dict(portico=key[0], nivel=floors[key[2] - 1], tramo=key[1], L=d['D']['L'],
                        Mu_neg=Mneg, Mu_pos=Mpos, Vu=Vu, As_neg=As_req(Mneg, beam_b, dd), As_pos=As_req(Mpos, beam_b, dd)))
    res['vigas'] = sorted(vig, key=lambda v: (v['nivel'], v['portico'], v['tramo']))
    res['deriva_max'] = max(c['max'] for c in res['casos'].values())
    return res

def As_req(Mu, b, d):
    """cm2 para Mu (t.m), seccion b x d (m), f'c 210, fy 4200, phi 0.9"""
    fc, fy = PARAM['fc'], 4200.0; bb = b * 100; dd = d * 100; Mu_kgcm = Mu * 1e5
    disc = 1 - 2 * Mu_kgcm / (0.9 * 0.85 * fc * bb * dd ** 2)
    if disc <= 0: return float('nan')
    rho = 0.85 * fc / fy * (1 - math.sqrt(disc))
    return max(rho, 0.7 * math.sqrt(fc) / fy) * bb * dd

if __name__ == '__main__':
    pkl = sys.argv[1] if len(sys.argv) > 1 else 'model_all.pkl'
    allres = {}
    for b, h in ((0.30, 0.50), (0.25, 0.40)):
        r = analizar(pkl, b, h)
        tag = f'{int(b * 100)}x{int(h * 100)}'
        allres[tag] = r
        print(f'== vigas {tag}: T={r["T"]:.3f} s  C={r["C"]:.2f}  P={r["P"]:.1f} t  V={r["V"]:.1f} t  deriva max={r["deriva_max"]:.4f} (lim {PARAM["deriva_max"]})')
    json.dump(allres, open('resultados_e030.json', 'w'), indent=1, default=float)
