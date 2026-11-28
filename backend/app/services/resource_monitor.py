from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _read_int(path: str) -> int | None:
    try:
        raw = Path(path).read_text(encoding="ascii").strip()
        if raw and raw != "max":
            return int(raw)
    except (OSError, ValueError):
        pass
    return None


def _memory_bytes() -> tuple[int | None, int | None, str]:
    """RAM disponible, en tenant compte des limites de conteneur Docker/cgroups."""
    host_total: int | None = None
    host_available: int | None = None
    source = "indisponible"
    try:
        import psutil  # type: ignore
        memory = psutil.virtual_memory()
        host_total, host_available, source = int(memory.total), int(memory.available), "psutil"
    except Exception:
        if os.name == "nt":
            try:
                import ctypes

                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]

                state = MEMORYSTATUSEX()
                state.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
                    host_total = int(state.ullTotalPhys)
                    host_available = int(state.ullAvailPhys)
                    source = "Windows GlobalMemoryStatusEx"
            except Exception:
                pass

        meminfo = Path("/proc/meminfo")
        if host_total is None and meminfo.exists():
            try:
                values: dict[str, int] = {}
                for line in meminfo.read_text(encoding="utf-8").splitlines():
                    key, raw = line.split(":", 1)
                    parts = raw.strip().split()
                    if parts:
                        values[key] = int(parts[0]) * 1024
                host_total = values.get("MemTotal")
                host_available = values.get("MemAvailable", values.get("MemFree"))
                source = "/proc/meminfo"
            except (ValueError, OSError):
                pass

    # cgroups v2 : les valeurs du conteneur sont plus pertinentes que la RAM hôte.
    limit = _read_int("/sys/fs/cgroup/memory.max")
    usage = _read_int("/sys/fs/cgroup/memory.current")
    if limit is not None and usage is not None and limit > 0 and (host_total is None or limit < host_total):
        return limit, max(0, limit - usage), "cgroups v2"

    # cgroups v1 : certains Docker Linux conservent cette hiérarchie.
    limit = _read_int("/sys/fs/cgroup/memory/memory.limit_in_bytes")
    usage = _read_int("/sys/fs/cgroup/memory/memory.usage_in_bytes")
    if limit is not None and usage is not None and limit > 0 and limit < 2**60 and (host_total is None or limit < host_total):
        return limit, max(0, limit - usage), "cgroups v1"

    return host_total, host_available, source


def _effective_cpu_count() -> float | None:
    available = float(os.cpu_count() or 0) or None
    # Docker/Podman peuvent limiter la CPU sans changer os.cpu_count().
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text(encoding="ascii").split()[:2]
        if quota != "max":
            quota_cores = int(quota) / int(period)
            if quota_cores > 0:
                available = min(available, quota_cores) if available else quota_cores
    except (OSError, ValueError, ZeroDivisionError):
        pass
    try:
        cpuset = Path("/sys/fs/cgroup/cpuset.cpus.effective").read_text(encoding="ascii").strip()
        count = 0
        for part in cpuset.split(","):
            if "-" in part:
                first, last = (int(item) for item in part.split("-", 1))
                count += max(0, last - first + 1)
            elif part:
                count += 1
        if count:
            available = min(available, float(count)) if available else float(count)
    except (OSError, ValueError):
        pass
    return round(available, 2) if available else None


def _cpu_name() -> str | None:
    candidates = [Path("/proc/cpuinfo")]
    for candidate in candidates:
        if candidate.exists():
            try:
                for line in candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.lower().startswith(("model name", "hardware", "processor")) and ":" in line:
                        value = line.split(":", 1)[1].strip()
                        if value:
                            return value
            except OSError:
                pass
    return platform.processor() or None


def _gpu_info() -> list[dict[str, Any]]:
    executable = shutil.which("nvidia-smi")
    if not executable:
        return []
    try:
        result = subprocess.run(
            [executable, "--query-gpu=name,memory.total,memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3, check=False,
        )
        if result.returncode != 0:
            return []
        devices = []
        for line in result.stdout.splitlines():
            fields = [field.strip() for field in line.split(",")]
            if len(fields) >= 4:
                devices.append({
                    "name": fields[0],
                    "memory_total_mb": _to_number(fields[1]),
                    "memory_free_mb": _to_number(fields[2]),
                    "utilization_percent": _to_number(fields[3]),
                    "detection_tool": "nvidia-smi",
                })
        return devices
    except (OSError, subprocess.TimeoutExpired):
        return []


def _to_number(value: str) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _recommendation(ram_available: int | None, gpus: list[dict[str, Any]]) -> dict[str, str]:
    if ram_available is None:
        return {
            "profile": "indéterminé",
            "message": "La mémoire disponible n'a pas pu être mesurée. Lance un benchmark réel avant de choisir un modèle.",
        }
    available_gb = ram_available / (1024 ** 3)
    if available_gb < 6:
        profile = "ressources très limitées"
        message = "Privilégier un petit modèle quantifié (environ 1B à 3B). Un modèle 8B risque de manquer de mémoire ou de devenir très lent."
    elif available_gb < 12:
        profile = "ressources intermédiaires"
        message = "Tester d'abord un modèle quantifié de petite ou moyenne taille. Un 8B peut fonctionner selon la quantification et les applications ouvertes, mais doit être mesuré."
    else:
        profile = "ressources plus confortables"
        message = "Un modèle quantifié de taille moyenne peut être testé. La mémoire réellement libre, le contexte et les autres applications restent déterminants."
    if not gpus:
        message += " Aucun GPU NVIDIA n'a été détecté par nvidia-smi ; l'inférence peut s'effectuer sur CPU ou sur un autre accélérateur non détecté."
    return {"profile": profile, "message": message}


def get_resource_report() -> dict[str, Any]:
    total, available, source = _memory_bytes()
    try:
        disk = shutil.disk_usage(Path.cwd())
        disk_info = {
            "total_bytes": disk.total,
            "free_bytes": disk.free,
            "used_bytes": disk.used,
        }
    except OSError:
        disk_info = {"total_bytes": None, "free_bytes": None, "used_bytes": None}

    gpus = _gpu_info()
    cpu_count = _effective_cpu_count()
    return {
        "platform": platform.platform(),
        "system": platform.system(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "cpu": {
            "name": _cpu_name(),
            "logical_cores": cpu_count,
            "reported_by": "os/cgroups (quota et cpuset si disponibles)",
        },
        "memory": {
            "total_bytes": total,
            "available_bytes": available,
            "used_bytes": (total - available) if total is not None and available is not None else None,
            "measurement_source": source,
        },
        "disk": disk_info,
        "gpus": gpus,
        "recommendation": _recommendation(available, gpus),
        "limitations": [
            "Le diagnostic matériel est une photographie au moment de la mesure.",
            "La recommandation est indicative ; seul un benchmark avec le modèle choisi valide les performances réelles.",
            "La détection GPU intégrée identifie NVIDIA via nvidia-smi ; les autres accélérateurs peuvent ne pas apparaître.",
        ],
    }
