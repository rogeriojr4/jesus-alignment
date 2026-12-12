"""Regression tests for the queue dispatcher (stages/dispatch.sh), one per race found in review.

The dispatcher is sourced as a library (JA_DISPATCH_LIB=1) so each test can play several
dispatchers in turn and step through an exact interleaving. Slurm commands are stubs on PATH.
Run: python -m scripts.arm_e.dispatch_test
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

DISPATCH = Path(os.environ.get("JA_DISPATCH_UNDER_TEST") or Path(__file__).resolve().parent / "stages" / "dispatch.sh")
HOUR_AGO = time.time() - 3600
HOST = subprocess.run(["hostname"], capture_output=True, text=True).stdout.strip()
STAGE = "#!/bin/bash\n# needs:\n# gpus: 0\nexit 0\n"


class DispatcherCase(unittest.TestCase):
    def setUp(self):
        self.q = Path(tempfile.mkdtemp(prefix="dq_"))
        for sub in ("pending", "running", "done", "failed", "logs"):
            (self.q / sub).mkdir()
        self.bin = self.q / "bin"
        self.bin.mkdir()
        self.stub("sacct", 'echo "${JA_TEST_SACCT:-COMPLETED}"')
        self.stub("squeue", 'if [ -n "${JA_TEST_SQUEUE_ERR:-}" ]; then echo "$JA_TEST_SQUEUE_ERR" >&2; exit 1; fi; '
                            'echo "${JA_TEST_SQUEUE:-}"')
        self.stub("scontrol", 'echo "${JA_TEST_SCONTROL:-}"')
        self.alive = subprocess.Popen(["sleep", "300"])
        dead = subprocess.Popen(["true"])
        dead.wait()
        self.dead_pid = dead.pid

    def tearDown(self):
        self.alive.kill()
        self.alive.wait()
        shutil.rmtree(self.q)

    def stub(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/bin/bash\n{body}\n")
        path.chmod(0o755)

    def sh(self, script: str, env: dict | None = None) -> subprocess.CompletedProcess:
        """Run bash with the dispatcher's functions loaded, inside the test queue."""
        full = (f'JA_DISPATCH_LIB=1 source "{DISPATCH}"; cd "{self.q}"; NGPU=1; DEADLINE=$(( $(date +%s) + 36000 ))\n'
                "as() { ME=\"$1 $2 $3\"; OWN_TAG=\"$1.$2.$3\"; }\n" + script)
        run_env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "SLURM_JOB_ID": "", **(env or {})}
        return subprocess.run(["bash", "-c", full], env=run_env, capture_output=True, text=True, timeout=60)

    def put(self, folder: str, name: str, text: str = STAGE, old: bool = True) -> Path:
        path = self.q / folder / name
        path.write_text(text)
        if old:
            os.utime(path, (HOUR_AGO, HOUR_AGO))
        return path

    def names(self, folder: str) -> list[str]:
        return sorted(p.name for p in (self.q / folder).iterdir())


class ClaimAndRecovery(DispatcherCase):
    def test_a_fresh_claim_of_an_old_stage_is_never_recovered(self):
        """B1: right after the claim's mv, recovery does not take it even with no ctime grace: the
        owner file exists before the mv."""
        self.put("pending", "x.sh")
        out = self.sh(f'''hooked=0
mv() {{ command mv "$@" || return; if [ $hooked -eq 0 ] && [ "$*" = "pending/x.sh running/x.sh" ]; then
  hooked=1; ( as - "$HOST" $$; requeue_orphans ); fi; }}
as - "$HOST" {self.alive.pid}; claim x.sh || exit 9; echo "hooked=$hooked"''', {"JA_OWNER_GRACE_S": "-1"})
        self.assertIn("hooked=1", out.stdout, out.stderr)
        self.assertIn("x.sh", self.names("running"))
        self.assertEqual(self.names("pending"), [])

    def test_a_stale_recoverer_leaves_a_freshly_reclaimed_stage_alone(self):
        """Round 2, P3: R2 judged x dead; before its mv, R1 requeued x and C claimed it."""
        self.put("running", "x.sh")
        dead_file = self.q / f"running/.x.sh.owner.-.{HOST}.{self.dead_pid}"
        dead_file.write_text(f"- {HOST} {self.dead_pid}\n")
        out = self.sh(f'''eval "orig_$(declare -f owner_dead)"; done_once=0
owner_dead() {{ orig_owner_dead "$@" || return 1
  if [ $done_once -eq 0 ]; then done_once=1
    command mv running/x.sh pending/x.sh; rm -f {dead_file}
    as - "$HOST" {self.alive.pid}; claim x.sh || exit 8; as - "$HOST" $$; fi
  return 0; }}
mv() {{ case "$2" in *recovering*) echo PRIVATE;; esac; command mv "$@"; }}
recover_stage x.sh; ls -A running''')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("PRIVATE", out.stdout)
        self.assertEqual(sorted(out.stdout.split()),
                         sorted([f".x.sh.owner.-.{HOST}.{self.alive.pid}", "x.sh"]))

    def test_dead_owner_files_are_gone_before_the_stage_is_back_in_pending(self):
        """Round 2, M15: once the stage is back in pending/, no owner file of the old run is left."""
        self.put("running", "x.sh")
        (self.q / f"running/.x.sh.owner.-.{HOST}.{self.dead_pid}").write_text(f"- {HOST} {self.dead_pid}\n")
        out = self.sh('mv() { [ "$2" = pending/x.sh ] && ls -A running | grep -c owner; command mv "$@"; }; '
                      'recover_stage x.sh')
        self.assertEqual(out.stdout.split()[0], "0", out.stdout + out.stderr)
        self.assertEqual(self.names("pending"), ["x.sh"])

    def test_two_recoverers_requeue_a_stage_once(self):
        """Round 2, M16: R1 finishes the whole recovery between R2's judgement and R2's mv."""
        self.put("running", "x.sh")
        (self.q / f"running/.x.sh.owner.-.{HOST}.{self.dead_pid}").write_text(f"- {HOST} {self.dead_pid}\n")
        out = self.sh('''eval "orig_$(declare -f owner_dead)"; inner=0
owner_dead() { orig_owner_dead "$@" || return 1
  if [ $inner -eq 0 ]; then inner=1; as R1 "$HOST" 1; recover_stage x.sh; as - "$HOST" $$; fi; return 0; }
recover_stage x.sh''')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.count("requeued"), 1, out.stdout)
        self.assertEqual(self.names("pending"), ["x.sh"])
        self.assertEqual(self.names("running"), [])

    def test_a_recoverer_that_passed_every_check_still_spares_a_new_claim(self):
        """Round 2, M16: R1 recovers and C claims x after R2's last check but before R2's move."""
        self.put("running", "x.sh")
        (self.q / f"running/.x.sh.owner.-.{HOST}.{self.dead_pid}").write_text(f"- {HOST} {self.dead_pid}\n")
        out = self.sh(f'''eval "orig_$(declare -f owners_unchanged)"; once=0
owners_unchanged() {{ orig_owners_unchanged "$@" || return 1
  if [ $once -eq 0 ]; then once=1
    as R1 "$HOST" 1; recover_stage x.sh; as - "$HOST" {self.alive.pid}; claim x.sh || exit 8; as - "$HOST" $$; fi; }}
recover_stage x.sh''')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.count("requeued"), 1, out.stdout)  # R1 only
        self.assertEqual(self.names("pending"), [])
        self.assertEqual(self.names("running"), [f".x.sh.owner.-.{HOST}.{self.alive.pid}", "x.sh"])

    def test_only_one_of_two_recoverers_that_both_passed_every_check_moves_the_stage(self):
        """Round 3, P7: R1 and C act after R2's last check; R2 holds the stage privately, so R1 cannot."""
        self.put("running", "x.sh")
        (self.q / f"running/.x.sh.owner.-.{HOST}.{self.dead_pid}").write_text(f"- {HOST} {self.dead_pid}\n")
        out = self.sh(f'''eval "orig_$(declare -f owners_unchanged)"; n=0
owners_unchanged() {{ n=$((n + 1)); orig_owners_unchanged "$@" || return 1
  if [ $n -eq 2 ]; then ( as R1 "$HOST" 1; recover_stage x.sh ); ( as - "$HOST" {self.alive.pid}; claim x.sh ); fi; return 0; }}
recover_stage x.sh''')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.count("requeued"), 1, out.stdout)
        self.assertEqual(self.names("pending"), ["x.sh"])
        self.assertEqual(self.names("running"), [])

    def test_an_owner_files_name_carries_the_same_fields_as_its_content(self):
        """Guard: recover_stage may read an owner file's content after judging it only because a path's
        content never changes. That holds while the name is built from the same job, host and pid."""
        self.put("pending", "x.sh")
        out = self.sh('claim x.sh || exit 9; echo "$OWN_TAG"', {"SLURM_JOB_ID": "4242"})
        self.assertEqual(out.returncode, 0, out.stderr)
        (owner,) = [p for p in (self.q / "running").iterdir() if p.name.startswith(".x.sh.owner.")]
        self.assertEqual(owner.name, ".x.sh.owner." + out.stdout.strip())
        self.assertEqual(owner.name.removeprefix(".x.sh.owner."), owner.read_text().strip().replace(" ", "."))
        self.assertTrue(owner.read_text().startswith("4242 "))

    def test_a_claim_that_cannot_write_its_owner_file_says_so(self):
        """Round 2, Nit 8: return 2 (main then sleeps) instead of looping hot."""
        self.put("pending", "x.sh")
        out = self.sh("chmod 500 running; claim x.sh; echo rc=$?; chmod 700 running")
        self.assertIn("rc=2", out.stdout)
        self.assertEqual(self.names("pending"), ["x.sh"])

    def test_a_need_under_recovery_is_known(self):
        """Round 2, Nit 10."""
        self.put("pending", "x.sh", "#!/bin/bash\n# needs: y\n# gpus: 0\n")
        self.put("running", ".y.sh.recovering.-.h.1")
        out = self.sh("s=$(pick)")
        self.assertNotIn("no queue folder", out.stderr)

    def test_claiming_a_vanished_stage_creates_nothing(self):
        """Claiming a stage that is gone creates nothing in running/ (no empty stage that 'succeeds')."""
        out = self.sh("claim gone.sh && exit 9; ls -A running")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "")

    def test_a_finishing_dispatcher_keeps_the_next_claimers_owner_files(self):
        """B2: A files x back to pending (exit 75) and B claims it before A's cleanup: B's owners survive."""
        self.put("pending", "x.sh")
        out = self.sh(f'''as 101 "$HOST" {self.alive.pid}; claim x.sh || exit 9
eval "orig_$(declare -f file_stage)"
file_stage() {{ orig_file_stage "$@"; as 202 "$HOST" $$; claim x.sh || exit 8; as 101 "$HOST" {self.alive.pid}; }}
finish_stage x.sh 75
as 202 "$HOST" $$; echo "$ME"''')
        self.assertEqual(out.returncode, 0, out.stderr)
        b_line = out.stdout.strip().splitlines()[-1]
        b_tag = b_line.replace(" ", ".")
        self.assertEqual(self.names("running"), [f".x.sh.owner.{b_tag}", "x.sh"])

    def test_a_stage_is_recovered_only_when_every_owner_is_dead(self):
        self.put("running", "x.sh")
        host = HOST
        (self.q / f"running/.x.sh.owner.-.{host}.{self.dead_pid}").write_text(f"- {host} {self.dead_pid}\n")
        (self.q / f"running/.x.sh.owner.-.{host}.{self.alive.pid}").write_text(f"- {host} {self.alive.pid}\n")
        self.sh("requeue_orphans")
        self.assertIn("x.sh", self.names("running"))
        (self.q / f"running/.x.sh.owner.-.{host}.{self.alive.pid}").unlink()
        out = self.sh("requeue_orphans")
        self.assertEqual(self.names("pending"), ["x.sh"], out.stdout + out.stderr)
        self.assertEqual(self.names("running"), [])

    def test_a_recoverer_puts_the_stage_back_when_a_fresh_claim_appears(self):
        """Owners are checked again after the private rename; a new live owner wins."""
        self.put("running", "x.sh")
        host = HOST
        dead_file = self.q / f"running/.x.sh.owner.-.{host}.{self.dead_pid}"
        dead_file.write_text(f"- {host} {self.dead_pid}\n")
        out = self.sh(f'''eval "orig_$(declare -f owner_files)"
owner_files() {{  # the second listing runs after the private rename: a claimer got in between
  echo x >> calls; [ "$(wc -l < calls)" -eq 2 ] && echo "- $HOST {self.alive.pid}" > "running/.x.sh.owner.-.$HOST.{self.alive.pid}"
  orig_owner_files "$@"
}}
recover_stage x.sh; ls -A running pending''')
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("x.sh", self.names("running"), out.stdout + out.stderr)
        self.assertEqual(self.names("pending"), [])
        self.assertTrue(dead_file.exists())

    def test_a_stage_without_owner_files_is_judged_by_ctime(self):
        self.put("running", "x.sh")  # old mtime, fresh ctime (just written)
        self.sh("requeue_orphans")
        self.assertIn("x.sh", self.names("running"))
        self.sh("requeue_orphans", env={"JA_OWNER_GRACE_S": "-1"})
        self.assertEqual(self.names("pending"), ["x.sh"])

    def test_a_stage_left_by_a_dead_recoverer_is_put_back(self):
        host = HOST
        self.put("running", f".x.sh.recovering.-.{host}.{self.dead_pid}")
        self.sh("drop_dead_strays")
        self.assertEqual(self.names("running"), ["x.sh"])

    def test_owner_files_of_a_stage_under_recovery_are_left_to_its_recoverer(self):
        """Round 4, nit 2."""
        self.put("running", f".x.sh.recovering.-.{HOST}.{self.alive.pid}")
        dead = self.q / f"running/.x.sh.owner.-.{HOST}.{self.dead_pid}"
        dead.write_text(f"- {HOST} {self.dead_pid}\n")
        self.sh("drop_dead_strays")
        self.assertTrue(dead.exists())

    def test_dead_stray_owner_files_are_dropped(self):
        host = HOST
        (self.q / f"running/.y.sh.owner.-.{host}.{self.dead_pid}").write_text(f"- {host} {self.dead_pid}\n")
        (self.q / f"running/.z.sh.owner.-.{host}.{self.alive.pid}").write_text(f"- {host} {self.alive.pid}\n")
        self.sh("drop_dead_strays")
        self.assertEqual(self.names("running"), [f".z.sh.owner.-.{host}.{self.alive.pid}"])


class OwnerLiveness(DispatcherCase):
    def dead(self, line: str, env: dict | None = None) -> bool:
        (self.q / "owner").write_text(line + "\n")
        return self.sh("owner_dead owner", env).returncode == 0

    def test_a_requeued_job_recovers_its_own_stage(self):
        """S1: same job id, other host or dead pid: the earlier run of this job is gone."""
        env = {"SLURM_JOB_ID": "77", "JA_TEST_SACCT": "RUNNING"}
        self.assertTrue(self.dead(f"77 otherhost {self.alive.pid}", env))
        self.assertTrue(self.dead(f"77 {HOST} {self.dead_pid}", env))
        self.assertFalse(self.dead(f"77 {HOST} {self.alive.pid}", env))

    def test_another_job_is_dead_only_when_sacct_and_squeue_agree(self):
        """S2: any query error counts as alive."""
        self.assertFalse(self.dead("88 h 1", {"JA_TEST_SACCT": "RUNNING"}))
        self.assertFalse(self.dead("88 h 1", {"JA_TEST_SACCT": "COMPLETED", "JA_TEST_SQUEUE": "88"}))
        self.assertTrue(self.dead("88 h 1", {"JA_TEST_SACCT": "COMPLETED", "JA_TEST_SQUEUE": ""}))
        self.assertTrue(self.dead("88 h 1", {"JA_TEST_SACCT": "TIMEOUT",
                                             "JA_TEST_SQUEUE_ERR": "slurm_load_jobs error: Invalid job id specified"}))
        self.assertFalse(self.dead("88 h 1", {"JA_TEST_SACCT": "COMPLETED", "JA_TEST_SQUEUE_ERR": "connection refused"}))
        self.stub("sacct", "exit 1")
        self.assertFalse(self.dead("88 h 1"))


class FilingAndHeaders(DispatcherCase):
    def test_success_clears_the_tried_marker(self):
        """S6."""
        self.put("pending", "x.sh")
        (self.q / "failed/.x.sh.tried").touch()
        self.sh("claim x.sh; finish_stage x.sh 0")
        self.assertEqual(self.names("done"), ["x.sh"])
        self.assertEqual(self.names("failed"), [])
        self.assertEqual(self.names("running"), [])

    def test_blocked_stage_carries_its_retry_delay_when_it_reappears(self):
        """S3: the retry file exists before the stage is back in pending/."""
        self.put("pending", "x.sh")
        out = self.sh('claim x.sh; eval "orig_$(declare -f file_stage)"\n'
                      'file_stage() { [ -e pending/.x.sh.retry_after ] || echo MISSING; orig_file_stage "$@"; }\n'
                      "finish_stage x.sh 76; pick")
        self.assertNotIn("MISSING", out.stdout)
        self.assertNotIn("pending/x.sh", out.stdout)  # not picked before the delay

    def test_malformed_gpus_header_moves_the_stage_to_failed(self):
        """S5."""
        self.put("pending", "bad.sh", "#!/bin/bash\n# gpus: two\n")
        out = self.sh("pick")
        self.assertEqual(self.names("failed"), ["bad.sh"])
        self.assertIn("malformed", out.stderr)

    def test_header_lines_after_the_first_ten_are_ignored(self):
        self.put("pending", "x.sh", "#!/bin/bash\n" + "#\n" * 10 + "# gpus: 8\n")
        out = self.sh("gpus_needed pending/x.sh")
        self.assertEqual(out.stdout.strip(), "1")

    def test_trailing_space_or_cr_in_a_header_is_accepted(self):
        self.put("pending", "x.sh", "#!/bin/bash\r\n# gpus: 1 \r\n")
        out = self.sh("reject_malformed pending/x.sh && echo REJECTED; gpus_needed pending/x.sh")
        self.assertEqual(out.stdout.split(), ["1"])

    def test_a_stage_that_cannot_be_filed_stays_owned(self):
        """Round 2, Should 6: keep the owner file so nobody reruns a finished stage."""
        self.put("pending", "x.sh")
        out = self.sh("claim x.sh; chmod 500 done; finish_stage x.sh 0; chmod 700 done; ls -A running")
        self.assertIn("file it by hand", out.stderr)
        names = out.stdout.split()
        self.assertIn("x.sh", names)
        self.assertEqual(sum(n.startswith(".x.sh.owner.") for n in names), 1)

    def test_unknown_needs_are_logged_once(self):
        """pick runs in a command substitution in main, so the record must survive subshells."""
        self.put("pending", "x.sh", "#!/bin/bash\n# needs: nowhere\n# gpus: 0\n")
        out = self.sh("for i in 1 2 3; do s=$(pick); done")
        self.assertEqual(out.stderr.count("needs nowhere"), 1)

class Deadline(DispatcherCase):
    def test_deadline_falls_back_to_scontrol_then_one_hour(self):
        """S7."""
        self.stub("squeue", "exit 1")
        env = {"SLURM_JOB_ID": "5", "JA_TEST_SCONTROL": "JobId=5 EndTime=2030-01-01T00:00:00 Deadline=N/A"}
        out = self.sh("job_deadline", env)
        expected = int(self.sh("to_epoch 2030-01-01T00:00:00").stdout)
        self.assertEqual(int(out.stdout.strip()), expected)
        out = self.sh("job_deadline", {"SLURM_JOB_ID": "5"})
        self.assertAlmostEqual(int(out.stdout.strip()), time.time() + 3600, delta=30)
        self.assertIn("unknown", out.stderr)


class FullRuns(DispatcherCase):
    def run_dispatchers(self, count: int, names: list[str], body: str) -> list[str]:
        for name in names:
            self.put("pending", name, f"#!/bin/bash\n# needs:\n# gpus: 0\necho {name} >> \"{self.q}/ran.txt\"\n{body}\n")
        env = dict(os.environ, JA_QUEUE=str(self.q), JA_RETRY_DELAY_S="1", JA_POLL_S="1", SLURM_JOB_ID="",
                   CUDA_VISIBLE_DEVICES="0", PATH=f"{self.bin}:{os.environ['PATH']}")
        procs = [subprocess.Popen(["bash", str(DISPATCH)], env=env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True) for _ in range(count)]
        outs = [p.communicate(timeout=120)[0] for p in procs]
        return outs

    def test_racing_dispatchers_run_each_stage_exactly_once(self):
        names = [f"s{i:02d}.sh" for i in range(8)]
        outs = self.run_dispatchers(3, names, "sleep 0.3")
        self.assertEqual(sorted((self.q / "ran.txt").read_text().split()), names, "\n".join(outs))
        self.assertEqual(self.names("done"), names)
        self.assertEqual(self.names("running"), [])

    def test_a_stage_that_appears_during_the_idle_check_still_runs(self):
        """S3: pick once more before the idle exit."""
        out = self.sh(r'''n=0
worth_waiting() { n=$((n + 1)); [ $n -eq 1 ] && printf '#!/bin/bash\n# gpus: 0\necho y >> ran.txt\n' > pending/y.sh; return 1; }
main''', {"JA_QUEUE": str(self.q), "CUDA_VISIBLE_DEVICES": "0"})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual((self.q / "ran.txt").read_text().split(), ["y"])

class MainLoop(DispatcherCase):
    def test_exit_codes_file_each_stage_and_75_stops_the_job(self):
        """Round 5, Should 2: 3 is retried later, 76 waits, 75 goes back and ends the job, so d never runs."""
        for name, code in (("a.sh", 3), ("b.sh", 76), ("c.sh", 75), ("d.sh", 0)):
            self.put("pending", name, f"#!/bin/bash\n# gpus: 0\necho ran-{name}\nexit {code}\n")
        out = self.sh("main", {"JA_QUEUE": str(self.q), "CUDA_VISIBLE_DEVICES": "0", "JA_RETRY_DELAY_S": "3600"})
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(self.names("done"), [])
        self.assertEqual(self.names("failed"), [".a.sh.tried"])
        self.assertEqual(self.names("pending"), [".a.sh.retry_after", ".b.sh.retry_after", "a.sh", "b.sh", "c.sh", "d.sh"])
        self.assertIn("ran-c.sh", (self.q / "logs/c-local.log").read_text())
        self.assertFalse((self.q / "logs/d-local.log").exists())

    def test_a_retry_in_the_same_job_keeps_the_first_failure_in_the_log(self):
        self.put("pending", "a.sh", "#!/bin/bash\n# gpus: 0\necho attempt\nexit 3\n")
        self.sh("main", {"JA_QUEUE": str(self.q), "CUDA_VISIBLE_DEVICES": "0", "JA_RETRY_DELAY_S": "1", "JA_POLL_S": "1"})
        log = (self.q / "logs/a-local.log").read_text()
        self.assertEqual(log.count("attempt"), 2)
        self.assertEqual(self.names("failed"), [".a.sh.tried", "a.sh"])

    def test_a_stage_cannot_read_the_dispatchers_stdin(self):
        self.put("pending", "a.sh", "#!/bin/bash\n# gpus: 0\nread -t 5 line && echo got-$line\nexit 0\n")
        full = (f'JA_DISPATCH_LIB=1 source "{DISPATCH}"; main')
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "SLURM_JOB_ID": "", "JA_QUEUE": str(self.q),
               "CUDA_VISIBLE_DEVICES": "0"}
        subprocess.run(["bash", "-c", full], input="secret\n", env=env, capture_output=True, text=True, timeout=60)
        self.assertNotIn("got-", (self.q / "logs/a-local.log").read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
