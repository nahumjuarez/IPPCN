"""Pruebas unitarias e integración sintética. No producen datos económicos."""
import copy
from decimal import Decimal
import math
import random
import unittest

from motor import (calcular, indice_calorico, kilocalorias, paridad,
                   ponderaciones, validar_canastas, validar_precios,
                   variacion_pct, variaciones)


def ejemplo():
    canastas = [{'version': 'sintetica-v1', 'dieta': d, 'alimento': a, 'peso': w}
                for d, pesos in [('habitual', (0.25, 0.75)), ('saludable', (0.75, 0.25))]
                for a, w in zip(('a', 'b'), pesos)]
    precios = []
    for t in ('2001-01', '2001-02', '2002-02'):
        for j in ('Iguala', 'Ciudad B'):
            for a in ('a', 'b'):
                valor = 100 if t == '2001-01' else (120 if a == 'a' else 140)
                if j == 'Ciudad B' and t != '2001-01':
                    valor += 10 if a == 'a' else 30
                precios.append(dict(periodo=t, ciudad=j, alimento=a, indice=valor,
                                    serie=f'{j}/{a}', referencia='2001-01=100',
                                    comparabilidad='sintetica-revisada', recurso='fixture-v1',
                                    procedencia='prueba sintética'))
    return canastas, precios


class MotorTest(unittest.TestCase):
    def setUp(self):
        self.c, self.p = ejemplo()

    def calcular(self, c=None, p=None, **opciones):
        return calcular(self.c if c is None else c, self.p if p is None else p,
                        base='2001-01', numeraria='Iguala', **opciones)

    def test_unidades(self):
        self.assertEqual(kilocalorias(200, 'g', 50), 100)
        self.assertEqual(kilocalorias(0.2, 'kg', 50), 100)
        self.assertEqual(kilocalorias(1, 'l', 50, gramos_por_unidad=1030), 515)
        self.assertEqual(kilocalorias(1000, 'ml', 50, gramos_por_unidad=1.03), 515)
        self.assertEqual(kilocalorias(2, 'pieza', 50, gramos_por_unidad=40), 40)
        self.assertEqual(kilocalorias(2, 'porcion', 50, gramos_por_unidad=100), 100)

    def test_unidades_ambiguas(self):
        for unidad in ('l', 'ml', 'pieza', 'porcion', 'vaso'):
            with self.subTest(unidad=unidad), self.assertRaises(ValueError):
                kilocalorias(1, unidad, 50)
        with self.assertRaises(ValueError):
            kilocalorias(1, 'g', 50, gramos_por_unidad=2)

    def test_dominio_calorico(self):
        for invalido in (-1, float('nan'), float('inf'), True, '1', None):
            with self.subTest(invalido=invalido), self.assertRaises(ValueError):
                kilocalorias(invalido, 'g', 100)
        self.assertEqual(kilocalorias(0, 'g', 100), 0)

    def test_ponderaciones(self):
        self.assertEqual(ponderaciones({'a': 1, 'b': 3, 'agua': 0}), {'a': .25, 'agua': 0, 'b': .75})
        self.assertEqual(math.fsum(ponderaciones({'a': 1, 'b': 2, 'c': 7}).values()), 1)
        for ks in ({}, {'a': 0}, {'a': -1}, {'a': float('inf')}):
            with self.subTest(ks=ks), self.assertRaises(ValueError):
                ponderaciones(ks)

    def test_pesos_invalidos_sin_normalizacion(self):
        for w in (-.25, .2, float('nan'), float('inf')):
            c = copy.deepcopy(self.c); c[0]['peso'] = w
            with self.subTest(w=w), self.assertRaises(ValueError):
                self.calcular(c=c)

    def test_kcal_consistentes(self):
        for f in self.c: f['kcal'] = f['peso'] * 1000
        validar_canastas(self.c)
        self.c[0]['kcal'] = 999
        with self.assertRaises(ValueError): validar_canastas(self.c)

    def test_kcal_incompletas(self):
        self.c[0]['kcal'] = 250
        with self.assertRaises(ValueError): validar_canastas(self.c)

    def test_canastas_incompletas_o_mezcladas(self):
        for c in ([], self.c[:2], self.c + [dict(self.c[0])]):
            with self.subTest(c=c), self.assertRaises(ValueError): self.calcular(c=c)
        self.c[0]['version'] = 'otra'
        with self.assertRaises(ValueError): self.calcular()

    def test_precios_positivos_finitos(self):
        for x in (0, -1, float('nan'), float('inf'), True, '100', None):
            self.p[0]['indice'] = x
            with self.subTest(x=x), self.assertRaises(ValueError): self.calcular()

    def test_duplicados(self):
        with self.assertRaises(ValueError): self.calcular(p=self.p + [self.p[0]])

    def test_cobertura_base_y_actual(self):
        for indice in (0, 2, 4, 10):
            with self.subTest(indice=indice), self.assertRaises(ValueError):
                self.calcular(p=[f for i, f in enumerate(self.p) if i != indice])

    def test_numeraria_ausente(self):
        with self.assertRaises(ValueError):
            self.calcular(p=[f for f in self.p if f['ciudad'] != 'Iguala'])
        with self.assertRaises(ValueError): self.calcular(ciudades=['Ciudad B'])

    def test_periodo_solicitado_ausente(self):
        with self.assertRaises(ValueError): self.calcular(periodos=['2001-03'])

    def test_referencias_y_comparabilidad(self):
        for campo in ('referencia', 'comparabilidad', 'serie'):
            p = copy.deepcopy(self.p); p[-1][campo] = 'incompatible'
            with self.subTest(campo=campo), self.assertRaises(ValueError): self.calcular(p=p)

    def test_procedencia_requerida(self):
        for campo in ('procedencia', 'serie', 'recurso'):
            p = copy.deepcopy(self.p); del p[0][campo]
            with self.subTest(campo=campo), self.assertRaises(ValueError): validar_precios(p)

    def test_periodo_y_claves(self):
        for t in ('2001-13', '2001-1', '0000-01', '', None):
            p = copy.deepcopy(self.p); p[0]['periodo'] = t
            with self.subTest(t=t), self.assertRaises(ValueError): self.calcular(p=p)
        self.p[0]['alimento'] = ' a'
        with self.assertRaises(ValueError): self.calcular()

    def test_escala_base_y_numeraria(self):
        for f in self.calcular():
            if f['periodo'] == '2001-01':
                self.assertEqual(f['indice_habitual'], 100)
                self.assertEqual(f['indice_saludable'], 100)
            if f['ciudad'] == 'Iguala':
                self.assertEqual(f['razon_paridad'], 1)
                self.assertEqual(f['margen_pct'], 0)

    def test_integracion_desde_insumos(self):
        f = next(f for f in self.calcular() if f['periodo']=='2001-02' and f['ciudad']=='Ciudad B')
        self.assertEqual(f['indice_habitual'], 160)
        self.assertEqual(f['indice_saludable'], 140)
        # Referencia independiente racional: (160/135)/(140/125) = 200/189.
        esperado = Decimal(200) / Decimal(189)
        self.assertAlmostEqual(f['razon_paridad'], float(esperado), places=14)

    def test_denominador_general_y_simplificacion(self):
        self.assertEqual(indice_calorico({'a': .5, 'b': .5}, {'a': 100, 'b': 200}, {'a': 50, 'b': 100}), 200)
        self.assertNotEqual(200, .5*100+.5*200)
        for base in ({'a': 0}, {'a': float('nan')}, {}):
            with self.subTest(base=base), self.assertRaises(ValueError):
                indice_calorico({'a': 1}, {'a': 100}, base)

    def test_peso_cero_no_exige_precio(self):
        self.c.append(dict(version='sintetica-v1', dieta='habitual', alimento='agua', peso=0))
        self.assertEqual(len(self.calcular()), 6)

    def test_paridad_escalas_y_signo(self):
        f = paridad(100, 200, 100, 100)
        self.assertEqual(f, dict(relativo_habitual=1, relativo_saludable=2, razon_paridad=.5, margen_pct=-50))
        for args in ((0,1,1,1), (1,1,0,1), (1,1,1,0), (1,float('inf'),1,1)):
            with self.subTest(args=args), self.assertRaises(ValueError): paridad(*args)

    def test_invariancia_orden_y_determinismo(self):
        esperado = self.calcular()
        random.Random(4).shuffle(self.c); random.Random(7).shuffle(self.p)
        self.assertEqual(self.calcular(), esperado)
        self.assertEqual(self.calcular(), esperado)

    def test_no_muta_entradas(self):
        antes = copy.deepcopy((self.c, self.p)); salida = self.calcular()
        salida[0]['indice_habitual'] = 99
        self.assertEqual((self.c, self.p), antes)

    def test_sin_redondeos_intermedios(self):
        pesos = {'a': 1/3, 'b': 2/3}
        valor = indice_calorico(pesos, {'a': 101.123456789, 'b': 113.987654321}, {'a':100,'b':100})
        self.assertAlmostEqual(valor, 109.699588477, places=11)
        self.assertNotEqual(valor, round(valor, 2))

    def test_inflacion_y_puntos_porcentuales(self):
        self.assertAlmostEqual(variacion_pct(110,100),10)
        filas = variaciones(self.calcular())
        f = next(f for f in filas if f['periodo']=='2001-02' and f['ciudad']=='Iguala')
        self.assertAlmostEqual(f['inflacion_habitual_pct'], 35)
        self.assertAlmostEqual(f['inflacion_saludable_pct'], 25)
        self.assertAlmostEqual(f['brecha_inflacion_pp'], 10)
        self.assertEqual(f['cambio_margen_pp'], 0)

    def test_rezago_calendario_sin_imputacion(self):
        r = self.calcular()
        f = next(f for f in variaciones(r) if f['periodo']=='2002-02')
        self.assertIsNone(f['inflacion_habitual_pct'])
        f = next(f for f in variaciones(r, meses=12) if f['periodo']=='2002-02')
        self.assertEqual(f['inflacion_habitual_pct'], 0)
        for n in (0,-1,True,1.5):
            with self.subTest(n=n), self.assertRaises(ValueError): variaciones(r, meses=n)

    def test_variaciones_incompatibles_y_duplicadas(self):
        r = self.calcular()
        with self.assertRaises(ValueError): variaciones(r+[r[0]])
        r[0]['version'] = 'otra'
        with self.assertRaises(ValueError): variaciones(r)

    def test_extremos_rechazados(self):
        with self.assertRaises(ValueError): kilocalorias(1e308,'kg',1e308)
        with self.assertRaises(ValueError): paridad(1e308,1,1e-308,1)
        with self.assertRaises(ValueError): ponderaciones({'a':1e308,'b':1e308})
        with self.assertRaises(ValueError): variacion_pct(1e308,1e-308)


if __name__ == '__main__':
    unittest.main()
