"""Tests for the scripts that publish a package. Run: python3 -m unittest discover tests"""
import hashlib
import io
import json
import os
import pathlib
import stat
import subprocess
import tarfile
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"

# Stands in for the GitHub CLI: releases are folders in $RELEASES.
FAKE_GH = r"""#!/usr/bin/env bash
set -euo pipefail
echo "$2" >> "$RELEASES/calls"
verb="$2" dir="$RELEASES/$3"; shift 3
case "$verb" in
  view) [ -d "$dir" ] || exit 1; ls "$dir" ;;
  create|upload) mkdir -p "$dir"; for f; do case "$f" in --*) break ;; esac; [ ! -e "$dir/$(basename "$f")" ] || exit 1; cp "$f" "$dir/"; done ;;
  download) while [ $# -gt 0 ]; do case "$1" in --pattern) p="$2" ;; --dir) to="$2" ;; esac; shift; done; cp "$dir/$p" "$to/" ;;
esac
"""


def package(path, manifest='{"name": "p", "version": "1.0.0"}', extra=()):
    members = [("manifest.json", manifest.encode())] if manifest is not None else []
    with tarfile.open(path, "w:gz") as archive:
        for name, content in [*members, *extra]:
            info = name if isinstance(name, tarfile.TarInfo) else tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return path


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = pathlib.Path(folder.name)
        self.env = {**os.environ, "PLUGIN_NAME": "p", "PLUGIN_VERSION": "1.0.0", "DESCRIPTION": 'a "$(touch pwned)" `b`',
                    "GITHUB_REPOSITORY": "o/r", "GITHUB_REF_NAME": "main", "GITHUB_SHA": "abc"}

    def run_script(self, *command, cwd=None, ok=True):
        done = subprocess.run(command, cwd=cwd or self.dir, env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode == 0, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr


class CheckPackage(Case):
    def check(self, ok, **package_args):
        path = package(self.dir / "p.bkg", **package_args)
        return self.run_script("python3", SCRIPTS / "check_package.py", path, "--name", "p", "--version", "1.0.0", ok=ok)

    def test_the_package_the_descriptor_names(self):
        self.check(True, extra=[("payloads/any-any/main.py", b"")])

    def test_another_plugin_or_version(self):
        self.assertIn("not 'p' '1.0.0'", self.check(False, manifest='{"name": "other", "version": "1.0.0"}'))
        self.check(False, manifest='{"name": "p", "version": "1.0.1"}')

    def test_no_or_two_manifests(self):
        self.check(False, manifest=None)
        self.check(False, manifest="[]")
        self.check(False, manifest="{")
        self.check(False, extra=[("manifest.json", b'{"name": "p", "version": "1.0.0"}')])

    def test_links_and_paths_that_lead_out(self):
        link = tarfile.TarInfo("payloads/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        self.check(False, extra=[(link, b"")])
        self.check(False, extra=[("payloads/../../x", b"")])
        self.check(False, extra=[("/x", b"")])

    def test_not_an_archive(self):
        (self.dir / "p.bkg").write_bytes(b"text")
        self.assertIn("cannot be read", self.run_script(
            "python3", SCRIPTS / "check_package.py", self.dir / "p.bkg", "--name", "p", "--version", "1.0.0", ok=False))


class PublishRelease(Case):
    def setUp(self):
        super().setUp()
        self.releases = self.dir / "releases"
        self.releases.mkdir()
        gh = self.dir / "bin" / "gh"
        gh.parent.mkdir()
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        self.env.update(RELEASES=str(self.releases), PATH=f"{gh.parent}:{os.environ['PATH']}")
        self.bkg = package(self.dir / "p-1.0.0.bkg")

    def publish(self, ok=True):
        return self.run_script("bash", SCRIPTS / "publish-release.sh", self.bkg, ok=ok)

    def assets(self):
        return sorted(p.name for p in (self.releases / "p-1.0.0").iterdir())

    def test_the_first_time(self):
        self.publish()
        self.assertEqual(self.assets(), ["p-1.0.0.bkg", "p-1.0.0.bkg.sha256"])
        self.assertEqual((self.releases / "p-1.0.0/p-1.0.0.bkg.sha256").read_text(), hashlib.sha256(self.bkg.read_bytes()).hexdigest())

    def test_the_same_package_again_adds_the_signature(self):
        self.publish()
        (self.dir / "p-1.0.0.bkg.sig").write_text("signature")
        self.publish()
        self.assertEqual(self.assets(), ["p-1.0.0.bkg", "p-1.0.0.bkg.sha256", "p-1.0.0.bkg.sig"])
        self.publish()
        self.assertEqual((self.releases / "calls").read_text().split().count("upload"), 1)

    def test_a_published_version_does_not_change(self):
        self.publish()
        before = self.bkg.read_bytes()
        package(self.bkg, extra=[("payloads/any-any/new.py", b"")])
        self.assertIn("Raise the version", self.publish(ok=False))
        self.assertEqual((self.releases / "p-1.0.0/p-1.0.0.bkg").read_bytes(), before)


class PublishIndex(Case):
    def git(self, *args, cwd=None):
        return self.run_script("git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args, cwd=cwd)

    def setUp(self):
        super().setUp()
        self.git("init", "-q", "--bare", "-b", "main", "origin.git")
        self.git("clone", "-q", "origin.git", "catalog")
        self.catalog = self.dir / "catalog"
        self.git("switch", "-q", "-c", "main", cwd=self.catalog)
        (self.catalog / "index.json").write_text('{"version": 1, "plugins": []}')
        self.git("add", ".", cwd=self.catalog)
        self.git("commit", "-qm", "start", cwd=self.catalog)
        self.git("push", "-q", "origin", "main", cwd=self.catalog)
        self.bkg = package(self.dir / "p-1.0.0.bkg")

    def index(self):
        return json.loads(self.git("show", "main:index.json", cwd=self.dir / "origin.git"))["plugins"]

    def test_the_entry_is_put_into_the_newest_index(self):
        self.git("clone", "-q", "origin.git", "other")
        other = self.dir / "other"
        (other / "index.json").write_text('{"version": 1, "plugins": [{"name": "q"}]}')
        self.git("commit", "-qam", "another plugin", cwd=other)
        self.git("push", "-q", "origin", "main", cwd=other)

        for _ in range(2):  # the second time there is nothing to do
            self.run_script("bash", SCRIPTS / "publish-index.sh", self.bkg, cwd=self.catalog)
        ours, q = self.index()
        self.assertEqual(q, {"name": "q"})
        self.assertEqual(ours, {
            "name": "p", "version": "1.0.0", "description": self.env["DESCRIPTION"],
            "archive_url": "https://github.com/o/r/releases/download/p-1.0.0/p-1.0.0.bkg",
            "sha256": hashlib.sha256(self.bkg.read_bytes()).hexdigest(),
        })
        self.assertEqual(self.git("rev-list", "--count", "main", cwd=self.dir / "origin.git").strip(), "3")
        self.assertFalse((self.catalog / "pwned").exists())


if __name__ == "__main__":
    unittest.main()
