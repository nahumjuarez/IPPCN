"""Núcleo puro IPPCN. Contratos y alcance: docs/metodologia.md.

No contiene una canasta oficial implícita: cada cálculo exige una versión,
ponderaciones y un panel cuya comparabilidad haya revisado el investigador.
"""
from collections import defaultdict
from collections.abc import Iterable, Mapping
from math import fsum, isclose, isfinite
from numbers import Real
import re
from typing import Any

Registro = Mapping[str, Any]


def _numero(valor: Any, nombre: str, *, positivo: bool = False) -> float:
    if isinstance(valor, bool) or not isinstance(valor, Real):
        raise ValueError(f'{nombre}: se requiere un número real, no texto ni bool.')
    try:
        n = float(valor)
    except OverflowError as exc:
        raise ValueError(f'{nombre}: fuera del rango numérico.') from exc
    if not isfinite(n) or (n <= 0 if positivo else n < 0):
        raise ValueError(f'{nombre}: valor no finito o fuera del dominio.')
    return n


def _texto(valor: Any, nombre: str) -> str:
    if not isinstance(valor, str) or not valor.strip() or valor != valor.strip():
        raise ValueError(f'{nombre}: texto no vacío, sin espacios extremos.')
    return valor


def _periodo(valor: Any) -> str:
    p = _texto(valor, 'periodo')
    if not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', p) or p[:4] == '0000':
        raise ValueError('periodo: formato mensual YYYY-MM, año 0001..9999.')
    return p


def _campos(fila: Registro, campos: tuple[str, ...]) -> None:
    if not isinstance(fila, Mapping) or any(c not in fila for c in campos):
        raise ValueError(f'Registro incompleto: se requieren {campos}.')


def _suma(valores: Iterable[float]) -> float:
    try:
        return _numero(fsum(valores), 'suma')
    except OverflowError as exc:
        raise ValueError('Suma fuera del rango numérico.') from exc


def kilocalorias(cantidad: float, unidad: str, kcal_por_100g: float,
                 *, gramos_por_unidad: float | None = None) -> float:
    """Convierte g/kg; ml/l/porción/pieza requieren masa explícita por unidad.

    Para litros el factor es g/l, para ml es g/ml. No supone densidad de agua.
    El factor debe tener una fuente documentada fuera del cálculo.
    """
    q = _numero(cantidad, 'cantidad')
    e = _numero(kcal_por_100g, 'kcal_por_100g')
    if unidad in ('g', 'kg'):
        if gramos_por_unidad is not None:
            raise ValueError('g/kg ya tienen conversión definida.')
        factor = 1.0 if unidad == 'g' else 1000.0
    elif unidad in ('ml', 'l', 'porcion', 'pieza'):
        factor = _numero(gramos_por_unidad, 'gramos_por_unidad', positivo=True)
    else:
        raise ValueError('Unidad no admitida; homologue explícitamente.')
    return _numero(q * factor / 100 * e, 'kilocalorias')


def ponderaciones(aportes: Mapping[str, float]) -> dict[str, float]:
    """K_i / sum(K). Construcción explícita, nunca reparación de pesos dados."""
    if not isinstance(aportes, Mapping) or not aportes:
        raise ValueError('Se requieren aportes por alimento.')
    ks = {_texto(k, 'alimento'): _numero(v, 'aporte') for k, v in aportes.items()}
    total = _numero(_suma(ks.values()), 'total calórico', positivo=True)
    return {k: ks[k] / total for k in sorted(ks)}


def validar_canastas(canastas: Iterable[Registro]) -> tuple[dict, ...]:
    """Una versión, dos dietas, clave (version,dieta,alimento); no normaliza."""
    filas, claves = [], set()
    grupos = defaultdict(list)
    for fila in canastas:
        _campos(fila, ('version', 'dieta', 'alimento', 'peso'))
        f = dict(fila)
        for c in ('version', 'dieta', 'alimento'):
            _texto(f[c], c)
        if f['dieta'] not in ('habitual', 'saludable'):
            raise ValueError('Dieta desconocida.')
        clave = (f['version'], f['dieta'], f['alimento'])
        if clave in claves:
            raise ValueError(f'Ingrediente duplicado: {clave}.')
        claves.add(clave)
        f['peso'] = _numero(f['peso'], 'peso')
        if 'kcal' in f:
            f['kcal'] = _numero(f['kcal'], 'kcal')
        grupos[f['dieta']].append(f)
        filas.append(f)
    if len({f['version'] for f in filas}) != 1 or set(grupos) != {'habitual', 'saludable'}:
        raise ValueError('Se requiere una versión con ambas dietas completas.')
    for dieta, registros in grupos.items():
        if not isclose(_suma(f['peso'] for f in registros), 1.0, rel_tol=0, abs_tol=1e-12):
            raise ValueError(f'Los pesos de {dieta} no suman uno; investigar origen.')
        if any('kcal' in f for f in registros):
            if not all('kcal' in f for f in registros):
                raise ValueError('kcal debe estar en todos los ingredientes de la dieta o en ninguno.')
            reconstruidos = ponderaciones({f['alimento']: f['kcal'] for f in registros})
            if any(not isclose(f['peso'], reconstruidos[f['alimento']], rel_tol=0, abs_tol=1e-12) for f in registros):
                raise ValueError('Ponderaciones y kcal inconsistentes; investigar antes de calcular.')
    return tuple(sorted(filas, key=lambda f: (f['dieta'], f['alimento'])))


def validar_precios(precios: Iterable[Registro]) -> tuple[dict, ...]:
    """Panel homologado mensual. La etiqueta de comparabilidad es una declaración."""
    filas, claves, series = [], set(), {}
    campos = ('periodo', 'ciudad', 'alimento', 'indice', 'serie',
              'referencia', 'procedencia', 'recurso', 'comparabilidad')
    for fila in precios:
        _campos(fila, campos)
        f = dict(fila)
        _periodo(f['periodo'])
        for c in campos:
            if c not in ('indice', 'periodo'):
                _texto(f[c], c)
        f['indice'] = _numero(f['indice'], 'indice', positivo=True)
        clave = (f['periodo'], f['ciudad'], f['alimento'])
        if clave in claves:
            raise ValueError(f'Precio duplicado: {clave}.')
        claves.add(clave)
        identidad = (f['ciudad'], f['alimento'])
        if identidad in series and series[identidad] != f['serie']:
            raise ValueError(f'Cambio de serie sin homologación: {identidad}.')
        series[identidad] = f['serie']
        filas.append(f)
    if not filas or len({(f['referencia'], f['comparabilidad']) for f in filas}) != 1:
        raise ValueError('Panel vacío o referencias/comparabilidad incompatibles.')
    return tuple(sorted(filas, key=lambda f: (f['periodo'], f['ciudad'], f['alimento'])))


def indice_calorico(pesos: Mapping[str, float], actuales: Mapping[str, float],
                    base: Mapping[str, float]) -> float:
    """100 sum(p_t*w)/sum(p_0*w). Todos los índices necesarios deben ser > 0."""
    if not pesos:
        raise ValueError('Canasta vacía.')
    ws = {_texto(k, 'alimento'): _numero(v, 'peso') for k, v in pesos.items()}
    if not isclose(_suma(ws.values()), 1, rel_tol=0, abs_tol=1e-12):
        raise ValueError('Los pesos no suman uno.')
    productos_t, productos_0 = [], []
    for alimento in sorted(ws):
        if ws[alimento] == 0:
            continue
        if alimento not in actuales or alimento not in base:
            raise ValueError(f'Falta índice necesario: {alimento}.')
        pt = _numero(actuales[alimento], alimento, positivo=True)
        p0 = _numero(base[alimento], alimento, positivo=True)
        productos_t.append(_numero(pt * ws[alimento], 'producto'))
        productos_0.append(_numero(p0 * ws[alimento], 'producto'))
    numerador = _numero(_suma(productos_t), 'numerador', positivo=True)
    denominador = _numero(_suma(productos_0), 'denominador', positivo=True)
    return _numero(100 * (numerador / denominador), 'indice calórico', positivo=True)


def paridad(habitual: float, saludable: float, habitual_numeraria: float,
            saludable_numeraria: float) -> dict[str, float]:
    """Operación final; no certifica los índices de dieta recibidos."""
    h, s, hr, sr = [_numero(v, 'indice de dieta', positivo=True)
                    for v in (habitual, saludable, habitual_numeraria, saludable_numeraria)]
    rh = _numero(h / hr, 'relativo habitual', positivo=True)
    rs = _numero(s / sr, 'relativo saludable', positivo=True)
    n = _numero(rh / rs, 'razon paridad', positivo=True)
    margen = 100 * (n - 1)
    if not isfinite(margen):
        raise ValueError('Margen fuera del rango numérico.')
    return {'relativo_habitual': rh, 'relativo_saludable': rs,
            'razon_paridad': n, 'margen_pct': margen}


def calcular(canastas: Iterable[Registro], precios: Iterable[Registro], *,
             base: str, numeraria: str,
             periodos: Iterable[str] | None = None,
             ciudades: Iterable[str] | None = None) -> list[dict]:
    """Panel rectangular explícito, ambas dietas, sin imputación ni redondeo.

    Si no se seleccionan periodos/ciudades, se usan todos los observados.
    La numeraria debe estar en la selección. Se exige la base para cada ciudad.
    """
    c = validar_canastas(canastas)
    p = validar_precios(precios)
    _periodo(base)
    _texto(numeraria, 'numeraria')
    ts = sorted({_periodo(t) for t in periodos} if periodos is not None else {f['periodo'] for f in p})
    js = sorted({_texto(j, 'ciudad') for j in ciudades} if ciudades is not None else {f['ciudad'] for f in p})
    if not ts or not js or numeraria not in js:
        raise ValueError('Selección vacía o falta ciudad numeraria.')
    panel = defaultdict(dict)
    for f in p:
        panel[f['periodo'], f['ciudad']][f['alimento']] = f['indice']
    ws = {d: {f['alimento']: f['peso'] for f in c if f['dieta'] == d}
          for d in ('habitual', 'saludable')}
    indices = {}
    for t in ts:
        for j in js:
            for d in ws:
                try:
                    indices[t, j, d] = indice_calorico(ws[d], panel[t, j], panel[base, j])
                except ValueError as exc:
                    raise ValueError(f'{t}/{j}/{d}: {exc}') from exc
    salida = []
    for t in ts:
        for j in js:
            h, s = indices[t, j, 'habitual'], indices[t, j, 'saludable']
            salida.append({'periodo': t, 'ciudad': j, 'version': c[0]['version'],
                           'base': base, 'numeraria': numeraria,
                           'referencia': p[0]['referencia'], 'comparabilidad': p[0]['comparabilidad'],
                           'indice_habitual': h, 'indice_saludable': s,
                           **paridad(h, s, indices[t, numeraria, 'habitual'],
                                     indices[t, numeraria, 'saludable'])})
    return salida


def variacion_pct(actual: float, anterior: float) -> float:
    """100*(actual/anterior-1), para niveles de índice estrictamente positivos."""
    a = _numero(actual, 'actual', positivo=True)
    b = _numero(anterior, 'anterior', positivo=True)
    resultado = 100 * (a / b - 1)
    if not isfinite(resultado):
        raise ValueError('Variación fuera del rango numérico.')
    return resultado


def variaciones(resultados: Iterable[Registro], *, meses: int = 1) -> list[dict]:
    """Tasas con rezago calendario exacto: 1 mensual, 12 anual.

    Sin antecedente devuelve None (no estimación). No calcula una tasa del
    margen: su cambio se expresa como diferencia en puntos porcentuales.
    """
    if isinstance(meses, bool) or not isinstance(meses, int) or meses <= 0:
        raise ValueError('meses debe ser un entero positivo.')
    panel = {}
    firmas = set()
    for fila in resultados:
        _campos(fila, ('periodo', 'ciudad', 'version', 'base', 'numeraria', 'referencia',
                      'comparabilidad', 'indice_habitual', 'indice_saludable', 'margen_pct'))
        f = dict(fila)
        _periodo(f['periodo'])
        _texto(f['ciudad'], 'ciudad')
        for campo in ('version', 'base', 'numeraria', 'referencia', 'comparabilidad'):
            _texto(f[campo], campo)
        _periodo(f['base'])
        for campo in ('indice_habitual', 'indice_saludable'):
            _numero(f[campo], campo, positivo=True)
        if isinstance(f['margen_pct'], bool) or not isinstance(f['margen_pct'], Real) or not isfinite(f['margen_pct']):
            raise ValueError('Margen inválido.')
        clave = (f['periodo'], f['ciudad'])
        if clave in panel:
            raise ValueError('Resultado duplicado.')
        firmas.add(tuple(f[k] for k in ('version', 'base', 'numeraria', 'referencia', 'comparabilidad')))
        panel[clave] = f
    if len(firmas) > 1:
        raise ValueError('Resultados metodológicamente incompatibles.')
    salida = []
    for (t, j), f in sorted(panel.items()):
        y, m = map(int, t.split('-'))
        yy, mm = divmod(y * 12 + m - 1 - meses, 12)
        anterior = panel.get((f'{yy:04d}-{mm+1:02d}', j))
        extras = {'inflacion_habitual_pct': None, 'inflacion_saludable_pct': None,
                  'brecha_inflacion_pp': None, 'cambio_margen_pp': None, 'rezago_meses': meses}
        if anterior is not None:
            ih = variacion_pct(f['indice_habitual'], anterior['indice_habitual'])
            iss = variacion_pct(f['indice_saludable'], anterior['indice_saludable'])
            delta = f['margen_pct'] - anterior['margen_pct']
            if not isfinite(delta) or not isfinite(ih - iss):
                raise ValueError('Diferencia fuera del rango numérico.')
            extras.update(inflacion_habitual_pct=ih, inflacion_saludable_pct=iss,
                          brecha_inflacion_pp=ih - iss, cambio_margen_pp=delta)
        salida.append({**f, **extras})
    return salida
