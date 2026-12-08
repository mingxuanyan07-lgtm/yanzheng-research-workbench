"""Preparation versus proof deadlines and status/probe concurrency boundaries."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
import lean_worker as worker
import lean_service as service


class PreparationProcessTest(unittest.TestCase):
    def run_fixture(self, directory, code, *, preparation=.6, case=.15):
        return worker.bounded_process([sys.executable,"-I","-B","-c",code],
            cwd=directory,env=worker.clean_environment(),timeout_seconds=case,
            readiness_file=Path(directory)/worker.READY_FILENAME,preparation_seconds=preparation)

    def test_slow_preparation_does_not_spend_proof_budget_but_proof_is_stopped(self):
        with tempfile.TemporaryDirectory() as directory:
            code=("import sys,time,pathlib;sys.stdin.buffer.read();time.sleep(.22);"
                  f"pathlib.Path({worker.READY_FILENAME!r}).write_text({worker.READY_CONTENT!r});time.sleep(3)")
            result=self.run_fixture(directory,code)
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["timeout_phase"],"verification")
        self.assertTrue(result["case_started"])
        self.assertGreaterEqual(result["preparation_duration_ms"],200)
        self.assertLess(result["case_duration_ms"],700)
        self.assertLess(result["duration_ms"],1800)
        self.assertTrue(result["tree_termination_confirmed"])

    def test_preparation_that_never_reaches_marker_is_bounded_and_not_a_proof(self):
        with tempfile.TemporaryDirectory() as directory:
            result=self.run_fixture(directory,"import sys,time;sys.stdin.buffer.read();time.sleep(3)",preparation=.2)
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["timeout_phase"],"preparation")
        self.assertFalse(result["case_started"])
        self.assertEqual(result["case_duration_ms"],0)
        self.assertLess(result["duration_ms"],1500)

    def test_repeated_markers_do_not_extend_case_deadline(self):
        with tempfile.TemporaryDirectory() as directory:
            code=("import sys,time,pathlib;sys.stdin.buffer.read();"
                  f"p=pathlib.Path({worker.READY_FILENAME!r});"
                  f"[(p.write_text({worker.READY_CONTENT!r}),time.sleep(.03)) for _ in range(100)]")
            result=self.run_fixture(directory,code)
        self.assertEqual(result["timeout_phase"],"verification")
        self.assertLess(result["case_duration_ms"],700)

    def test_stale_or_outside_marker_is_rejected_before_spawn(self):
        with tempfile.TemporaryDirectory() as directory:
            marker=Path(directory)/worker.READY_FILENAME
            marker.write_text(worker.READY_CONTENT)
            with patch.object(worker.subprocess,"Popen") as spawn:
                with self.assertRaises(ValueError):self.run_fixture(directory,"")
                with self.assertRaises(ValueError):
                    worker.bounded_process(["never"],cwd=directory,env={},timeout_seconds=.1,
                        readiness_file=Path(directory).parent/worker.READY_FILENAME,preparation_seconds=.2)
                spawn.assert_not_called()


class ProbeBoundaryTest(unittest.TestCase):
    def test_maximum_outer_budget_and_cleanup_fit_durable_reservation_lease(self):
        import lean_api
        maximum=(worker.AUDITOR_BUILD_SECONDS + worker.PREPARATION_SECONDS
                 + worker.validate_timeout(30) + worker.WORKER_OVERHEAD_SECONDS)
        self.assertLessEqual(maximum, 160)
        self.assertGreaterEqual(worker.WORKER_OVERHEAD_SECONDS,
            worker.PROBE_SECONDS+2*worker.PROCESS_CLEANUP_SECONDS+4)
        self.assertLess(maximum+worker.PROCESS_CLEANUP_SECONDS,lean_api.LEASE_SECONDS)

    def test_correct_version_does_not_mask_transport_or_cleanup_failure(self):
        version=f"Lean (version 4.33.1, commit {worker.LEAN_COMMIT}, Release)".encode()
        good={"stdout":version,"stderr":b"","exit_code":0,"timed_out":False,"start_error":None,
              "output_limited":False,"limiter_applied":True,"limiter":"fixture",
              "tree_termination_confirmed":True,"reader_complete":True}
        for flags in ({"timed_out":True},{"start_error":"OutputReadIncomplete"},{"output_limited":True},
                      {"limiter_applied":False},{"tree_termination_confirmed":False},{"reader_complete":False}):
            with self.subTest(flags=flags),patch.object(worker.os,"name","nt"), \
                 patch.object(worker,"_lean_candidate",return_value=BASE/"lean_worker.py"), \
                 patch.object(worker,"bounded_process",return_value=dict(good,**flags)):
                record=worker.probe_environment()
                self.assertFalse(record["available"])
                self.assertEqual(record["error_code"],"toolchain_probe_failed")

    def test_status_caches_only_success_and_invalidates_changed_binary(self):
        with tempfile.TemporaryDirectory() as directory:
            binary=Path(directory)/"fixed-lean.exe";binary.write_bytes(b"fixture")
            with patch.object(worker,"_lean_candidate",return_value=binary), \
                 patch.object(worker,"probe_environment",return_value={"available":True,"automatic_downloads":False}) as probe, \
                 patch.object(service,"_ENV_CACHE",None),patch.object(service,"_ENV_CACHE_KEY",None):
                first=service.environment();second=service.environment()
                self.assertEqual(first["probe_state"],"fresh")
                self.assertEqual(second["probe_state"],"cached")
                self.assertEqual(probe.call_count,1)
                second["available"]=False
                self.assertTrue(service.environment()["available"])
                binary.write_bytes(b"changed fixture")
                self.assertEqual(service.environment()["probe_state"],"fresh")
                self.assertEqual(probe.call_count,2)

    def test_status_during_run_does_not_start_a_competing_probe(self):
        with patch.object(service,"_ENV_CACHE",None),patch.object(worker,"probe_environment") as probe:
            service._RUN_LOCK.acquire()
            try:record=service.environment()
            finally:service._RUN_LOCK.release()
        self.assertFalse(record["available"])
        self.assertEqual(record["error_code"],"verification_busy")
        probe.assert_not_called()

    def test_failed_probe_is_not_cached_as_success(self):
        with patch.object(service,"_ENV_CACHE",None),patch.object(worker,"probe_environment",return_value={"available":False}) as probe:
            service.environment();service.environment()
            self.assertEqual(probe.call_count,2)


if __name__=="__main__":unittest.main()
