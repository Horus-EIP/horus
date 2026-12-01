from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import hardware  # noqa: E402
import horus_install  # noqa: E402
import profiles  # noqa: E402
import unsupported  # noqa: E402
from common import Log, Result  # noqa: E402

try:
    import yaml
except ImportError:
    yaml = None

REPO = Path(__file__).resolve().parents[2]
GIB = 1024**3
GPU_PROFILES = [name for name in profiles.PROFILE_ORDER if profiles.get(name).runs_vllm]
CPU_PROFILES = [name for name in profiles.PROFILE_ORDER if profiles.is_cpu_profile(name)]


def gpu_probe(
    capability: str | None,
    vram: float = 11,
    ram: float = 32,
    name: str = "NVIDIA GeForce RTX 2080 Ti",
) -> dict:
    return {
        "os": {"system": "Linux", "machine": "x86_64", "platform": "linux"},
        "cpu": {"physical_cores": 8, "avx2": True},
        "memory": {"total_bytes": int(ram * GIB)},
        "docker": {"mem_total_bytes": int(ram * GIB)},
        "gpu": {
            "vendor": "nvidia",
            "name": name,
            "vram_bytes": int(vram * GIB),
            "compute_capability": capability,
        },
        "docker_gpu_test": {"usable": True, "skipped_reason": None},
        "cuda_usable_in_docker": True,
    }


def nvidia_smi(answers: dict[str, Result]):
    def run(cmd, log, timeout=None, **kwargs):
        query = next(arg for arg in cmd if arg.startswith("--query-gpu="))
        return answers[query.split("=", 1)[1]]

    return run


class HostProbe(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.log = Log(Path(self._tmp.name) / "log.txt")
        self.addCleanup(self.log.close, 0)

    def detect(self, answers: dict[str, Result]) -> dict:
        with (
            mock.patch.object(hardware.shutil, "which", return_value="nvidia-smi"),
            mock.patch.object(hardware, "run", side_effect=nvidia_smi(answers)),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            return hardware.detect_gpu_host(self.log, {"system": "Windows"})

    def test_the_compute_capability_of_the_card_is_read(self):
        gpu = self.detect(
            {
                "name,memory.total": Result(0, "NVIDIA GeForce RTX 2080 Ti, 11264 MiB\n", ""),
                "driver_version": Result(0, "610.88\n", ""),
                "compute_cap": Result(0, "7.5\n", ""),
            }
        )
        self.assertEqual(gpu["compute_capability"], "7.5")
        self.assertEqual(gpu["gpus"][0]["compute_capability"], "7.5")

    def test_the_largest_card_gives_the_compute_capability(self):
        gpu = self.detect(
            {
                "name,memory.total": Result(
                    0, "NVIDIA GeForce GTX 1060, 6144 MiB\nNVIDIA GeForce RTX 3090, 24576 MiB\n", ""
                ),
                "driver_version": Result(0, "610.88\n610.88\n", ""),
                "compute_cap": Result(0, "6.1\n8.6\n", ""),
            }
        )
        self.assertEqual(gpu["name"], "NVIDIA GeForce RTX 3090")
        self.assertEqual(gpu["compute_capability"], "8.6")

    def test_a_driver_that_cannot_answer_leaves_it_unknown(self):
        gpu = self.detect(
            {
                "name,memory.total": Result(0, "NVIDIA GeForce GTX 1080, 8192 MiB\n", ""),
                "driver_version": Result(0, "470.00\n", ""),
                "compute_cap": Result(2, "", 'Field "compute_cap" is not a valid field to query.'),
            }
        )
        self.assertEqual(gpu["vendor"], "nvidia")
        self.assertEqual(gpu["vram_bytes"], 8192 * 1024**2)
        self.assertIsNone(gpu["compute_capability"])

    def test_an_unreadable_value_is_unknown(self):
        gpu = self.detect(
            {
                "name,memory.total": Result(0, "NVIDIA GeForce RTX 4070, 12282 MiB\n", ""),
                "driver_version": Result(0, "610.88\n", ""),
                "compute_cap": Result(0, "[N/A]\n", ""),
            }
        )
        self.assertIsNone(gpu["compute_capability"])


class ProfileChoice(unittest.TestCase):
    def test_a_card_older_than_turing_is_not_used(self):
        name, reasons = profiles.select_profile(
            gpu_probe("6.1", vram=8, name="NVIDIA GeForce GTX 1070")
        )
        self.assertEqual(name, "cpu-standard")
        joined = " ".join(reasons)
        self.assertIn("NVIDIA GeForce GTX 1070 has compute capability 6.1", joined)
        self.assertIn("7.5 (RTX 20-series) and newer", joined)

    def test_an_old_card_on_a_small_machine_takes_the_memory_path(self):
        probe = gpu_probe("6.1", vram=6, ram=8, name="NVIDIA GeForce GTX 1060 6GB")
        self.assertEqual(profiles.select_profile(probe)[0], profiles.NOT_SUPPORTED)
        detail = " ".join(unsupported.refusal(probe).detail.split())
        self.assertIn("compute capability 6.1", detail)
        self.assertNotIn("of VRAM is under", detail)

    def test_turing_and_newer_cards_keep_their_gpu_profile(self):
        for capability in ("7.5", "8.6", "8.9", "12.0"):
            with self.subTest(capability):
                self.assertEqual(profiles.select_profile(gpu_probe(capability))[0], "gpu-16g")

    def test_an_unknown_compute_capability_changes_nothing(self):
        for capability in (None, "", "N/A"):
            with self.subTest(capability):
                self.assertEqual(profiles.select_profile(gpu_probe(capability))[0], "gpu-16g")


class AttentionBackend(unittest.TestCase):
    def backend(self, profile: str, probe: dict | None) -> str | None:
        return profiles.env_for(profile, probe).get(profiles.ATTENTION_BACKEND_KEY)

    def test_a_turing_card_gets_the_triton_backend(self):
        for name in GPU_PROFILES:
            with self.subTest(name):
                self.assertEqual(self.backend(name, gpu_probe("7.5")), "TRITON_ATTN")

    def test_ampere_and_newer_cards_let_vllm_choose(self):
        for capability in ("8.0", "8.6", "8.9", "9.0", "12.0"):
            with self.subTest(capability):
                self.assertEqual(self.backend("gpu-8g", gpu_probe(capability)), "auto")

    def test_an_unknown_compute_capability_lets_vllm_choose(self):
        self.assertEqual(self.backend("gpu-8g", gpu_probe(None)), "auto")
        self.assertEqual(self.backend("gpu-8g", None), "auto")

    def test_cpu_and_mock_profiles_write_no_backend(self):
        for name in [*CPU_PROFILES, profiles.MOCK_PROFILE]:
            with self.subTest(name):
                self.assertIsNone(self.backend(name, gpu_probe("7.5")))

    def test_the_backend_is_managed_so_a_cpu_reinstall_deactivates_it(self):
        self.assertIn(profiles.ATTENTION_BACKEND_KEY, profiles.MANAGED_KEYS)

    def test_the_triton_choice_is_derived_and_explained(self):
        provenance = profiles.provenance_for("gpu-16g", gpu_probe("7.5"))
        setting = provenance[profiles.ATTENTION_BACKEND_KEY]
        self.assertEqual(setting["provenance"], profiles.DERIVED)
        self.assertIn("compute capability 7.5", setting["why"])


class SimulatedMachines(unittest.TestCase):
    def test_an_rtx_2080_ti_gets_a_gpu_profile_with_the_triton_backend(self):
        probe = dict(horus_install.SIMULATIONS["nvidia-turing-11gb"])
        name, _ = profiles.select_profile(probe)
        self.assertEqual(name, "gpu-16g")
        self.assertEqual(
            profiles.env_for(name, probe)[profiles.ATTENTION_BACKEND_KEY], "TRITON_ATTN"
        )

    def test_a_gtx_1070_runs_on_the_cpu(self):
        probe = dict(horus_install.SIMULATIONS["nvidia-pascal-8gb"])
        self.assertEqual(profiles.select_profile(probe)[0], "cpu-standard")

    def test_the_rtx_40_machines_let_vllm_choose(self):
        for simulation in ("nvidia-8gb", "nvidia-16gb", "nvidia-24gb"):
            with self.subTest(simulation):
                probe = dict(horus_install.SIMULATIONS[simulation])
                name, _ = profiles.select_profile(probe)
                self.assertEqual(
                    profiles.env_for(name, probe)[profiles.ATTENTION_BACKEND_KEY], "auto"
                )


@unittest.skipUnless(yaml is not None, "needs PyYAML to read the compose file")
class ComposePassesTheBackend(unittest.TestCase):
    def setUp(self) -> None:
        compose = yaml.safe_load(
            (REPO / "src" / "infra" / "docker-compose.yml").read_text(encoding="utf-8")
        )
        self.vllm = compose["services"]["vllm"]

    def test_the_backend_goes_on_the_command_line_and_defaults_to_auto(self):
        command = self.vllm["command"]
        position = command.index("--attention-config")
        self.assertEqual(
            command[position + 1],
            '{"backend": "${' + profiles.ATTENTION_BACKEND_KEY + ':-auto}"}',
        )

    def test_the_variable_vllm_ignores_is_gone(self):
        names = [entry.split("=", 1)[0] for entry in self.vllm["environment"]]
        self.assertNotIn("VLLM_ATTENTION_BACKEND", names)


if __name__ == "__main__":
    unittest.main()
