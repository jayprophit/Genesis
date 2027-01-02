import pytest

from genesis_model.virtual_compute import (
    FloquetTimeCrystalToy,
    TernaryProcessor,
    VirtualQuantumProcessor,
)


@pytest.mark.parametrize("value", range(-100, 101))
def test_balanced_ternary_round_trips(value):
    assert TernaryProcessor.decode(TernaryProcessor.encode(value)) == value


def test_ternary_processor_arithmetic_and_validation():
    assert TernaryProcessor.decode(TernaryProcessor.add(123, -47)) == 76
    assert TernaryProcessor.decode(TernaryProcessor.multiply(-12, 9)) == -108
    with pytest.raises(ValueError, match="digits"):
        TernaryProcessor.decode([1, 2])


def test_virtual_quantum_processor_bell_state_sampling_is_bounded():
    processor = VirtualQuantumProcessor(2)
    processor.h(0)
    processor.cnot(0, 1)
    assert processor.sample(100, seed=7) == processor.sample(100, seed=7)
    assert set(processor.sample(100, seed=7)) <= {"00", "11"}
    assert abs(processor.expectation_z(0)) < 1e-10


def test_quantum_measurement_collapses_state():
    processor = VirtualQuantumProcessor(1)
    processor.h(0)
    outcome = processor.measure(0, seed=1)
    assert outcome in (0, 1)
    assert processor.expectation_z(0) == 1.0 - 2 * outcome


def test_floquet_toy_reports_ideal_period_doubling_without_claiming_physics():
    toy = FloquetTimeCrystalToy(n_spins=4, coupling=0.2)
    signal = toy.run(8)
    assert signal == pytest.approx([-1.0, 1.0] * 4, abs=1e-10)
    assert toy.subharmonic_score(signal) == pytest.approx(1.0)


def test_virtual_processor_resource_and_parameter_bounds():
    with pytest.raises(ValueError, match="1..12"):
        VirtualQuantumProcessor(13)
    with pytest.raises(ValueError, match="qubit index"):
        VirtualQuantumProcessor(1).h(1)
    with pytest.raises(ValueError, match="periods"):
        FloquetTimeCrystalToy().run(0)
