"""Ties every program the app starts to the app's own life (Windows job object).

Killing only the Python process (Task Manager, a crash) runs no cleanup code, so FFmpeg, yt-dlp
or the speech process would keep running. A job object with "kill on close" is closed by Windows
itself when the last handle goes, which is when this process ends, however it ends.
"""

from __future__ import annotations

import ctypes
import logging
import sys

logger = logging.getLogger(__name__)

_EXTENDED_LIMIT_INFORMATION = 9
_LIMIT_BREAKAWAY_OK = 0x00000800
_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
# Start flag of a program that must outlive the app (for example Explorer).
BREAKAWAY_FROM_JOB = 0x01000000


class _BasicLimits(ctypes.Structure):
    """`JOBOBJECT_BASIC_LIMIT_INFORMATION` of the Windows API."""

    _fields_ = (
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    )


class _IoCounters(ctypes.Structure):
    """`IO_COUNTERS` of the Windows API."""

    _fields_ = tuple(
        (name, ctypes.c_uint64)
        for name in (
            "ReadOperationCount",
            "WriteOperationCount",
            "OtherOperationCount",
            "ReadTransferCount",
            "WriteTransferCount",
            "OtherTransferCount",
        )
    )


class _ExtendedLimits(ctypes.Structure):
    """`JOBOBJECT_EXTENDED_LIMIT_INFORMATION` of the Windows API."""

    _fields_ = (
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    )


# Kept open on purpose until the process ends: closing it kills everything in the job.
_job_handle: int | None = None


def end_children_with_this_process() -> bool:
    """Put this process into a kill-on-close job; every program it starts joins that job.

    Call once, at the start of the server. Returns False (and logs why) when Windows refuses,
    and on other systems.
    """
    global _job_handle
    if sys.platform != "win32":
        return False
    if _job_handle is not None:
        return True
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p)
    kernel.SetInformationJobObject.argtypes = (
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_uint32,
    )
    kernel.AssignProcessToJobObject.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    handle = kernel.CreateJobObjectW(None, None)
    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = _LIMIT_KILL_ON_JOB_CLOSE | _LIMIT_BREAKAWAY_OK
    ready = bool(handle) and bool(
        kernel.SetInformationJobObject(
            handle, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)
        )
    )
    if not ready or not kernel.AssignProcessToJobObject(handle, kernel.GetCurrentProcess()):
        logger.warning(
            "Programs started by the app may keep running if it is killed (Windows error %s).",
            ctypes.get_last_error(),
        )
        if handle:
            kernel.CloseHandle(handle)
        return False
    _job_handle = handle
    return True
