"""Tests for the AirSim bridge and LoopRunner (no real simulator)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from airsim_plan.bridge import AirSimBridge, LoopRunner, LoopRunnerError
from airsim_plan.bridge.loop_runner import LoopRunner as LR
from airsim_plan.missions import load_manifest


GOOD_MANIFEST = {
    "mission_id": "PERIMETER_NORTH_01",
    "summary": "x",
    "waypoints": [
        {"x": 0, "y": 50, "z": -10},
        {"x": 50, "y": 100, "z": -10},
    ],
}


from airsim_plan.bridge import BridgeError

def test_bridge_dry_run_takeoff(monkeypatch: pytest.MonkeyPatch) -> None:
    # Simulador ausente, con un cliente falso: el test nunca debe hablar con
    # un AirSim real (si estuviera abierto, armaria y despegaria el dron).
    from airsim_plan.bridge import airsim_bridge

    client = MagicMock()
    client.confirmConnection.side_effect = ConnectionRefusedError("no simulator")
    fake_airsim = MagicMock()
    fake_airsim.MultirotorClient.return_value = client
    monkeypatch.setattr(airsim_bridge, "airsim", fake_airsim)

    bridge = AirSimBridge()
    with pytest.raises(BridgeError):
        bridge.hand_off(altitude=-5.0)
    bridge.disconnect()
    client.armDisarm.assert_not_called()
    client.takeoffAsync.assert_not_called()


def test_bridge_without_airsim_package(monkeypatch: pytest.MonkeyPatch) -> None:
    from airsim_plan.bridge import airsim_bridge

    monkeypatch.setattr(airsim_bridge, "airsim", None)
    with pytest.raises(BridgeError, match="not installed"):
        AirSimBridge().hand_off(altitude=-5.0)


def test_bridge_initial_state_shape() -> None:
    manifest = load_manifest(
        Path(__file__).resolve().parent.parent / "missions" / "flightplans" / "perimeter_north_01.json"
    )

    runner = LoopRunner(manifest)
    state = runner.build_initial_state()
    assert state["mission_id"] == "PERIMETER_NORTH_01"
    assert len(state["waypoints"]) == 7


def test_loop_runner_handles_missing_package(monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = load_manifest(
        Path(__file__).resolve().parent.parent / "missions" / "flightplans" / "perimeter_north_01.json"
    )
    runner = LoopRunner(manifest)

    # Forzar que falle el import.
    import builtins

    orig_import = builtins.__import__

    def fake_import(name, *args, **kwargs):  # noqa: ANN001
        if name == LR.LOOP_PACKAGE:
            raise ImportError("synthetic failure")
        return orig_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(LoopRunnerError):
        runner._run_in_process({"mission_id": manifest.mission_id})


def test_loop_runner_invokes_graph_then_returns(monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = load_manifest(
        Path(__file__).resolve().parent.parent / "missions" / "flightplans" / "perimeter_north_01.json"
    )
    runner = LoopRunner(manifest)

    fake_module = MagicMock()
    fake_graph = MagicMock()

    calls = {"n": 0}

    def invoke(state):  # noqa: ANN001
        calls["n"] += 1
        # Primer llamado: mantener rumbo. Segundo llamado: RTL -> el loop debe salir.
        if calls["n"] == 2:
            return {
                "next_action": "RETURN_TO_LAUNCH",
                "velocity_command": {},
                "route": "deliberative",
            }
        return {
            "next_action": "MANTENER_RUMBO",
            "velocity_command": {},
            "route": "reactive",
        }

    fake_graph.invoke.side_effect = invoke
    fake_module.compile_workflow.return_value = fake_graph
    monkeypatch.setitem(__import__("sys").modules, LR.LOOP_PACKAGE, fake_module)

    # Reemplazar el bridge para no hablar de verdad con AirSim.
    bridge = MagicMock()
    bridge.hand_off.return_value = True
    bridge.land.return_value = True
    runner._bridge = bridge

    runner._run_in_process(
        {
            "mission_id": manifest.mission_id,
            "waypoints": [w.model_dump() for w in manifest.waypoints],
        }
    )
    assert calls["n"] == 2
    # El runner se corrió vía _run_in_process directamente, así que el bridge
    # solo se consulta a través del entrypoint explícito run(). Verificar que
    # el mock del grafo y del bridge quedaron intactos por lo demás.
    bridge.hand_off.assert_not_called()
    bridge.land.assert_not_called()


def test_loop_runner_run_calls_bridge_then_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = load_manifest(
        Path(__file__).resolve().parent.parent / "missions" / "flightplans" / "perimeter_north_01.json"
    )
    runner = LoopRunner(manifest)

    fake_module = MagicMock()
    fake_graph = MagicMock()

    calls = {"n": 0}

    def invoke(state):  # noqa: ANN001
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "next_action": "RETURN_TO_LAUNCH",
                "velocity_command": {},
                "route": "deliberative",
            }
        raise AssertionError("should not be called more than once")

    fake_graph.invoke.side_effect = invoke
    fake_module.compile_workflow.return_value = fake_graph
    monkeypatch.setitem(__import__("sys").modules, LR.LOOP_PACKAGE, fake_module)

    bridge = MagicMock()
    bridge.hand_off.return_value = True
    bridge.land.return_value = True
    runner._bridge = bridge

    runner.run()
    bridge.hand_off.assert_called_once()
    bridge.land.assert_called_once()
    assert calls["n"] == 1


def test_subprocess_output_with_progress_bar_chars(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys) -> None:
    """La barra de "Loading weights" (U+258D, U+258F) no se decodifica en cp1252: antes cortaba el
    reenvio y run() aterrizaba el dron en pleno vuelo. Debe reenviarse sin error."""
    from airsim_plan.config import Settings

    monkeypatch.setenv("MISSION_DIR", str(tmp_path))
    script = tmp_path / "fake_loop.py"
    script.write_text(
        "import sys\n"
        "sys.stdout.write('Loading weights: 14%|\\u2588\\u258d   | 39/287\\n')\n"
        "sys.stdout.write('Loading weights: 15%|\\u2588\\u258f   | 43/287\\n')\n"
        "print('Mision completada')\n",
        encoding="utf-8",
    )
    manifest = load_manifest(
        Path(__file__).resolve().parent.parent / "missions" / "flightplans" / "perimeter_north_01.json"
    )
    runner = LoopRunner(manifest, settings=Settings(), loop_path=script, bridge=MagicMock())
    runner._run_as_subprocess({})
    out = capsys.readouterr().out
    assert "Mision completada" in out
    assert "39/287" in out and "43/287" in out


def _subprocess_runner(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, body: str):
    from airsim_plan.config import Settings

    monkeypatch.setenv("MISSION_DIR", str(tmp_path))
    script = tmp_path / "fake_loop.py"
    script.write_text(body, encoding="utf-8")
    manifest = load_manifest(
        Path(__file__).resolve().parent.parent / "missions" / "flightplans" / "perimeter_north_01.json"
    )
    bridge = MagicMock()
    return LoopRunner(manifest, settings=Settings(), loop_path=script, bridge=bridge), bridge


def test_stop_reaches_subprocess_loop_via_stop_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """WebDCS no puede cambiar el entorno del lazo: stop() debe llegarle por el archivo de detencion."""
    import threading
    import time

    runner, bridge = _subprocess_runner(monkeypatch, tmp_path, (
        "import os, time\n"
        "f = os.environ['AIRSIM_PLAN_STOP_FILE']\n"
        "for _ in range(300):\n"
        "    if os.path.exists(f):\n"
        "        print('detenido'); raise SystemExit(0)\n"
        "    time.sleep(0.05)\n"
        "raise SystemExit(3)\n"
    ))
    assert runner.is_running  # pendiente de lanzamiento: ya cuenta como en vuelo
    t = threading.Thread(target=runner.run)
    t.start()
    for _ in range(100):
        if runner._process is not None:
            break
        time.sleep(0.05)
    assert runner.is_running
    runner.stop(grace_s=10)
    t.join(timeout=15)
    assert not t.is_alive() and not runner.is_running
    # El lazo termino bien (aterrizo por su cuenta): el runner no vuelve a pedir aterrizaje.
    bridge.land.assert_not_called()
    bridge.disconnect.assert_called_once()


def test_stop_terminates_loop_that_ignores_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import threading
    import time

    runner, bridge = _subprocess_runner(monkeypatch, tmp_path, "import time\ntime.sleep(60)\n")
    t = threading.Thread(target=lambda: pytest.raises(LoopRunnerError, runner.run))
    t.start()
    for _ in range(100):
        if runner._process is not None:
            break
        time.sleep(0.05)
    runner.stop(grace_s=0.5)
    t.join(timeout=15)
    assert not t.is_alive() and not runner.is_running
    # El lazo no termino bien: el runner intenta aterrizar el dron.
    bridge.land.assert_called_once()


def _runner_with_finalizer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, exit_code: int, viewer: bool):
    """Lazo falso que anuncia su corrida como main.py, mas un finalize_run.py falso al lado."""
    run_dir = tmp_path / "runs" / "RUN-1"
    body = (
        "import sys\n"
        "from pathlib import Path\n"
        f"d = Path(r'{run_dir}')\n"
        "d.mkdir(parents=True)\n"
        "(d / 'RUN-1.jsonl').write_text('{}', encoding='utf-8')\n"
        "(d / 'RUN-1.webm').write_bytes(b'x')\n"
        f"if {viewer!r}: (d / 'RUN-1.viewer.html').write_text('v', encoding='utf-8')\n"
        "print(f'[FlightLogger] Telemetria de esta corrida en {d / \"RUN-1.jsonl\"} (y otro.csv para inspeccion).')\n"
        f"raise SystemExit({exit_code})\n"
    )
    runner, bridge = _subprocess_runner(monkeypatch, tmp_path, body)
    experiments = tmp_path / "experiments"
    experiments.mkdir()
    (experiments / "finalize_run.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "(Path(sys.argv[1]) / 'finalized.txt').write_text('ok', encoding='utf-8')\n",
        encoding="utf-8",
    )
    return runner, run_dir


def test_failed_loop_run_is_finalized(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Si el lazo termina mal no escribe el visor: el runner cierra la corrida con finalize_run.py."""
    runner, run_dir = _runner_with_finalizer(monkeypatch, tmp_path, exit_code=1, viewer=False)
    with pytest.raises(LoopRunnerError):
        runner.run()
    assert (run_dir / "finalized.txt").exists()


def test_clean_loop_run_is_not_finalized_again(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    runner, run_dir = _runner_with_finalizer(monkeypatch, tmp_path, exit_code=0, viewer=True)
    runner.run()
    assert not (run_dir / "finalized.txt").exists()
