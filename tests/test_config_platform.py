"""Windows branches use fakes off Windows; native ACL tests use isolated homes."""
import contextlib
import errno
import io
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import config_backup
import config_platform
import configure


class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_preview_does_not_import_unix_locking_or_write_targets(self):
        home = self.root / "untouched"
        script = '''import sys
from pathlib import Path
sys.modules["fcntl"] = None
sys.path.insert(0, sys.argv[1])
import configure
configure.main(["install", "--clients", "opencode", "--home", sys.argv[2]])
'''
        result = subprocess.run([sys.executable, "-c", script, str(ROOT / "scripts"), str(home)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(home.exists())

    def test_windows_directory_uses_acl_instead_of_posix_ownership(self):
        directory = self.root / "private"
        with patch.object(config_platform, "WINDOWS", True), patch.object(config_platform, "WindowsSecurity") as security:
            with patch.object(os, "getuid", side_effect=AssertionError("Unix ownership"), create=True):
                config_platform.private_directory(directory)
        security.return_value.protect.assert_called_once_with(directory, directory=True)

    def test_windows_write_protects_empty_temporary_then_preserves_target_acl(self):
        target = self.root / "config.json"
        target.write_bytes(b"original")
        security = Mock()

        def protect(path):
            self.assertEqual(path.read_bytes(), b"")
            self.assertEqual(target.read_bytes(), b"original")

        def preserve(source, destination):
            self.assertEqual(source, target)
            self.assertEqual(source.read_bytes(), b"original")
            self.assertEqual(destination.read_bytes(), b"replacement")

        security.protect.side_effect = protect
        security.preserve.side_effect = preserve
        with patch.object(config_platform, "WINDOWS", True), patch.object(config_platform, "WindowsSecurity", return_value=security):
            with patch.object(os, "fchmod", side_effect=AssertionError("Unix permissions"), create=True):
                configure.atomic_write(target, b"replacement")
        self.assertEqual(target.read_bytes(), b"replacement")
        security.protect.assert_called_once()
        security.preserve.assert_called_once()
        self.assertEqual(list(self.root.glob(".ai-workbench-*")), [])

    def test_windows_acl_failure_leaves_target_unchanged_and_removes_temporary(self):
        target = self.root / "config.json"
        target.write_bytes(b"original")
        with patch.object(config_platform, "WINDOWS", True), patch.object(config_platform, "WindowsSecurity") as security:
            security.return_value.protect.side_effect = OSError("ACL unavailable")
            with self.assertRaisesRegex(OSError, "ACL unavailable"):
                configure.atomic_write(target, b"replacement")
        self.assertEqual(target.read_bytes(), b"original")
        self.assertEqual(list(self.root.glob(".ai-workbench-*")), [])

    def test_missing_windows_dependency_does_not_fall_back_to_chmod(self):
        target = self.root / "config.json"
        with patch.object(config_platform, "WINDOWS", True), patch.dict(sys.modules, {"win32api": None}):
            with self.assertRaisesRegex(ValueError, "requires pywin32"):
                configure.atomic_write(target, b"replacement")
        self.assertFalse(target.exists())
        self.assertEqual(list(self.root.glob(".ai-workbench-*")), [])

    def test_acl_preservation_failure_does_not_replace_target(self):
        target = self.root / "config.json"
        target.write_bytes(b"original")
        with patch.object(config_platform, "WINDOWS", True), patch.object(config_platform, "WindowsSecurity") as security:
            security.return_value.preserve.side_effect = OSError("Cannot preserve DACL")
            with self.assertRaisesRegex(OSError, "Cannot preserve DACL"):
                configure.atomic_write(target, b"replacement")
        self.assertEqual(target.read_bytes(), b"original")
        self.assertEqual(list(self.root.glob(".ai-workbench-*")), [])

    def test_windows_lock_is_nonblocking_and_releases_on_failure(self):
        backend = SimpleNamespace(LK_NBLCK=1, LK_UNLCK=0, locking=Mock())
        with patch.object(config_platform, "WINDOWS", True), patch.object(config_platform, "WindowsSecurity"):
            with patch.dict(sys.modules, {"msvcrt": backend}):
                with self.assertRaisesRegex(RuntimeError, "operation failed"):
                    with config_platform.install_lock(self.root / "install.lock"):
                        raise RuntimeError("operation failed")
        self.assertEqual([call.args[1:] for call in backend.locking.call_args_list], [(1, 1), (0, 1)])
        fd = backend.locking.call_args_list[0].args[0]
        with self.assertRaises(OSError):
            os.fstat(fd)

    def test_windows_busy_lock_fails_without_entering_operation(self):
        backend = SimpleNamespace(LK_NBLCK=1, LK_UNLCK=0,
                                  locking=Mock(side_effect=OSError(errno.EACCES, "locked")))
        with patch.object(config_platform, "WINDOWS", True), patch.object(config_platform, "WindowsSecurity"):
            with patch.dict(sys.modules, {"msvcrt": backend}):
                with self.assertRaisesRegex(ValueError, "Another configuration operation"):
                    with config_platform.install_lock(self.root / "install.lock"):
                        self.fail("A busy lock entered the operation")
        self.assertEqual(backend.locking.call_count, 1)

    def test_reparse_points_are_rejected_without_reading_contents(self):
        path = Mock()
        path.lstat.return_value = SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
        with self.assertRaisesRegex(ValueError, "reparse point"):
            config_backup.read_target(path)
        path.read_bytes.assert_not_called()


class WindowsACLTests(unittest.TestCase):
    def security(self):
        security = config_platform.WindowsSecurity.__new__(config_platform.WindowsSecurity)
        security.api = SimpleNamespace(
            SE_FILE_OBJECT=1, OWNER_SECURITY_INFORMATION=1, DACL_SECURITY_INFORMATION=4,
            PROTECTED_DACL_SECURITY_INFORMATION=0x80000000, UNPROTECTED_DACL_SECURITY_INFORMATION=0x20000000,
            SE_DACL_PROTECTED=0x1000, ACL_REVISION=2, OBJECT_INHERIT_ACE=1, CONTAINER_INHERIT_ACE=2,
            ACL=Mock(), GetNamedSecurityInfo=Mock(), SetNamedSecurityInfo=Mock(),
        )
        security.sid = "current-user-sid"
        security.full_access = 0x1F01FF
        security.error = OSError
        return security

    def test_private_acl_is_protected_and_grants_only_current_user(self):
        for directory in (False, True):
            with self.subTest(directory=directory):
                security = self.security()
                descriptor = security.api.GetNamedSecurityInfo.return_value
                descriptor.GetSecurityDescriptorOwner.return_value = security.sid
                descriptor.GetSecurityDescriptorControl.return_value = (0x1000, 1)
                acl = security.api.ACL.return_value
                descriptor.GetSecurityDescriptorDacl.return_value = acl
                acl.GetAceCount.return_value = 1
                acl.GetAce.return_value = ((0, 3 if directory else 0), security.full_access, security.sid)
                security.protect(Path("private"), directory=directory)
                acl.AddAccessAllowedAceEx.assert_called_once_with(2, 3 if directory else 0,
                                                                  security.full_access, security.sid)
                security.api.SetNamedSecurityInfo.assert_called_once_with(
                    "private", 1, 0x80000004, None, None, acl, None)

    def test_foreign_owner_is_rejected_before_acl_changes(self):
        security = self.security()
        security.api.GetNamedSecurityInfo.return_value.GetSecurityDescriptorOwner.return_value = "another-user"
        with self.assertRaisesRegex(ValueError, "current user"):
            security.protect(Path("private"))
        security.api.SetNamedSecurityInfo.assert_not_called()

    def test_unenforced_acl_is_not_accepted(self):
        security = self.security()
        descriptor = security.api.GetNamedSecurityInfo.return_value
        descriptor.GetSecurityDescriptorOwner.return_value = security.sid
        descriptor.GetSecurityDescriptorControl.return_value = (0, 1)
        with self.assertRaisesRegex(OSError, "did not enforce"):
            security.protect(Path("private"))

    def test_existing_dacl_and_inheritance_setting_are_preserved(self):
        for protected in (False, True):
            with self.subTest(protected=protected):
                security = self.security()
                descriptor = security.api.GetNamedSecurityInfo.return_value
                descriptor.GetSecurityDescriptorOwner.return_value = security.sid
                descriptor.GetSecurityDescriptorControl.return_value = (0x1000 if protected else 0, 1)
                descriptor.GetSecurityDescriptorDacl.return_value.GetAceCount.return_value = 0
                security.preserve(Path("original"), Path("temporary"))
                security.api.SetNamedSecurityInfo.assert_called_once_with(
                    "temporary", 1, 4 | (0x80000000 if protected else 0x20000000),
                    None, None, descriptor.GetSecurityDescriptorDacl.return_value, None)

    def test_changed_existing_access_policy_aborts_replacement(self):
        security = self.security()
        source, destination = Mock(), Mock()
        for descriptor in (source, destination):
            descriptor.GetSecurityDescriptorOwner.return_value = security.sid
            descriptor.GetSecurityDescriptorControl.return_value = (0x1000, 1)
        source.GetSecurityDescriptorDacl.return_value.GetAceCount.return_value = 1
        destination.GetSecurityDescriptorDacl.return_value.GetAceCount.return_value = 0
        security.api.GetNamedSecurityInfo.side_effect = [source, destination]
        with self.assertRaisesRegex(OSError, "did not preserve"):
            security.preserve(Path("original"), Path("temporary"))


@unittest.skipUnless(os.name == "nt", "Native Windows ACLs require Windows and pywin32")
class NativeWindowsTests(unittest.TestCase):
    def test_install_backup_and_restore_preserve_existing_acl(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            home = Path(temporary) / "Unicode ž home"
            target = home / ".config/opencode/opencode.jsonc"
            target.parent.mkdir(parents=True)
            original = '// User setting: žluťoučký\n{"custom": true}\n'.encode()
            target.write_bytes(original)
            security = config_platform.WindowsSecurity()
            before = security.descriptor(target).GetSecurityDescriptorDacl()
            before_aces = [before.GetAce(index) for index in range(before.GetAceCount())]
            snapshot = configure.apply_plan(configure.install_plan(home, ["opencode", "codex"]))
            after = security.descriptor(target).GetSecurityDescriptorDacl()
            self.assertEqual([after.GetAce(index) for index in range(after.GetAceCount())], before_aces)
            for path in [snapshot, *snapshot.iterdir()]:
                acl = security.descriptor(path).GetSecurityDescriptorDacl()
                self.assertEqual(acl.GetAceCount(), 1)
                self.assertEqual(acl.GetAce(0)[2], security.sid)
            _, plan = config_backup.restore_plan(snapshot, configure.validate_contents)
            configure.apply_plan(configure.Plan(home, plan), operation="restore", restores=snapshot)
            self.assertEqual(target.read_bytes(), original)
            self.assertFalse((home / ".codex/config.toml").exists())
