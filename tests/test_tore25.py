import unittest
import tore25


class Modelltest(unittest.TestCase):
    def test_keine_zukunft(self):
        alt = [(0.7, 0), (0.8, 1)]
        _, a = tore25.pruefen({"a":alt,"b":[(0.75,1)]})
        _, b = tore25.pruefen({"a":alt,"b":[(0.75,0)],"c":alt})
        self.assertAlmostEqual(a[0]["neu"],b[0]["neu"])
        self.assertEqual(len(a),1)

    def test_keine_inverse_steigung(self):
        m = tore25.lernen([(0.65,1),(0.85,0)])
        self.assertEqual(tore25.anwenden(0.9,m),0.5)
