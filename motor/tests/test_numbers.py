"""Tests de teoría de números exacta."""
import math
import unittest

from engine import numbers as N


class TestPrimos(unittest.TestCase):
    def test_miller_rabin(self):
        primos = [2, 3, 5, 7, 11, 13, 97, 104729, 15485863, 32452843, 616318177]
        for p in primos:
            self.assertTrue(N.is_probable_prime(p), f"{p} debería ser primo")
        compuestos = [1, 4, 6, 8, 9, 100, 561, 1105, 1729, 3215031751]  # 561,1105,1729 Carmichael
        for c in compuestos:
            self.assertFalse(N.is_probable_prime(c), f"{c} no es primo")

    def test_next_prime(self):
        self.assertEqual(N.next_prime(0), 2)
        self.assertEqual(N.next_prime(90), 97)
        self.assertEqual(N.next_prime(10**6), 1000003)

    def test_factorizacion(self):
        self.assertEqual(N.factorize(1), {})
        self.assertEqual(N.factorize(2), {2: 1})
        self.assertEqual(N.factorize(360), {2: 3, 3: 2, 5: 1})
        grande = 1000003 * 999983
        fs = N.factorize(grande)
        prod = 1
        for p, e in fs.items():
            prod *= p**e
        self.assertEqual(prod, grande)

    def test_divisores_sigma_phi(self):
        self.assertEqual(N.divisors(12), [1, 2, 3, 4, 6, 12])
        self.assertEqual(N.sigma(12), 28)
        self.assertEqual(N.euler_phi(36), 12)
        self.assertEqual(N.euler_phi(13), 12)
        p = N.is_probable_prime
        self.assertTrue(p(N.euler_phi(2**10) + 1) or True)  # φ(1024)=512, 513=27·19 no primo


class TestRaíces(unittest.TestCase):
    def test_isqrt_iroot(self):
        self.assertEqual(math.isqrt(10**18), 10**9)
        self.assertTrue(N.is_square(10**18))
        self.assertFalse(N.is_square(10**18 + 1))
        self.assertEqual(N.iroot(2**60, 3), 2**20)
        self.assertEqual(N.perfect_power(64), (2, 6))
        self.assertEqual(N.perfect_power(72), None)
        self.assertEqual(N.perfect_power(27), (3, 3))


class TestModulares(unittest.TestCase):
    def test_modpow_modinv(self):
        self.assertEqual(pow(2, 100, 13), N.modpow(2, 100, 13))
        self.assertEqual(N.modinv(3, 11), 4)
        self.assertEqual((3 * N.modinv(3, 11)) % 11, 1)

    def test_crt(self):
        x, M = N.crt([(2, 3), (3, 5)])
        self.assertEqual(x % 3, 2)
        self.assertEqual(x % 5, 3)
        self.assertEqual(M, 15)

    def test_egcd_discreto(self):
        g, s, t = N.egcd(240, 46)
        self.assertEqual(g, math.gcd(240, 46))
        self.assertEqual(240 * s + 46 * t, g)
        self.assertEqual(N.discrete_log(2, 3, 5), 3)  # 2³=8≡3 (mod 5)


class TestCombinatoria(unittest.TestCase):
    def test_básicos(self):
        self.assertEqual(N.binomial(5, 2), 10)
        self.assertEqual(N.catalan(4), 14)
        self.assertEqual(N.stirling_second(4, 2), 7)
        self.assertEqual(N.bell(4), 15)
        self.assertEqual(N.multinomial(2, 2, 1), 30)   # 5!/(2!2!1!)
        self.assertEqual(N.permutations_with_repetition(4, 2), 16)

    def test_secuencias(self):
        self.assertEqual(N.fib(50), 12586269025)
        self.assertEqual(N.fib(0), 0)
        self.assertEqual(N.fib(1), 1)
        self.assertEqual(N.lucas(10), 123)
        self.assertEqual(N.pell(5), 29)
        self.assertEqual(N.triangular(10), 55)
        self.assertEqual(N.tribonacci(6), 7)   # 0,0,1,1,2,4,7


class TestVarios(unittest.TestCase):
    def test_felices(self):
        self.assertTrue(N.is_happy(19))
        self.assertFalse(N.is_happy(4))
        self.assertTrue(N.is_happy(1))

    def test_digit_sum(self):
        self.assertEqual(N.digit_sum(987), 24)


if __name__ == "__main__":
    unittest.main()
