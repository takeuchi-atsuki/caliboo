"""Ollama と子 runner を合計 8 GB の Windows ジョブで実行する。"""

import argparse
from contextlib import ExitStack
import os
import shutil
import subprocess
import sys

import pywintypes
import win32api
import win32event
import win32job
import win32process
import winerror


JOB_NAME = r"Local\CalibooStrengthOllama"
COMMIT_LIMIT_BYTES = 8_000_000_000


def serve(executable: str) -> int:
    environment = {
        **os.environ,
        "OLLAMA_HOST": "127.0.0.1:11434",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_CONTEXT_LENGTH": "8192",
        "OLLAMA_NO_CLOUD": "1",
    }
    with ExitStack() as handles:
        job = win32job.CreateJobObject(None, JOB_NAME)
        already_running = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS
        handles.callback(job.Close)
        if already_running:
            raise RuntimeError(f"同名のジョブが使用中です: {JOB_NAME}")
        info_class = win32job.JobObjectExtendedLimitInformation
        limits = win32job.QueryInformationJobObject(job, info_class)
        limits["BasicLimitInformation"]["LimitFlags"] = (
            win32job.JOB_OBJECT_LIMIT_JOB_MEMORY | win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )
        limits["JobMemoryLimit"] = COMMIT_LIMIT_BYTES
        win32job.SetInformationJobObject(job, info_class, limits)

        # !NOTE: runner が生成される前に制限を適用するため、一時停止した状態で登録する。
        process, thread, pid, _thread_id = win32process.CreateProcess(
            executable, subprocess.list2cmdline([executable, "serve"]),
            None, None, False,
            win32process.CREATE_SUSPENDED | win32process.CREATE_UNICODE_ENVIRONMENT,
            environment, None, win32process.STARTUPINFO(),
        )
        handles.callback(process.Close)
        handles.callback(thread.Close)
        try:
            win32job.AssignProcessToJobObject(job, process)
        except BaseException:
            win32process.TerminateProcess(process, 1)
            raise
        handles.callback(win32job.TerminateJobObject, job, 1)
        win32process.ResumeThread(thread)
        print(f"Ollama PID {pid} | {JOB_NAME} | commit 上限 {COMMIT_LIMIT_BYTES:,} bytes", flush=True)
        # 有限の待ち時間を使い、Ctrl+C を Python 側でも処理できるようにする。
        while win32event.WaitForSingleObject(process, 250) == win32event.WAIT_TIMEOUT:
            pass
        return win32process.GetExitCodeProcess(process)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", default="ollama", help="ollama.exe のパス（既定は PATH 上の ollama）")
    executable = shutil.which(parser.parse_args().ollama)
    if executable is None:
        parser.error("ollama.exe が見つかりません。--ollama でパスを指定してください。")
    try:
        return serve(executable)
    except KeyboardInterrupt:
        return 130
    except (RuntimeError, pywintypes.error) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
