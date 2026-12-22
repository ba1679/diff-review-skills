import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILLS = Path(__file__).resolve().parents[1] / "skills"
RUNNER = SKILLS / "diff-crosscheck/scripts/run_codex_review.py"


class ReviewConfigTest(unittest.TestCase):
    def test_codex_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session = root / "sessions/2026/01/01/rollout-test.jsonl"
            session.parent.mkdir(parents=True)
            session.touch()
            cli = root / "codex"
            cli.write_text("""#!/usr/bin/env python3
import json, sys
from pathlib import Path
if "--help" in sys.argv:
    print("--json --sandbox --output-last-message --cd resume")
else:
    Path("argv.json").write_text(json.dumps(sys.argv[1:]))
    Path(sys.argv[sys.argv.index("--output-last-message")+1]).write_text("ok")
""")
            cli.chmod(0o700)
            env = dict(os.environ, CODEX_HOME=tmp, PATH=tmp + os.pathsep + os.environ["PATH"])
            for resume in (False, True):
                for effort in (None, "high"):
                    with self.subTest(resume=resume, effort=effort):
                        cmd = [sys.executable, RUNNER, "--repo", tmp, "--brief", cli,
                               "--out-dir", tmp, "--model", "test-model"]
                        if resume:
                            cmd += ["--resume", "test"]
                        if effort:
                            cmd += ["--reasoning-effort", effort]
                        status = json.loads(subprocess.check_output(cmd, env=env))
                        args = json.loads((root / "argv.json").read_text())
                        self.assertEqual(args[args.index("--model")+1], "test-model")
                        self.assertIn('sandbox_mode="read-only"' if resume else "read-only", args)
                        self.assertEqual([a for a in args if a.startswith("model_reasoning_effort=")],
                                         ['model_reasoning_effort="high"'] if effort else [])
                        self.assertEqual(status["attempts"][-1]["requested_reasoning_effort"], effort)

    def test_first_use_save_reset_and_invalid_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, XDG_CONFIG_HOME=tmp)
            cmd = [sys.executable, SKILLS / "diff-review/scripts/config.py", "--host", "codex"]

            def read():
                return json.loads(subprocess.check_output(cmd, env=env))["config"]

            self.assertIsNone(read())
            config = {}
            for role, effort in zip(("explain", "review", "crosscheck", "codex"),
                                    (None, "high", "medium", "low")):
                config[role] = {"model": role, "reasoning_effort": effort}
            for model in ("first", "second"):
                config["review"]["model"] = model
                subprocess.check_output(cmd + ["--save", json.dumps(config)], env=env)
                self.assertEqual(read(), config)
            invalid = subprocess.run(cmd + ["--save", "{}"], env=env, capture_output=True)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertEqual(read(), config)

    def test_diagram_is_per_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, XDG_CONFIG_HOME=tmp)
            cmd = [sys.executable, SKILLS / "diff-review/scripts/config.py", "--host", "codex"]

            def run(*flags):
                return json.loads(subprocess.check_output(cmd + list(flags), env=env))

            first = run("--no-diagram")
            self.assertFalse(first["diagram"])
            path = Path(first["path"])
            self.assertFalse(path.exists())
            config = {role: {"model": None, "reasoning_effort": None}
                      for role in ("explain", "review", "crosscheck", "codex")}
            run("--save", json.dumps(config))
            self.assertFalse(run("--no-diagram")["diagram"])
            self.assertTrue(run()["diagram"])
            self.assertTrue(run("--diagram")["diagram"])
            conflict = subprocess.run(cmd + ["--diagram", "--no-diagram"], env=env, capture_output=True)
            self.assertNotEqual(conflict.returncode, 0)
            self.assertEqual(json.loads(path.read_text()), config)
            path.write_text(json.dumps(dict(config, include_explain=False)))
            self.assertTrue(run()["diagram"])
            self.assertEqual(run()["config"], config)

    def test_host_detection_and_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = [sys.executable, SKILLS / "diff-review/scripts/config.py"]
            env = {"XDG_CONFIG_HOME": tmp, "PATH": os.environ["PATH"]}
            codex = dict(env, CODEX_THREAD_ID="test")
            claude = dict(env, CLAUDECODE="1")
            both = dict(claude, CODEX_SESSION_ID="test")

            def run(session, *args):
                return json.loads(subprocess.check_output(cmd + list(args), env=session))

            config = {r: {"model": "gpt-6.2-sol", "reasoning_effort": "medium"}
                      for r in ("explain", "review", "crosscheck", "codex")}
            legacy = Path(tmp) / "diff-review/config.json"
            legacy.parent.mkdir()
            legacy.write_text(json.dumps(config))
            for session in (env, both):
                result = subprocess.run(cmd + ["--save", json.dumps(config)], env=session, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
            self.assertEqual(list(legacy.parent.iterdir()), [legacy])
            self.assertIsNone(run(claude)["config"])
            self.assertEqual(run(codex)["config"], config)
            self.assertTrue(legacy.with_name("codex.json").exists())
            other = {role: {"model": "sonnet", "reasoning_effort": "high"}
                     for role in ("explain", "review", "crosscheck")}
            other["codex"] = config["codex"]
            run(claude, "--save", json.dumps(other))
            self.assertEqual(run(both, "--host", "claude")["config"], other)
            self.assertEqual(run(codex)["config"], config)
            self.assertEqual(json.loads(legacy.read_text()), config)
            config["review"]["reasoning_effort"] = "high"
            run(codex, "--save", json.dumps(config))
            self.assertEqual(run(codex)["config"]["review"]["reasoning_effort"], "high")
            self.assertEqual(run(claude)["config"], other)
            legacy.with_name("claude.json").unlink()
            legacy.write_text(json.dumps(other))
            self.assertEqual(run(claude)["config"], other)

    def test_same_scope_with_and_without_explanation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            subprocess.check_call(["git", "init", "-q", repo])
            for value in ("base", "head"):
                (repo / "file").write_text(value)
                subprocess.check_call(["git", "add", "file"], cwd=repo)
                subprocess.check_call(["git", "-c", "user.name=test", "-c", "user.email=test@example.org",
                                       "-c", "commit.gpgsign=false", "commit", "-qm", value], cwd=repo)
            cmd = [sys.executable, SKILLS / "diff-explain/scripts/resolve_diff_scope.py",
                   "--repo", repo, "--base", "HEAD~1", "--head", "HEAD", "--run-root"]
            full = json.loads(subprocess.check_output(cmd + [root / "full"]))
            short = json.loads(subprocess.check_output(cmd + [root / "short", "--review-only"]))
            self.assertEqual(full["report_kind"], "explain")
            self.assertEqual(short["report_kind"], "review")
            self.assertTrue(short["review_only"])
            self.assertEqual(short["criteria"], full["criteria"][:1])
            self.assertEqual(len(full["criteria"]), 2)
            for ref in ("base", "head"):
                self.assertEqual(full[ref]["sha"], short[ref]["sha"])
            self.assertEqual((Path(full["run_dir"]) / "diff.patch").read_bytes(),
                             (Path(short["run_dir"]) / "diff.patch").read_bytes())
