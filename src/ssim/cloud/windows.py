"""Ends a program on Windows with all it started, which has no process groups. Only Windows can import this."""

import ctypes
import subprocess
import weakref
from ctypes import wintypes

LIMITS, KILL_ON_CLOSE = 9, 0x2000


class _Basic(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", wintypes.DWORD), ("least_memory", ctypes.c_size_t), ("most_memory", ctypes.c_size_t),
                ("processes", wintypes.DWORD), ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD)]


class _Limits(ctypes.Structure):
    _fields_ = [("basic", _Basic), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                ("most_process_memory", ctypes.c_size_t), ("most_job_memory", ctypes.c_size_t)]


_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateJobObjectW.argtypes, _kernel.CreateJobObjectW.restype = [wintypes.LPVOID, wintypes.LPCWSTR], wintypes.HANDLE
_kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
_kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]


class Job:
    """Holds a program and all it starts from now on. Windows ends them too when this program ends, however it does."""

    def __init__(self, process: subprocess.Popen) -> None:
        self.process, self._handle = process, _kernel.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        weakref.finalize(self, _kernel.CloseHandle, self._handle)
        limits = _Limits()
        limits.basic.flags = KILL_ON_CLOSE
        _kernel.SetInformationJobObject(self._handle, LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
        # Fails for a program that is already over, which is fine.
        _kernel.AssignProcessToJobObject(self._handle, int(process._handle))

    def kill(self) -> None:
        _kernel.TerminateJobObject(self._handle, 1)
        self.process.kill()
