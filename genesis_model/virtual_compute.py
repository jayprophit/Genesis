"""Bounded classical simulations of ternary, quantum, and driven-spin systems.

These are educational/research models only. They are not quantum hardware,
time-crystal evidence, or an acceleration backend for Genesis inference.
"""
from __future__ import annotations

import math

import numpy as np


class TernaryProcessor:
    """Balanced-ternary integer ALU implemented with ordinary Python integers."""

    @staticmethod
    def encode(value: int) -> tuple[int, ...]:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("value must be an integer")
        if value == 0:
            return (0,)
        digits: list[int] = []
        while value:
            value, digit = divmod(value, 3)
            if digit == 2:
                digit = -1
                value += 1
            digits.append(digit)
        return tuple(reversed(digits))

    @staticmethod
    def decode(digits: tuple[int, ...] | list[int]) -> int:
        if not digits or any(
            isinstance(digit, bool) or digit not in (-1, 0, 1)
            for digit in digits
        ):
            raise ValueError("balanced ternary digits must be a non-empty sequence of -1, 0, 1")
        value = 0
        for digit in digits:
            value = value * 3 + digit
        return value

    @classmethod
    def add(cls, left: int, right: int) -> tuple[int, ...]:
        return cls.encode(cls.decode(cls.encode(left)) + cls.decode(cls.encode(right)))

    @classmethod
    def multiply(cls, left: int, right: int) -> tuple[int, ...]:
        return cls.encode(cls.decode(cls.encode(left)) * cls.decode(cls.encode(right)))


class VirtualQuantumProcessor:
    """Small state-vector simulator; qubit 0 is the least-significant bit."""

    def __init__(self, n_qubits: int = 1) -> None:
        if isinstance(n_qubits, bool) or not isinstance(n_qubits, int) or not 1 <= n_qubits <= 12:
            raise ValueError("n_qubits must be an integer in 1..12")
        self.n_qubits = n_qubits
        self.state = np.zeros(1 << n_qubits, dtype=np.complex128)
        self.state[0] = 1.0

    def _check_qubit(self, qubit: int) -> None:
        if isinstance(qubit, bool) or not isinstance(qubit, int) or not 0 <= qubit < self.n_qubits:
            raise ValueError("qubit index out of range")

    def _apply_single(self, qubit: int, gate: np.ndarray) -> None:
        self._check_qubit(qubit)
        gate = np.asarray(gate, dtype=np.complex128)
        if gate.shape != (2, 2) or not np.allclose(
            gate.conj().T @ gate, np.eye(2), atol=1e-10
        ):
            raise ValueError("gate must be a 2x2 unitary matrix")
        indices = np.arange(self.state.size)
        zero = indices[(indices & (1 << qubit)) == 0]
        one = zero | (1 << qubit)
        a = self.state[zero].copy()
        b = self.state[one].copy()
        self.state[zero] = gate[0, 0] * a + gate[0, 1] * b
        self.state[one] = gate[1, 0] * a + gate[1, 1] * b

    def h(self, qubit: int) -> None:
        self._apply_single(qubit, np.array([[1, 1], [1, -1]]) / math.sqrt(2))

    def x(self, qubit: int) -> None:
        self._apply_single(qubit, np.array([[0, 1], [1, 0]]))

    def z(self, qubit: int) -> None:
        self._apply_single(qubit, np.diag([1, -1]))

    def rx(self, qubit: int, angle: float) -> None:
        if not math.isfinite(angle):
            raise ValueError("rotation angle must be finite")
        cosine = math.cos(angle / 2)
        sine = -1j * math.sin(angle / 2)
        self._apply_single(qubit, np.array([[cosine, sine], [sine, cosine]]))

    def cnot(self, control: int, target: int) -> None:
        self._check_qubit(control)
        self._check_qubit(target)
        if control == target:
            raise ValueError("control and target qubits must differ")
        indices = np.arange(self.state.size)
        swap = indices[
            (((indices >> control) & 1) == 1)
            & (((indices >> target) & 1) == 0)
        ]
        partners = swap | (1 << target)
        values = self.state[swap].copy()
        self.state[swap] = self.state[partners]
        self.state[partners] = values

    def zz_phase(self, left: int, right: int, angle: float) -> None:
        self._check_qubit(left)
        self._check_qubit(right)
        if left == right or not math.isfinite(angle):
            raise ValueError("distinct qubits and a finite angle are required")
        indices = np.arange(self.state.size)
        z_left = 1 - 2 * ((indices >> left) & 1)
        z_right = 1 - 2 * ((indices >> right) & 1)
        self.state *= np.exp(-1j * angle * z_left * z_right)

    def expectation_z(self, qubit: int) -> float:
        self._check_qubit(qubit)
        indices = np.arange(self.state.size)
        signs = 1 - 2 * ((indices >> qubit) & 1)
        return float(np.sum(np.abs(self.state) ** 2 * signs).real)

    def measure(self, qubit: int, *, seed: int | None = None) -> int:
        self._check_qubit(qubit)
        probabilities = np.abs(self.state) ** 2
        p_one = float(probabilities[((np.arange(self.state.size) >> qubit) & 1) == 1].sum())
        outcome = int(np.random.default_rng(seed).random() < p_one)
        indices = np.arange(self.state.size)
        keep = ((indices >> qubit) & 1) == outcome
        self.state[~keep] = 0
        norm = np.linalg.norm(self.state)
        if norm == 0:
            raise RuntimeError("measurement collapsed to a zero-norm state")
        self.state /= norm
        return outcome

    def sample(self, shots: int = 1, *, seed: int | None = None) -> list[str]:
        if isinstance(shots, bool) or not isinstance(shots, int) or not 1 <= shots <= 100_000:
            raise ValueError("shots must be an integer in 1..100000")
        probabilities = np.abs(self.state) ** 2
        probabilities = probabilities / probabilities.sum()
        outcomes = np.random.default_rng(seed).choice(
            self.state.size, size=shots, p=probabilities
        )
        return [
            format(int(outcome), f"0{self.n_qubits}b")
            for outcome in outcomes
        ]


class FloquetTimeCrystalToy:
    """Finite driven-spin toy exposing period-doubling diagnostics only."""

    def __init__(
        self,
        n_spins: int = 4,
        *,
        coupling: float = 0.2,
        pulse_error: float = 0.0,
    ) -> None:
        if isinstance(n_spins, bool) or not isinstance(n_spins, int) or not 1 <= n_spins <= 10:
            raise ValueError("n_spins must be an integer in 1..10")
        if not math.isfinite(coupling) or not math.isfinite(pulse_error):
            raise ValueError("coupling and pulse_error must be finite")
        self.n_spins = n_spins
        self.coupling = coupling
        self.pulse_error = pulse_error
        self.processor = VirtualQuantumProcessor(n_spins)

    def step(self) -> float:
        for qubit in range(self.n_spins):
            self.processor.rx(qubit, math.pi + self.pulse_error)
        for qubit in range(self.n_spins - 1):
            self.processor.zz_phase(qubit, qubit + 1, self.coupling)
        return sum(
            self.processor.expectation_z(qubit)
            for qubit in range(self.n_spins)
        ) / self.n_spins

    def run(self, periods: int) -> list[float]:
        if isinstance(periods, bool) or not isinstance(periods, int) or not 1 <= periods <= 1000:
            raise ValueError("periods must be an integer in 1..1000")
        return [self.step() for _ in range(periods)]

    @staticmethod
    def subharmonic_score(signal: list[float]) -> float:
        if len(signal) < 2 or any(not math.isfinite(value) for value in signal):
            raise ValueError("signal must contain at least two finite samples")
        return sum(-signal[i] * signal[i - 1] for i in range(1, len(signal))) / (len(signal) - 1)
